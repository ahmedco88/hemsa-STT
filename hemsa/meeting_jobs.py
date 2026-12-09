"""The meetings pipeline worker. One daemon thread walks each meeting through
transcribing -> summarising -> done, writing status to the store at every step so a
crash can never lose more than the step in flight. Dictation always wins: the
wait_idle hook passed to longform blocks between chunks while the controller is
mid-dictation or the engine is decoding.
"""

import logging
import queue
import shutil
import threading
import time
from pathlib import Path

from . import (cohere_engine, dictionary, importer, longform, meeting_audio, meetings, summarize,
               whisper_engine)

log = logging.getLogger("hemsa.meeting_jobs")

# Written beside the WAVs when capture aborted mid-recording; read back at the end
# of _run() so a partial meeting finishes in "error", not in "done".
CAPTURE_ERROR = "capture_error.txt"


class MeetingJobs:
    def __init__(self, cfg, engine, controller, on_change):
        self.cfg = cfg
        self.engine = engine
        self.controller = controller
        self.on_change = on_change
        self.recording_id: str | None = None
        # (done, total) for the transcription bar. Written from the worker
        # thread and READ by the UI timer - plain ints, never a Tk callback.
        self.progress: tuple[int, int] = (0, 0)
        self._stop = threading.Event()        # set by stop_transcribing, per job
        self.engine_name = ""      # what the transcribing card names; set per job
        self._recorder: meeting_audio.MeetingRecorder | None = None
        self._q: queue.Queue[str] = queue.Queue()
        threading.Thread(target=self._worker, daemon=True,
                         name="meeting-jobs").start()

    # ---- public API (UI thread) ----
    def start_recording(self) -> str:
        # The source is stamped on the MEETING, not read from the config later:
        # the config can change before this recording is transcribed, and a
        # mic-only meeting must never be read back as a two-speaker one.
        source = "mic" if self.cfg.get("meeting_source", "both") == "mic" else "record"
        mid = meetings.create(source)
        rec = meeting_audio.MeetingRecorder(self.cfg, meetings.folder(mid))
        try:
            rec.start()
        except Exception as exc:
            log.exception("meeting capture failed to start")
            meetings.set_status(mid, "error", f"couldn't start capture: {exc}")
            self.on_change(mid)
            raise
        self._recorder, self.recording_id = rec, mid
        self.on_change(mid)
        return mid

    def stop_recording(self) -> None:
        rec, mid = self._recorder, self.recording_id
        self._recorder = self.recording_id = None
        if rec is None or mid is None:
            return
        seconds = rec.stop()
        meetings.set_duration(mid, seconds)
        if rec.error:
            # A stream aborted mid-meeting (headset unplugged, format change), so
            # what is on disk is a PARTIAL call. It still gets transcribed - never
            # lose captured audio - but the meeting must not end up saying "Done"
            # over half a call, so the reason is parked next to the audio and read
            # back at the end of _run(). A file, not an attribute: it has to
            # survive a crash and the next start's recover().
            d = meetings.folder(mid)
            d.mkdir(parents=True, exist_ok=True)
            (d / CAPTURE_ERROR).write_text(
                f"Recording stopped early: {rec.error}. What was captured up to "
                "that point has been kept.", encoding="utf-8")
        meetings.set_status(mid, "transcribing")
        self.on_change(mid)
        self._q.put(mid)

    def import_file(self, src: Path) -> str:
        mid = meetings.create("import")
        d = meetings.folder(mid)
        d.mkdir(parents=True, exist_ok=True)
        (d / "source_name.txt").write_text(Path(src).name, encoding="utf-8")
        (d / "pending_import").write_text(str(src), encoding="utf-8")
        self.on_change(mid)
        self._q.put(mid)
        return mid

    def stop_transcribing(self) -> None:
        """Takes effect between chunks (up to ~35 s with Whisper)."""
        self._stop.set()

    def retry_summary(self, mid: str) -> None:
        meetings.set_status(mid, "summarising")
        self.on_change(mid)
        self._q.put(mid)

    def recover(self) -> None:
        for m in meetings.unfinished():
            if m["status"] == "recording":
                meetings.set_status(m["id"], "error",
                                    "interrupted - audio kept")
                self.on_change(m["id"])
            else:
                self._q.put(m["id"])

    # ---- worker thread ----
    def _wait_idle(self) -> None:
        while self.controller.state != "idle" or self.engine.busy:
            time.sleep(0.2)

    def _worker(self) -> None:
        while True:
            mid = self._q.get()
            try:
                self._run(mid)
            except Exception as exc:
                log.exception("meeting %s failed", mid)
                meetings.set_status(mid, "error", str(exc))
            self.on_change(mid)

    def _run(self, mid: str) -> None:
        m = meetings.get(mid)
        if m is None:
            return
        d = meetings.folder(mid)
        pending = d / "pending_import"
        if pending.exists():
            src = Path(pending.read_text(encoding="utf-8"))
            try:
                seconds = importer.to_wav(src, d / "import.wav")
            except importer.ImportUnsupported as exc:
                (d / "import.wav").unlink(missing_ok=True)
                pending.unlink(missing_ok=True)
                meetings.set_status(mid, "error", str(exc))
                return
            meetings.set_duration(mid, seconds)
            pending.unlink()
        if not m["segments"]:
            self._stop.clear()
            stopped = False
            meetings.set_status(mid, "transcribing")
            self.progress = (0, 0)
            self.on_change(mid)
            words = dictionary.load()
            segs = []
            # two channels are two runs of chunks, so the bar counts BOTH as one
            # job: an offset keeps it moving forward instead of restarting at 0
            base = [0]

            def _progress(done, total, base=base):
                self.progress = (base[0] + done, base[0] + total)

            # Whisper and Cohere are loaded for this meeting only and raise, rather
            # than falling back to Parakeet, if their model is missing.
            choice = self.cfg.get("meeting_engine", "parakeet")
            if choice == "whisper":
                engine = whisper_engine.WhisperEngine(self.cfg)
                chunk_s, self.engine_name = whisper_engine.CHUNK_S, "Whisper large-v3-turbo"
            elif choice == "cohere":
                engine = cohere_engine.CohereEngine(self.cfg)
                chunk_s, self.engine_name = cohere_engine.CHUNK_S, cohere_engine.ENGINE_NAME
            else:
                engine = self.engine
                chunk_s, self.engine_name = longform.MAX_CHUNK_S, "Parakeet"
            try:
                for name, channel in (("me.wav", "me"), ("them.wav", "them"),
                                      ("import.wav", "me")):
                    path = d / name
                    if path.exists():
                        segs.extend(longform.transcribe_wav(
                            path, channel, engine, words, self._wait_idle,
                            on_progress=_progress, max_chunk_s=chunk_s,
                            should_stop=self._stop.is_set))
                        base[0] = self.progress[1]
            except longform.Stopped as halt:
                segs.extend(halt.partial)
                stopped = True
            finally:
                del engine
            segs = longform.merge(segs)
            meetings.save_segments(mid, segs)
            if stopped:
                done, total = self.progress
                meetings.set_status(
                    mid, "stopped",
                    f"Stopped by you after {done} of {total} parts. What was "
                    "already read is kept below; the recording is unchanged.")
                return
            m = meetings.get(mid)
        # no segments = nothing was said (or nothing was captured). Summarising an
        # empty transcript wakes Ollama for seconds to produce nothing.
        if (self.cfg.get("meeting_treatment", "ai") == "ai" and m["segments"]
                and not m["summary"]):
            meetings.set_status(mid, "summarising")
            self.progress = (0, 0)
            self.on_change(mid)
            result = summarize.summarize(
                m["segments"], self.cfg,
                labelled=m["source"] in meetings.LABELLED)
            if result is not None:
                meetings.save_summary(mid, *result)
        # Everything that could be salvaged has been: transcript and summary are
        # saved. Only now does a mid-recording capture failure decide the status.
        aborted = d / CAPTURE_ERROR
        if aborted.exists():
            meetings.set_status(mid, "error", aborted.read_text(encoding="utf-8"))
            return
        meetings.set_status(mid, "done")
