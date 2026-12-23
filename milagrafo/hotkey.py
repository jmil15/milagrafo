"""How presses of the talk key turn into start, stop and cancel. Seeing the key is up to windows/keys.py or mac/keys.py."""
import threading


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
    """run() watches the keyboard and tells the gesture; that part differs per system."""

    def __init__(self, key, emit):
        super().__init__(daemon=True)
        self.emit, self.gesture, self.lock = emit, Gesture(emit), threading.RLock()
        self.use(key)

    def use(self, key):
        self.key = key

    def toggle(self):
        with self.lock:
            self.gesture.toggle()

    def reset(self):
        """The recording ended by itself (no microphone, time limit)."""
        with self.lock:
            self.gesture.mode = "idle"
