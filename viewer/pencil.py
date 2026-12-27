"""Marks as with a pencil on the original: a ring, a line, an arrow, brackets, a box. What is marked is said by ../reader/signs.py. Nothing of it is written anywhere, and Zotero knows nothing of it."""
import os
from PySide6.QtCore import QObject, QPointF, QProcess, QRectF, Qt, QTimer
from PySide6.QtGui import QActionGroup, QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsPathItem, QTextBrowser
import found, match, names, night, pages, reread, signs, translate

SHOWN = [("reason", "理由", "丸"), ("contrast", "対比", "丸"), ("result", "帰結", "矢印"), ("pair", "呼応（um … zu など）", "下線"), ("list", "列挙", "山括弧"), ("verb", "分離動詞（独）", "下線"), ("name", "人名", "四角")]
WHERE = ["本文と下の欄", "下の欄だけ", "なし"]; MADE = 1  # as in ../ner/verbs.py

def pen(width): p = QPen(QColor(214, 209, 199, 105) if night.on else QColor(70, 70, 70, 125), width); p.setCapStyle(Qt.RoundCap); p.setJoinStyle(Qt.RoundJoin); return p
def path(group, rows):
    """rows: [(x0, y0, x1, y1)], one for every line of print the words stand on"""
    p = QPainterPath(); h = rows[0][3] - rows[0][1]; line = lambda *P: (p.moveTo(*P[0]), [p.lineTo(*q) for q in P[1:]])
    for x0, y0, x1, y1 in rows:
        if group in ("reason", "contrast"): p.addRoundedRect(QRectF(x0 - .16 * h, y0 - .02 * h, x1 - x0 + .32 * h, y1 - y0 + .06 * h), .5 * h, .5 * h)
        elif group == "name": p.addRect(QRectF(x0 - .1 * h, y0 - .02 * h, x1 - x0 + .2 * h, y1 - y0 + .06 * h))
        elif group in ("pair", "verb"): line((x0, y1 + .03 * h), (x1, y1 + .03 * h))
        elif group == "result": y, e = y1 + .06 * h, x1 + .08 * h; line((x0, y), (e, y)); line((e - .17 * h, y - .13 * h), (e, y), (e - .17 * h, y + .13 * h))
    if group == "list":
        (x, a, _, b), (_, c, z, d) = rows[0], rows[-1]; line((x - .03 * h, a + .1 * h), (x - .24 * h, (a + b) / 2), (x - .03 * h, b - .06 * h)); line((z + .03 * h, c + .1 * h), (z + .24 * h, (c + d) / 2), (z + .03 * h, d - .06 * h))
    return p

class Text(QTextBrowser):
    """The box below the pages, with the same marks on the original"""
    def __init__(self, window): super().__init__(); self.w = window
    def paintEvent(self, e):
        super().paintEvent(e); w, s = self.w, self.w.paper and self.w.paper.by.get(self.w.below.id)
        if not s or w.pencil.where > 1: return
        b = self.document().begin()
        while b.isValid() and b.text() != s["text"]: b = b.next()
        if not b.isValid(): return
        p = QPainter(self.viewport()); p.setRenderHint(QPainter.Antialiasing); p.setPen(pen(1.2)); o = self.document().documentLayout().blockBoundingRect(b).topLeft() - QPointF(self.horizontalScrollBar().value(), self.verticalScrollBar().value()); L = b.layout(); p.translate(o)
        for group, places in w.pencil.marks(s):
            for a, z in places:
                rows = []
                for k in range(L.lineCount()):
                    l = L.lineAt(k); i, j = max(a, l.textStart()), min(z, l.textStart() + l.textLength())
                    if i < j: x = [l.cursorToX(n) for n in (i, j)]; x = [v[0] if isinstance(v, tuple) else v for v in x]; y = l.y() + l.ascent(); m = self.fontMetrics(); rows.append((x[0], y - .8 * m.ascent(), x[1], y + .8 * m.descent()))
                if rows: p.drawPath(path(group, rows))
        p.end()

class Pencil(QObject):
    COMMAND = [found.Finder.COMMAND[0], "-X", "utf8", os.path.join(found.NER, "verbs.py")]
    def __init__(self, window):
        super().__init__(window); self.w = window; kept = window.places.get("pencil", {}); self.off, self.where = {*kept.get("off", [])}, kept.get("where", 0); self.items, self.known, self.mine = [], {}, (None, None)  # known: {sentence: where its letters stand}, of the page on the left
        self.soon = QTimer(self, singleShot=True, interval=90, timeout=self.draw); self.p, self.tried = None, set(); self.later = QTimer(self, singleShot=True, interval=5000, timeout=self.begin); self.watch = QTimer(self, interval=1500, timeout=self.news)
    # the menu
    def menu(self, bar):
        m = bar.addMenu("マーキング"); self.actions = {}
        for g, name, how in SHOWN: a = m.addAction(f"{name}\t{how}", lambda g=g: self.turn(g)); a.setCheckable(True); a.setChecked(g not in self.off); self.actions[g] = a
        m.addSeparator(); one = QActionGroup(m)
        for k, name in enumerate(WHERE): a = m.addAction(name, lambda k=k: self.put(k)); a.setCheckable(True); a.setChecked(k == self.where); one.addAction(a)
        m.aboutToShow.connect(self.look); return m
    def look(self): lang = self.w.paper.doc["language"]; [a.setEnabled(lang == "de" or lang == "en" and g != "verb") for g, a in self.actions.items()]
    def turn(self, g): self.off ^= {g}; self.keep()
    def put(self, k): self.where = k; self.keep()
    def keep(self): self.w.places["pencil"] = dict(off=sorted(self.off), where=self.where); self.w.save.start(); self.refresh()
    # what is marked
    def of_paper(self):
        P = self.w.paper
        if self.mine[0] is not P.store: self.mine = P.store, signs.Found(P.folder); self.mine[1].news()
        return self.mine[1]
    def people(self, P):
        p = names.pattern(tuple(P.known())); full = P.store.full
        return lambda t: [(m.start(), m.start() + len(m[0].rstrip("’'"))) for m in p.finditer(t) if not names.given(m, t, full)] if p else []
    def marks(self, s, people=None): P = self.w.paper; return [m for m in signs.look(s, lambda t: translate.language(t, P.doc["language"]), self.of_paper(), people or self.people(P)) if m[0] not in self.off]
    # the page on the left
    def start(self):
        """Another page, or the same one anew: the page itself comes first"""
        self.clear(); self.soon.start(); self.later.isActive() or self.later.start()
    def refresh(self): self.draw(); self.w.below.text.viewport().update(); self.later.isActive() or self.later.start()
    def clear(self): [x.scene().removeItem(x) for x in self.items]; self.items = []
    def draw(self):
        self.soon.stop(); self.clear(); w, v = self.w, self.w.left; P = w.paper
        if not self.wanted() or not v.page: return
        M = self.look_up(w.n, v)
        for i, L in M.items():
            at = self.known[i]
            for group, places in L:
                for a, b in places:
                    if rows := self.rows(at, a, b): x = QGraphicsPathItem(path(group, rows)); x.setPen(pen(.75)); x.setZValue(.6); x.setAcceptedMouseButtons(Qt.NoButton); v.scene().addItem(x); self.items.append(x)
    def wanted(self): return not self.where and self.w.facing and self.w.paper.doc["language"] in ("de", "en")
    def look_up(self, n, v):
        """-> {sentence: its marks} on page n; where their letters stand is looked up once for a page. v: the sheet, or match.Print for a page that is not shown yet"""
        P = self.w.paper; people = self.people(P); M = {s["id"]: m for s in P.on.get(n, []) if s["id"] in v.areas and (m := self.marks(s, people))}; self.known = known = self.w.now.marked.get(n, dict)
        if left := [i for i in M if i not in known]:
            O = match.owned(v, left)
            for i in left: known[i] = self.lines(O.get(i, []), P.by[i]["text"])
        return M
    def prepare(self, n):
        w = self.w
        if n in w.now.marked: return False
        f, was = w.printed(n), self.known; areas = {i: [f.rect(r) for r in R] if f else R for i, R in w.places_on(n).items()}; self.look_up(n, match.Print(areas, w.left.letters_of(w.sheet(n), f))); self.known = was; return True
    def lines(self, L, text):
        """{place in the text: (line, left, right)}, and how high each line stands"""
        at = match.aligned(L, text); high = {}
        for x in at.values(): high.setdefault(x[3], []).append(x[1])
        mid = lambda V: sorted(V)[len(V) // 2]; return at, {k: (mid([b[1] for b in B]), mid([b[3] for b in B])) for k, B in high.items()}
    def rows(self, known, a, b):
        at, high = known; out = {}
        for k in range(a, b):
            if x := at.get(k): r = out.get(x[3], (x[1][0], x[1][2])); out[x[3]] = min(r[0], x[1][0]), max(r[1], x[1][2])
        return [(x0, high[k][0], x1, high[k][1]) for k, (x0, x1) in out.items()]
    # verbs and "um … zu" are looked for once in a paper, by a program of its own that ends when it is done
    def begin(self):
        w, P = self.w, self.w.paper; key = P.name, P.stamp[0]
        if self.where > 1 or {"verb", "pair"} <= self.off or P.doc["language"] != "de" or key in self.tried or self.p or not os.path.exists(self.COMMAND[0]) or self.COMMAND is Pencil.COMMAND and pages.READER != found.REAL: return
        if w.finder.p or w.letters.running or reread.free_memory() < 2: return self.later.start(30000)
        if not self.of_paper().lacks(P.doc["sentences"], MADE): return self.tried.add(key)
        self.tried.add(key); here = next((s["id"] for s in P.on.get(w.n, []) if s["kind"] in ("body", "quote", "note")), ""); self.p = QProcess(self); self.p.finished.connect(self.over); self.p.errorOccurred.connect(lambda e: self.over() if e == QProcess.FailedToStart else None)
        self.p.setStandardOutputFile(QProcess.nullDevice()); self.p.setStandardErrorFile(QProcess.nullDevice()); self.p.start(self.COMMAND[0], [*self.COMMAND[1:], P.folder, here]); self.watch.start()
    def news(self):
        if self.of_paper().news(): self.refresh()
    def over(self, *_):
        if self.p: self.p.deleteLater(); self.p = None; self.watch.stop(); self.news(); self.later.start()  # another paper may be open now
    def close(self):
        [t.stop() for t in (self.soon, self.later, self.watch)]
        if self.p: p, self.p = self.p, None; p.kill(); p.waitForFinished(3000)
