# SPDX-License-Identifier: Apache-2.0
# Portions ported from whisperian/cohere-transcribe-2.0-nano-onnx @0f160e8
# (transcribe.py, unpack.py); rewritten in numpy. Licence text: licenses/Apache-2.0.txt.
# The rest of Hemsa is MIT (LICENSE).
"""Optional Cohere Transcribe 2 Nano (onnxruntime) for meetings AND, by choice, dictation.

Why it exists: 14 languages including Arabic, which Parakeet v2 (English only) cannot do,
and which Whisper failed at on this PC (learnings.md, 2026-09-29).

The model is the community ONNX conversion `whisperian/cohere-transcribe-2.0-nano-onnx`
(Apache-2.0; decoder by Masterx; original model by Cohere Labs). This file is a numpy
port of that repo's `transcribe.py` - no torch, no tokenizers - so the only new runtime is
onnxruntime. Its weights ship byte-shuffled and gzipped (`*.bsgz`); `_unpack` restores
them in place on first load, checking the SHA-256 the bundle's config.json pins.

Not bundled. Choosing Cohere starts a one-time download (~276 MB) of the files below,
pinned to one revision and checked against SHA-256s taken from Hugging Face's own LFS oids
(small git files: hashed from a copy fetched at that revision). Same transport rules as
the Parakeet download. A missing model is still an ERROR at meeting time, never a fall
back to Parakeet - same rule and same reason as whisper_engine. Dictation keeps the
same rule: Arabic speech decoded by an English-only model is confident nonsense.

Mode is always "verbatim": the "clean" prompt lets the model drop and reword speech in
the recognition pass, the same risk the cleanup guards exist for, with nothing checking.
"""

import gzip
import hashlib
import json
import logging
import re
import threading
import time

import numpy as np

from . import config
from .model_manifest import ModelFile

log = logging.getLogger("hemsa.cohere")

MODEL_DIR = "cohere-transcribe-2.0-nano"
ENGINE_NAME = "Cohere Transcribe 2 Nano"
CHUNK_S = 30            # the model takes up to 35 s; longform cuts on silence below this
GRAPHS = ("encoder", "cache_init", "decoder")
# the bundle's prompt keys. A fixed language matters for dictation: the output carries no
# language tag, so under "auto" a Latin-script language would get the English passes.
LANGUAGES = (("en", "English"), ("ar", "Arabic"), ("auto", "Auto-detect"),
             ("de", "German"), ("el", "Greek"), ("es", "Spanish"), ("fr", "French"),
             ("it", "Italian"), ("ja", "Japanese"), ("ko", "Korean"), ("nl", "Dutch"),
             ("pl", "Polish"), ("pt", "Portuguese"), ("vi", "Vietnamese"), ("zh", "Chinese"))
_BYTE = re.compile(r"<0x([0-9A-Fa-f]{2})>")

REPO = "whisperian/cohere-transcribe-2.0-nano-onnx"
REVISION = "0f160e8363f4febc59b4d8524a12239995f25b5f"
BASE_URL = f"https://huggingface.co/{REPO}/resolve/{REVISION}"
FILES = (
    ModelFile("config.json", 11722,
              "116dbc63cec3d0e1b0400ae0cc97e834b6e8367229179e69c83798c566786a4f"),
    ModelFile("tokenizer.json", 1816684,
              "e1d0e811976d86979b8d4320d26b52c626b45588b1d9bb39846613bdb054fee5"),
    ModelFile("frontend.f32", 133184,
              "9146ac7cbdcc9daa9d28e4ef7ee9959b44a6990a30e8af2698ead4ab49176f9f"),
    ModelFile("LICENSE", 11358,
              "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
    ModelFile("NOTICE.md", 1047,
              "04a97d8d67c65624225f57f43a505157ec20eb997070364bc628c118c76ce374"),
    ModelFile("encoder/model.onnx", 524810,
              "b691c5c0c0c446a8fd6b44de428eff7041c0f49ca06c86ccb7fd0f9b5effaa33"),
    ModelFile("encoder/model.onnx.data.bsgz", 205877976,
              "c1bbe19608d61f0296c2c3e54b7423e68ead2a347bef7350dd688d5f434d4ea9"),
    ModelFile("cache_init/model.onnx", 11955,
              "a890b3b7f34edc7a721852155380418f3cc95c8f88204c07a4005aa8756b7888"),
    ModelFile("cache_init/model.onnx.data.bsgz", 4206269,
              "95a43b7152f665fe9616e9fa5886bed9f3ed9b69bb99b214d4b811c4d2213cc6"),
    ModelFile("decoder/model.onnx", 235381,
              "29a52b7c228dce41c68e9ca404449d29de05280aa237fe48c3ce655a6de3a8fa"),
    ModelFile("decoder/model.onnx.data.bsgz", 70880047,
              "eedfd7c657c4ac80c3d81348776754c6d99d62d7480e07b7f0394064800c6225"),
)
DOWNLOAD_BYTES = sum(f.size for f in FILES)
UNPACKED_EXTRA = 487_442_432      # the three .data files, written beside the packed ones


class CohereUnavailable(Exception):
    """Model files or runtime missing - the message is shown to the user."""


def model_dir(cfg: dict):
    return config.models_dir(cfg).parent / MODEL_DIR


def _bundle(d) -> dict:
    return json.loads((d / "config.json").read_text(encoding="utf-8"))["onnx_bundle"]


def _todo(d) -> list:
    """Files still to fetch. A packed file whose unpacked twin exists is done: the
    twin only appears after its checksum passed (written as .part, then renamed)."""
    out = []
    for f in FILES:
        p = d / f.name
        if f.name.endswith(".bsgz") and p.with_suffix("").is_file():
            continue
        try:
            if p.stat().st_size == f.size:
                continue
        except OSError:
            pass
        out.append(f)
    return out


def available(cfg: dict) -> bool:
    """Every file is there, unpacked or still packed."""
    return not _todo(model_dir(cfg))


# One download per process, shared by Settings and the Meetings page.
_dl = {"state": "idle", "done": 0, "total": 0, "error": ""}
_dl_lock = threading.Lock()


def start_download(cfg: dict) -> None:
    """Fetch, verify and unpack in the background. A no-op while one is running."""
    d = model_dir(cfg)
    with _dl_lock:
        if _dl["state"] in ("downloading", "unpacking"):
            return
        _dl.update(state="downloading", done=0, total=0, error="")

    def work():
        from . import download            # pulls in requests; only when actually fetching
        try:
            download.run(d, lambda done, total, _n: _dl.update(done=done, total=total),
                         files=_todo(d), base_url=BASE_URL, extra_space=UNPACKED_EXTRA)
            _dl["state"] = "unpacking"
            _unpack(d, _bundle(d)["files"], _bundle(d)["storage_block_bytes"])
            _dl["state"] = "done"
            log.info("cohere model ready")
        except Exception as exc:
            log.exception("cohere download failed")
            _dl.update(state="error", error=str(exc) or type(exc).__name__)

    threading.Thread(target=work, daemon=True, name="cohere-download").start()


def ensure(cfg: dict, retry: bool = False) -> None:
    """Start the download if Cohere is chosen and its model is missing. After a
    failure only an explicit choice (retry=True) tries again, so a page refreshing
    its message can never loop a failing download."""
    if not chosen(cfg) or available(cfg) or busy():
        return
    if _dl["state"] != "error" or retry:
        start_download(cfg)


def chosen(cfg: dict) -> bool:
    return "cohere" in (cfg.get("meeting_engine"), cfg.get("dictation_engine"))


def busy() -> bool:
    return _dl["state"] in ("downloading", "unpacking")


def status(cfg: dict) -> tuple[str, bool] | None:
    """(message, is_problem) for the engine pickers; None when the model is ready."""
    if _dl["state"] == "downloading":
        pct = 100 * _dl["done"] // _dl["total"] if _dl["total"] else 0
        return (f"Downloading the Cohere model once ({DOWNLOAD_BYTES >> 20} MB): {pct}%. "
                "Hemsa can use it when this finishes.", False)
    if _dl["state"] == "unpacking":
        return "Unpacking and checking the Cohere model...", False
    if available(cfg):
        return None
    if _dl["state"] == "error":
        return (f"Cohere download failed: {_dl['error']}. Choose Cohere again to retry.",
                True)
    return "Cohere model not downloaded yet.", True


def _unpack(d, files: dict, block: int) -> None:
    """Port of the conversion's unpack.py: restore each byte-shuffled gzip file in
    place, refusing a result whose size or SHA-256 differs from the pinned one."""
    for name, e in files.items():
        target = d / name
        if target.is_file() or e["encoding"] == "raw":
            continue
        if e["encoding"] != "byte-shuffle-gzip-v1":
            raise CohereUnavailable(f"Unknown packing {e['encoding']} for {name}")
        tmp = target.with_suffix(target.suffix + ".part")
        digest = hashlib.sha256()
        with gzip.open(d / e["asset"], "rb") as src, tmp.open("wb") as out:
            remaining = e["bytes"]
            while remaining:
                count = min(remaining, block)
                chunk = src.read(count)
                if len(chunk) != count:
                    raise CohereUnavailable(f"{e['asset']} is truncated")
                aligned = count // 4 * 4
                restored = (np.frombuffer(chunk[:aligned], np.uint8).reshape(4, -1).T
                            .tobytes() + chunk[aligned:])
                out.write(restored)
                digest.update(restored)
                remaining -= count
        if digest.hexdigest() != e["sha256"]:
            tmp.unlink()
            raise CohereUnavailable(f"{name} failed its checksum after unpacking")
        tmp.replace(target)
        (d / e["asset"]).unlink()      # verified copy exists; the packed one is ~276 MB dead weight
        log.info("unpacked %s", name)


def features(audio: np.ndarray, tables: np.ndarray, c: dict) -> dict:
    """16 kHz mono float32 -> normalised 128-band log-mel, as transcribe.py's
    features() (torch.stft, center=True, zero padding) but in numpy."""
    n = len(audio)
    hop, win, fft = c["hop_size"], c["window_size"], c["fft_size"]
    valid = n // hop
    if valid < 2:
        return {}
    # transcribe.py dithers with torch's RNG; any tiny seeded noise serves the purpose
    x = audio.astype(np.float32) + c["dither"] * np.random.default_rng(n).standard_normal(
        n).astype(np.float32)
    x = np.concatenate((x[:1], x[1:] - c["preemphasis"] * x[:-1]))
    window = np.zeros(fft, np.float32)
    left = (fft - win) // 2                       # torch centres a short window
    window[left:left + win] = tables[:win]
    mel = tables[win:].reshape(c["feature_bins"], -1)
    x = np.pad(x, fft // 2)
    frames = 1 + (len(x) - fft) // hop
    idx = np.arange(fft)[None, :] + hop * np.arange(frames)[:, None]
    power = np.abs(np.fft.rfft(x[idx] * window, axis=1)) ** 2          # [frames, bins]
    values = np.log(power @ mel.T + 2 ** -24).astype(np.float32)[None]  # [1, frames, 128]
    mask = np.arange(values.shape[1])[None, :] < valid
    m = mask[..., None]
    mean = (values * m).sum(1, keepdims=True) / valid
    var = (((values * m) - mean) ** 2 * m).sum(1, keepdims=True) / (valid - 1)
    values = (values - mean) / (np.sqrt(var) + 1e-5) * m
    return {"input_features": values.astype(np.float32), "attention_mask": mask}


def _canon(name: str) -> str:
    return name.removeprefix("input.").removeprefix("output.")


def _run(session, values: dict) -> dict:
    out = session.run(None, {i.name: values[_canon(i.name)] for i in session.get_inputs()})
    return {_canon(o.name): v for o, v in zip(session.get_outputs(), out)}


class Detokenizer:
    """Vocab-only decode of the BPE tokenizer.json: specials dropped, U+2581 -> space,
    <0xNN> byte-fallback pieces joined as UTF-8."""

    def __init__(self, path):
        t = json.loads(path.read_text(encoding="utf-8"))
        self.pieces = {i: p for p, i in t["model"]["vocab"].items()}
        self.special = {a["id"] for a in t["added_tokens"] if a.get("special")}

    def decode(self, ids) -> str:
        out = bytearray()
        for i in ids:
            if i in self.special or i not in self.pieces:
                continue
            piece = self.pieces[i]
            b = _BYTE.fullmatch(piece)
            out += bytes([int(b.group(1), 16)]) if b else piece.replace(
                "▁", " ").encode("utf-8")
        return out.decode("utf-8", errors="replace").strip()


class CohereEngine:
    """Same transcribe(audio) contract as engine.Engine. Load per meeting, then drop:
    it holds about 1 GB while alive."""

    def __init__(self, cfg: dict, lang: str | None = None):
        d = model_dir(cfg)
        if busy():
            raise CohereUnavailable(
                "The Cohere model is still downloading. Retry this meeting when "
                "Settings says it is ready.")
        if not available(cfg):
            raise CohereUnavailable(
                f"Cohere model not found in {d}. Choose Cohere again in Settings to "
                "download it, or choose Parakeet.")
        try:
            import onnxruntime as ort
        except Exception as exc:
            raise CohereUnavailable(f"Cohere runtime missing ({exc})") from exc
        self.c = _bundle(d)
        _unpack(d, self.c["files"], self.c["storage_block_bytes"])
        lang = lang or cfg.get("meeting_language", "en")
        self.lang = lang
        self.prompt = self.c["prompts"].get(lang, self.c["prompts"]["en"])["verbatim"]
        t0 = time.perf_counter()
        ort.disable_telemetry_events()
        self.sessions = []
        for g in GRAPHS:
            o = ort.SessionOptions()
            o.intra_op_num_threads = 4
            o.inter_op_num_threads = 1
            o.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            o.enable_cpu_mem_arena = g == "decoder"
            self.sessions.append(ort.InferenceSession(
                str(d / g / "model.onnx"), o, providers=["CPUExecutionProvider"]))
        self.tables = np.fromfile(d / "frontend.f32", dtype="<f4")
        self.tok = Detokenizer(d / "tokenizer.json")
        log.info("cohere nano loaded in %.1f s (%s)", time.perf_counter() - t0, lang)

    def transcribe(self, audio: np.ndarray) -> str:
        """16 kHz mono float32 -> text. Under 20 ms there are no frames: empty text."""
        enc, init, dec = self.sessions
        feats = features(audio, self.tables, self.c)
        if not feats:
            return ""
        encoded = _run(enc, feats)
        mask = encoded["attention_mask"]
        values = _run(init, {"encoder_outputs.last_hidden_state": encoded["last_hidden_state"],
                             "encoder_outputs.attention_mask": mask})
        values["cross_bias"] = np.where(mask[:, None, None, :], np.float32(0),
                                        np.float32(-1e4))
        for i in dec.get_inputs():
            if i.name.startswith("past_key_values."):
                values[i.name] = np.empty((1, int(i.shape[1]), 0, int(i.shape[3])),
                                          np.float32)
        tokens, position, out = list(self.prompt), 0, []
        for _ in range(self.c["max_length"] - len(self.prompt)):
            values["input_ids"] = np.asarray([tokens], np.int64)
            values["position_ids"] = np.arange(position, position + len(tokens),
                                               dtype=np.int64)[None]
            res = _run(dec, values)
            token = int(res["logits"][0, -1].argmax())
            if token == self.c["eos_token_id"]:
                break
            out.append(token)
            position += len(tokens)
            tokens = [token]
            for k, v in res.items():
                if k.startswith("present."):
                    values["past_key_values." + k.removeprefix("present.")] = v
        else:
            log.warning("cohere hit the %d-token limit before end of text",
                        self.c["max_length"])
        return spaced(self.tok.decode(out))


# The model writes no space where a language switch follows a sentence end
# ("أخباركم؟Yes", heard 2026-12-09). Sentence-end marks only: "e.g." must not split.
_SWITCH_RE = re.compile(r"([؟،؛.!?])(?=[^\W\d_])")


def spaced(text: str) -> str:
    """Space after a sentence mark that runs straight into a letter of the other script."""
    def gap(m):
        nxt = text[m.end()]
        latin_next = nxt < "ɐ"
        # an Arabic mark before Latin, or a Latin mark before Arabic: never Latin.Latin
        return m.group(1) + " " if (m.group(1) in "؟،؛") == latin_next else m.group(1)
    return _SWITCH_RE.sub(gap, text)


class Dictation:
    """engine.Engine's contract (state, error, busy, transcribe) plus `lang`, for
    push-to-talk. Loads in the background like Parakeet. While the model is still
    downloading the state reads "error", so a keypress is refused at once instead of
    recording into a model that is not there; once the download lands it loads itself."""

    def __init__(self, cfg: dict):
        self._cfg = cfg
        self.lang = cfg.get("dictation_language", "ar")
        self._eng: CohereEngine | None = None
        self._phase = "loading"              # waiting (download) | loading | loaded | error
        self._error: str | None = None
        self._ready = threading.Event()
        self._lock = threading.Lock()
        self._busy = 0
        threading.Thread(target=self._load, daemon=True, name="cohere-load").start()

    def _load(self) -> None:
        try:
            ensure(self._cfg)
            while busy():
                self._phase = "waiting"
                time.sleep(1.0)
            self._phase = "loading"
            self._eng = CohereEngine(self._cfg, self.lang)
            self._phase = "loaded"
        except Exception as exc:
            self._error = str(exc)
            self._phase = "error"
            log.error("cohere dictation load failed: %s", exc)
        finally:
            self._ready.set()

    @property
    def state(self) -> str:
        return "error" if self._phase == "waiting" else self._phase

    @property
    def error(self) -> str | None:
        if self._phase == "waiting":
            return (status(self._cfg) or ("Cohere model downloading",))[0]
        return self._error

    @property
    def busy(self) -> bool:
        return bool(self._busy)

    def transcribe(self, audio: np.ndarray) -> str:
        self._ready.wait()
        if self._eng is None:
            raise RuntimeError(self._error or "Cohere not loaded")
        # A whole 58 s clip came back with 100 of its 135 words: past ~35 s the model
        # drops speech without raising. Cut at quiet points, as meetings do.
        from .longform import plan_chunks
        spans = plan_chunks(len(audio), 16000, lambda a, b: audio[a:b], CHUNK_S)
        with self._lock:
            self._busy += 1
            try:
                return " ".join(t for a, b in spans
                                if (t := self._eng.transcribe(audio[a:b])))
            finally:
                self._busy -= 1
