"""0.7.0: Cohere as a dictation engine. Arabic skips every English-only pass."""

import numpy as np
import pytest

from hemsa import cohere_engine, controller


@pytest.mark.parametrize("lang, text, ok", [
    ("en", "anything", True),
    ("ar", "the patient", False),            # a fixed non-English language: never
    ("auto", "take one tablet", True),
    ("auto", "café crème", True),            # Latin with accents is still Latin
    ("auto", "خذ قرص واحد", False),
    ("auto", "BP مرتفع", False),             # mixed: any Arabic letter keeps it raw
])
def test_english_gate(lang, text, ok):
    assert controller.english(lang, text) is ok


class _Engine:
    state = "loaded"

    def __init__(self, lang, said):
        self.lang, self.said = lang, said

    def transcribe(self, clip):
        return self.said


class _Rec:
    level = 0.0

    def __init__(self, cfg):
        pass


def _run(monkeypatch, engine, mode="fast"):
    monkeypatch.setattr(controller.audio, "Recorder", _Rec)
    monkeypatch.setattr(controller.dictionary, "load", lambda: ["Ozempic"])
    pasted = []
    monkeypatch.setattr(controller.injector, "paste", pasted.append)
    monkeypatch.setattr(controller.history, "append", lambda *a: None)
    monkeypatch.setattr(controller.stats, "record", lambda *a: None)
    monkeypatch.setattr(controller.winutil, "focus_window", lambda h: True)
    monkeypatch.setattr(controller.winutil, "has_caret", lambda h: True)
    c = controller.Controller({"sounds": False, "cleanup_mode": mode,
                               "spoken_punctuation": True}, engine, lambda fn: None)
    c.cleanup_mode = mode
    c._process(np.full(16000, 0.1, dtype=np.float32))
    return pasted


def test_arabic_text_is_pasted_exactly_as_heard(monkeypatch):
    said = "خذ قرص واحد يوميا comma"
    assert _run(monkeypatch, _Engine("ar", said)) == [said]


@pytest.mark.parametrize("before, after, out", [
    ("كلمة", "", " خذ قرص."),          # against a word: a space, nothing else
    ("نص. ", "", "خذ قرص."),
    ("", "", "خذ قرص."),
    ("x", "وبعد", " خذ قرص. "),         # Arabic after: the full stop stays
])
def test_fit_to_cursor_only_spaces_arabic(before, after, out):
    from hemsa import dictionary, fastclean
    assert fastclean.fit("خذ قرص.", before, after, dictionary.COMMON) == out


def test_long_dictation_is_cut_below_the_models_limit(monkeypatch):
    seen = []
    d = cohere_engine.Dictation.__new__(cohere_engine.Dictation)
    d._ready, d._lock, d._busy = __import__("threading").Event(), \
        __import__("threading").Lock(), 0
    d._ready.set()
    d._eng = type("E", (), {"transcribe": lambda s, a: seen.append(len(a)) or "x"})()
    assert d.transcribe(np.full(16000 * 70, 0.1, np.float32)) == "x x x"
    assert max(seen) <= cohere_engine.CHUNK_S * 16000 and sum(seen) == 16000 * 70


def test_english_still_gets_the_word_list_and_rules(monkeypatch):
    out = _run(monkeypatch, _Engine("en", "um start ozempic five milligrams"))
    assert out == ["Start Ozempic 5 mg."]


def test_start_turns_cleanup_off_for_a_fixed_non_english_language(monkeypatch):
    monkeypatch.setattr(controller.audio, "Recorder", lambda cfg: type(
        "R", (), {"start": lambda s: None})())
    monkeypatch.setattr(controller.dictionary, "load", lambda: [])
    monkeypatch.setattr(controller.winutil, "foreground_window", lambda: 0)
    monkeypatch.setattr(controller.sounds, "play_start", lambda cfg: None)
    c = controller.Controller({"sounds": False, "cleanup_mode": "ai", "live_preview": False},
                              _Engine("ar", ""), lambda fn: None)
    c._start()
    assert c.cleanup_mode == "off"


def test_refused_keypress_says_why(monkeypatch):
    monkeypatch.setattr(controller.audio, "Recorder", _Rec)
    monkeypatch.setattr(controller.dictionary, "load", lambda: [])
    posted = []
    eng = type("E", (), {"state": "error", "error": "Downloading the Cohere model"})()
    c = controller.Controller({"sounds": False}, eng, posted.append)
    seen = []
    c.on_engine_error = seen.append
    c._start()
    for fn in posted:
        fn()
    assert seen == ["Downloading the Cohere model"] and c.state == "idle"


def test_cohere_download_starts_for_dictation_too(monkeypatch):
    started = []
    monkeypatch.setattr(cohere_engine, "available", lambda cfg: False)
    monkeypatch.setattr(cohere_engine, "start_download", started.append)
    monkeypatch.setitem(cohere_engine._dl, "state", "idle")
    cohere_engine.ensure({"meeting_engine": "parakeet", "dictation_engine": "cohere"})
    cohere_engine.ensure({"meeting_engine": "parakeet", "dictation_engine": "parakeet"})
    assert len(started) == 1


def test_dictation_with_no_model_is_an_error_not_parakeet(monkeypatch, tmp_path):
    monkeypatch.setattr(cohere_engine, "model_dir", lambda cfg: tmp_path)
    monkeypatch.setitem(cohere_engine._dl, "state", "error")   # no auto-retry
    d = cohere_engine.Dictation({"dictation_engine": "cohere", "dictation_language": "ar"})
    d._ready.wait(5)
    assert d.state == "error" and "not found" in d.error and d.lang == "ar"
    with pytest.raises(RuntimeError):
        d.transcribe(np.zeros(16000, np.float32))


def test_language_switch_gets_a_space_after_the_sentence_mark():
    from hemsa.cohere_engine import spaced
    assert spaced("شو أخباركم؟Yes, fine.") == "شو أخباركم؟ Yes, fine."
    assert spaced("Thank you.مرحبا") == "Thank you. مرحبا"
    assert spaced("e.g. 3.5 mg") == "e.g. 3.5 mg"          # Latin.Latin untouched
    assert spaced("مرحبا، شلون") == "مرحبا، شلون"          # already spaced
