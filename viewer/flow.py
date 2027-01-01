"""通読: the whole translation as one long text. It is set in pieces, each with the paragraphs that begin on one page of the original; only the pieces near the view are set and drawn.
A piece never depends on the others, so what is being read does not move when another one is set. The height of one that was never set is guessed."""
import bisect, re
import pymupdf
from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QApplication, QGraphicsView, QWidget
import match, night, paint, pages
from sheet import Sheet, read_letters
MM = 72 / 25.4; WIDE = 32 * 11; WIDTH = 96 * MM + WIDE; TEXT = 14 * MM; NOTES = 28 * MM + WIDE  # as in through.typ: the width of the paper, where the text begins, where the notes begin
LINE, GAP, HEAD = 20.9, 20.35, 26  # a line, the room between paragraphs (it is the upper margin of a piece), the strip with chapter and section (pixels)
WHEEL = 2 / 3  # one notch of the wheel: two lines of the text where Windows says three
KEEP = 5  # so many pieces before and after the view stay as they are

APART = {"quote", "list", "literature", "note", "figure"}  # these stand apart from the text
GOES_ON = re.compile(r"[a-zäöüß]|と(?![きこもりくに])|という|といった|である")  # a sentence goes on after the quotation: no new paragraph (JLREQ 3.5.1)

class Plan:
    """Which sentence stands in which piece, under which heading, and where the pages begin"""
    def __init__(self, P):
        self.P = P; S = P.doc["sentences"]; foot = lambda s: s["kind"] == "note" and not s.get("endnote"); text = [s for s in S if not foot(s)]
        self.starts = sorted({s["pages"][0] for s in text if s["first"]} | {1}); self.first = {}; self.piece = {}; begun = set()
        for s in text:
            n = s["pages"][0]; begun |= {n} if s["first"] else set(); k = max(0, (bisect.bisect if n in begun else bisect.bisect_left)(self.starts, n) - 1)  # what stands on a page before the first paragraph that begins there belongs to the piece before
            self.piece[s["id"]] = k; self.first.setdefault(s["pages"][0], s["id"])
        for s in S:
            if foot(s): self.piece[s["id"]] = self.piece.get(P.home.get(s["par"]), bisect.bisect(self.starts, s["pages"][0]) - 1)
        levels = sorted({e["level"] for e in P.contents()}); self.rank = {e["id"]: min(2, levels.index(e["level"]) + (len(levels) == 1)) for e in P.contents() if e["id"]}  # 0: a chapter, 1: a section, 2: all below
        self.order = {s["id"]: k for k, s in enumerate(S)}; self.heads = P.contents(); at = [self.order.get(e["id"], self.order.get(self.first.get(e["page"]), 0)) for e in self.heads]; self.begins = [max(at[:k + 1]) for k in range(len(at))]
        size = {}
        for s in text: size.setdefault(self.piece[s["id"]], {}).setdefault((s["par"], s["kind"]), []).append(len(s["text"]))
        self.guess = [sum(-(-sum(n) // 70) * LINE + GAP - LINE * .43 for n in size.get(k, {}).values()) or LINE for k in range(len(self.starts))]
        self.numbers = {}; self.shown = {}; self.pages = {}
        if P.epub:  # no page to quote from: the paragraphs are counted, in every chapter anew
            n, sec = 0, None
            for s in text:
                if s["kind"] != "body" or not s["first"]: continue
                if (c := self.chapter(self.section(s["id"]))) != sec: n, sec = 0, c
                n += 1
                if not P.numbered(s["pages"][0]): self.numbers[s["id"]] = f"¶ {n}"
    def section(self, i): return bisect.bisect(self.begins, self.order.get(i, 0)) - 1
    def chapter(self, k): return next((j for j in range(k, -1, -1) if self.heads[j]["level"] == min(e["level"] for e in self.heads[:k + 1])), -1)
    def over(self, k):
        """The headings a section stands under, from the chapter down"""
        out = []
        while k >= 0:
            if not out or self.heads[k]["level"] < out[-1]["level"]: out.append(self.heads[k])
            k -= 1
        return out[::-1]
    def forget(self, ids=None):
        """These sentences read otherwise by now"""
        self.pages.clear(); [self.shown.pop(i, None) for i in ids] if ids is not None else self.shown.clear()
    def words(self, i):
        """The words of the glossary in a sentence, over which the original stands"""
        if i not in self.shown: P = self.P; s = P.by[i]; self.shown[i] = {p[0] for p in P.shown(s)[1] if not isinstance(p, str) and len(p) == 3 and p[2].startswith("gloss")} if P.state(s) == "draft" else set()
        return self.shown[i]
    def content(self, k):
        """What through.typ is given for piece k"""
        P = self.P; a = self.starts[k]; z = self.starts[k + 1] if k + 1 < len(self.starts) else P.count + 1; out = []
        with P.store.still():
            for n in range(a, min(z, P.count) + 1):
                L = self.page(n)["paragraphs"]; lead = 0
                while lead < len(L) and not L[lead]["first"]: lead += 1
                for g in (L[:lead] if n == z else L[lead:] if n == a and k else L):
                    last = next((o for o in reversed(out) if g["kind"] == "figure" or o["kind"] not in ("picture", "figure")), None)  # a paragraph is not torn by the picture beside it
                    if last and last["kind"] == g["kind"] and not g["first"]: last["sentences"] += g["sentences"]
                    else: out.append(dict(g, sentences=list(g["sentences"])))
            self.once(out); self.apart(out, k)
        for k, m in enumerate(m for g in out for x in g["sentences"] for m in x["notes"]): m["k"] = k
        return dict(page=a, language=P.doc["language"], small=P.small, faint=140, paragraphs=out)
    def apart(self, out, k):
        """gap: an empty line stands before it; indent: its first line begins one letter lower; rank: how high a heading is"""
        S = self.P.doc["sentences"]; i = self.order[out[0]["sentences"][0]["id"]] - 1 if out and out[0]["sentences"] and out[0]["sentences"][0]["id"] else -1
        while i >= 0 and S[i]["kind"] == "note" and not S[i].get("endnote"): i -= 1
        was = S[i]["kind"] if i >= 0 else "body" if k else None
        for g in out:
            now = "figure" if g["kind"] == "picture" else g["kind"]; a = self.P.by[g["sentences"][0]["id"]]["text"] if g["sentences"] and g["sentences"][0]["id"] else ""
            g.update(after=was, gap=was not in (None, now, "heading") and now != "heading" and bool({was, now} & APART), indent=bool(g["first"]) and now == "body" and not (was == "quote" and GOES_ON.match(a)), rank=self.rank.get(g["sentences"][0]["id"], 2) if now == "heading" and g["sentences"] else 2); was = now
    def page(self, n):
        if n in self.pages: return self.pages[n]
        P = self.P; c = P.alone(n)
        for g in c["paragraphs"]:
            for x in g["sentences"]:
                if x["id"]: x["across"] = None; x["turn"] = P.label(n) if P.numbered(n) and self.first.get(n) == x["id"] else self.numbers.get(x["id"])
        self.pages[n] = c
        while len(self.pages) > 12: del self.pages[next(iter(self.pages))]
        return c
    def once(self, out):
        """The original over a word of the glossary: only the first time in a section"""
        S = self.P.doc["sentences"]; seen, sec = set(), None
        for g in out:
            for x in g["sentences"]:
                if not x["id"]: continue
                if (j := self.section(x["id"])) != sec:
                    sec, seen = j, set(); k = self.order[x["id"]] - 1
                    while k >= max(0, self.begins[j] if j >= 0 else 0): seen |= self.words(S[k]["id"]) if S[k]["kind"] != "note" else set(); k -= 1
                for y in (x, *(y for m in x["notes"] for y in m["sentences"])):
                    parts = []
                    for p in y["parts"]:
                        if not isinstance(p, str) and len(p) == 3 and p[2].startswith("gloss"):
                            if p[0] in seen: p = p[1] if p[2] == "gloss" else [p[1], "", "em"]
                            else: seen.add(p[0])
                        parts.append(p)
                    y["parts"] = parts

class Piece:
    """y: where it stands; h: how high its text is; low, high: where its notes end and begin, None without any"""
    def __init__(self, k, h): self.k, self.h, self.y, self.low, self.high, self.known = k, h, 0, None, None, False; self.drop()
    def drop(self): self.content, self.page, self.areas, self.drawn, self.items, self.chars, self.stale = None, None, {}, None, [], None, False

class Paper:
    """What a Sheet asks its page for"""
    def __init__(self): self.rect = pymupdf.Rect(0, 0, WIDTH, 100)
    def get_images(self): return []

class Strip(QWidget):
    """The running title: the chapter at the left, the section at the right"""
    def __init__(self, flow): super().__init__(flow); self.flow, self.words = flow, ("", ""); f = self.font(); f.setFamilies(["Palatino Linotype", "Noto Serif CJK JP", "Yu Mincho"]); f.setPointSizeF(10); self.setFont(f)
    def say(self, a, b):
        if (a, b) != self.words: self.words = a, b; self.setToolTip("\n".join(filter(None, (a, b)))); self.update()
    def paintEvent(self, e):
        v = self.flow; p = QPainter(self); p.fillRect(self.rect(), night.colour("#555", "#101010")); a, z, l, r = v.ends(); p.fillRect(a, 0, z - a, self.height(), night.colour("#fff", night.PAPER))
        l, r = max(8, l), min(self.width() - 8, r); p.setPen(QPen(night.colour("#c0c0c0", "#4a4a4a"))); p.drawLine(l, self.height() - 1, r, self.height() - 1); p.setPen(QPen(night.colour("#555", "#a09d97")))
        f = p.fontMetrics(); room = r - l - 24; left, right = self.words; wide = f.horizontalAdvance(right); most = max(room // 2, room - f.horizontalAdvance(left)) if right else 0; b = f.elidedText(right, Qt.ElideRight, most); p.drawText(QRectF(l, 0, r - l, self.height() - 1), Qt.AlignVCenter | Qt.AlignRight, b); p.drawText(QRectF(l, 0, r - l, self.height() - 1), Qt.AlignVCenter | Qt.AlignLeft, f.elidedText(left, Qt.ElideRight, room - min(wide, most)))

class Flow(Sheet):
    fresh = Signal()  # other pieces are there, or they stand elsewhere: what lies over them has to be laid anew
    plan, rest = None, 0  # rest: the part of a pixel still to be moved
    paged = False
    came = Signal(str)  # another sentence is the first in view
    def __init__(self, setter):
        super().__init__(); self.setter, self.plan, self.L, self.live, self.asked, self.first_seen, self.held = setter, None, [], [], None, None, False; self.setViewportMargins(0, HEAD, 0, 0); self.setTransformationAnchor(QGraphicsView.NoAnchor); self.setResizeAnchor(QGraphicsView.NoAnchor); self.strip = Strip(self); setter.ready.connect(self.ready)
        self.paper = self.scene().addRect(QRectF(), QPen(Qt.NoPen)); self.paper.setZValue(-2); self.soon = QTimer(self, singleShot=True, interval=0, timeout=self.see); self.verticalScrollBar().valueChanged.connect(lambda _: self.held or self.soon.start())
        self.horizontalScrollBar().valueChanged.connect(lambda _: self.strip.update()); self.more = QTimer(self, singleShot=True, interval=30, timeout=self.draw_more); self.later = QTimer(self, singleShot=True, interval=300, timeout=self.see)
    def resizeEvent(self, e):
        at = self.top() if self.plan else None; super().resizeEvent(e); at and Sheet.hold(self, at); q = self.viewport().geometry(); self.strip.setGeometry(q.x(), q.y() - HEAD, q.width(), HEAD); self.soon.start()
    def ends(self):
        """For the strip: where the paper and the text on it begin and end"""
        x = lambda q: self.mapFromScene(q, 0).x() + self.viewport().x() - self.strip.x(); return x(0), x(WIDTH), x(TEXT), x(WIDTH - 6 * MM)
    # the pieces
    def open(self, P):
        """Another paper, or the same one read anew"""
        if self.plan and self.plan.P is P: return
        for c in self.L: self.wipe(c)
        self.plan = Plan(P); self.L = [Piece(k, h) for k, h in enumerate(self.plan.guess)]; self.live, self.asked, self.first_seen, self.range = [], None, None, None; self.page = Paper(); self.scan = False; self.marked = None; self.layout()
    def wipe(self, c): [self.scene().removeItem(b) for b, _ in c.items]; c.drop()
    def layout(self):
        y = 0; busy = 0
        for c in self.L:
            if c.high is not None: y = max(y, busy + 5 - c.high)
            c.y = y; busy = max(busy, y + c.low) if c.low else busy; y += c.h
        h = max(y, busy) + 40; self.page.rect = pymupdf.Rect(0, 0, WIDTH, h); self.held = True; self.scene().setSceneRect(0, 0, WIDTH, h); self.held = False; self.paper.setRect(0, 0, WIDTH, h); self.paper.setBrush(night.colour("#fff", night.PAPER))
        for c in self.live:
            for b, top in c.items: b.setPos(b.x(), c.y + top)
    def view(self): a = self.mapToScene(0, 0).y(); return a, a + self.viewport().height() / self.transform().m11()
    def around(self):
        """-> the pieces in view, and in which order the others around them are wanted"""
        a, b = self.view(); Y = [c.y for c in self.L]; i, j = max(0, bisect.bisect(Y, a) - 1), max(0, bisect.bisect(Y, b) - 1); return self.L[i:j + 1], [self.L[k] for k in (j + 1, i - 1, j + 2) if 0 <= k < len(self.L)]
    def lay(self, c, content, pdf, areas):
        """A piece has been set: it takes its place"""
        doc = pymupdf.open("pdf", pdf); self.wipe(c); c.content, c.page, c.areas, c.known = content, doc[0], areas, True; c.doc = doc
        notes = {y["id"] for g in content["paragraphs"] for x in g["sentences"] for m in x["notes"] for y in m["sentences"]}; body = [r[3] for i, R in areas.items() if i not in notes for r in R]; side = [r for i, R in areas.items() if i in notes for r in R]; c.body = [i for i in areas if i and i not in notes]
        c.pictures = [(b[1], b[3]) for b in (i["bbox"] for i in doc[0].get_image_info())]; c.h = max([*body, *(b for _, b in c.pictures)], default=GAP + LINE); c.low, c.high = (max(r[3] for r in side) + 2, min(r[1] for r in side) - 2) if side else (None, None)
        if c not in self.live: self.live = sorted([*self.live, c], key=lambda c: c.k)
    def draw(self, c):
        """The picture of a piece: the text with the page numbers, and the notes, which may reach down beside the next piece"""
        k = self.transform().m11() * self.devicePixelRatioF(); key = round(k, 5), night.on
        if c.drawn == key or not c.page: return False
        pic = paint.picture(c.page, k); [self.scene().removeItem(b) for b, _ in c.items]; c.items, c.drawn = [], key
        for x, z, a, b, over in ((0, NOTES - 4, 0, c.h + 2.5, 0), *([(NOTES - 4, WIDTH, c.high, c.low, 1)] if c.high is not None else [])):
            q = pic.copy(round(x * k), round(a * k), round((z - x) * k), round((b - a) * k)); i = self.scene().addPixmap(q); i.setTransformationMode(Qt.SmoothTransformation); i.setScale(1 / k); a = round(a * k) / k; i.setPos(round(x * k) / k, c.y + a); i.setZValue(over - 1); c.items.append((i, a))
        return True
    def settled(self, at):
        """After pieces have changed: everything stands where it belongs, and what was being read where it was"""
        r = self.range and [self.where(j) for j in self.range]; pressed = self.anchor and self.where(self.anchor[1]); self.layout(); self.gather(); held, self.held = self.held, True; self.put_back(at); self.held = held; self.mark(self.marked); self.speak(self.voice)
        if self.anchor: k = self.index(pressed); self.anchor = (self.n, k) if k is not None else None; self.start = self.start if self.anchor else None  # the letters before it have become more or fewer
        L = r and [self.index(q) for q in r]; self.choose(tuple(L) if L and None not in L else None); self.fresh.emit()
    def gather(self):
        self.areas, self.chars, self.spots, self.flows = {}, None, None, None
        for c in self.live:
            for i, R in c.areas.items(): self.areas.setdefault(i, [(a, b + c.y, x, d + c.y) for a, b, x, d in R])
    def where(self, j):
        for c, n in self.parts:
            if c.chars is None: return None  # it was set anew
            if j < n + len(c.chars): return c, j - n
    def index(self, q): self.letters(); return next((n + q[1] for c, n in self.parts if q and c is q[0]), None)
    def place(self):
        a, _ = self.view(); at = self.top(); c = next((c for c in reversed(self.L) if c.y <= a), None); return at, (c, a - c.y) if c else None
    def put_back(self, x):
        at, rough = x
        if at and self.areas.get(at[0]): super().hold(at)
        elif rough: self.to(rough[0].y + rough[1])
    def to(self, y): self.verticalScrollBar().setValue(round(y * self.transform().m11()))
    def set(self, C, now=True):
        """These pieces at once"""
        at = self.place(); did = False
        for c in C:
            if c.page and not c.stale: continue
            content = self.plan.content(c.k); self.lay(c, content, *self.setter.set(content)); did = True
        if did: self.asked = None; self.settled(at); [self.draw(c) for c in C]
        return did
    def ready(self, x):
        c, content, plan = x
        if plan is not self.plan or self.asked is not content: return
        if c.page and self.choosing: self.asked = None; return self.later.start()
        self.asked = None; at = self.place(); self.lay(c, content, *self.setter.set(content)); self.settled(at); self.draw(c); self.soon.start()
    def see(self):
        """What is in view is looked after, and what comes next"""
        if not self.plan or not self.isVisible(): return
        now, then = self.around()
        for c in now: self.draw(c)
        for c in [] if self.start is not None else [c for c in self.live if c.k < now[0].k - KEEP or c.k > now[-1].k + KEEP]:
            self.clear(); self.wipe(c); self.live.remove(c); self.gather()
        self.told(); self.more.start()
        wait = self.choosing and any(c.page and c.stale for c in (*now, *then)); wait and self.later.start()  # words are just being chosen
        if not self.asked: self.ask(next((c for c in (*now, *then) if not c.page or c.stale and not wait), None))
    def ask(self, c):
        if not c: return
        content = self.plan.content(c.k); self.asked = content
        if self.setter.has(content): return self.ready((c, content, self.plan))
        self.setter.ahead(content, (c, content, self.plan))
    def draw_more(self):
        if any(self.draw(c) for c in self.around()[1]): self.more.start()
    def told(self):
        """The heading over the first line in view, and which sentence that is"""
        at = self.top()
        if not at: return
        X = self.plan.over(self.plan.section(at[0])); T = [" ".join(e["text"].split()) for e in X]; self.strip.say(T[0] if T else "", T[-1] if len(T) > 1 else "")
        if at[0] != self.first_seen: self.first_seen = at[0]; self.came.emit(at[0])
    def news(self, ids=None):
        """New translations, or (None) everything may read otherwise: what is shown stays until the new is set"""
        if not self.plan: return
        self.plan.forget(ids); K = None if ids is None else {self.plan.piece.get(i) for i in ids}
        for c in self.live:
            if K is None or c.k in K or c.content and any(s["id"] in ids for s in match.sentences(c.content)): c.stale = True
        self.asked = None; self.soon.start()
    def again(self): self.news(); self.set([c for c in self.around()[0]])
    def sentences(self): return dict(paragraphs=[g for c in self.live for g in c.content["paragraphs"]])
    # going there
    def ensure(self, i):
        k = self.plan.piece.get(i) if self.plan else None
        if k is None: return False
        if i not in self.areas or self.L[k].stale: self.set([self.L[k]])
        return i in self.areas
    def hold(self, at):
        """This sentence so far below the upper edge; what comes into view with it is set at once"""
        if not at or not self.ensure(at[0]): return
        self.held = True; super().hold(at)
        for _ in range(3):
            if not self.set(self.around()[0]): break
            super().hold(at)
        self.held = False; self.see()
    def above(self, i):
        """How high the picture is that stands over its description i: with it one goes to the picture"""
        if not self.ensure(i): return 0
        c = self.L[self.plan.piece[i]]; y = self.areas[i][0][1] - c.y; return next((y - a for a, b in c.pictures if 0 <= y - b < LINE * 1.5), 0)
    def bring(self, i):
        if not self.ensure(i): return
        a, b = self.view(); R = self.areas[i]
        if R[0][1] < a + 4 or R[-1][3] > b - 4 and R[0][1] > a + (b - a) * .3: self.hold((i, (b - a) * .25))
    def top(self):
        """The first sentence of the text that can be seen, and how far below the upper edge it stands"""
        y = self.mapToScene(0, 0).y(); L = [(self.areas[i][0][1], i) for c in self.live for i in c.body if self.areas.get(i)]
        a = next((x for x in L if x[0] >= y - 2), L[-1] if L else None); return (a[1], a[0] - y) if a else None
    # as a Sheet
    def letters(self):
        if self.chars is None:
            self.chars, self.parts, line = [], [], 0
            for c in self.live:
                if c.chars is None: c.chars = read_letters(c.page, None)
                self.parts.append((c, len(self.chars))); self.chars += [((b[0], b[1] + c.y, b[2], b[3] + c.y), (o[0], o[1] + c.y), t, n + line) for b, o, t, n in c.chars]; line += max((x[3] for x in c.chars), default=0) + 2
        return self.chars
    def show_page(self, *_): raise NotImplementedError
    def render_page(self):
        self.sharp.stop(); self.setBackgroundBrush(night.colour("#555", "#101010")); self.paper.setBrush(night.colour("#fff", night.PAPER)); self.strip.update()
        if self.plan: [self.draw(c) for c in self.around()[0]]; self.soon.start()
    def zoom(self, k, now=False):
        super().zoom(k); self.strip.update()
        if now: self.render_page()
    def keyPressEvent(self, e):
        """No pages to turn: the arrows move a little, the space bar a screen"""
        k = e.key(); b = self.verticalScrollBar(); d = self.viewport().height()
        if k == Qt.Key_Space: b.setValue(b.value() + round((d - LINE * 2 * self.transform().m11()) * (-1 if e.modifiers() & Qt.ShiftModifier else 1)))
        elif k in (Qt.Key_Return, Qt.Key_Enter): super().keyPressEvent(e)
        elif k in (Qt.Key_Up, Qt.Key_Down): self.move_lines(1 if k == Qt.Key_Down else -1)
        else: QGraphicsView.keyPressEvent(self, e)
    def move_lines(self, n): self.rest += n * LINE * self.transform().m11(); d = int(self.rest); self.rest -= d; b = self.verticalScrollBar(); b.setValue(b.value() + d)
    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier: return self.zoomed.emit(1.0015 ** e.angleDelta().y())
        d = e.angleDelta()
        if e.modifiers() & (Qt.ShiftModifier | Qt.AltModifier) or not d.y(): return QGraphicsView.wheelEvent(self, e)  # sideways
        self.move_lines(-d.y() / 120 * QApplication.wheelScrollLines() * WHEEL); e.accept()
        if self.start is not None and self.anchor: self.reach(self.near)
