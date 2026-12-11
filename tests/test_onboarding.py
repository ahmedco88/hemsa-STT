"""The first-run window is fixed-size, so its own size has to go through px() like
everything inside it. A bare 540x690 stayed 540x690 real pixels at 250% while the
content grew 2.5x: the Download button got no room at all, and Start, which only
enables once the model is on disk, could never be pressed (2026-12-10)."""

from hemsa import config
from hemsa.ui import onboarding, scale


def test_setup_window_is_sized_in_scaled_pixels(clean_root, monkeypatch):
    monkeypatch.setattr(scale, "K", 2.5)
    monkeypatch.setattr(onboarding.audio, "device_names", lambda: [])
    placed = []
    monkeypatch.setattr(onboarding.winutil, "place_near_tray",
                        lambda win, w, h: placed.append((w, h)))
    monkeypatch.setattr(clean_root, "wait_window", lambda win: win.destroy())
    onboarding.OnboardingWindow(clean_root, dict(config.DEFAULTS)).run()
    assert placed == [(1350, 1725)]
