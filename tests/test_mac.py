"""The parts that only exist on a Mac. How they work together is tried by tests/mac_live.py."""
import sys

import pytest

if sys.platform != "darwin":
    pytest.skip("for a Mac", allow_module_level=True)

import AppKit
import Quartz as q

from milagrafo.mac import desk, keys, paste

RIGHT_OPTION, OPTION, LEFT_SHIFT = 0x40, q.kCGEventFlagMaskAlternate, 0x02 | q.kCGEventFlagMaskShift


def press(w, code, down=True, flags=0, kind=None):
    e = q.CGEventCreateKeyboardEvent(None, code, down)
    q.CGEventSetFlags(e, flags)
    return w.act(kind or (q.kCGEventKeyDown if down else q.kCGEventKeyUp), e)


def option(w, down, more=0):
    return press(w, 61, down, (RIGHT_OPTION | OPTION if down else 0) | more, q.kCGEventFlagsChanged)


@pytest.fixture
def watch():
    out = []
    w = keys.Watcher("right option", out.append)
    w.out, w.gesture.TAP = out, 0
    return w


def test_hold_right_option(watch):
    assert not option(watch, True) and not option(watch, False)
    assert watch.out == ["start", "stop"]


def test_left_option_is_not_the_talk_key(watch):
    press(watch, 58, True, 0x20 | OPTION, q.kCGEventFlagsChanged)
    assert watch.out == []


def test_shortcuts_and_esc_cancel(watch):
    option(watch, True), press(watch, 14, True, RIGHT_OPTION | OPTION), option(watch, False)
    option(watch, True), press(watch, keys.ESC, True, RIGHT_OPTION | OPTION), option(watch, False)
    assert watch.out == ["start", "cancel"] * 2
    option(watch, True, LEFT_SHIFT)
    assert watch.out == ["start", "cancel"] * 2


def test_typing_while_listening_hands_free_goes_on(watch):
    watch.toggle()
    press(watch, 0), press(watch, 0, False), option(watch, True)
    assert watch.out == ["start", "free", "stop"]


def test_a_function_key_is_kept_from_other_programs(watch):
    watch.use("f9")
    assert press(watch, 101) and press(watch, 101) and press(watch, 101, False)
    assert watch.out == ["start", "stop"] and not press(watch, 0)


def test_our_own_paste_does_not_cancel_the_next_dictation(watch):
    option(watch, True)
    e = q.CGEventCreateKeyboardEvent(None, paste.V, True)
    q.CGEventSetIntegerValueField(e, q.kCGEventSourceUserData, keys.OURS)
    assert not watch.act(q.kCGEventKeyDown, e) and watch.out == ["start"]


def test_clipboard_comes_back(monkeypatch):
    board = AppKit.NSPasteboard.pasteboardWithUniqueName()
    monkeypatch.setattr(paste, "_board", lambda: board)
    monkeypatch.setattr(paste, "allowed", lambda: True)
    pasted = []
    monkeypatch.setattr(paste, "_press_paste", lambda: pasted.append(board.stringForType_(paste.TEXT)))
    old = [[(paste.TEXT, AppKit.NSData.dataWithBytes_length_("καλή μέρα".encode(), 17)), ("public.png", AppKit.NSData.dataWithBytes_length_(b"\x89PNG", 4))]]
    paste._set(board, old)
    assert paste.paste("Hello") and pasted == ["Hello"]
    assert [[(t, bytes(d)) for t, d in item] for item in paste._save(board)] == [[(t, bytes(d)) for t, d in item] for item in old]


def test_start_at_login(tmp_path, monkeypatch):
    monkeypatch.setattr(desk, "AGENT", tmp_path / "LaunchAgents" / "a.plist")
    assert not desk.autostarts()
    desk.autostart(True)
    assert desk.autostarts()
    desk.autostart(False)
    desk.autostart(False)
    assert not desk.autostarts()


def test_only_one_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(desk.config, "HOME", tmp_path)
    first = desk.alone()
    assert first and desk.alone() is None
