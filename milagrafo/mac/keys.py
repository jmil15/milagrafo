"""The talk key on a Mac. Programs that watch keys need the Accessibility permission; until it is given this
waits for it. Every key passes through here, but only the talk key is acted on, and other keys only while it
is down or a recording runs, to tell a shortcut from talking and to see Esc; they are never stored."""
import logging
import time

import ApplicationServices as ax
import Quartz as q

from .. import hotkey
from . import desk

log = logging.getLogger("milagrafo")
# The number of each key, and for Option and the like the mark that says the right one is down.
KEYS = {"right option": (61, 0x40), "right command": (54, 0x10), "right control": (62, 0x2000), "right shift": (60, 0x04),
        "f8": (100, 0), "f9": (101, 0)}
SIDES = 0x207F      # those marks for Control, Shift, Command and Option, left and right
ESC = 53
OURS = 0x4D494C41   # on the paste shortcut that Milagrafo presses itself


def allowed(ask=False):
    return bool(ax.AXIsProcessTrustedWithOptions({ax.kAXTrustedCheckOptionPrompt: ask}))


class Watcher(hotkey.Watcher):
    def run(self):
        if not allowed():
            self.emit("blocked")
            while not desk.microphone_asked():      # one question at a time
                time.sleep(0.5)
            allowed(ask=True)
            while not allowed():
                time.sleep(1)
            self.emit("allowed")
        while True:
            self.listen()
            time.sleep(1)

    def listen(self):
        """Watches until the permission is taken away. Keeping hold of the keys after that would block the keyboard."""
        mask = sum(q.CGEventMaskBit(k) for k in (q.kCGEventFlagsChanged, q.kCGEventKeyDown, q.kCGEventKeyUp))
        tap = q.CGEventTapCreate(q.kCGSessionEventTap, q.kCGHeadInsertEventTap, q.kCGEventTapOptionDefault, mask, self.seen, None)
        if not tap:
            return
        q.CFRunLoopAddSource(q.CFRunLoopGetCurrent(), q.CFMachPortCreateRunLoopSource(None, tap, 0), q.kCFRunLoopDefaultMode)
        try:
            while allowed():
                if not q.CGEventTapIsEnabled(tap):      # macOS switches it off if an answer ever took too long
                    q.CGEventTapEnable(tap, True)
                q.CFRunLoopRunInMode(q.kCFRunLoopDefaultMode, 1, False)
        finally:
            q.CFMachPortInvalidate(tap)

    def seen(self, _, kind, event, __):
        try:
            return None if self.act(kind, event) else event
        except Exception:
            log.exception("key")
            return event

    def act(self, kind, event):
        """True if the key is the talk key and other programs should not see it."""
        if kind not in (q.kCGEventFlagsChanged, q.kCGEventKeyDown, q.kCGEventKeyUp):
            return False
        if q.CGEventGetIntegerValueField(event, q.kCGEventSourceUserData) == OURS:
            return False
        code, flags = q.CGEventGetIntegerValueField(event, q.kCGKeyboardEventKeycode), q.CGEventGetFlags(event)
        number, mark = KEYS[self.key]
        ours = code == number and not mark
        with self.lock:
            g = self.gesture
            if mark:
                key = bool(flags & mark)
            else:
                key = kind == q.kCGEventKeyDown if ours else g.held
            other = bool(flags & SIDES & ~mark) or kind == q.kCGEventKeyDown and not ours and code != ESC
            if key != g.held or g.mode != "idle":
                g.update(time.monotonic(), key, other and (key or g.mode == "hold"), kind == q.kCGEventKeyDown and code == ESC)
        return ours
