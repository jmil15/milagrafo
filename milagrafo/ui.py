"""The pill and the icon by the clock."""
import math
import time

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from .system import desk

INK, EDGE, QUIET, VOICE, GOOD, WARN = (QColor(c) for c in ("#17181c", "#3a3c44", "#8b8e99", "#ff8a5c", "#5fd39a", "#ffc857"))
BARS = 15
SIZES = {"idle": (46, 12), "loading": (118, 32), "listening": (118, 32), "writing": (118, 32), "done": (46, 32)}
CANVAS_W, CANVAS_H = 380, 56


def decibels(a):
    return 20 * math.log10(float(np.sqrt((a ** 2).mean())) + 1e-7) if len(a) else -140.0


def bar_levels(a, room=-55.0):
    """15 bar heights, 0 to 1, from the newest sound: the voice range split into bands, low notes in the middle.
    room is how loud this microphone is, in dB, when nobody talks."""
    if len(a) < 512:
        return np.zeros(BARS)
    loud = np.clip((decibels(a) - room - 7) / 18, 0, 1)
    if loud <= 0:
        return np.zeros(BARS)
    n = 1024
    spec = np.abs(np.fft.rfft(a[-n:] * np.hanning(len(a[-n:])), n))
    half = BARS // 2 + 1
    edges = np.geomspace(110, 5000, half + 1) / 16000 * n
    band = np.array([spec[int(lo):max(int(lo) + 1, int(hi))].max() for lo, hi in zip(edges, edges[1:])])
    band = np.sqrt(band / (band.max() + 1e-9))
    side = np.clip(band * (0.35 + 0.65 * loud) * loud ** 0.5, 0, 1) * np.linspace(1, 0.7, half)
    return np.concatenate([side[:0:-1], side])


class Pill(QWidget):
    clicked, menu = Signal(), Signal(object)

    def __init__(self, place, show_idle, sound):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setWindowTitle("Milagrafo")
        self.place, self.show_idle, self.sound = place, show_idle, sound
        self.state, self.note, self.hover, self.free = "loading", "", False, False
        self.w, self.h = SIZES["idle"]
        self.bars, self.since = np.zeros(BARS), time.monotonic()
        self.room = -55.0
        self.edge = 1 if desk.TIGHT_PILL else 8     # empty space between the pill and the edge of its window
        self.resize(CANVAS_W, CANVAS_H)
        self.font_ = QFont(*desk.FONT, QFont.DemiBold)
        self.ticker = QTimer(self, interval=16, timeout=self.tick)
        self.ticker.start()
        self.back = QTimer(self, singleShot=True, timeout=lambda: self.set("idle"))
        QGuiApplication.instance().primaryScreenChanged.connect(lambda _: self.settle())
        self.settle()
        self.show()
        desk.float_window(self)

    def settle(self):
        """Above the clock, or bottom middle, of the main screen."""
        area = QGuiApplication.primaryScreen().availableGeometry()
        gap = 8 - self.edge
        x = area.right() - self.width() - 4 - gap if self.place == "clock" else area.center().x() - self.width() // 2
        self.move(x, area.bottom() - self.height() - gap)

    def fit(self, w, h):
        """On a Mac the whole window takes the mouse, drawn on or not, so it is kept as small as the pill.
        It grows at once and shrinks when the movement is over."""
        need = [2 * math.ceil(max(a, b) / 2) + 2 * self.edge for a, b in ((w, self.w), (h, self.h))]
        if need != [self.width(), self.height()] and (need[0] > self.width() or need[1] > self.height()
                                                      or abs(w - self.w) < 0.5 and abs(h - self.h) < 0.5):
            self.resize(*need)
            self.settle()

    def set(self, state, note="", ms=0):
        self.back.stop()
        self.state, self.note, self.since = state, note, time.monotonic()
        if state != "listening":
            self.free = False
        if ms:
            self.back.start(ms)
        self.settle()
        if not desk.TIGHT_PILL:     # on a Mac Qt would bring the program forward too, and the text would lose the cursor
            self.raise_()
        self.ticker.start()

    def label(self):
        if self.note:
            return self.note
        if self.state == "idle" and self.hover:
            return self.hint
        return ""

    hint = ""

    def body(self):
        w, h = self.w, self.h
        x = self.width() - w - self.edge if self.place == "clock" else (self.width() - w) / 2
        return QRectF(x, self.height() - h - self.edge, w, h)

    def tick(self):
        w, h = SIZES.get(self.state, SIZES["done"])
        if self.label():
            w, h = QFontMetricsF(self.font_).horizontalAdvance(self.label()) + 30, 32
        self.w += (w - self.w) * 0.28
        self.h += (h - self.h) * 0.28
        if desk.TIGHT_PILL:
            self.fit(w, h)
        if self.state == "listening":
            a = self.sound()
            if len(a) and a.any():      # learn the room: quickly when it is quieter than thought, slowly when louder
                d = decibels(a) - self.room
                self.room = float(np.clip(self.room + d * (0.1 if d < 0 else 0.002), -75, -40))
            target = bar_levels(a, self.room)
            rise = target > self.bars
            self.bars += (target - self.bars) * np.where(rise, 0.55, 0.16)     # up fast, down slow, like a meter
        else:
            self.bars *= 0.8
        if self.state == "idle" and abs(w - self.w) < 0.2 and abs(h - self.h) < 0.2:
            self.w, self.h = w, h
            if desk.TIGHT_PILL:
                self.fit(w, h)
            self.ticker.stop()      # nothing moves: no work until the next change
        self.update()

    def paintEvent(self, _):
        if self.state == "idle" and not self.show_idle and self.w < 60 and not self.hover:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.body().adjusted(0.5, 0.5, -0.5, -0.5)
        resting = self.state == "idle" and not self.label()
        p.setOpacity(0.72 if resting else 0.97)
        edge = {"listening": VOICE if self.free else EDGE}.get(self.state, WARN if self.state == "problem" else EDGE)
        p.setPen(QPen(edge, 1.4 if self.free else 1))
        p.setBrush(INK)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setOpacity(1)
        p.setPen(Qt.NoPen)
        c, t = r.center(), time.monotonic() - self.since
        if self.label():
            if r.width() > 60:
                p.setPen(WARN if self.state == "problem" else QColor("#e9eaee"))
                p.setFont(self.font_)
                p.drawText(r, Qt.AlignCenter, self.label())
        elif self.state == "idle":
            p.setBrush(QUIET)
            for i in (-1, 0, 1):
                p.drawEllipse(QPointF(c.x() + i * 7, c.y()), 1.4, 1.4)
        elif self.state == "done":
            k = min(1.0, t / 0.18)
            path = QPainterPath(QPointF(c.x() - 6, c.y()))
            path.lineTo(c.x() - 2, c.y() + 4)
            path.lineTo(c.x() - 2 + 8 * k, c.y() + 4 - 9 * k)
            p.setPen(QPen(GOOD, 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        else:
            self.draw_bars(p, c, r, t)

    def draw_bars(self, p, c, r, t):
        gap, high = 6.2, r.height() - 12
        for i in range(BARS):
            x = c.x() + (i - BARS // 2) * gap
            if abs(x - c.x()) > r.width() / 2 - 10:
                continue
            if self.state == "listening":
                level = float(self.bars[i])
                h, colour = 3 + level * (high - 3), VOICE if level > 0.06 else QUIET
            else:  # a wave that travels along the bars: working, not listening
                wave = max(0.0, math.sin(t * 6 - i * 0.55))
                h, colour = 3 + wave ** 2 * high * 0.4, QColor("#e9eaee") if self.state == "writing" else QUIET
            p.setBrush(colour)
            p.drawRoundedRect(QRectF(x - 1.6, c.y() - h / 2, 3.2, h), 1.6, 1.6)

    # Windows lets clicks through where nothing is drawn, so only the pill itself takes the mouse. For a Mac see fit().
    def enterEvent(self, _):
        self.hover = True
        self.ticker.start()

    def leaveEvent(self, _):
        self.hover = False
        self.ticker.start()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
        elif e.button() == Qt.RightButton:
            self.menu.emit(e.globalPosition().toPoint())


def tray_icon(state, level=0.0):
    """Three bars; orange and moving while it listens."""
    px = QPixmap(64, 64)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#5b5e69"), 2))
    p.setBrush(INK)
    p.drawRoundedRect(QRect(2, 2, 60, 60), 18, 18)
    p.setPen(Qt.NoPen)
    p.setBrush({"listening": VOICE, "problem": WARN, "loading": QUIET}.get(state, QColor("#e9eaee")))
    for x, k in ((17, 0.55), (32, 1.0), (47, 0.7)):
        h = 10 + 34 * k * (level if state == "listening" else 0.6)
        p.drawRoundedRect(QRectF(x - 4.5, 32 - h / 2, 9, h), 4.5, 4.5)
    p.end()
    return QIcon(px)
