"""The reader in its own window: the PDF on the left, its translation set by Typst on the right.  app.py [paper] [page]
Papers and translations are kept in ../reader/data. places.json: where each paper was left, and what was typed but not saved."""
import ctypes, difflib, gc, html, json, os, re, sys, threading, time
import pymupdf
from PySide6.QtCore import QEvent, QPointF, QRectF, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QCursor, QAction, QColor, QDesktopServices, QFontMetrics, QIcon, QKeySequence, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QComboBox, QDockWidget, QFileDialog, QGraphicsLineItem, QGraphicsRectItem, QGraphicsScene, QGraphicsView, QHeaderView, QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTextBrowser, QToolBar, QToolTip, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget
import pages  # knows where the reader is
import ahead, anew, backup, behind, citing, disk, door, export, found, index, ink, keep, library, match, mend, menus, names, night, paint, papers, pencil, placed, refer, translate, typeset, uses, work, zot
HERE = os.path.dirname(os.path.abspath(__file__)); PLACES = pages.where.PLACES
QApplication.setStyle("windowsvista")  # the plain look of Windows, nothing of our own on it; "windows11" fills a pressed button with the accent colour
WIDEST = 1.75  # the translation alone is not blown up to the whole width of a large window

class NoPaper(Exception): """None of the papers can be opened; the text is for the reader"""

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
        self.range, self.chosen, rows = r, [], {}
        if r:
            for box, _, _, k in self.letters()[r[0]:r[1] + 1]: a = rows.get(k, box); rows[k] = (min(a[0], box[0]), min(a[1], box[1]), max(a[2], box[2]), max(a[3], box[3]))
            pen = QPen(night.colour("#0050c8", "#7db4f0"), 1, Qt.DashLine); pen.setCosmetic(True); self.chosen = self.boxes(rows.values(), pen, QColor(80, 150, 240, 70) if night.on else QColor(0, 90, 220, 50))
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

class Line(QPlainTextEdit):
    """One sentence is written here, so Enter means: done. (Enter that settles a Japanese conversion never arrives here.)"""
    done = Signal()
    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) : return None if e.isAutoRepeat() else self.done.emit()
        super().keyPressEvent(e)

class Below(QWidget):
    """Under the pages: what they cannot show of the marked sentence, and the place to write one's own translation and to put the letters of the original right"""
    def __init__(self, window):
        super().__init__(); self.w, self.editing, self.id, self.wants = window, False, None, None; box = QVBoxLayout(self); box.setContentsMargins(menus.EDGE, 0, menus.EDGE, 0); box.setSpacing(4); self.text, self.source, self.area, self.raw, self.texts = pencil.Text(window), Line(), Line(), {(n, i): t for n, L in window.places.get("typed_source", {}).items() for i, t in L.items()}, {}; [x.done.connect(self.save) for x in (self.source, self.area)]; self.text.setOpenLinks(False); self.text.anchorClicked.connect(lambda u: self.report(int(u.fragment()))); self.given = None; self.text.setContextMenuPolicy(Qt.CustomContextMenu); self.text.customContextMenuRequested.connect(self.show_menu)
        for x in (self.text, self.source, self.area): f = x.font(); f.setFamilies(["Palatino Linotype", "Noto Serif JP", "Yu Mincho"]); f.setPointSize(12); x.setFont(f); x.document().setDocumentMargin(10); box.addWidget(x)
        self.source.setContextMenuPolicy(Qt.CustomContextMenu); self.source.customContextMenuRequested.connect(lambda p: self.show_menu(p, self.source)); self.source.setAccessibleName("原文"); self.source.setPlaceholderText("原文"); self.area.setPlaceholderText("訳"); self.source.textChanged.connect(self.typed_source); [x.setTabChangesFocus(True) for x in (self.source, self.area)]
        self.area.setAccessibleName("訳"); self.area.textChanged.connect(self.typed); self.tools = QWidget(); h = work.row(*(b := [work.button("保存", self.save), work.button("", self.other), work.button("再翻訳", lambda: window.work.ask([self.id], True)), work.button("逆翻訳", lambda: self.back(self.id)), work.button("キャンセル", self.drop), work.button("用語集に追加", lambda: window.add_term(window.paper.by[self.id], self.chosen(), ja=self.area.textCursor().selectedText().strip()))])); h.setContentsMargins(0, 0, 0, 6); self.tools.setLayout(h); box.addWidget(self.tools); self.keepb, self.otherb = b[0], b[1]; self.compare = b[3]
        a = QAction(self); a.setShortcut(QKeySequence("Ctrl+S")); a.setShortcutContext(Qt.WidgetWithChildrenShortcut); a.triggered.connect(self.save); self.addAction(a); self.keepb.setToolTip("Enter"); b[4].setToolTip("Esc")
    def chosen(self, at=None, v=None):
        """The words of the original that are chosen here, or the one under the mouse: [word] or []"""
        v = v or (self.source if self.editing else self.text); c = v.textCursor(); t = c.selectedText()
        if not t.strip() and at is not None:
            c = v.cursorForPosition(at); t = c.block().text(); k = c.positionInBlock(); r = v.cursorRect(c); k -= bool(k and at.x() < r.x())
            m = next((m for m in re.finditer(r"[^\W\d_]+(?:-[^\W\d_]+)*", t) if m.start() <= k < m.end()), None); t = m[0] if m else ""
        t = " ".join(re.sub(r"[\u2028\u2029]", " ", t).split()).strip(" .,;:!?»«„“”()"); return [t] if t and len(t) < 61 and self.id and t in self.w.paper.by[self.id]["text"] else []
    def show_menu(self, at, v=None):
        v = v or self.text; m = QMenu(self); words = self.chosen(at, v)
        if self.id: self.w.word_menu(m, self.w.paper.by[self.id], words, [w for w in self.w.paper.store.named(self.w.paper.by[self.id]["text"]) if words and w in words[0]])
        if v is self.source: m.addSeparator(); [m.addAction(t, f).setEnabled(on) for t, f, on in (("切り取り", v.cut, v.textCursor().hasSelection()), ("コピー", v.copy, v.textCursor().hasSelection()), ("貼り付け", v.paste, v.canPaste()))]
        elif v.textCursor().hasSelection(): m.addSeparator(); m.addAction("コピー", v.copy)
        if m.actions(): m.exec(v.viewport().mapToGlobal(at))
    def notes(self): return self.w.typed_.setdefault(self.w.paper.name, {})
    def remember(self):
        """Which sentence the text that is not saved belongs to; to be called before the paper is read anew or left"""
        P = self.w.paper
        for i in [*self.notes(), *(i for n, i in self.raw if n == P.name)]:
            if i in P.by: self.texts[P.name, i] = P.by[i]["text"]
    def follow(self):
        """Read anew, a sentence may have another id: what was typed goes with it. If the sentence is gone, it waits until it is there again."""
        P, notes = self.w.paper, self.notes(); now = {}
        for n, i in [k for k, t in self.raw.items() if k[0] == P.name and k[1] in P.by and t == P.by[k[1]]["text"]]: del self.raw[n, i]  # it was put right after all, and the window closed before that was seen
        for s in P.doc["sentences"]: now.setdefault(s["text"], []).append(s["id"])
        for i in {*notes, *(i for n, i in self.raw if n == P.name)}:
            t = self.texts.get((P.name, i)); L = now.get(t, [])
            if i in L or len(L) != 1 or L[0] in notes or (P.name, L[0]) in self.raw: continue
            if i in notes: notes[L[0]] = notes.pop(i)
            if (P.name, i) in self.raw: self.raw[P.name, L[0]] = self.raw.pop((P.name, i))
            self.texts[P.name, L[0]] = t
    def typed(self):
        if self.editing and not self.filling: self.notes()[self.id] = self.area.toPlainText(); self.w.save.start()
    def fill(self):
        P = self.w.paper; s = P.by[self.id]; state, parts = P.shown(s); t = self.notes().get(self.id)
        t = t if t is not None else "" if state in ("raw", "ref") else pages.plain(parts)
        self.filling = True
        if t != self.area.toPlainText(): self.area.setPlainText(t)
        t = self.raw.get((P.name, self.id), self.now(s))
        if t != self.source.toPlainText(): self.source.setPlainText(t)
        self.filling = False
    def typed_source(self):
        if not self.editing or self.filling: return
        P, t = self.w.paper, self.source.toPlainText(); self.raw[P.name, self.id] = t; self.w.save.start()
        if t == self.now(P.by[self.id]): del self.raw[P.name, self.id]
    def now(self, s): return self.w.paper.coming.get(s["id"], s["text"])
    filling = False
    def edit(self, source=False): self.editing = True; self.source.setReadOnly(self.w.paper.epub); self.fill(); self.show_sentence(self.id); (self.source if source else self.area).setFocus()
    def report(self, k):
        """The translation with "という。" and the like added is put into the field, to be looked at and saved there. A second choice takes the place of the first."""
        P = self.w.paper; s = P.by[self.id]; now = self.area.toPlainText() if self.editing else self.notes().get(self.id); g = self.given
        if g and g[0] == self.id and now == g[2]: now = g[1]
        L = P.reports(s, now)
        if k not in L: return
        if not self.editing: self.w.edit(self.id)
        old, new = now or pages.plain(P.shown(s)[1]), L[k][1]; self.given = self.id, old, new; c = self.area.textCursor(); c.select(c.SelectionType.Document); c.insertText(new); self.area.setFocus()
    def whose(self):
        """From the menu: "X によれば、", one of those who are named nearby"""
        P = self.w.paper; L = {k: t for k, (t, _) in P.reports(P.by[self.id]).items() if k > 1}
        if len(L) < 2: return [self.report(k) for k in L]
        m = QMenu(self); [m.addAction(t, lambda k=k: self.report(k)) for k, t in L.items()]; m.exec(self.w.right.mapToGlobal(self.w.right.rect().center()))
    def leave(self):
        self.editing = False; self.show_sentence(self.id)
        if self.w.isVisible(): self.w.right.setFocus()
    def drop(self): self.notes().pop(self.id, None); self.raw.pop((self.w.paper.name, self.id), None); self.w.save.start(); self.leave()
    def save(self):
        t = self.area.toPlainText().strip(); P = self.w.paper
        if not self.editing: return
        s = P.by[self.id]; new = " ".join(self.source.toPlainText().split())
        if new and new != " ".join(self.now(s).split()): return self.save_both(s, new, t)
        if not t: return
        P.store.own(self.id, P.by[self.id]["text"], t); self.notes().pop(self.id, None); self.w.save.start(); self.leave(); self.w.look(); self.w.status.setText("保存しました")
    def save_both(self, s, new, t):
        """The letters go to the reading; a translation of one's own goes with the sentence as it will read then"""
        P, i = self.w.paper, self.id
        state, parts = P.shown(s)
        if t and t != ("" if state in ("raw", "ref") else pages.plain(parts)): P.store.own(i, s["text"], t)
        self.notes().pop(i, None); self.raw.pop((P.name, i), None); self.w.save.start(); m = P.store.of(i, P.pattern)["mine"]; self.w.mend.letters(s, new, dict(ja=m["ja"], use=m["use"]) if m and m["source"] == s["text"] else None); self.leave(); self.w.look(); self.w.renew(); self.w.status.setText("文字認識を直しています…")
    def other(self): P = self.w.paper; self.notes().pop(self.id, None); self.w.use(self.id, P.shown(P.by[self.id])[0] != "mine"); self.fill()
    def back(self, i):
        self.w.pick(i, False); P = self.w.paper
        if not P.store.of(i, P.pattern)["back"]: self.w.work.worker.back(P.store, i, P.by[i]["text"]); self.w.watch.start(400)
        self.wants = i; self.show_sentence(i)
    def show_sentence(self, i):
        """The original, if only the translation is on the page; all of a sentence cut by the turn of the page; notes printed elsewhere; what to look at in the translation"""
        P = self.w.paper; s = P.by.get(i); out = []
        if i != self.id: self.editing = False; self.wants = self.wants if self.wants == i else None
        self.id = i if s else None; self.editing = self.editing and bool(s)
        if s:
            esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;"); o = P.store.of(i, P.pattern); state = P.shown(s)[0]
            ja = lambda x: (lambda st, p: "" if st in ("raw", "ref") else esc(pages.plain(p)))(*P.shown(x)); small = lambda t: f'<p style="font-size:10pt">{esc(t)}</p>'
            whole = "".join(esc(p) if isinstance(p, str) else f"<i>{esc(p[0])}</i>" for p in P.original(s))
            if self.editing: pass  # it stands in its own field
            elif len(s["pages"]) > 1: out.append("".join(f"<p>{t}</p>" for t in (whole, ja(s)) if t))
            elif not self.w.facing: out.append(f"<p>{whole}</p>")
            if self.wants == i:
                b = o["back"]; line = lambda l: "".join(f"<u><b>{esc(x[0])}</b></u>" if isinstance(x, (list, tuple)) else esc(x) for x in l)
                out.append(small("原文") + f"<p>{line(b['source'])}</p>" + small("逆翻訳") + f"<p>{line(b['text'])}</p>" if b else small("逆翻訳中…"))
            out += [small("線（{colour}）".format(colour=zot.COLOURS.get(l["colour"], l["colour"])) + (f"　{l['memo']}" if l["memo"] else "")) for l in self.w.lines.on.get(i, []) if l["memo"] or l["colour"] != "#ffd400"]
            out += [small(t) for t in P.warn(s)]; out += [small("文字認識の自動修正：" + "、".join(q))] if (q := P.righted(s)) else []; out += [small("強調：" + "、".join(q))] if (q := P.unsaid(s)) else []; out += [small("書名：" + "、".join(q))] if (q := P.untitled(s)) else []; verb, told, he = P.marks(s)
            if verb:
                out.append(small("接続法I式（{verb}）".format(verb=verb) + ("" if told else "：訳抜け？")))
                if L := P.reports(s): out.append('<p style="font-size:10pt">' + "　".join(f'<a href="#{k}">{esc(t)}</a>' for k, (t, _) in L.items()) + "</p>")
                for name, x in P.holders(s): q = x["text"]; at = max(0, q.find(name) - 90); out.append(small("誰の説：{name}？".format(name=name) + ("" if x is s else f"〔{P.label(x['pages'][0])}〕 " + ("…" if at else "") + q[at:at + 200] + ("…" if at + 200 < len(q) else ""))))
            if he: out.append(small("、".join(he[0]) + " → " + "、".join(he[1]) + "：人以外？"))
            if self.editing:
                d = o["draft"]
                if state == "mine" and P.fits(d, s): out.append(small("下訳") + f"<p>{esc(pages.plain(d['parts']))}</p>")
                if d and d["terms"]: out.append(small("用語集：" + "、".join(f"{a} → {b}" for a, b in d["terms"].items())))
                self.otherb.setVisible(bool(o["mine"])); self.otherb.setText("下訳に戻す" if state == "mine" else "私訳を使う"); self.compare.setVisible(state in ("draft", "mine"))
                if self.id not in self.notes() or (P.name, self.id) not in self.raw: self.fill()
            elif self.w.facing and s["kind"] != "note":
                for l in s["links"]:
                    N = P.notes.get(P.goal(l), [])
                    if N and not set(N[0]["pages"]) & set(s["pages"]): out.append(f"<p><b>{l['note']}</b>〔{P.label(N[0]['pages'][0])}〕 {esc(' '.join(x['text'] for x in N))}</p>" + "".join(f"<p>{ja(x)}</p>" for x in N if ja(x)))
        html = "".join(out); size = (html, self.editing)
        there = bool(out) or self.editing
        if size == getattr(self, "last", None) and self.isVisible() == there: return
        self.last = size; old = self.isVisible(); self.text.setHtml(html); self.text.setVisible(bool(out)); [x.setVisible(self.editing) for x in (self.source, self.area, self.tools)]; self.setVisible(there); a = self.w.all
        if there:
            self.text.document().setTextWidth(a.width() - 24); h = min(round(self.text.document().size().height()) + 8, a.height() // 3) if out else 0
            if self.editing: m = self.source.fontMetrics(); k = min(round(m.boundingRect(0, 0, max(200, a.width() - 60), 10 ** 6, Qt.TextWordWrap, s["text"]).height() / m.lineSpacing()) + 0, 5); f = max(1, k) * m.lineSpacing() + 28; self.source.setFixedHeight(f); h += f + 154
            a.setSizes([a.height() - h, h])
        if there != old and i: QApplication.processEvents(); self.w.right.bring(i)

class Now:
    """All that belongs to the paper on the screen. Another paper is another Now, so nothing of the one before can stay behind."""
    def __init__(self, paper=None, pdf=None):
        self.placed = placed.Placed(paper.folder, paper.pdf) if paper else None; self.pdf, self.on, self.content, self.keys, self.heard, self.called = pdf, None, {}, {}, 0, ("", ""); self.read(paper)  # on: the marked sentence; content: what stands on the right; keys: books found in Zotero; heard: how much of what was translated is shown
    def read(self, paper): self.paper, self.prints, self.hits, self.hit, self.letters, self.sheets, self.marked, self.raw = paper, {}, [], -1, *(ahead.Kept(6) for _ in range(3)), ahead.Kept(2)
    # also when the same paper is read anew; prints: where the lines of a scan are printed; hits: what was searched for; of the last few pages: letters, sheets (of the PDF), marked (where the letters of its sentences stand), raw (the letters as the PDF says)
def held(name): return property(lambda w: getattr(w.now, name), lambda w, v: setattr(w.now, name, v))

class Window(QMainWindow):
    store = property(lambda self: self.paper.store)
    paper, pdf, on, content, keys, heard, called, prints, hits, hit = map(held, ("paper", "pdf", "on", "content", "keys", "heard", "called", "prints", "hits", "hit"))
    def __init__(self, name=None, n=None):
        super().__init__(); self.now = Now(); self.places = self.read_places(); night.set(bool(self.places.get("night"))) if night.on != bool(self.places.get("night")) else None; have = pages.names(); self.n = 1; self.watch = QTimer(self, interval=1500, timeout=lambda: self.look(True)); self.save = QTimer(self, singleShot=True, interval=1000, timeout=self.write_places); self.typed_ = self.places.setdefault("typed", {}); self.mend = mend.Mend(self); self.mend.said.connect(lambda t: self.status.setText(t)); self.mend.done.connect(self.mended); self.finder = found.Finder(self); self.pencil = pencil.Pencil(self); self.finder.said.connect(lambda t: self.status.setText(t)); self.letters = mend.Letters(self); self.letters.said.connect(lambda t: self.status.setText(t)); self.lines = zot.Lines(self); self.lines.printed = self.printed; self.lines.changed.connect(self.show_lines); self.lines.said.connect(lambda t: self.status.setText(t)); self.shelf = zot.Shelf(self); self.shelf.changed.connect(lambda: self.keys.clear()); self.shelf.found.connect(self.to_page); self.citing, self.were, self.fixed = citing.Citing(self), {}, []; self.others = QTimer(self, singleShot=True, interval=1000, timeout=self.citing.look); self.behind = behind.Behind(self); self.work = work.Work(self); self.work.said.connect(lambda t: self.status.setText(t))
        self.setters = {True: typeset.Setter("facing.typ"), False: typeset.Setter("page.typ")}; [x.ready.connect(self.arrived) for x in self.setters.values()]; self.near, self.anew, self.turns = ahead.Ahead(self), anew.Anew(self), 0; self.facing, self.k, self.whole, self.back, self.ahead, self.last, self.moving, self.reading, self.choosing = True, {True: 1.0, False: 1.0}, False, [], [], None, False, None, None
        self.left, self.right, self.below = Sheet(), Sheet(), Below(self); [x.setAcceptDrops(False) for v in (self.left, self.right) for x in (v, v.viewport())]; self.left.painter = paint.Painter(self); self.left.painter.drawn.connect(self.left.painted); self.left.letters_of = lambda page, fit: self.now.letters.get((page, fit), lambda: read_letters(page, fit, self.raw(page), self.now.placed)); self.pair, self.all = QSplitter(), QSplitter(Qt.Vertical); self.below.hide()
        for v in (self.left, self.right):
            self.pair.addWidget(v); v.picked.connect(self.pick); v.leap.connect(self.leap); v.find_spots = self.note_spots; v.find_refs, v.tell, v.leads = self.refs_on, self.tell, self.leads; v.shelf.connect(self.to_shelf); v.zoomed.connect(self.zoom); v.turn.connect(self.turn); v.opened.connect(lambda i, v=v: self.edit(i, bool(i) and v is self.left)); v.menu.connect(self.show_menu); v.verticalScrollBar().valueChanged.connect(lambda _: self.work.auto and self.work.settle.start()); v.used.connect(lambda v: setattr(self, "last", v))
        for a, b in ((self.left, self.right), (self.right, self.left)): a.verticalScrollBar().valueChanged.connect(lambda v, b=b: self.together(v, b))
        self.all.addWidget(self.pair); self.all.addWidget(self.below); self.all.setSizes([760, 160]); self.all.setCollapsible(0, False); self.setCentralWidget(self.all)
        self.toc = QTreeWidget(); self.toc.setHeaderHidden(True); self.toc.header().setStretchLastSection(False); self.toc.header().setSectionResizeMode(QHeaderView.ResizeToContents); self.toc.setAutoScroll(False); self.toc.setExpandsOnDoubleClick(False); self.dock = QDockWidget("目次", self); self.dock.setWidget(self.toc); self.addDockWidget(Qt.LeftDockWidgetArea, self.dock); self.dock.hide(); self.index = index.Index(self); self.addDockWidget(Qt.RightDockWidgetArea, self.index); self.index.hide(); self.toc.itemClicked.connect(self.to_part)
        self.bars = menus.Bars(self, have); self.wait = QTimer(self, singleShot=True, interval=60, timeout=self.refit); [v.wider.connect(self.wait.start) for v in (self.left, self.right)]; self.watch.start()
        self.status = QLabel(); self.statusBar().setContentsMargins(menus.EDGE, 0, menus.EDGE, 0); self.statusBar().addWidget(self.status, 1); self.halt = QPushButton("停止"); self.halt.clicked.connect(self.stop); self.plain = QLabel("斜体は読み取れません"); self.small = QLabel(); self.naming = QLabel("人名認識中…"); self.naming.setContentsMargins(0, 0, 12, 0); self.naming.hide(); self.statusBar().addPermanentWidget(self.naming); self.naming.hide(); self.statusBar().addPermanentWidget(self.small); self.statusBar().addPermanentWidget(self.plain); self.statusBar().addPermanentWidget(self.halt); self.halt.hide(); g, room = self.places.get("window"), QApplication.primaryScreen().availableSize(); self.resize(*(g if g and g[0] < room.width() - 20 else (1280, 940)))  # the size it takes when it is no longer maximized
        last = name if name in have else self.places.get("last"); last = last if last in have else have[0]; seen = self.places.get("papers", {})
        if not self.open(last, n):  # another one, so that the window is there at least
            why = self.status.text()
            if not any(self.open(x) for x in sorted(have, key=lambda x: -seen.get(x, {}).get("at", 0)) if x != last): [x.stop() for x in (self.watch, self.wait, self.save)]; raise NoPaper(why)
            self.status.setText(why)
    def together(self, v, other):
        """Both sides move; the shorter page stops at its end and does not hold the longer one back."""
        if self.facing and not self.moving: self.moving = True; other.verticalScrollBar().setValue(v); self.moving = False
    def paragraph(self, i):
        """The sentences of the text that are translated in one go with this one"""
        s = self.paper.by[i]; return [x["id"] for x in self.paper.doc["sentences"] if x["par"] == s["par"] and x["kind"] == s["kind"]] if s["kind"] in ("body", "quote") else []
    # places
    def read_places(self):
        try: return translate.read(PLACES)
        except ValueError: disk.aside(PLACES)  # what was typed may still be found in it
        except OSError: pass
        return {}
    def note_place(self):
        if self.paper: self.places.setdefault("papers", {})[self.paper.name] = dict(page=self.n, label=self.paper.doc["pages"][self.n - 1]["label"] or self.paper.sheet(self.n, ""), top=self.right.top(), alone=not self.facing, at=round(time.time())); self.places["last"] = self.paper.name
    def write_places(self):
        self.note_place(); self.places["typed"] = self.typed_ = {k: v for k, v in self.typed_.items() if v}; self.places["typed_source"] = {}; [self.places["typed_source"].setdefault(n, {}).update({i: t}) for (n, i), t in [*(((os.path.basename(f), i), t) for f in {x["folder"] for x in (*self.mend.asked, *self.mend.held)} for i, t in self.mend.typed(f).items()), *self.below.raw.items()]]; self.places["window"] = [(r := self.normalGeometry() if self.isMaximized() else self.geometry()).width(), r.height()]
        translate.write(PLACES, self.places)
    def closeEvent(self, e):
        try: self.write_places()
        except OSError: pass  # the rest has to be closed all the same
        if self.behind.begin(): return e.ignore()
        self.near.stop(); self.near.helper.close(); self.hide(); self.finder.close(); self.pencil.close(); self.letters.close(); self.mend.close(not self.behind.off); super().closeEvent(e)
    def showEvent(self, e): self.behind.end(); super().showEvent(e)
    # the paper
    def open(self, name, n=None, keep=False):
        """keep: one can come back from there. -> False if it cannot be opened: the paper that is open stays"""
        try: paper = pages.Paper(name); pdf = pymupdf.open(paper.pdf)
        except (OSError, ValueError, KeyError, RuntimeError) as e: self.status.setText(("元のファイルが見つかりません" if paper.zotero.get("library") == 0 else "PDFがこのパソコンにありません。Zoteroで一度開いてから、もう一度試してください。") if isinstance(e, pymupdf.FileNotFoundError) else "この論文を開けませんでした（{why}）".format(why=type(e).__name__)); return False
        self.note_place(); self.work.stop(); self.paper and (self.below.leave(), self.below.remember()); self.mend.seen(paper); self.now = Now(paper, pdf); self.left.painter.open(paper.pdf, len(pdf)); self.below.follow(); fast = self.is_fast(); self.fast.setChecked(fast); self.work.use(translate.LIGHT if fast else translate.FULL); self.paper.small = self.places.get("small", True); self.lines.open(paper, pdf); self.works = refer.Works(os.path.join(pages.READER, "data", "works.json")); self.shelf.look(); self.others.start(); keep or (self.back.clear(), self.ahead.clear(), self.were.clear()); self.said.clear(); self.status.clear(); p = self.places.get("papers", {}).get(name, {})
        self.places["away"] = [x for x in self.places.get("away", []) if x != name]; self.called = papers.called(name, library.label(self.paper.folder), self.paper.doc["title"]); self.choice.setText(self.called[0] + "  ▾"); self.bars.suit(self.paper); self.bars.fit(); self.count.setMinimumWidth(self.count.fontMetrics().horizontalAdvance(f" {self.paper.sheet(self.paper.count)} / {self.paper.count} ") + 12); self.choice.setToolTip(self.called[1]); self.setWindowTitle(" ".join(self.called).strip() + " - 余師"); self.left.by_word = self.paper.doc["language"] != "ja"; self.fill_toc(); self.set_way(not p.get("alone")); self.go(n or p.get("page", 1)); self.right.setFocus()
        if not n and p.get("top"): self.right.hold(p["top"])
        self.work.resume(); self.mend.catch_up(self.paper.folder); self.finder.look(); [d.fill() for d in (self.reading, self.choosing) if d and d.isVisible()]; self.settle(); return True
    def settle(self):
        """Python goes through everything it holds now and then, and a whole book takes it a tenth of a second: what belongs to the paper is left out of that. What is left of the paper before is cleared away first."""
        gc.unfreeze(); gc.collect(); gc.freeze()
    def fill_toc(self):
        """The parts of the paper in the words of the original. When the paper is read anew, what was closed stays closed."""
        P = self.paper; self.plain.setVisible(P.doc.get("emphasis") == "none"); same = self.toc.property("paper") == P.name; at = self.toc.verticalScrollBar().value() * same
        shut = {i.text(0) for i in self.parts() if same and i.childCount() and not i.isExpanded()}; self.toc.clear(); self.toc.setProperty("paper", P.name); above = []
        for e in P.contents():
            del above[e["level"] - 1:]; n = P.doc["pages"][e["page"] - 1]["label"]; i = QTreeWidgetItem(above[-1] if above else self.toc, [f"{n}　{e['text']}" if n else e["text"]]); i.setData(0, Qt.UserRole, (e["id"], e["page"])); above.append(i)
        L = self.parts(); self.toc.setRootIsDecorated(any(i.childCount() for i in L)); [i.setExpanded(i.text(0) not in shut) for i in L]; self.toc.verticalScrollBar().setValue(at)
        if getattr(self, "uses", None) and self.uses.isVisible(): self.uses.fill()
        self.index.fill()
    def parts(self):
        """Every line of the table of contents, from top to bottom"""
        out, L = [], [self.toc.topLevelItem(k) for k in range(self.toc.topLevelItemCount())]
        while L: i = L.pop(0); out.append(i); L[:0] = [i.child(k) for k in range(i.childCount())]
        return out
    def to_part(self, i, _=0):
        s, n = i.data(0, Qt.UserRole); self.show_sentence(s) if s in self.paper.by else self.jump(n); self.right.setFocus()
    def look(self, aside=False, p=None):
        """What has been translated and corrected appears; the line being read stays where it is. aside: the page is set, and a changed paper read, while the window goes on, and appears then. p: the paper that was read"""
        try:
            what = None if p else self.paper.changed()
            if what == "reading" and aside: self.anew.begin()
            elif what == "reading": p = self.paper.fresh()
            elif what: self.paper.pattern, self.paper.stamp = self.paper.store.pattern(), self.paper.now()
            seq, new = self.paper.store.news(self.heard)
        except (OSError, ValueError, KeyError): return  # being written at this moment
        self.heard = seq; text = self.work.tell(); text = self.letters.text() or text; n = self.work.left(); self.halt.setVisible(bool(n) or self.letters.running); self.end.setEnabled(self.paper.doc["language"] != "ja" and not self.work.goal()); self.out.setEnabled(bool(self.paper.store.drafts or self.paper.store.mine))
        if text is not None: self.status.setText(text)
        if not n and not self.work.worker.down: self.watch.setInterval(1500)
        if p: p.small = self.paper.small; self.mend.seen(p); self.below.remember(); self.now.read(p); self.below.follow(); self.lines.read_again(p); self.work.resume()
        if p: self.fill_toc(); gc.freeze()
        here = {s["id"] for s in match.sentences(self.content)}
        if p or what == "words" or here & set(new) and not aside: self.again()
        elif here & set(new): self.renew()
        elif self.on in new: self.below.show_sentence(self.on)
        if new or p or what == "words": self.near.start()
    def renew(self):
        """There are new translations on the page: only the right-hand side changes"""
        c = self.content_of(self.n)
        if self.setter.has(c): self.arrived((self.turns, c))
        else: self.setter.ahead(c, (self.turns, c))
    @pages.still
    def arrived(self, x):
        turns, c = x
        if turns != self.turns: return  # another page by now, or this one was set anew
        at = self.right.top(); self.content = c; self.show_right(); self.fit(True); self.show_lines(False); self.show_small(); self.right.hold(at); self.right.mark(self.on); self.below.show_sentence(self.on)
    def again(self):
        at, on = self.right.top(), self.on if self.on in self.paper.by else None; self.set_pages(); self.right.hold(at); self.on = on
        for v in (self.left, self.right): v.mark(on)
        self.below.show_sentence(on)
    def words_changed(self): self.paper.pattern = self.paper.store.pattern(); self.paper.stamp = self.paper.now(); self.again()
    def set_small(self, on): self.places["small"] = self.paper.small = on; self.save.start(); self.again()
    def stop(self):
        if self.letters.running: return self.letters.stop()  # the translations are waiting for it anyway
        self.work.stop(); self.work.give_up(); self.selfrun.setChecked(False); self.work.set_auto(False); self.status.setText("停止しました"); self.halt.hide()
    def is_fast(self):
        """What was chosen for this paper; otherwise English goes to the small model, everything else to the large one"""
        n = self.paper.name; return n in self.places.get("fast", []) or n not in self.places.get("full", []) and self.paper.doc["language"] == "en"
    def set_fast(self, on):
        """The small model for this paper: three times as fast, for skimming. What the large one has translated stays, and it goes over the rest when it is chosen again."""
        for k, yes in (("fast", on), ("full", not on)): self.places[k] = [x for x in self.places.get(k, []) if x != self.paper.name] + [self.paper.name] * yes
        self.save.start(); self.work.use(translate.LIGHT if on else translate.FULL); self.work.resume()
    @pages.still
    def show_small(self):
        """Which model made the translation: of the sentence that is chosen, otherwise of the page"""
        P = self.paper; one = P.by.get(self.on); state = one and P.shown(one)[0]; L = [P.light(s) for s in ([one] if state == "draft" else P.on.get(self.n, [])) if P.shown(s)[0] == "draft"]; n = sum(L)
        self.small.setText("" if state == "mine" or not L else "PLaMo翻訳：2B" if n == len(L) else "PLaMo翻訳：8B" if not n else "PLaMo翻訳：8B {m}文・2B {n}文".format(m=len(L) - n, n=n))
    def translate_page(self):
        n = self.work.ask([s["id"] for s in self.paper.on.get(self.n, []) if self.paper.lacks(s, self.work.worker.engine)])
        if not n: self.status.setText("このページは翻訳済み")
    setter = property(lambda self: self.setters[self.facing])
    def raw(self, page): return self.now.raw.get(page, lambda: ink.letters(page))
    def sheet(self, n): return self.now.sheets.get(n, lambda: self.pdf[n - 1])
    def rects_on(self, n): return [q[1:] for s in self.paper.on.get(n, []) for q in s["rects"] if q[0] == n]
    def places_on(self, n): return {s["id"]: [q[1:] for q in s["rects"] if q[0] == n] for s in self.paper.on.get(n, [])}
    def content_of(self, n): r = self.sheet(n).rect; return self.paper.facing(n, (r.width, r.height)) if self.facing else self.paper.alone(n)
    def show_right(self): pdf, areas = self.setter.set(self.content); self.right.show_page(pymupdf.open("pdf", pdf)[0], areas)
    def set_pages(self):
        n = self.n; self.turns += 1
        with self.paper.store.still():
            if self.facing: self.left.show_page(self.sheet(n), self.places_on(n), self.printed(n))
            self.content = self.content_of(n); self.show_right(); self.fit(True); self.show_lines(False); self.pencil.start(); self.show_small()
    def letters_new(self, n):
        """Look up the letters of a page that is not shown yet -> whether they were not known"""
        key = self.sheet(n), self.printed(n); new = key not in self.now.letters; self.left.letters_of(*key); return new
    def picture_new(self, page):
        """Draw a page of the original that is not shown yet, as large as the one that is"""
        k = self.left.transform().m11() * self.left.devicePixelRatioF() * self.sheet(self.n).rect.width / page.rect.width; key = page, round(k, 5), night.on; new = key not in self.left.pictures
        if new and self.left.painter.able: self.left.painter.ask(key, k)
        elif new: self.left.pictures.put(key, paint.picture(page, k))
        return new
    def printed(self, n):
        """Where the lines of page n are really printed; None if the letters stand there already"""
        if n not in self.prints: page = self.sheet(n); self.prints[n] = self.now.placed.fit(page, lambda: self.raw(page), self.rects_on(n)) if page.get_images() else None
        return self.prints[n]
    def show_lines(self, news=True):
        """What is marked in Zotero: where it stands on the left, and the sentences it belongs to on the right"""
        L = self.lines
        if self.facing: self.left.lines([(R, l["colour"], True) for l, R in getattr(L, "at", {}).get(self.n, [])])
        self.right.lines([(self.right.areas[i], l["colour"], l["whole"][i] > .8) for i, X in L.on.items() if i in self.right.areas for l in X[:1]])
        if news and self.on: self.below.show_sentence(self.on)
    def draw_line(self, colour=None):
        """A line on the marked sentence, or on every sentence of the chosen words; words chosen in the translation go into its comment"""
        v = self.last or self.right; ids, memo = [self.on] if self.on else [], ""; colour = colour or self.places.get("colour", "#ffd400")
        if not self.lines.key: return self.status.setText("Zoteroの論文のみに線を引けます")
        if v.range:
            if v is self.right: memo, ids = self.words_right(v); memo = memo.strip() if len(ids) == 1 and memo.strip() != pages.plain(self.paper.shown(self.paper.by[ids[0]])[1]) else ""
            else: ids = self.under(v)
        self.places["colour"] = colour; self.save.start()
        for i in ids:
            if not any(l["whole"][i] > .8 for l in self.lines.on.get(i, [])): self.lines.draw(self.paper.by[i], colour, memo)
        v.choose(None)
    def under(self, v):
        """The sentences to which the chosen letters of the original belong"""
        a, b = v.range; N = {i: sum(a <= x[0] <= b for x in L) for i, L in match.owned(v).items()}; N = {i: n for i, n in N.items() if n}
        return [i for i, n in N.items() if n > 2 or len(N) == 1]
    def write_memo(self, line):
        t, yes = QInputDialog.getMultiLineText(self, "メモ", "", line["memo"])
        if yes and t.strip() != line["memo"]: self.lines.memo(line, t.strip())
    def go(self, n, end=False):
        n = max(1, min(self.paper.count, n)); way = (n > self.n) - (n < self.n); self.n = n; self.set_pages(); self.near.start(way); self.bars.at(n); self.count.setText(f" {self.paper.sheet(n)} / {self.paper.count} "); self.pick(None); self.work.settle.start()
        for v in (self.left, self.right): b = v.verticalScrollBar(); b.setValue(b.maximum() if end else 0); v.horizontalScrollBar().setValue(0)
        self.save.start()
    def turn(self, d):
        end = d == -1; d = 1 if d > 0 else -1
        if 1 <= self.n + d <= self.paper.count: self.go(self.n + d, end)
    def jump(self, n):
        """A leap, from which one can come back"""
        if n != self.n: self.back.append((self.paper.name, self.n, self.right.top())); self.ahead.clear(); self.go(n)
        self.undo.setEnabled(bool(self.back)); self.redo.setEnabled(bool(self.ahead))
    def travel(self, a, b):
        while a and a[-1][0] != self.paper.name and a[-1][0] not in pages.names(): a.pop()  # a paper that is gone
        if a:
            here = self.paper.name, self.n, self.right.top(); name, n, top = a.pop(); left = self.paper.name
            if name == left: self.go(n)
            elif self.open(name, n, True):
                if left in self.were: self.places["papers"][left] = self.were.pop(left)  # one only looked something up there
            else: here = None
            if here: b.append(here); self.right.hold(top)
        self.undo.setEnabled(bool(self.back)); self.redo.setEnabled(bool(self.ahead))
    def visit(self, name, L):
        """To where a paper names a book; F3 goes on to the next place. L: [(sentence, page)]"""
        if name != self.paper.name:
            old = self.places.get("papers", {}).get(name); old = old and dict(old); here = self.paper.name, self.n, self.right.top()
            if not self.open(name, L[0][1], True): return
            self.back.append(here); self.ahead.clear(); old and self.were.setdefault(name, old)
        self.find.clear(); self.hits, self.hit = [i for i, _ in L if i in self.paper.by], -1; self.seek(1); self.undo.setEnabled(bool(self.back)); self.redo.setEnabled(bool(self.ahead))
    def citers(self, m, L):
        for n, P in L: x = papers.about(n, self.places); a = m.addAction(" ".join((x["who"] + "　" + (x["title"][:50] + "…" * (len(x["title"]) > 50))).split(" ")).replace("&", "&&") + f"\t{len(P)}か所", lambda n=n, P=P: self.visit(n, P)); a.setEnabled(n != self.paper.name or len(P) > 1)
    def typed(self):
        """The printed number of a page; or its place in the PDF, for a number that is not printed anywhere"""
        t = self.box.text().strip(); P = self.paper; hit = [n for n in range(1, P.count + 1) if (P.doc["pages"][n - 1]["label"] or "").lower() == t.lower()]
        if hit: self.jump(min(hit, key=lambda n: abs(n - self.n)))
        elif t.isdecimal() and 1 <= int(t) <= P.count: self.jump(int(t))
        self.bars.at(self.n); self.right.setFocus()
    def show_sentence(self, i):
        s = self.paper.by.get(i)
        if s: self.jump(s["pages"][0]); self.pick(i); [v.bring(i) for v in (self.left, self.right) if v.isVisible()]
    def leap(self, i):
        """To a note or back. What stands on the page already is only marked."""
        if i not in self.right.areas: return self.show_sentence(i)
        self.pick(i, False); [v.bring(i) for v in (self.left, self.right) if v.isVisible()]
    def note_of(self, s, l): N = self.paper.notes.get(self.paper.goal(l)); return N[0]["id"] if N else None
    def note_spots(self, v):
        """[(place, sentence)]: the numbers of notes on this page, in the text and before the notes"""
        P = self.paper; goals = {i: [(l, g) for l in P.by[i]["links"] if (g := self.note_of(P.by[i], l))] for i in v.areas if i in P.by and P.by[i]["kind"] != "note"}; goals = {i: G for i, G in goals.items() if G}
        starts = {i: P.home[P.by[i]["par"]] for i, R in v.areas.items() if R and i in P.by and P.by[i]["kind"] == "note" and P.by[i]["first"] and P.by[i]["pages"][0] == self.n and P.by[i]["par"] in P.home}
        return self.spots_left(v, goals, starts) if v is self.left else self.spots_right(v, goals, {i: h for i, R in v.areas.items() if R and i in P.by and P.by[i]["kind"] == "note" and P.by[i]["first"] and (h := P.home.get(P.by[i]["par"]))})
    def spots_left(self, v, goals, starts):
        """In a scan the number itself is often read wrongly, so its place is the one after the letter it follows in the sentence."""
        P, out = self.paper, []
        for i, L in match.owned(v, {*goals, *starts}).items():
            at = {k: x[1] for k, x in match.aligned(L, P.by[i]["text"], 2).items()}
            if i in starts:
                if (k := min(at, default=99)) < 12: b = at[k]; x = b[0] if k < 2 else b[0] - 4 * k; out.append((QRectF(x - 14, b[1] - 1, 13.5, b[3] - b[1] + 2), starts[i]))
                continue
            for l, g in goals[i]:
                k = next((l["at"] - d for d in range(1, 5) if l["at"] - d in at), None)
                if k is None: continue
                b, z = at[k], at.get(next((x for x in range(l["at"], l["at"] + 4) if x in at), None)); w = 4.6 * len(str(l["note"])) + 2
                if z and abs(z[1] - b[1]) < 5 and z[0] > b[2]: w = max(5, min(w, z[0] - b[2]))
                out.append((QRectF(b[2] - .5, b[1] - 1, w, b[3] - b[1] + 2), g))
        return out
    def spots_right(self, v, goals, starts):
        """Here the numbers are set by this program"""
        P, runs, out = self.paper, [], []
        for b, _, c, k in v.letters():
            if not c.isdigit() or not c.isascii(): runs.append(None); continue
            if runs and runs[-1] and runs[-1][2] == k and -1 < b[0] - runs[-1][0][2] < 2: r = runs[-1]; r[0] = (r[0][0], min(r[0][1], b[1]), b[2], max(r[0][3], b[3])); r[1] += c
            else: runs.append([b, c, k])
        gap = lambda b, r: max(r[0] - b[2], b[0] - r[2], 0) + 3 * max(r[1] - b[3], b[1] - r[3], 0)
        for r in filter(None, runs):
            b, t, _ = r; y = (b[1] + b[3]) / 2; found = [(abs(b[0] - v.areas[i][0][0]), h) for i, h in starts.items() if str(P.by[i]["note"]) == t and -2 < v.areas[i][0][0] - b[2] < 14 and v.areas[i][0][1] - 3 < y < v.areas[i][0][3] + 3]
            for i, G in goals.items() if not found else ():
                q = min(v.areas[i], key=lambda q: gap(b, q), default=None)
                if q and b[3] - b[1] < .8 * (q[3] - q[1]): found += [(gap(b, q), g) for l, g in G if str(l["note"]) == t and gap(b, q) < 4 + 12 * len(G)]
            if found: out.append((QRectF(b[0] - 1.5, b[1] - 1.5, b[2] - b[0] + 3, b[3] - b[1] + 3), min(found)[1]))
        return out
    # references: the book is shown where the mouse rests, and stands in Zotero, the shelf, if it is clicked
    def refs_on(self, v):
        """[(place, reference)] on this page, one place for every line"""
        P, R, out = self.paper, self.paper.refs(), []; have = {i for i in v.areas if i in R}
        if not have: return []
        texts = {s["id"]: pages.plain(s["parts"]) for s in match.sentences(self.content)} if v is self.right else {}
        for i, L in match.owned(v, have).items():
            text = texts.get(i, "") if v is self.right else P.by[i]["text"]; where = match.aligned(L, text); at = 0
            signs = 0; year = lambda r: r.mark if isinstance(r, refer.Dated) else r.short and r.short[0] + r.short[1]
            for a, b, r in R[i]:
                if v is self.right:  # in a translation the reference stands as it is printed, but elsewhere in the sentence; at the turn of a page only a part of it
                    m = re.compile(r"\s*".join(map(re.escape, r.text.split()))).search(text, at)
                    if m: a, b = m.span(); at = b
                    elif y := year(r):  # "ベック（2016、116頁）": its year, if no other book of that year is named there
                        L = list(re.finditer(rf"(?<!\d){re.escape(y)}(?![\da-z]|\s?年(?!\s?[）)、,；;]))", text)); mine_ = [x for *_, x in R[i] if year(x) == y]; k = next(k for k, x in enumerate(mine_) if x is r)
                        if any(x.found is not r.found for x in mine_) or k >= len(L): continue
                        a, b = L[k].span()
                    elif isinstance(r, refer.Sign):
                        m = re.compile(rf"(?<![A-Za-z]){re.escape(r.sign)}(?![A-Za-z\d])").search(text, signs)
                        if not m: continue
                        a, b = m.span(); signs = b
                    else:
                        m = difflib.SequenceMatcher(None, text, r.text, autojunk=False).find_longest_match()
                        if m.size < max(12, len(r.text) / 3): continue
                        a, b = m.a, m.a + m.size
                rows = {}
                for k in range(a, b):
                    if k in where: _, q, _, n = where[k]; o = rows.get(n, q); rows[n] = (min(o[0], q[0]), min(o[1], q[1]), max(o[2], q[2]), max(o[3], q[3]))
                out += [(QRectF(q[0], q[1] - 1, q[2] - q[0], q[3] - q[1] + 2), r) for q in rows.values()]
        return out
    def key_of(self, r):
        if r is None or not r.found: return None
        if r not in self.keys: k = self.works.get("same", r); self.keys[r] = k if k and self.item(k) else refer.shelf(r, self.shelf.items)
        return self.keys[r]
    def item(self, key): return next((i for i in self.shelf.items if i["key"] == key), None)
    def original(self, r):
        """The original of this translation, as the reader has said"""
        k = self.works.get("original", r); return k if k and k != self.key_of(r) and self.item(k) else None
    def maybe(self, r):
        """What this book may be, as long as nothing is known"""
        if not r or not r.found or self.key_of(r) or self.original(r): return []
        if (r, 0) not in self.keys: self.keys[r, 0] = refer.choices(r, self.shelf.items)
        return self.keys[r, 0]
    def leads(self, r): return bool(r and r.found and (self.key_of(r) or self.original(r) or self.maybe(r)))
    def bind(self, what, r, key): self.works.put(what, r, key); self.keys.clear()
    def take(self, r, i): self.bind("original" if refer.translated(r, i) else "same", r, i["key"]); self.to_item(i["key"])
    def offer(self, m, r):
        for i in self.maybe(r): m.addAction((refer.called(i) + "　PDF" * (i["key"] in self.shelf.pdfs)).replace("&", "&&") + "？", lambda i=i: self.take(r, i))
    def to_item(self, key): QDesktopServices.openUrl(QUrl("zotero://select/library/items/" + key))
    def to_shelf(self, r):
        if k := self.key_of(r) or self.original(r): return self.to_item(k)
        m = QMenu(self); self.offer(m, r); m.exec(QCursor.pos())
    def to_page(self, pdf, n, page):
        if n: self.status.clear(); QDesktopServices.openUrl(QUrl(f"zotero://open-pdf/library/items/{pdf}?page={n}"))
        else: self.status.setText(f"{page}ページが見つかりません")
    def quoted(self, key):
        """[(page, words)]: what this paper quotes from the book, with the page it gives. It shows how the pages of that PDF are counted."""
        P, out = self.paper, []
        for s in P.doc["sentences"]:
            if s["kind"] == "note": continue
            for l in s["links"]:
                R = [r for x in P.notes.get(P.goal(l), []) for _, _, r in P.refs().get(x["id"], [])]
                if len(R) == 1 and self.key_of(R[0]) == key and len(p := refer.cited(R[0])) == 1 and p[0].isdigit(): out += [(int(p[0]), q[1:-1]) for q in re.findall(r"»[^»«]{25,}«|“[^“”]{25,}”|„[^„“”]{25,}[“”]", s["text"])]
        return out
    def ref_menu(self, m, v, pos, s):
        """The reference under the mouse; or the only one in the note, or in the note whose number is under the mouse"""
        P = self.paper; r = v.ref(pos)[0]; n = P.by.get(v.spot(pos)); n = n if n and n["kind"] == "note" else s
        if not r and n and n["kind"] == "note": R = [r for x in P.notes[n["par"]] for _, _, r in P.refs().get(x["id"], [])]; r = R[0] if len(R) == 1 else None
        if not r or not r.found: return
        k = self.key_of(r)
        for p in refer.cited(r) if k in self.shelf.pdfs else (): m.addAction(f"Zoteroで{p}ページを開く", lambda p=p: self.shelf.page(k, p, self.quoted(k)))
        if o := self.original(r): m.addAction("原著：" + refer.called(self.item(o)).replace("&", "&&"), lambda: self.to_item(o))
        self.offer(m, r)
        m.addAction("書誌をコピー", lambda: QApplication.clipboard().setText(r.found.book()))
        if L := self.citing.of(r): self.citers(m.addMenu("引いている論文"), L)
        if self.shelf.items: m.addAction("原著を指定…", lambda: work.Original(self, r).exec())
        if k and k == self.works.get("same", r): m.addAction("文献の指定を外す", lambda: self.bind("same", r, None))
        m.addSeparator()
    def tell(self, v, x):
        """What appears where the mouse rests: on the number of a note the note, on a reference the book in full. x: a sentence or a refer.Ref"""
        P = self.paper; wide = QFontMetrics(QToolTip.font()).horizontalAdvance; line = lambda t: f'<table width="{min(560, wide(t) + 14)}"><tr><td>{html.escape(t)}</td></tr></table>'; bare = lambda t: "".join(t.split())
        if isinstance(x, refer.Ref):
            b = x.found and x.found.book(); o = self.original(x) if b else None
            return (line(b) if b and bare(b) not in bare(x.text) else "") + (line("原著：" + refer.called(self.item(o))) if o else "")
        s = P.by.get(x)
        if not s or s["kind"] != "note": return ""
        N = P.notes[s["par"]]; t = " ".join(y["text"] if v is self.left else pages.plain(P.shown(y)[1]) for y in N); books = [r.found.book() for y in N for _, _, r in P.refs().get(y["id"], []) if r.found and r.back and (not r.title or isinstance(r, refer.Sign))]
        return line(t[:900] + "…" * (len(t) > 900)) + "".join(map(line, dict.fromkeys(books)))
    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.ActivationChange and self.isActiveWindow() and hasattr(self, "shelf"): self.shelf.look()  # a book may have been added there
    def seek(self, d):
        t = " ".join(self.find.text().split()).casefold()
        if not t and not self.hits: return
        if not self.hits: self.index.ask(self.find.text())
        if t and self.hits and self.hit < 0:  # from the page in view on
            here = [k for k, i in enumerate(self.hits) if self.paper.by[i]["pages"][-1] >= self.n]; self.hit = (here[0] if here else 0) - (d > 0)
        if self.hits: self.hit = (self.hit + d) % len(self.hits); self.show_sentence(self.hits[self.hit]); self.said.setText(f" {self.hit + 1} / {len(self.hits)}")
        else: self.said.setText(" 0")
    # the two layouts
    def set_way(self, facing): self.facing = facing; self.way.setText("訳のみ" if facing else "対訳"); self.left.setVisible(facing)
    def other(self):
        at, on, old = self.right.top(), self.on, getattr(self, "flip", None)
        if old and old[0] == (self.paper.name, self.n) and old[2] == at: at = old[1]  # nothing was moved since: back to exactly where one was
        self.set_way(not self.facing); QApplication.processEvents(); self.go(self.n); self.right.hold(at); self.pick(on); self.flip = ((self.paper.name, self.n), at, self.right.top())
    def fit(self, now=False):
        S = [v for v in (self.left, self.right) if v is self.right or self.facing]
        if any(not v.page or v.viewport().width() < 40 for v in S): return self.wait.start()  # not laid out yet
        k = min(v.viewport().width() / v.page.rect.width for v in S)
        if not self.facing: k = min(k, WIDEST)
        if self.whole: k = min([k] + [v.viewport().height() / v.page.rect.height for v in S])
        for v in S: v.zoom(k * self.k[self.facing] * .995, now)
        self.near.start()
    def refit(self):
        """The room for the pages changed: the window, the table of contents, the border between the two"""
        at = self.right.top(); self.fit(); self.right.hold(at)
    def zoom(self, f): at = self.right.top(); self.k[self.facing] = max(.3, min(6, self.k[self.facing] * f)); self.fit(); self.right.hold(at)
    def other_size(self): self.whole = not self.whole; self.size.setText("幅合わせ" if self.whole else "全体"); self.k[self.facing] = 1.0; self.fit()
    def resizeEvent(self, e): super().resizeEvent(e); self.wait.start()
    # a sentence
    @pages.still
    def pick(self, i, bring=True):
        P = self.paper; s = P.by.get(i); self.on = i if s else None
        if s and not self.facing and s["pages"][0] < self.n and any(g["kind"] == "lead" and g["sentences"][0]["id"] == i for g in self.content["paragraphs"]): self.jump(s["pages"][0]); return self.pick(i)
        for v in (self.left, self.right): v.mark(self.on)
        if s and bring and self.facing: (self.right if self.sender() is self.left else self.left).bring(i)
        self.pen.setEnabled(bool(s)); self.show_small(); self.below.show_sentence(self.on)
    def edit(self, i, source=False):
        """source: the original comes first, for its letters"""
        i = i or self.on
        if i in self.paper.by: self.pick(i, False); self.below.edit(source)
    def leave(self): self.below.drop() if self.below.editing else self.pick(None)
    def show_menu(self, v, e):
        """The menu of the right button: what can be done with this sentence and this word"""
        P = self.paper; at = v.mapToScene(e.pos()); i = v.at(at); m = QMenu(self); self.ref_menu(m, v, e.pos(), P.by.get(i))
        if i and i in P.by:
            if i != self.on: self.pick(i, False)
            s = P.by[i]; state, parts = P.shown(s); o = P.store.of(i, P.pattern)
            m.addAction("翻訳を直す" + "\tEnter", lambda: self.edit(i)); [m.addAction(t, lambda k=k: self.below.report(k)) for k, (t, _) in P.reports(s).items()]; m.addAction("再翻訳" if o["draft"] else "この文を翻訳", lambda: self.work.ask([i], True))
            par = self.paragraph(i); made = [P.store.drafts[x] for x in par if x in P.store.drafts]
            if len(par) > 1 and any(not d.get("unit") for d in made): m.addAction("段落ごと再翻訳", lambda: self.work.ask(par, True))
            small = [x for x in par if P.light(P.by[x])]
            if P.light(s): m.addAction("8Bで再翻訳", lambda: self.work.ask([i], True, translate.FULL))
            if len(small) > 1 or small and small != [i]: m.addAction("段落を8Bで再翻訳", lambda: self.work.ask(small, True, translate.FULL))
            if o["mine"]: m.addAction("下訳に戻す" if state == "mine" else "私訳を使う", lambda: self.use(i, state != "mine"))
            if state in ("draft", "mine"): m.addAction("逆翻訳", lambda: self.below.back(i))
            goals = {l["note"]: g for l in s["links"] if (g := self.note_of(s, l))} if s["kind"] != "note" else {}
            for x, g in list(goals.items())[:6]: m.addAction("注{n}へ".format(n=x), lambda g=g: self.leap(g))
            if s["kind"] == "note" and s["par"] in P.home: m.addAction("本文へ", lambda: self.leap(P.home[s["par"]]))
            m.addSeparator(); lines = self.lines.on.get(i, [])
            if self.lines.key:
                if not any(l["whole"][i] > .8 for l in lines): m.addAction("線を引く" + "\tA", self.draw_line)
                c = m.addMenu("線の色"); [c.addAction(name, lambda x=x: self.lines.colour(lines[0], x) if lines else self.draw_line(x)) for x, name in zot.COLOURS.items()]
                for l in lines[:3]:
                    part = f"「{l['text'][:18]}…」" if len(lines) > 1 else ""; m.addAction("メモ" + part, lambda l=l: self.write_memo(l)); m.addAction("線を消す" + part, lambda l=l: self.lines.erase(l))
                m.addSeparator()
            words = self.originals(v, at, s, o)
            self.word_menu(m, s, words, self.named(v, at, s), v)
            m.addSeparator(); P.epub or self.mend_menu(m, v, at, s)
        elif not P.epub: m.addAction("ページ番号を直す", self.label_page)
        if v.range or i: m.addAction("コピー" + "\tCtrl+C", self.copy)
        if m.actions(): m.exec(e.globalPos())
    def word_menu(self, m, s, words, people, v=None):
        """What can be done with these words of the original"""
        for x in words[:4]: m.addAction("「{word}」を術語に指定".format(word=x), lambda x=x: self.keep_word(s, [x]))
        if s["kind"] != "literature": m.addAction("用語集に追加", lambda: self.add_term(s, words, v))
        for x in words[:4]: m.addAction("「{word}」の用例".format(word=x), lambda x=x: self.show_uses(x))
        for x in people: m.addAction("「{word}」のカナ表記".format(word=x), lambda x=x: work.Names(self, x).exec())
        if not words: m.addAction("術語を選択", lambda: self.keep_word(s))
    def keep_word(self, s, words=()): work.KeepWord(self, self.words_of(s), *words[:1]).exec()
    def mended(self, q, a):
        """The corrected paper is there: it is taken in at once, and what was marked stays marked"""
        if os.path.abspath(q["folder"]) != os.path.abspath(self.paper.folder):  # another paper was opened meanwhile
            if any(x.get("mine") for x in q["list"]):  # one's own translation belongs to the sentence as it reads now
                B = {s["id"]: s for s in translate.read(os.path.join(q["folder"], "doc.json"))["sentences"]}; S = translate.Store(q["folder"])
                for x, y in zip(q["list"], a["list"]):
                    i, m = y.get("id") or x.get("id"), x.get("mine")
                    if y.get("ok") and m and i in B: S.own(i, B[i]["text"], m["ja"]); m["use"] or S.own(i, B[i]["text"], use=False)
            return self.tell_mended(q)
        self.anew.begin(lambda: self.corrected(q, a))
    def tell_mended(self, q):
        """Unless something else has been said meanwhile"""
        if self.status.text() in ("文字認識を直しています…", ""): self.status.setText(q["told"])
    def corrected(self, q, a):
        if os.path.abspath(q["folder"]) != os.path.abspath(self.paper.folder): return self.mended(q, a)  # another one was opened while it was read
        on = i = self.on; self.look(); P = self.paper; self.tell_mended(q)
        for x, y in zip(q["list"], a["list"]):
            if not y.get("ok"): continue
            k, m = y.get("id") or x.get("id"), x.get("mine")
            if m and k in P.by and not any(z.get("id") == x["id"] and z["op"] == "letters" for z in self.mend.held): self.fixed.append((P.name, k, x["text"], P.by[k]["text"])); self.keep_mine(k, m)
            if x["op"] == "undo": self.unfix()
            if x.get("id") == on: i = k  # another sentence may be read by now: that one stays
        if i in P.by and self.n in P.by[i]["pages"] and not self.below.editing: self.pick(i, False)
        if self.choosing and any(x["op"] == "undo" for x in q["list"]): self.choosing.made.clear()
        for d in (self.reading, self.choosing):
            if d and d.isVisible(): d.fill()
        self.work.settle.start()
    def unfix(self):
        """Letters were put back: one's own translation goes back with them"""
        P = self.paper
        if self.fixed and (x := self.fixed[-1])[0] == P.name and x[1] in P.by and P.by[x[1]]["text"] == x[2]: m = P.store.of(x[1], P.pattern)["mine"]; self.fixed.pop(); m and m["source"] == x[3] and self.keep_mine(x[1], m)
    def taken_back(self, x):
        """A correction that was still waiting"""
        if x["op"] == "word" and self.choosing: self.choosing.made.clear(); self.choosing.isVisible() and self.choosing.fill()
        self.again(); self.bars.at(self.n)
    def keep_mine(self, i, m):
        """One's own translation belongs to the sentence as it reads now"""
        S, t = self.paper.store, self.paper.by[i]["text"]; S.own(i, t, m["ja"]); m["use"] or S.own(i, t, use=False); self.look(); self.below.last = None
    def set_night(self, yes):
        """Only the colours change: the place, the chosen sentence and what is being typed stay"""
        night.set(yes); self.places["night"] = yes; self.save.start()
        self.right.page = pymupdf.open("pdf", self.setters[self.facing].set(self.content)[0])[0]  # the grey of what is not translated
        for v in (self.left, self.right): v.render_page(); v.mark(v.marked); v.choose(v.range)
        self.show_lines(False); self.pencil.refresh(); self.bars.fit(); self.near.start()
        for x in (self.reading, getattr(self, "uses", None)):
            if x and x.isVisible(): x.fill()
        if self.choosing and self.choosing.isVisible() and self.choosing.word(): self.choosing.pic.setPixmap(self.choosing.printed(self.choosing.word()))
    def show_reading(self): self.reading = self.reading or mend.Reading(self); self.reading.fill(); self.reading.show(); self.reading.raise_()
    def choose_words(self, w=None): self.choosing = self.choosing or mend.Choose(self); self.choosing.start(w); self.choosing.show(); self.choosing.raise_(); self.choosing.activateWindow()
    def mend_menu(self, m, v, at, s):
        """What the reading got wrong is put right where it stands: the word and the line under the mouse are meant"""
        c = m.addMenu("文字認識を直す"); P = self.paper; ask = self.mend.ask; S = [x for x in P.doc["sentences"] if x["par"] == s["par"] and x["kind"] == s["kind"]]
        def add(text, f, on=True): c.addAction(text, f).setEnabled(on)
        for d in s["doubt"] if not s["checked"] else (): c.addAction(d).setEnabled(False)
        if s["doubt"] and not s["checked"]: add("確認済み", lambda: ask("ok", s)); c.addSeparator()
        c.addAction("文字を直す", lambda: self.edit(s["id"], True))
        for w in [w for w in P.doc.get("words", []) if w["id"] == s["id"]][:8]: c.addAction("「{word}」の綴り".format(word=(w["old"] or w["new"])[:30]), lambda w=w: self.choose_words(w))
        word = v.word(at) if at and v is self.left else ""; spot = None if not at else v.fit.back(at.x(), at.y()) if v.fit else (at.x(), at.y())  # as the reading counts
        if word: add("「{word}」から新しい文".format(word=word), lambda: ask("split", s, page=self.n, **dict(zip("xy", spot))))
        add("前の文とつなぐ", lambda: ask("join", s, what="s", dir=-1)); add("次の文とつなぐ", lambda: ask("join", s, what="s", dir=1)); c.addSeparator()
        add("この文から新しい段落", lambda: ask("paragraph", s), not s["first"] and s["at_line_start"]); add("前の段落とつなぐ", lambda: ask("join", s, what="p", dir=-1)); add("次の段落とつなぐ", lambda: ask("join", s, what="p", dir=1))
        k = c.addMenu("段落の種類")
        for x, name in mend.KINDS.items(): b = k.addAction(name, lambda x=x: ask("kind", s, kind=x)); b.setCheckable(True); b.setChecked(x == s["kind"]); b.setEnabled(x != s["kind"])
        if v is self.left: add("この行を外す", lambda: ask("row", s, page=self.n, y=spot[1]))
        c.addSeparator(); add("取り消し" + "\tCtrl+Z", self.mend.undo, self.mend.undoable())
    def label_page(self):
        n = self.n; t, yes = QInputDialog.getText(self, "ページ", "PDF %d" % n, text=self.paper.doc["pages"][self.n - 1]["label"] or "")
        if yes: self.mend.ask("label", page=n, label=t.strip()); self.again(); self.bars.at(self.n)
    def show_uses(self, word=""):
        if not getattr(self, "uses", None): self.uses = uses.Uses(self)
        self.uses.ask(word); self.uses.show(); self.uses.raise_(); self.uses.activateWindow()
    def words_of(self, s): return list(dict.fromkeys(w for w in re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", s["text"]) if len(w) > 3))
    def originals(self, v, at, s, o):
        """Which word of the original is meant: the one under the mouse, the chosen ones, or the one the glossary gives for the chosen Japanese"""
        L = v.letters(); text = (self.words_left(v)[0] if v is self.left else "".join(c[2] for c in L[v.range[0]:v.range[1] + 1])).strip() if v.range else v.word(at); text = " ".join(text.split())
        if not text or len(text) > 60: return []
        if not re.search(r"[ぁ-んァ-ヶ一-龥]", text): return [text] if keep.find(s["text"], keep.pattern([text], self.paper.store.lang)) or text in s["text"] else []
        if not v.range:  # the PDF of the page gives some letters twice
            k = v.nearest(at); once = lambda t: re.sub(r"(.)\1+", r"\1", t); near = lambda b: once("".join(c[2] for c in L[max(0, k - len(b) - 2):k + len(b) + 3] if not c[2].isspace())); return [a for a, b in ((o["draft"] or {}).get("terms") or {}).items() if once(b) in near(b)]
        return [a for a, b in ((o["draft"] or {}).get("terms") or {}).items() if b in text or text in b]
    def add_term(self, s, words=(), v=None, ja=""):
        """The word under the mouse or the chosen ones are already filled in, on whichever side they are"""
        if v is self.right and v.range: ja = self.words_right(v)[0].strip()
        work.Term(self, s, self.words_of(s), words[0] if words else "", ja if len(ja) < 40 else "").exec()
    def named(self, v, at, s):
        """The person under the mouse, in the original or in katakana; else those of the sentence"""
        P = self.paper; got = P.store.named(s["text"]); word = v.word(at) or ""; spell = P.store.persons()[0]
        return [w for w in got if word and (any(x in word for x in w.split()) or spell.get(w) and spell[w] in word)] or got[:3]
    def use(self, i, mine): self.paper.store.own(i, self.paper.by[i]["text"], use=mine); self.look()
    def copy(self):
        """The words chosen with the mouse, or the marked sentence, with the number of the page as it is printed"""
        P = self.paper; v = self.last or self.right
        if v.range: text, ids = (self.words_left if v is self.left else self.words_right)(v)
        elif self.on: s = P.by[self.on]; text, ids = s["text"] if v is self.left else pages.plain(P.shown(s)[1]), [self.on]
        else: return
        made = v is self.right and any(P.shown(P.by[i])[0] == "draft" for i in ids)  # so that a draft is not quoted as if it were one's own
        n = [self.n] if v is self.left and v.range else sorted({p for i in ids for p in P.by[i]["pages"]}) or [self.n]
        QApplication.clipboard().setText(f"{text.strip()}（{P.place([n[0], n[-1]] if len(n) > 1 else n)}{'、' + 'PLaMo翻訳' if made else ''}）")
    def write_word(self):
        """The paper as a Word document, which is then opened"""
        name = " ".join(self.called).strip(); there = self.places.get("out", ""); there = there if os.path.isdir(there) else QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        alone, both = "訳文のみ" + " (*.docx)", "原文と訳文" + " (*.docx)"; path, kind = QFileDialog.getSaveFileName(self, "書き出す", os.path.join(there, re.sub(r'[\\/:*?"<>|…\s]+', " ", name)[:90].strip(" .") + ".docx"), alone + ";;" + both)
        if not path: return
        self.places["out"] = os.path.dirname(path)
        try: export.Export(self.paper, kind == both).save(path, name)
        except OSError: QMessageBox.warning(self, "書き出す", "保存できません。Wordで開いていれば閉じてください。"); return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
    def words_left(self, v):
        out, line = "", None
        for _, _, c, k in v.letters()[v.range[0]:v.range[1] + 1]:
            if k != line and c.isspace(): continue
            if line is not None and k != line:
                out = out.rstrip(); out = out[:-1] if out[-1:] in "-\u00ad" and len(out) > 1 and out[-2].isalpha() and c.islower() else out + " "
            out += c; line = k
        return out, []
    def words_right(self, v):
        """The PDF of the page gives some letters twice and note numbers in between: what was chosen is looked up in the sentence itself."""
        L = match.chosen(v, {s["id"]: pages.plain(s["parts"]) for s in match.sentences(self.content)}); return "".join(t + (" " if t[-1:].isascii() else "") for _, t in L), [i for i, _ in L]

if __name__ == "__main__":
    args = sys.argv[1:]; file = os.path.abspath(args.pop(0)) if args and door.is_file(args[0]) else ""
    if door.knock(args[0] if args else "", file): sys.exit()  # already open: that window comes to the front
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("yoshi.reader")  # its own place in the taskbar, not that of Python
    app = QApplication(sys.argv); app.setApplicationName("余師"); app.setWindowIcon(QIcon(os.path.join(HERE, "yoshi.ico")))
    w = None
    while not w:
        try: w = Window(args[0] if args else None, int(args[1]) if len(args) > 1 else None) if pages.names() else None
        except NoPaper as e: QMessageBox.warning(None, "余師", str(e))
        if w: break
        app.setQuitOnLastWindowClosed(False); one = door.First().ask(file); file = ""; app.setQuitOnLastWindowClosed(True)  # the first paper, or one whose PDF is found again
        if not one: sys.exit()
        args = [one]
    w.door = door.Door(w); file and w.door.files.open(file); w.behind.may = True; app.commitDataRequest.connect(w.behind.shut_down, Qt.DirectConnection); w.showMaximized()
    told, news = [], []
    def keep_twice():
        """The glossary and what the reader has made go to a second place and to Google Drive, if anything is new"""
        try: why = "" if backup.both() else "Google Driveに控えを置けませんでした"
        except OSError as e: why = "控えを取れませんでした（{why}）".format(why=e.strerror or type(e).__name__)
        if why and why not in told: told.append(why); news.append(why)  # once is enough: it is made up for later
    later = lambda: threading.Thread(target=keep_twice, daemon=True).start()  # a drive in the net may take its time
    show = QTimer(w, interval=1000, timeout=lambda: news and w.status.setText(news.pop(0))); show.start()  # only the window itself writes on the window
    twice = QTimer(w, interval=600000, timeout=later); twice.start(); QTimer.singleShot(3000, later); app.aboutToQuit.connect(keep_twice); sys.exit(app.exec())
