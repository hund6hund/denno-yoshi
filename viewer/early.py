"""The original while its translation is still being made ready: one page at a time, to be scrolled and turned, nothing else. Without the rest of the program."""
import time
from PySide6.QtCore import QEvent, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtPdf import QPdfDocument
from PySide6.QtWidgets import QAbstractScrollArea
KEYS = Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down, Qt.Key_PageUp, Qt.Key_PageDown, Qt.Key_Home, Qt.Key_End, Qt.Key_Space

class Leaf(QAbstractScrollArea):
    def __init__(self, parent, file, n=1, dark=False, part=None, moved=lambda: None):
        """n: counted within part = (first, last), if only that is read"""
        super().__init__(parent); self.doc = QPdfDocument(self); there = self.doc.load(file) == QPdfDocument.Error.None_ and self.doc.pageCount(); a, b = part or (1, there); self.before, self.whole, self.count = a - 1, there, min(b, there) - a + 1; self.dark, self.moved, self.touched, self.edge = dark, moved, False, 0
        self.k, self.image, self.drawn = None, None, None; self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn); self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.setFocusPolicy(Qt.StrongFocus); self.n = max(1, min(n, self.count)) if self.count > 0 else 0
        self.verticalScrollBar().actionTriggered.connect(self.touch)
    def touch(self, *_):
        if not self.touched: self.touched = True
        self.moved()
    def size_(self): return self.doc.pagePointSize(self.before + self.n - 1)
    def scale(self): return self.k or self.viewport().width() / max(1, self.size_().width()) * .995  # as in app.py: fit
    def fit(self, y=None):
        """y: how far down, in points of the page"""
        if not self.n: return
        b, s, k, h = self.verticalScrollBar(), self.size_(), self.scale(), self.viewport().height(); b.setRange(0, max(0, round(s.height() * k) - h)); b.setPageStep(h); b.setSingleStep(max(1, h // 20)); y is None or b.setValue(round(y * k)); self.viewport().update()
    def picture(self):
        key = self.n, round(self.scale() * self.devicePixelRatioF(), 5)
        if key != self.drawn:
            s = self.size_(); p = self.doc.render(self.before + self.n - 1, QSize(max(1, round(s.width() * key[1])), max(1, round(s.height() * key[1])))); self.drawn, self.image = key, None
            if not p.isNull():
                self.image = QImage(p.size(), QImage.Format_RGB32); self.image.fill(Qt.white); a = QPainter(self.image); a.drawImage(0, 0, p); a.end(); self.dark and self.image.invertPixels()
        return self.image
    def at(self): return self.n, self.verticalScrollBar().value() / self.scale()
    def turn(self, d, end=False):
        if 1 <= self.n + d <= self.count: self.n += d; self.k = None; self.fit(1e6 if end else 0); self.touch()
    def paintEvent(self, e):
        p = QPainter(self.viewport()); r = self.viewport().rect(); p.fillRect(r, QColor("#101010" if self.dark else "#555"))
        if self.n and (i := self.picture()): k = self.devicePixelRatioF(); w, h = i.width() / k, i.height() / k; p.drawImage(QRectF(max(0, (r.width() - w) / 2), max(0, (r.height() - h) / 2) - self.verticalScrollBar().value(), w, h), i)
    def resizeEvent(self, e): super().resizeEvent(e); self.fit()
    def scrollContentsBy(self, x, y): self.viewport().update()
    # as in sheet.py: past the end of the page comes the next one
    def wheelEvent(self, e):
        b, d, now = self.verticalScrollBar(), e.angleDelta().y(), time.monotonic(); end = d < 0 and b.value() >= b.maximum() or d > 0 and b.value() <= 0
        if e.modifiers() & Qt.ControlModifier or not d: return
        if end:
            if now - self.edge > .25: self.turn(1 if d < 0 else -1, d > 0)
            self.edge = now
        else: super().wheelEvent(e); self.touch(); self.edge = now if b.value() in (b.maximum(), 0) else 0
    def event(self, e):
        if e.type() == QEvent.ShortcutOverride and e.key() in KEYS and not e.modifiers() & (Qt.ControlModifier | Qt.AltModifier): e.accept(); return True  # else the paper underneath would turn its pages
        return super().event(e)
    def keyPressEvent(self, e):
        b, k, once = self.verticalScrollBar(), e.key(), not e.isAutoRepeat(); up = k == Qt.Key_Up or k == Qt.Key_Space and bool(e.modifiers() & Qt.ShiftModifier)
        if k not in KEYS: return e.ignore()
        if k in (Qt.Key_Left, Qt.Key_PageUp): self.turn(-1)
        elif k in (Qt.Key_Right, Qt.Key_PageDown): self.turn(1)
        elif k in (Qt.Key_Home, Qt.Key_End): self.turn((1 if k == Qt.Key_Home else self.count) - self.n)
        elif b.value() == (0 if up else b.maximum()): (once or k == Qt.Key_Space) and self.turn(-1 if up else 1, up)
        else: b.setValue(b.value() + (-1 if up else 1) * (round(b.pageStep() * .9) if k == Qt.Key_Space else b.singleStep())); self.touch()
