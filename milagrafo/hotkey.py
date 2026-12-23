"""The talk key. Right Ctrl and Right Shift do nothing by themselves, so their state is simply read 100
times a second. The other keys do something (Alt opens the menu bar, Caps Lock turns capitals on), so a
keyboard hook keeps them from reaching other programs; it passes every other key on untouched. Other keys
are only looked at while the talk key is down or a recording runs, to tell a shortcut from talking and to
see Esc; they are never stored."""
import ctypes
import ctypes.wintypes as wt
import threading
import time

KEYS = {"right ctrl": 0xA3, "right alt": 0xA5, "right shift": 0xA1, "caps lock": 0x14, "pause": 0x13, "f8": 0x77, "f9": 0x78}
HARMLESS = {"right ctrl", "right shift"}
ESC = 0x1B
user32 = ctypes.WinDLL("user32")
_state = user32.GetAsyncKeyState
_state.restype = ctypes.c_short
_PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)
user32.SetWindowsHookExW.restype, user32.SetWindowsHookExW.argtypes = wt.HANDLE, [ctypes.c_int, _PROC, wt.HINSTANCE, wt.DWORD]
user32.CallNextHookEx.restype, user32.CallNextHookEx.argtypes = ctypes.c_ssize_t, [wt.HANDLE, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.UnhookWindowsHookEx.argtypes = [wt.HANDLE]


def down(vk):
    return bool(_state(vk) & 0x8000)


class Keeper(threading.Thread):
    """Holds back one key and remembers whether it is down."""

    def __init__(self, vk):
        super().__init__(daemon=True)
        self.vk, self.held, self.over = vk, False, threading.Event()

    def run(self):
        def seen(code, what, where):
            if code == 0 and ctypes.cast(where, ctypes.POINTER(wt.DWORD))[0] == self.vk:
                self.held = what in (0x100, 0x104)  # WM_KEYDOWN, WM_SYSKEYDOWN
                return 1
            return user32.CallNextHookEx(None, code, what, where)

        proc, msg = _PROC(seen), wt.MSG()
        hook, set_at = user32.SetWindowsHookExW(13, proc, None, 0), time.monotonic()
        while not self.over.is_set():
            user32.MsgWaitForMultipleObjects(0, None, False, 200, 0x04FF)
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                pass
            # Windows drops a hook without a word if it was ever slow to answer, so set it again now and then.
            if not self.held and time.monotonic() - set_at > 20:
                user32.UnhookWindowsHookEx(hook)
                hook, set_at = user32.SetWindowsHookExW(13, proc, None, 0), time.monotonic()
        user32.UnhookWindowsHookEx(hook)


class Gesture:
    """Turns key presses into start, stop and cancel.

    Hold: start on press, stop on release. Two quick taps: keep recording until the next tap.
    A single quick tap, another key during the hold, or Esc: cancel."""
    TAP, GAP = 0.25, 0.40

    def __init__(self, emit):
        self.emit, self.mode = emit, "idle"
        self.pressed_at, self.tapped_at, self.held = 0.0, -9.0, False

    def update(self, t, key, other=False, esc=False):
        pressed, released = key and not self.held, self.held and not key
        self.held = key
        if self.mode == "idle":
            if pressed and not other:
                self.mode, self.pressed_at = "hold", t
                self.emit("start")
        elif esc:
            self._end("cancel")
        elif self.mode == "hold":
            if other:
                self._end("cancel")
            elif released and t - self.pressed_at >= self.TAP:
                self._end("stop")
            elif released and self.pressed_at - self.tapped_at <= self.GAP:
                self.mode = "free"
                self.emit("free")
            elif released:
                self.tapped_at = t
                self._end("cancel")
        elif self.mode == "free" and pressed:
            self._end("stop")

    def toggle(self):
        """A click on the pill: start hands-free, or stop."""
        if self.mode == "idle":
            self.mode = "free"
            self.emit("start")
            self.emit("free")
        else:
            self._end("stop")

    def _end(self, what):
        self.mode = "idle"
        self.emit(what)


class Watcher(threading.Thread):
    def __init__(self, key, emit):
        super().__init__(daemon=True)
        self.gesture, self.lock, self.keeper = Gesture(emit), threading.RLock(), None
        self.use(key)

    def use(self, key):
        if self.keeper:
            self.keeper.over.set()
        self.keeper = None if key in HARMLESS else Keeper(KEYS[key])
        if self.keeper:
            self.keeper.start()
        self.key = key

    def toggle(self):
        with self.lock:
            self.gesture.toggle()

    def reset(self):
        """The recording ended by itself (no microphone, time limit)."""
        with self.lock:
            self.gesture.mode = "idle"

    def run(self):
        while True:
            vk, keeper = KEYS[self.key], self.keeper
            with self.lock:
                key, g = keeper.held if keeper else down(vk), self.gesture
                # 0x08 up leaves out mouse buttons; 0x10 to 0x12 are the side-less twins of Ctrl, Shift, Alt.
                other = (key or g.mode == "hold") and any(down(v) for v in range(0x08, 0xFF) if v != vk and not 0x10 <= v <= 0x12)
                g.update(time.monotonic(), key, other, g.mode != "idle" and down(ESC))
            time.sleep(0.01)
