import json

import numpy as np
import pytest

from milagrafo import config
from milagrafo.audio import is_silent
from milagrafo.hotkey import Gesture
from milagrafo.system import desk
from milagrafo.ui import BARS, CANVAS_H, CANVAS_W, Pill, bar_levels


def play(*steps):
    out = []
    g = Gesture(out.append)
    for step in steps:
        g.update(*step)
    return out, g


def test_hold_and_let_go():
    assert play((0, True), (1, True), (2, False))[0] == ["start", "stop"]


def test_one_quick_tap_writes_nothing():
    out, g = play((0, True), (0.1, False), (5, True), (5.1, False))
    assert out == ["start", "cancel"] * 2 and g.mode == "idle"


def test_two_quick_taps_keep_listening_until_the_next_tap():
    out, _ = play((0, True), (0.1, False), (0.3, True), (0.4, False), (9, False), (20, True), (20.1, False))
    assert out == ["start", "cancel", "start", "free", "stop"]


def test_a_shortcut_is_not_dictation():
    out, _ = play((0, True), (0.5, True, True), (0.6, True), (1, False))
    assert out == ["start", "cancel"]


def test_key_pressed_while_another_is_down_does_not_start():
    assert play((0, True, True), (0.5, True), (1, False))[0] == []


def test_esc_cancels_both_ways_of_recording():
    assert play((0, True), (1, True, False, True), (2, False))[0] == ["start", "cancel"]
    out, g = play()
    g.toggle()
    g.update(1, False, False, True)
    assert g.mode == "idle"


def test_click_starts_and_click_stops():
    out, g = play()
    g.toggle()
    g.toggle()
    assert out == ["start", "free", "stop"]


def test_word_fixes():
    fixes = {"R 410A": "R-410A", "410": "four ten", "quen": "Qwen", "c++": "C++"}
    assert config.fix_words("Use r 410a, not Quen.", fixes) == "Use R-410A, not Qwen."
    assert config.fix_words("frequently", fixes) == "frequently"
    assert config.fix_words("I like c++ a lot", fixes) == "I like C++ a lot"
    assert config.fix_words("same", {}) == "same"


def test_words_file(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "HOME", tmp_path)
    monkeypatch.setattr(config, "WORDS", tmp_path / "words.json")
    assert "_how" not in config.words() and config.words()["chat gpt"] == "ChatGPT"
    config.WORDS.write_text("{ broken", encoding="utf-8")
    with pytest.raises(ValueError):
        config.words()


def test_settings_survive_a_broken_or_partial_file(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG", tmp_path / "config.json")
    assert config.load() == config.DEFAULTS
    config.CONFIG.write_text(json.dumps({"key": "f9", "junk": 1}), encoding="utf-8")
    assert config.load() == {**config.DEFAULTS, "key": "f9"}
    config.CONFIG.write_text("{", encoding="utf-8")
    assert config.load() == config.DEFAULTS


def test_silence_and_waves():
    rng = np.random.default_rng(0)
    quiet, t = rng.normal(0, 0.0003, 16000).astype(np.float32), np.arange(16000) / 16000
    voice = (0.1 * np.sin(2 * np.pi * 180 * t) + 0.05 * np.sin(2 * np.pi * 900 * t)).astype(np.float32)
    assert is_silent(quiet) and not is_silent(np.concatenate([quiet, voice]))
    assert bar_levels(quiet[:1600]).max() == 0 and bar_levels(np.zeros(0)).shape == (BARS,)
    assert 0.5 < bar_levels(voice[:1600]).max() <= 1


@pytest.mark.parametrize("place", ["clock", "center"])
def test_the_pill_window(place, monkeypatch):
    from PySide6.QtWidgets import QApplication
    qt = QApplication.instance() or QApplication([])  # noqa: F841
    raised = []
    monkeypatch.setattr(Pill, "raise_", lambda self: raised.append(1))
    for tight in (False, True):
        monkeypatch.setattr(desk, "TIGHT_PILL", tight)
        raised.clear()
        p = Pill(place, True, lambda: np.zeros(1600))

        def settled(state, note=""):
            p.set(state, note)
            at = p.geometry()
            for _ in range(80):
                p.tick()
                assert p.rect().contains(p.body().toAlignedRect())      # never cut off, not even on the way
            g = p.geometry()
            assert abs(g.bottom() - at.bottom()) <= 1 and (abs(g.right() - at.right()) <= 1 if place == "clock" else abs(g.center().x() - at.center().x()) <= 1)
            return g.width(), g.height()

        sizes = [settled("idle"), settled("listening"), settled("problem", "No microphone"), settled("idle")]
        if tight:
            assert sizes[0] == sizes[3] == (48, 14) and sizes[1] == (120, 34) and sizes[2][0] > 120 and not raised
        else:
            assert set(sizes) == {(CANVAS_W, CANVAS_H)} and raised
        p.close()
