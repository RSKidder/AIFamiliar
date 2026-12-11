"""The floating character window."""
import math
import time

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QApplication, QWidget

FLOWER = 190
W, H = 340, 340

# How strongly the glow shows in each state; the colors come from the identity.
GLOW_STRENGTH = {
    "loading": 0.25, "wake": 0.35, "command": 0.85, "followup": 0.5,
    "thinking": 0.7, "speaking": 0.75, "paused": 0.0, "error": 0.5,
}
DEFAULT_COLORS = {
    "loading": "#968caa", "wake": "#d97757", "command": "#9fd3c7", "followup": "#9fd3c7",
    "thinking": "#f2d58a", "speaking": "#e98a6a", "paused": "#78787f", "error": "#c85a5a",
}
SPEED = {"thinking": 2.6, "speaking": 1.3, "command": 1.1, "paused": 0.0, "loading": 0.4}


class FamiliarWindow(QWidget):
    clicked = Signal()
    context_menu = Signal(QPoint)
    moved = Signal(int, int)

    def __init__(self, settings, identity):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(W, H)
        self.setWindowTitle(identity.name)
        self.glow = {k: (QColor(identity.colors.get(k, c)), GLOW_STRENGTH[k]) for k, c in DEFAULT_COLORS.items()}
        self.core_at = identity.animation.get("core", [0.5, 0.5])
        self.frames = []
        for path in identity.frame_paths():
            pm = QPixmap(path)
            pm.setDevicePixelRatio(1.0)
            self.frames.append(pm.scaled(FLOWER, FLOWER, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.state = "loading"
        self.level = 0.0
        self.phase = 0.0
        self.caption = "Waking up…"
        self.caption_who = ""
        self.caption_time = time.monotonic()
        self.followup_start = 0.0
        self.followup_len = settings.followup_seconds
        self.press = None
        self.dragging = False
        self.settings = settings
        self.setWindowFlag(Qt.WindowTransparentForInput, settings.click_through)
        self._place(settings.position)
        self.timer = QTimer(self, interval=33, timeout=self._tick)
        self.timer.start()

    # ---------- public ----------
    def set_state(self, state):
        if state == "followup":
            self.followup_start = time.monotonic()
        self.state = state
        self.update()

    def set_level(self, level):
        self.level = 0.6 * self.level + 0.4 * level

    def set_click_through(self, on):
        visible = self.isVisible()
        self.setWindowFlag(Qt.WindowTransparentForInput, on)  # changing flags hides the window
        if visible:
            self.show()

    def set_caption(self, who, text):
        self.caption_who, self.caption = who, text
        self.caption_time = time.monotonic()
        self.update()

    # ---------- internals ----------
    def _place(self, pos):
        geo = QApplication.primaryScreen().availableGeometry()
        if pos and len(pos) == 2 and any(s.availableGeometry().contains(QPoint(*pos)) for s in QApplication.screens()):
            self.move(*pos)
        else:
            self.move(geo.right() - W - 8, geo.bottom() - H - 4)

    def _tick(self):
        self.phase += SPEED.get(self.state, 1.0)
        if self.state not in ("command", "followup", "speaking"):
            self.level *= 0.85
        self.update()

    def _flower_rect(self):
        return QRectF(W - FLOWER - 10, H - FLOWER - 6, FLOWER, FLOWER)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = self._flower_rect()
        core = QPointF(r.left() + r.width() * self.core_at[0], r.top() + r.height() * self.core_at[1])
        t = time.monotonic()

        color, strength = self.glow.get(self.state, self.glow["wake"])
        if self.state == "thinking":
            strength *= 0.75 + 0.25 * math.sin(t * 4)
        elif self.state == "wake":
            strength *= 0.85 + 0.15 * math.sin(t * 1.2)
        strength = min(1.0, strength + self.level * 0.8)
        if strength > 0.01:
            radius = FLOWER * (0.46 + 0.12 * self.level)
            g = QRadialGradient(core, radius)
            c0, c1 = QColor(color), QColor(color)
            c0.setAlphaF(0.55 * strength)
            c1.setAlphaF(0.0)
            g.setColorAt(0.0, c0)
            g.setColorAt(0.45, QColor(c0.red(), c0.green(), c0.blue(), int(c0.alpha() * 0.45)))
            g.setColorAt(1.0, c1)
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(core, radius, radius)

        if self.frames:
            frame = self.frames[int(self.phase) % len(self.frames)]
            scale = 1.0 + (0.04 if self.state == "command" else 0.0) + 0.05 * self.level
            p.save()
            p.setOpacity(0.38 if self.state in ("paused", "loading") else 1.0)
            p.translate(core)
            p.scale(scale, scale)
            p.translate(-core)
            p.drawPixmap(r.topLeft(), frame)
            p.restore()

        if self.state == "followup" and self.followup_len > 0:
            left = max(0.0, 1 - (t - self.followup_start) / self.followup_len)
            pen = QPen(QColor(159, 211, 199, 170), 2.0)
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            ring = QRectF(core.x() - 84, core.y() - 84, 168, 168)
            p.drawArc(ring, 90 * 16, int(-360 * 16 * left))

        self._paint_caption(p, r)
        p.end()

    def _paint_caption(self, p, flower):
        age = time.monotonic() - self.caption_time
        busy = self.state in ("thinking", "speaking", "loading", "error")
        if not self.settings.captions or not self.caption or (age > 9 and not busy):
            return
        alpha = 1.0 if busy or age < 7 else max(0.0, 1 - (age - 7) / 2)
        font = QFont("Segoe UI", 10)
        p.setFont(font)
        fm = QFontMetrics(font)
        text = self.caption if len(self.caption) < 280 else "…" + self.caption[-277:]
        if self.caption_who:
            text = f"{self.caption_who}: {text}"
        max_w = W - 24
        box = fm.boundingRect(0, 0, max_w - 20, 1000, Qt.TextWordWrap, text)
        max_h = int(flower.top() + flower.height() * 0.15)
        bw, bh = box.width() + 22, min(box.height() + 14, max_h)
        bubble = QRectF(W - bw - 12, max(2, flower.top() + 8 - bh), bw, bh)
        path = QPainterPath()
        path.addRoundedRect(bubble, 12, 12)
        p.setOpacity(alpha)
        p.setPen(QPen(QColor(255, 255, 255, 28), 1))
        p.setBrush(QColor(28, 26, 43, 232))
        p.drawPath(path)
        p.setPen(QColor(243, 234, 216))
        inner = bubble.adjusted(11, 7, -11, -7)
        p.setClipRect(inner)
        # Keep the newest words in view when the text is taller than the bubble.
        shift = max(0, box.height() - inner.height())
        p.drawText(inner.adjusted(0, -shift, 0, 0), Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignTop, text)
        p.setClipping(False)
        p.setOpacity(1.0)

    # ---------- mouse ----------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.press = e.globalPosition().toPoint()
            self.origin = self.pos()
            self.dragging = False
        elif e.button() == Qt.RightButton:
            self.context_menu.emit(e.globalPosition().toPoint())

    def mouseMoveEvent(self, e):
        if self.press is not None:
            delta = e.globalPosition().toPoint() - self.press
            if self.dragging or delta.manhattanLength() > 5:
                self.dragging = True
                self.move(self.origin + delta)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.press is not None:
            if self.dragging:
                self.moved.emit(self.x(), self.y())
            elif self._flower_rect().contains(e.position()):
                self.clicked.emit()
            self.press = None
