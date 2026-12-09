import gzip
import hashlib
import json

import numpy as np
import pytest

from hemsa import cohere_engine


def _cfg(tmp_path, **kw):
    return {"models_dir": str(tmp_path / "parakeet-v2"), **kw}


def _packed_bundle(d, payload: bytes, block: int = 1 << 20):
    """A one-file bundle packed the way the conversion packs it: each block
    byte-shuffled on its own, then the whole stream gzipped."""
    d.mkdir(parents=True)
    shuffled = b""
    for i in range(0, len(payload), block):
        part = payload[i:i + block]
        aligned = len(part) // 4 * 4
        shuffled += (np.frombuffer(part[:aligned], np.uint8).reshape(-1, 4).T.tobytes()
                     + part[aligned:])
    (d / "w.bsgz").write_bytes(gzip.compress(shuffled))
    entry = {"encoding": "byte-shuffle-gzip-v1", "asset": "w.bsgz", "bytes": len(payload),
             "sha256": hashlib.sha256(payload).hexdigest()}
    (d / "config.json").write_text(json.dumps({"onnx_bundle": {"files": {"w.data": entry}}}))
    return {"w.data": entry}


def test_missing_model_is_an_error_not_a_fallback(tmp_path):
    cfg = _cfg(tmp_path)
    assert cohere_engine.available(cfg) is False
    with pytest.raises(cohere_engine.CohereUnavailable) as exc:
        cohere_engine.CohereEngine(cfg)
    assert "Cohere model not found" in str(exc.value)


def test_todo_counts_sizes_and_treats_an_unpacked_twin_as_done(tmp_path, monkeypatch):
    from hemsa.model_manifest import ModelFile
    monkeypatch.setattr(cohere_engine, "FILES", (
        ModelFile("config.json", 3, "x"), ModelFile("enc/w.data.bsgz", 5, "y")))
    cfg = _cfg(tmp_path)
    d = cohere_engine.model_dir(cfg)
    assert d == tmp_path / cohere_engine.MODEL_DIR
    assert [f.name for f in cohere_engine._todo(d)] == ["config.json", "enc/w.data.bsgz"]
    (d / "enc").mkdir(parents=True)
    (d / "config.json").write_bytes(b"ab")             # truncated: still to fetch
    (d / "enc" / "w.data.bsgz").write_bytes(b"12345")
    assert [f.name for f in cohere_engine._todo(d)] == ["config.json"]
    (d / "config.json").write_bytes(b"abc")
    assert cohere_engine.available(cfg) is True
    (d / "enc" / "w.data.bsgz").unlink()               # unpack deletes the packed copy...
    (d / "enc" / "w.data").write_bytes(b"restored")    # ...after writing its twin
    assert cohere_engine.available(cfg) is True


def test_pinned_files_are_a_fixed_revision_with_full_checksums():
    assert len(cohere_engine.REVISION) == 40 and cohere_engine.REVISION in cohere_engine.BASE_URL
    assert all(len(f.sha256) == 64 for f in cohere_engine.FILES)
    assert cohere_engine.BASE_URL.startswith("https://huggingface.co/")


def test_ensure_starts_only_for_cohere_and_never_auto_retries_a_failure(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(cohere_engine, "start_download", lambda cfg: started.append(1))
    monkeypatch.setitem(cohere_engine._dl, "state", "idle")
    cohere_engine.ensure(_cfg(tmp_path, meeting_engine="parakeet"))
    assert started == []
    cohere_engine.ensure(_cfg(tmp_path, meeting_engine="cohere"))
    assert started == [1]
    monkeypatch.setitem(cohere_engine._dl, "state", "error")
    cohere_engine.ensure(_cfg(tmp_path, meeting_engine="cohere"))        # a page refresh
    assert started == [1]
    cohere_engine.ensure(_cfg(tmp_path, meeting_engine="cohere"), retry=True)   # a choice
    assert started == [1, 1]


def test_unpack_restores_bytes_and_drops_the_packed_copy(tmp_path):
    payload = bytes(range(256)) * 9 + b"tail!"          # not a multiple of 4
    d = tmp_path / "m"
    files = _packed_bundle(d, payload, block=1000)
    cohere_engine._unpack(d, files, block=1000)          # several blocks, ragged last one
    assert (d / "w.data").read_bytes() == payload
    assert not (d / "w.bsgz").exists()


def test_unpack_refuses_a_checksum_mismatch(tmp_path):
    d = tmp_path / "m"
    files = _packed_bundle(d, b"abcdefgh" * 50)
    files["w.data"]["sha256"] = "0" * 64
    with pytest.raises(cohere_engine.CohereUnavailable):
        cohere_engine._unpack(d, files, block=1 << 20)
    assert not (d / "w.data").exists() and (d / "w.bsgz").exists()


def test_detokenizer_drops_specials_and_joins_utf8_bytes(tmp_path):
    p = tmp_path / "tokenizer.json"
    p.write_text(json.dumps({
        "model": {"vocab": {"<|en|>": 0, "▁Hi": 1, "<0xD8>": 2, "<0xB3>": 3, "▁x": 4}},
        "added_tokens": [{"id": 0, "special": True}]}), encoding="utf-8")
    assert cohere_engine.Detokenizer(p).decode([0, 1, 2, 3, 4]) == "Hiس x"


def test_features_shape_and_too_short_audio():
    c = {"hop_size": 160, "window_size": 400, "fft_size": 512, "feature_bins": 128,
         "dither": 1e-5, "preemphasis": 0.97}
    tables = np.ones(400 + 128 * 257, np.float32)
    assert cohere_engine.features(np.zeros(100, np.float32), tables, c) == {}
    f = cohere_engine.features(np.random.default_rng(0).normal(0, .1, 16000)
                               .astype(np.float32), tables, c)
    assert f["input_features"].shape == (1, 101, 128) and f["attention_mask"].sum() == 100
