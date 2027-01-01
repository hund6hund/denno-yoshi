"""What is seen while a paper is being opened: a picture of the window as it was left, or the original of the paper that Zotero has sent. The original can be read meanwhile (early.py). Made without the rest of the program."""
import glob, json, os, re
from PySide6.QtCore import QBuffer, QEvent, QPoint, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QWidget
import early, where
DATA = os.path.join(where.HOME, "reader", "data"); LAST = "last.png"  # one picture, written over at each closing
OPENING, READING = "開いています…", "読み取り中…"

def read(path):
    try:
        with open(path, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return {}

def png(picture, note=None):
    """note: what stands where on it, kept in the file itself"""
    i = picture.toImage(); note and i.setText("yoshi", json.dumps(note)); b = QBuffer(); b.open(QBuffer.WriteOnly); i.save(b, "PNG", 80); return bytes(b.data())
def note(w):
    """What a window shows: where the two pages lie on it, and which page of which file is on the left"""
    place = lambda v: [*(p := v.mapTo(w, QPoint(0, 0))).toTuple(), v.width(), v.height()]; b = w.left.verticalScrollBar()
    if w.left.isVisible() and (b.maximum() == 0 or w.left.transform().m11()): return dict(paper=w.paper.name, pdf=w.paper.pdf, page=w.n, count=w.paper.count, y=b.value() / w.left.transform().m11(), k=w.left.transform().m11(), left=place(w.left), right=place(w.right))
def settle(w, at):
    """The window goes on where one was reading"""
    n, y = at; n = min(n, w.paper.count); w.n != n and w.go(n); w.facing and w.left.verticalScrollBar().setValue(round(y * w.left.transform().m11()))

def known(data, q):
    """-> the name of the paper that Zotero means, if it is here already"""
    for f in glob.glob(os.path.join(data, "*", "zotero.json")):
        z, d = read(f), os.path.dirname(f); part = f"{z['first']}-{z['last']}" if z.get("first") else ""
        if z.get("key") == q.get("key") and z.get("library") == int(q.get("library") or 0) and part == str(q.get("pages") or "").replace(" ", "") * bool(part) and os.path.exists(os.path.join(d, "doc.json")): return os.path.basename(d)

class Veil(QWidget):
    def __init__(self, over=None, dark=False):
        """over: the part of an open window that it covers"""
        super().__init__(over.window() if over else None); self.over, self.dark, self.shut, self.image, self.whole, self.title, self.text, self.count = over, dark, False, None, False, "", OPENING, 0; self.name, self.note, self.leaf = None, None, None; self.setFocusPolicy(Qt.StrongFocus)
        if over: over.installEventFilter(self); self.cover()
    def cover(self): self.setGeometry(QRect(self.over.mapTo(self.over.window(), QPoint(0, 0)), self.over.size()))
    def eventFilter(self, o, e):
        if e.type() in (QEvent.Resize, QEvent.Move): self.cover()
        return False
    def last(self, name=None, data=None):
        """The window as it was left, if it was as large as this one. name: the paper that will be opened"""
        i = QImage(os.path.join(data or DATA, LAST)); s = self.size() * self.devicePixelRatioF()
        if not i.isNull() and abs(i.width() - s.width()) < 3 and abs(i.height() - s.height()) < 3:
            try: self.note = json.loads(i.text("yoshi"))
            except ValueError: self.note = None  # left by an older version, or only the translation was seen
            if self.note and name and self.note["paper"] != name: self.note = None; return
            self.image, self.whole = QPixmap.fromImage(i), True
            if self.note: self.name = self.note["paper"]
        self.update()
    def paper(self, q, data=None, places=None):
        """The page of the original that will be shown. -> the name of the paper if it is known, else None"""
        data = data or DATA; self.name = name = known(data, q); self.image, self.whole, self.note, self.count = None, False, None, 0; self.title = " ".join(str(x) for x in (q.get("creator"), q.get("year"), q.get("title")) if x); self.text = OPENING if name else READING; self.leaf = self.leaf and self.leaf.deleteLater()
        own = [x for x in (os.path.join(data, name, name + ".pdf"), os.path.join(data, name, "original.pdf"), os.path.join(data, name, "original-2.pdf")) if os.path.exists(x)] if name else []; f = (own + [str(q.get("path") or "")])[0]; n = ((places or {}).get("papers", {}).get(name) or {}).get("page", 1); m = None if name else re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+)\s*)?", str(q.get("pages") or "")); part = m and (int(m[1]), int(m[2] or m[1]))
        if f.lower().endswith(".pdf"):
            l = early.Leaf(self, f, n, self.dark, part, self.update)
            if l.n: self.leaf, self.count = l, l.whole; self.place(); l.fit(0); self.image = l.picture(); l.show(); l.setFocus()
            else: l.deleteLater()
        self.update(); return name
    def place(self):
        """The page lies where the window will have it"""
        if not self.leaf: return
        if self.note: return self.leaf.setGeometry(*self.note["left"])
        v = self.over and getattr(self.over.window(), "left", None); top = 0 if self.over else 76
        self.leaf.setGeometry(QRect(v.mapTo(self.over, QPoint(0, 0)), v.size()) if v and v.isVisible() else QRect(0, top, self.width() // 2, self.height() - top))
    def begin(self):
        """The picture of last time is touched: its left page becomes a real one"""
        x = self.note
        if self.leaf or not x: return
        l = early.Leaf(self, x["pdf"], x["page"], self.dark, None, self.update)
        if l.whole != x["count"]: self.note = None; return l.deleteLater()
        self.leaf = l; self.place(); l.k = x["k"]; l.show(); l.fit(x["y"]); l.setFocus(); return l
    def at(self): return self.leaf.at() if self.leaf and self.leaf.touched else None
    def resizeEvent(self, e): super().resizeEvent(e); self.place()
    def showEvent(self, e): super().showEvent(e); self.place()
    def paintEvent(self, e):
        p = QPainter(self); r = self.rect(); back, ink = (QColor("#2b2a28"), QColor("#c9c5bd")) if self.dark else (QColor("#f3f3f3"), QColor("#444")); p.fillRect(r, back); p.setPen(ink)
        if self.whole:
            p.drawPixmap(r, self.image); band = r.adjusted(0, r.height() - 24, -r.width() // 2, 0); p.fillRect(band, back); p.drawText(band.adjusted(10, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text)  # where the window says what it is doing
            if self.leaf and self.leaf.n != self.note["page"]: right = QRect(*self.note["right"]); p.fillRect(right, back); p.drawText(right, Qt.AlignCenter, self.text)  # the translation belongs to another page
            return
        g = self.leaf and self.leaf.geometry(); room = QRectF(g.right() + 41, g.top(), max(80, r.width() - g.right() - 80), g.height()) if g else QRectF(r).adjusted(40, 0, -40, 0); p.drawText(room, Qt.AlignCenter | Qt.TextWordWrap, "\n\n".join(filter(None, (self.title, self.text))))
    # a click that only brings the window to the front does not take it away; Esc and the list of papers do (app.py: unveil)
    def mousePressEvent(self, e): self.begin()
    def wheelEvent(self, e): (l := self.begin()) and QRect(l.geometry()).contains(e.position().toPoint()) and l.wheelEvent(e)
    def keyPressEvent(self, e):
        if e.key() in early.KEYS and (l := self.begin()): l.keyPressEvent(e)
    def closeEvent(self, e): self.shut = True; super().closeEvent(e)
    def drop(self):
        if self.over: self.over.removeEventFilter(self)
        self.hide(); self.deleteLater()
