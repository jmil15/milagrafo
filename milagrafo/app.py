"""Milagrafo: hold a key, talk, let go, and the words appear at the cursor."""
import logging
import os
import queue
import sys
import threading
import time
import winreg
from logging.handlers import RotatingFileHandler
from pathlib import Path

import win32api
import win32event
import winerror
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QSystemTrayIcon

from . import audio, config, exact, hotkey, paste
from .server import Server
from .ui import Pill, bar_levels, tray_icon

log = logging.getLogger("milagrafo")
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
TALKING = 0.1   # pill bar height above which somebody is talking
RECORDINGS = "Recordings (*.wav *.mp3 *.m4a *.aac *.flac *.ogg *.opus *.webm *.wma *.amr *.mp4 *.mov *.mkv *.avi);;All files (*)"
TAIL = 0.15     # keep listening this long after the key is let go: people let go on the last word


class App(QObject):
    gesture = Signal(str)                   # from the key watcher
    result = Signal(str, str, int)          # from the writer: pill state, note, how long to show it
    loaded = Signal(str)                    # "" or what went wrong
    asked = Signal(object)                  # from the local address: a server.Ask that wants to listen
    dropped = Signal(object)                # the program that asked went away
    transcribed = Signal(str, str)          # from an exact transcript: the text file, or what went wrong

    def __init__(self, qt):
        super().__init__()
        self.qt, self.cfg, self.engine = qt, config.load(), None
        if self.cfg["key"] not in hotkey.KEYS:
            self.cfg["key"] = config.DEFAULTS["key"]
        self.rec, self.recording, self.last, self.waiting = audio.Recorder(), False, "", 0
        self.jobs, self.ask, self.folder = queue.Queue(), None, ""
        self.pill = Pill(self.cfg["pill_place"], self.cfg["show_idle_pill"], self.rec.recent)
        self.pill.clicked.connect(self.on_click)
        self.pill.menu.connect(lambda at: self.menu.popup(at))
        self.tray = QSystemTrayIcon(tray_icon("loading"), self)
        self.build_menu()
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda why: why == QSystemTrayIcon.Trigger and self.menu.popup(self.tray.geometry().topLeft()))
        self.tray.show()
        self.meter = QTimer(self, interval=80, timeout=self.on_meter)
        self.gesture.connect(self.on_gesture)
        self.result.connect(self.on_result)
        self.loaded.connect(self.on_loaded)
        self.asked.connect(self.on_asked)
        self.dropped.connect(self.on_dropped)
        self.transcribed.connect(self.on_transcribed)
        self.pill.set("loading")
        self.name_key()
        self.watch = hotkey.Watcher(self.cfg["key"], self.gesture.emit)
        threading.Thread(target=self.write_loop, daemon=True).start()
        self.open_address()

    # --- menu

    def build_menu(self):
        self.menu = m = QMenu()
        self.status = m.addAction("Loading")
        self.status.setEnabled(False)
        m.addSeparator()
        self.copy_last = m.addAction("Copy last dictation", lambda: paste.copy(self.last))
        self.copy_last.setEnabled(False)
        m.addAction("Edit my words", self.edit_words)
        self.exact = m.addAction("Transcribe a recording", self.pick_recording)
        self.exact.setVisible(bool(self.cfg["gateway"]))
        m.addSeparator()
        self.mics = m.addMenu("Microphone")
        self.mics.aboutToShow.connect(self.fill_mics)
        self.fill_mics()
        self.choices(m.addMenu("Talk key"), [(k.title(), k) for k in hotkey.KEYS], "key", self.use_key)
        self.choices(m.addMenu("Show the pill"), [("Above the clock", "clock"), ("Bottom middle", "center")], "pill_place", self.use_place)
        idle = QAction("Hide the pill when idle", m, checkable=True, checked=not self.cfg["show_idle_pill"])
        idle.toggled.connect(self.use_idle)
        m.addAction(idle)
        start = QAction("Start with Windows", m, checkable=True, checked=starts_with_windows())
        start.toggled.connect(start_with_windows)
        m.addAction(start)
        m.addSeparator()
        self.address = m.addAction("")
        self.address.setEnabled(False)
        m.addAction("Quit Milagrafo", self.qt.quit)

    def choices(self, menu, items, setting, then):
        group = QActionGroup(menu)
        for label, value in items:
            a = QAction(label, menu, checkable=True, checked=self.cfg[setting] == value)
            a.triggered.connect(lambda _=False, v=value: (self.keep(setting, v), then(v)))
            group.addAction(a)
            menu.addAction(a)

    def keep(self, setting, value):
        self.cfg[setting] = value
        config.save(self.cfg)

    def fill_mics(self):
        self.mics.clear()
        self.choices(self.mics, [("Windows default", "")] + [(n, n) for n in audio.microphones()], "mic", lambda _: None)

    def use_key(self, key):
        self.watch.use(key)
        self.name_key()

    def name_key(self):
        key = self.cfg["key"].title()
        self.pill.hint = f"Hold {key} and talk"
        self.tray.setToolTip(f"Milagrafo: hold {key} and talk")
        if self.engine:
            self.status.setText(f"Ready. Hold {key} and talk")

    def use_place(self, place):
        self.pill.place = place
        self.pill.set(self.pill.state)

    def use_idle(self, hide):
        self.keep("show_idle_pill", not hide)
        self.pill.show_idle = not hide
        self.pill.ticker.start()

    def edit_words(self):
        try:
            config.words()
        except ValueError:
            pass    # unreadable: open it so it can be repaired
        os.startfile(config.WORDS, "edit")

    # --- recording

    def on_click(self):
        if self.engine:
            self.watch.toggle()

    def on_gesture(self, what):
        if what == "start":
            self.start()
        elif what == "free":
            self.pill.free = self.recording
        elif what == "stop" and self.recording:
            QTimer.singleShot(int(TAIL * 1000), self.finish)
        elif what == "cancel" and self.recording:
            self.recording = False
            self.meter.stop()
            self.rec.stop()
            if self.ask:
                self.ask.fail(409, "Cancelled")
                self.ask = None
            self.show_state()

    def start(self):
        if self.recording:      # pressed again within the 0.15 s tail
            self.finish()
        if not self.engine:
            return self.watch.reset()
        try:
            self.rec.start(self.cfg["mic"])
        except Exception as e:
            log.warning("microphone: %s", e)
            self.watch.reset()
            return self.problem("No microphone")
        self.recording = True
        self.pill.set("listening")
        self.meter.start()

    def finish(self):
        if not self.recording:
            return
        self.recording = False
        self.meter.stop()
        a = self.rec.stop()
        if self.ask:        # another program asked: it gets the words, nothing is typed
            self.ask.give(a)
            self.ask = None
            self.show_state()
            return self.rescan()
        if len(a) < 0.3 * audio.RATE or audio.is_silent(a):
            return self.problem("Didn't hear anything")
        self.waiting += 1
        self.jobs.put(a)
        self.show_state()

    def on_meter(self):
        level = float(bar_levels(self.rec.recent(), self.pill.room).max())
        self.tray.setIcon(tray_icon("listening", level))
        longest = self.ask.seconds if self.ask else audio.MAX_SECONDS
        if self.rec.seconds() >= longest or self.ask and self.ask.ended(time.monotonic(), level > TALKING):
            self.watch.reset()
            self.finish()

    def show_state(self):
        state = "listening" if self.recording else "writing" if self.waiting else "idle"
        self.pill.set(state)
        self.tray.setIcon(tray_icon(state))

    def problem(self, note):
        self.pill.set("problem", note, 2200)
        self.tray.setIcon(tray_icon("idle"))

    # --- for other programs

    def open_address(self):
        port = self.cfg["port"]
        if not port:
            return self.address.setVisible(False)
        try:
            self.server = Server(port, self)
        except (OSError, OverflowError, TypeError) as e:
            log.warning("local address: %s", e)
            return self.address.setText(f"Local address {port} is not available")
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.address.setText(f"Other programs: http://127.0.0.1:{port}")

    def on_asked(self, ask):
        with self.watch.lock:
            if not self.engine:
                return ask.fail(503, "Milagrafo is still loading")
            if self.recording or self.watch.gesture.mode != "idle":
                return ask.fail(409, "Milagrafo is already recording")
            self.ask = ask
            self.watch.toggle()     # the same as a click on the pill, so the pill shows it and a tap or Esc ends it
            if not self.recording:
                self.ask = None
                ask.fail(503, "No microphone")

    def on_dropped(self, ask):
        if self.ask is ask:
            self.watch.reset()
            self.on_gesture("cancel")

    # --- exact transcripts

    def pick_recording(self):
        name, _ = QFileDialog.getOpenFileName(None, "Transcribe a recording", self.folder, RECORDINGS)
        if name:
            self.folder = str(Path(name).parent)
            self.exact.setEnabled(False)
            self.exact.setText("Transcribing " + Path(name).name.replace("&", "&&"))
            threading.Thread(target=self.transcribe_file, args=(name,), daemon=True).start()

    def transcribe_file(self, name):
        t = time.time()
        try:
            said = exact.transcribe(exact.decode(name), self.cfg)
            text = exact.paragraphs(said, self.fix)
            if not text:
                raise exact.Failed("Nobody speaks in this recording")
            to = exact.save(name, text)
            log.info("exact transcript: %.0f s of sound in %.1f s, %d characters", said.get("duration", 0), time.time() - t, len(text))
            self.transcribed.emit(str(to), "")
        except exact.Failed as e:
            log.warning("exact transcript: %s", e)
            self.transcribed.emit("", str(e))
        except OSError as e:
            log.warning("exact transcript: %s", e.strerror)
            self.transcribed.emit("", f"The transcript could not be saved next to the recording: {e.strerror}")
        except Exception:
            log.exception("exact transcript")
            self.transcribed.emit("", "Something went wrong, see milagrafo.log")

    def on_transcribed(self, to, error):
        self.exact.setText("Transcribe a recording")
        self.exact.setEnabled(True)
        if error:
            self.tray.showMessage("No transcript", error, QSystemTrayIcon.Warning)
        else:
            os.startfile(to)

    def fix(self, text):
        """The person's word fixes; without them if words.json cannot be read."""
        try:
            return config.fix_words(text, config.words())
        except (OSError, ValueError):
            return text

    # --- writing

    def write_loop(self):
        """Loads the model, then writes out one recording after the other."""
        try:
            from .engine import Nano
            t = time.time()
            self.engine = Nano(config.ROOT / "models" / "cohere-nano")
            log.info("model loaded in %.1f s", time.time() - t)
            self.loaded.emit("")
        except Exception as e:
            log.exception("model")
            return self.loaded.emit(str(e))
        while True:
            a = self.jobs.get()
            try:
                self.result.emit(*self.write(a))
            except Exception as e:
                log.exception("writing")
                self.result.emit("problem", str(e)[:50] or "Something went wrong", 4000)

    def write(self, a):
        t = time.time()
        text = self.engine.transcribe(a, self.cfg["language"])
        note = ""
        try:
            text = config.fix_words(text, config.words())
        except (OSError, ValueError):
            note = "words.json has a mistake in it"
        # Lengths and times only: what was said is never written to the log.
        log.info("%.1f s of speech in %.2f s, %d characters", len(a) / audio.RATE, time.time() - t, len(text))
        if not text:
            return "problem", "Didn't hear anything", 2200
        self.last = text
        if not paste.paste(text + (" " if self.cfg["trailing_space"] else "")):
            return "problem", "Can't type here. Press Ctrl+V", 4000
        return ("problem", note, 4000) if note else ("done", "", 700)

    def on_loaded(self, error):
        if error:
            self.status.setText("The speech model did not load")
            self.tray.setIcon(tray_icon("problem"))
            return self.pill.set("problem", "Speech model did not load")
        self.name_key()
        self.show_state()
        self.watch.start()
        if not config.CONFIG.exists():      # the first start: say how it works, once
            config.save(self.cfg)
            self.tray.showMessage("Milagrafo is ready", f"Hold {self.cfg['key'].title()} and talk, then let go. "
                                  "The words appear where the cursor is. Click this icon for the menu.", tray_icon("idle"), 15000)

    def on_result(self, state, note, ms):
        self.waiting -= 1
        self.copy_last.setEnabled(bool(self.last))
        if self.recording:
            return
        if self.waiting:
            return self.show_state()
        self.pill.set(state, note, ms)
        self.tray.setIcon(tray_icon("idle"))
        self.rescan()

    def rescan(self):
        try:
            audio.rescan()      # nothing records now: notice a changed default microphone
        except Exception as e:
            log.warning("rescan: %s", e)


def command():
    if config.INSTALLED:
        return f'"{sys.executable}"'
    return f'"{config.ROOT / ".venv" / "Scripts" / "pythonw.exe"}" "{config.ROOT / "Milagrafo.pyw"}"'


def starts_with_windows():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as k:
            return winreg.QueryValueEx(k, "Milagrafo")[0] == command()
    except OSError:
        return False


def start_with_windows(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, "Milagrafo", 0, winreg.REG_SZ, command())
        else:
            try:
                winreg.DeleteValue(k, "Milagrafo")
            except FileNotFoundError:
                pass


def main():
    config.HOME.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                        handlers=[RotatingFileHandler(config.HOME / "milagrafo.log", maxBytes=300_000, backupCount=1, encoding="utf-8")])
    lock = win32event.CreateMutex(None, False, os.environ.get("MILAGRAFO_INSTANCE", "Milagrafo-single"))  # noqa: F841, held until the end; the installer looks for it too
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return 0
    qt = QApplication(sys.argv)
    qt.setApplicationName("Milagrafo")
    qt.setQuitOnLastWindowClosed(False)
    qt.setWindowIcon(tray_icon("idle"))
    app = App(qt)  # noqa: F841
    return qt.exec()
