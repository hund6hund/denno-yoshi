"""One page as it is seen: its picture, what is laid over it, the words chosen on it, the mouse and the keys"""
import time
from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QGraphicsLineItem, QGraphicsRectItem, QGraphicsScene, QGraphicsView, QToolTip
import ahead, ink, match, night, paint, placed

def read_letters(page, f, raw=None, known=None):
    """[(box, origin, letter, line)], each where it is printed"""
    L = placed.moved(raw or ink.letters(page), f); return L if not page.get_images() else known.snap(page, L, f) if known else ink.snap(page, L)

class Sheet(QGraphicsView):
    """One PDF page. Points of the page are the units of the scene, so nothing laid over it moves when the picture is made anew for another size."""
    fit = None  # ink.Fit of the page
    painter = None  # paint.Painter: the picture comes a moment later
    leap = Signal(str)  # a number of a note was clicked: to the note, or back to the text
    shelf = Signal(object)  # a reference was clicked whose book stands in Zotero, or may stand there
    picked, zoomed, turn, used, opened, menu = Signal(str), Signal(float), Signal(int), Signal(object), Signal(str), Signal(object, object)
    wider = Signal()  # or narrower
    def resizeEvent(self, e): super().resizeEvent(e); e.size().width() != e.oldSize().width() and self.wider.emit()
    def __init__(self):
        super().__init__(); self.pictures, self.letters_of, self.drawn_as = ahead.Kept(3), read_letters, None; self.setScene(QGraphicsScene(self)); self.setRenderHints(QPainter.SmoothPixmapTransform); self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.spots, self.find_spots, self.leapt = None, lambda v: [], 0; self.refs, self.find_refs, self.tell, self.leads = [], lambda v: [], lambda v, i: "", lambda r: False; self.meant, self.once = None, QTimer(self, singleShot=True, timeout=lambda: self.shelf.emit(self.meant)); self.viewport().setMouseTracking(True); self.seek = QTimer(self, singleShot=True, interval=200, timeout=lambda: self.spot(self.viewport().mapFromGlobal(self.cursor().pos()))); self.drawn = []; self.page, self.areas, self.over, self.chosen, self.chars, self.range, self.start, self.edge = None, {}, [], [], None, None, None, 0; self.marked = None; self.pic = self.scene().addPixmap(QPixmap())
        self.sharp = QTimer(self, singleShot=True, interval=120, timeout=self.render_page)
    def show_page(self, page, areas, fit=None):
        """fit: for a scan whose letters lie beside the print. Everything on this sheet stands where it is printed."""
        self.fit = fit; self.areas = areas
        if fit: self.areas = areas = {i: [fit.rect(r) for r in R] for i, R in areas.items()}
        self.page, self.areas, self.chars, self.spots = page, areas, None, None; self.scan = paint.is_scan(page); self.viewport().unsetCursor(); self.choose(None); r = page.rect; self.scene().setSceneRect(0, 0, r.width, r.height); self.mark(None)
    def render_page(self):
        if not self.page: return
        self.sharp.stop(); k = self.transform().m11() * self.devicePixelRatioF(); self.setBackgroundBrush(night.colour("#555", "#101010")); key = self.page, round(k, 5), night.on; same = self.drawn_as and self.drawn_as[::2] == key[::2]; self.drawn_as = self.page, k, night.on
        if not (self.painter and self.painter.able) or key in self.pictures: self.put(self.pictures.get(key, lambda: paint.picture(self.page, k)), k)
        else:  # until then the same page as it was, only less sharp, or empty paper: never another page
            same or self.put(paint.blank(self.page, k), k); self.painter.ask(key, k, True)
    def put(self, picture, k): self.pic.setPixmap(picture); self.pic.setScale(1 / k)
    def painted(self, key, picture):
        self.pictures.put(key, picture)
        if self.drawn_as and key == (self.drawn_as[0], round(self.drawn_as[1], 5), self.drawn_as[2]): self.put(picture, self.drawn_as[1])
    def zoom(self, k, now=False):
        if abs(k - self.transform().m11()) > 1e-6: self.resetTransform(); self.scale(k, k); self.sharp.start()
        if now and self.drawn_as != (self.page, self.transform().m11() * self.devicePixelRatioF(), night.on): self.render_page()
    def boxes(self, rects, pen, fill):
        out = []
        for x0, y0, x1, y1 in rects: b = QGraphicsRectItem(QRectF(x0, y0, x1 - x0, y1 - y0)); b.setPen(pen); b.setBrush(fill); self.scene().addItem(b); out.append(b)
        return out
    def mark(self, i):
        for b in self.over: self.scene().removeItem(b)
        self.marked = i; pen = QPen(night.colour("#5b2bbf", "#a78be8"), 1.2); pen.setCosmetic(True); self.over = self.boxes(self.areas.get(i, []), pen, QColor(150, 115, 250, 55) if night.on else QColor(120, 70, 220, 40))
    def lines(self, L):
        """L: [(places, colour, sure)]: what is marked in Zotero. A rule under the words as well as the colour, for a screen in black and white; broken where only a part of the sentence is marked."""
        for b in self.drawn: self.scene().removeItem(b)
        self.drawn = []
        for R, colour, sure in L:
            c = QColor(colour); pale = QColor(c); pale.setAlpha(60 if night.on else 75); pen = QPen(c if night.on else c.darker(150), 1.4, Qt.SolidLine if sure else Qt.DashLine); pen.setCosmetic(True); B = self.boxes(R, QPen(Qt.NoPen), pale)
            for a, _, x, d in R: l = QGraphicsLineItem(a, d, x, d); l.setPen(pen); self.scene().addItem(l); B.append(l)
            for b in B: b.setZValue(.5)
            self.drawn += B
    def bring(self, i):
        if self.areas.get(i): a = self.areas[i]; self.ensureVisible(QRectF(a[0][0], a[0][1], 1, min(a[-1][3] - a[0][1], self.viewport().height() / self.transform().m11() - 40)), 0, 30)
    def at(self, p): return next((i for i, R in self.areas.items() if any(a <= p.x() <= c and b - 1 <= p.y() <= d + 1 for a, b, c, d in R)), None)
    def top(self):
        """The first sentence that can be seen, and how far below the upper edge it stands"""
        y = self.mapToScene(0, 0).y(); L = sorted((R[0][1], i) for i, R in self.areas.items() if R and i)
        a = next((x for x in L if x[0] >= y - 2), L[-1] if L else None); return (a[1], a[0] - y) if a else None
    def hold(self, at):
        if at and self.areas.get(at[0]): b = self.verticalScrollBar(); b.setValue(b.value() + round((self.areas[at[0]][0][1] - at[1] - self.mapToScene(0, 0).y()) * self.transform().m11()))
    # choosing words with the mouse
    def letters(self):
        if self.chars is None:
            self.chars = self.letters_of(self.page, self.fit)
        return self.chars
    def nearest(self, p):
        L = self.letters(); x, y = p.x(), p.y()
        return min(range(len(L)), key=lambda k: max(L[k][0][1] - y, y - L[k][0][3], 0) * 20 + abs((L[k][0][0] + L[k][0][2]) / 2 - x)) if L else None
    by_word = False  # a language with spaces between its words: they are chosen whole
    def whole(self, a, b):
        """The places of the words between and around these two letters"""
        L = self.letters(); word = lambda j: L[j][2].isalnum() or L[j][2] in "-\u00ad'’" and 0 < j < len(L) - 1 and L[j - 1][2].isalnum() and L[j + 1][2].isalnum() and L[j - 1][3] == L[j + 1][3]
        while a < b and not word(a): a += 1
        while b > a and not word(b): b -= 1
        if not word(a): return None
        while a and word(a - 1) and L[a - 1][3] == L[a][3]: a -= 1
        while b + 1 < len(L) and word(b + 1) and L[b + 1][3] == L[b][3]: b += 1
        return a, b
    def choose(self, r):
        for b in self.chosen: self.scene().removeItem(b)
        self.range, self.chosen = r, []
        if r:
            pen = QPen(night.colour("#0050c8", "#7db4f0"), 1, Qt.DashLine); pen.setCosmetic(True); self.chosen = self.boxes(match.lines((k, b) for b, _, _, k in self.letters()[r[0]:r[1] + 1]).values(), pen, QColor(80, 150, 240, 70) if night.on else QColor(0, 90, 220, 50))
    def spot(self, pos):
        """The sentence to which a number under the mouse leads"""
        if self.spots is None: self.spots = self.find_spots(self) if self.page else []; self.refs = self.find_refs(self) if self.page else []; self.seek.stop()
        p = self.mapToScene(pos); return next((i for r, i in self.spots if r.contains(p)), None)
    def ref(self, pos):
        """The reference under the mouse and where it stands"""
        if self.spots is None: self.spot(pos)
        p = self.mapToScene(pos); return next(((r, q) for q, r in self.refs if q.contains(p)), (None, None))
    def viewportEvent(self, e):
        if e.type() != QEvent.ToolTip: return super().viewportEvent(e)
        i = self.spot(e.pos()); r, q = self.ref(e.pos()); t = self.tell(self, i or r)
        if t: q = q if not i else next(q for q, x in self.spots if x == i and q.contains(self.mapToScene(e.pos()))); QToolTip.showText(e.globalPos(), t, self.viewport(), self.mapFromScene(q).boundingRect(), 120000)
        else: QToolTip.hideText()
        return True
    def mousePressEvent(self, e):
        super().mousePressEvent(e); self.used.emit(self)
        if e.button() == Qt.LeftButton: self.start = e.position().toPoint(); self.choose(None)
    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e)
        if self.spots is None: self.seek.start()  # looked for when the mouse rests
        elif not e.buttons(): self.viewport().setCursor(Qt.PointingHandCursor) if self.spot(e.position().toPoint()) or self.leads(self.ref(e.position().toPoint())[0]) else self.viewport().unsetCursor()
        if self.start and e.buttons() & Qt.LeftButton and (e.position().toPoint() - self.start).manhattanLength() > 6:
            a, b = self.nearest(self.mapToScene(self.start)), self.nearest(self.mapToScene(e.position().toPoint()))
            if a is not None: self.choose(self.whole(min(a, b), max(a, b)) if self.by_word else (min(a, b), max(a, b)))
    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        at, self.start = self.start, None
        if not at or self.range: return
        if i := self.spot(at): self.leapt = time.monotonic(); self.leap.emit(i)
        elif self.leads(r := self.ref(at)[0]): self.meant = r; self.once.start(QApplication.doubleClickInterval())  # a double click opens the sentence below, not the shelf
        elif i := self.at(self.mapToScene(at)): self.picked.emit(i)
    def mouseDoubleClickEvent(self, e):
        self.once.stop()
        self.start = None
        if e.button() == Qt.LeftButton and time.monotonic() - self.leapt > .6 and (i := self.at(self.mapToScene(e.position().toPoint()))): self.opened.emit(i)
    def contextMenuEvent(self, e): self.used.emit(self); self.menu.emit(self, e)
    def word(self, p):
        """The word at this place; one that is divided at the end of the line is put together"""
        L = self.letters(); k = self.nearest(p)
        if k is None or not L[k][2].isalpha() or not L[k][0][1] - 2 <= p.y() <= L[k][0][3] + 2: return ""
        a = b = k; ok = lambda j: L[j][2].isalpha()
        def far(j, d):
            while True:
                while 0 <= j + d < len(L) and ok(j + d) and L[j + d][3] == L[j][3]: j += d
                q = j + d
                while 0 <= q < len(L) and (L[q][2].isspace() or L[q][2] in "-\u00ad"): q += d
                if 0 <= q < len(L) and ok(q) and abs(L[q][3] - L[j][3]) == 1 and any(L[x][2] in "-\u00ad" for x in range(min(j, q), max(j, q))): j = q
                else: return j
        a, b = far(k, -1), far(k, 1); return "".join(c[2] for c in L[a:b + 1] if c[2].isalpha())
    # wheel and keys as in other readers: past the end of the page comes the next one
    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier: return self.zoomed.emit(1.0015 ** e.angleDelta().y())
        b = self.verticalScrollBar(); d = e.angleDelta().y(); end = d < 0 and b.value() >= b.maximum() or d > 0 and b.value() <= b.minimum(); now = time.monotonic()
        if d and end:
            if now - self.edge > .25: self.turn.emit(1 if d < 0 else -1)  # what is left of the turn that reached the end does not turn the page
            self.edge = now
        else:
            super().wheelEvent(e); self.edge = now if b.value() in (b.maximum(), b.minimum()) else 0
    def keyPressEvent(self, e):
        b = self.verticalScrollBar(); back = bool(e.modifiers() & Qt.ShiftModifier)
        k = e.key(); once = not e.isAutoRepeat()
        if k in (Qt.Key_Return, Qt.Key_Enter): return once and self.opened.emit("")
        if k in (Qt.Key_Left, Qt.Key_Right) and not e.modifiers() & ~Qt.KeypadModifier:  # with Shift a page wider than the window is moved sideways
            return self.turn.emit(2 if k == Qt.Key_Right else -2)  # 2: to the head of the page
        if k in (Qt.Key_Up, Qt.Key_Down) and b.value() == (b.maximum() if k == Qt.Key_Down else b.minimum()): return once and self.turn.emit(1 if k == Qt.Key_Down else -1)
        if k != Qt.Key_Space: return super().keyPressEvent(e)
        if b.value() == (b.minimum() if back else b.maximum()): self.turn.emit(-1 if back else 1)
        else: b.setValue(b.value() + round(self.viewport().height() * (-.9 if back else .9)))
