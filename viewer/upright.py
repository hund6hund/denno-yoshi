"""通読 in vertical writing: one screen after the other, the lines from right to left, the notes in one column at the left, which is scrolled by itself if they are longer. A screen begins with any line.
What is shown is asked for as in flow.py, piece by piece; tate.py sets the pieces."""
import time
import pymupdf
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QGraphicsView, QScrollBar
import ahead, flow, night, tate
from sheet import Sheet
from tate import EM, NOTE, PITCH, ROW, ts
LETTERS, CHOICE, LARGE = 40, (30, 35, 40, 45, 50), 25  # so many letters stand in a line, at most LARGE pixels high, unless something else is chosen
SIDE, RIGHT, TOP, FOOT = EM * 2.4, EM * 7.5, EM * 1.2, EM * 2  # the room at the left and, where one begins to read, at the right, above and below the lines; below them stand the numbers of the pages
BARE = -(-(RIGHT - SIDE) // PITCH)  # without notes the left margin is as wide as the right one: so many lines fewer
CUT, AFTER, WIDE = PITCH * 1.5, NOTE * .55, 24  # between the text and the notes, after a note, how many letters a line of a note has
TURN, REST = 240, .3  # the wheel: two notches turn to the next screen, and then it is still for so long (seconds)
MARKS = dict(doubt="？", warn="訳？")

class Screen:
    """start: (piece, line); n: so many lines; notes: [(a note, how far down it begins, what it is)], long: how high they are; end: where the next one begins"""
    def __init__(self, start, n, notes, long, end): self.start, self.n, self.notes, self.long, self.end = start, n, notes, long, end

class Upright(Sheet):
    fresh, came = Signal(), Signal(str)  # as in flow.py
    rest = 0
    paged, plan, room, high, most, x0, w, widest = False, None, None, 0, 1, 0, 0, 3  # widest: so many lines a picture takes at most
    def __init__(self):
        super().__init__(); self.setViewportMargins(0, flow.HEAD, 0, 0); self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.setAlignment(Qt.AlignLeft | Qt.AlignTop); self.strip = flow.Strip(self); self.wanted, self.letters_ = LETTERS, LETTERS
        self.sets, self.leaf, self.here, self.trail, self.first_seen, self.grown, self.sizes, self.rolled = ahead.Kept(14), None, None, [], None, 1.0, None, (0, 0); self.soon = QTimer(self, singleShot=True, interval=0, timeout=self.renew); self.next_ = QTimer(self, singleShot=True, interval=60, timeout=self.prepare); self.numbers = []; self.side = []; self.low = 0; self.beside = self.scene().addPixmap(QPixmap()); self.beside.setZValue(-1); self.bar = QScrollBar(Qt.Vertical, self.viewport()); self.bar.hide(); self.bar.setCursor(Qt.ArrowCursor); self.bar.valueChanged.connect(self.roll)
    def resizeEvent(self, e): QGraphicsView.resizeEvent(self, e); q = self.viewport().geometry(); self.strip.setGeometry(q.x(), q.y() - flow.HEAD, q.width(), flow.HEAD); self.wider.emit()
    def ends(self): x = lambda q: round(q * self.transform().m11()); return 0, self.width(), x(self.x0), x(self.x0 + self.w)
    # the lines
    def open(self, P):
        if self.plan and self.plan.P is P: return
        same = self.plan and self.plan.P.name == P.name; self.plan = flow.Plan(P); self.sets.clear(); self.trail.clear(); self.leaf = None; self.here = self.here if same else None; self.first_seen = None; self.page = flow.Paper(); self.scan = False; self.marked = None; self.areas = {}
    def piece(self, k): return self.sets.get((k, self.letters_, self.room, self.widest, night.on), lambda: tate.Set(self.plan.content(k), self.letters_, MARKS, self.room, self.widest))
    def after(self, k, l): return (k, l + 1) if l + 1 < len(self.piece(k).lines) else (k + 1, 0) if k + 1 < len(self.plan.starts) else None
    def before(self, k, l): return (k, l - 1) if l else (k - 1, len(self.piece(k - 1).lines) - 1) if k else None
    def fill(self, start):
        """The screen that begins here"""
        at = start
        while at and self.piece(at[0]).lines[at[1]] is None: at = self.after(*at)  # no empty line at the beginning
        if not at: return Screen(start, 0, [], 0, None)
        if (x := self.picture(at)): at = at[0], at[1] - x[1]  # it is not divided
        start, own, n, heads = at, [], 0, 0; fewer = max(1, int((self.w - self.room - CUT) / PITCH + 1e-6)); bare = max(fewer, int(self.most - BARE))
        while at and n < (fewer if own else bare):
            S = self.piece(at[0]); L = S.notes.get(at[1], [])
            if L and n >= fewer: break
            if n and (x := self.picture(at)) and not x[1] and n + len(x[0].lay) + x[0].under > (fewer if own else bare): break
            own += [(S, m, n) for m in L]; heads = heads + 1 if S.lines[at[1]] is None or at[1] in S.head else 0; n += 1; at = self.after(*at)
        if at and heads and heads < n:  # a heading does not stand at the end
            for _ in range(heads): at = self.before(*at)
            n -= heads
        notes, y = [], 0.0
        for S, m, k in own:
            if k < n: x = S.side(m); notes.append((x, y, m)); y += len(x.lay) * ROW + AFTER
        return Screen(start, n, notes, max(0, y - AFTER), at)
    def picture(self, at): x = self.piece(at[0]).lines[at[1]]; return x if x and isinstance(x[0], tate.Picture) else None
    def back(self, start):
        """The screen that ends where this one begins"""
        L, at = [], self.before(*start)
        while at and len(L) < self.most + 3: L.append(at); at = self.before(*at)
        for a in reversed(L):
            s = self.fill(a)
            if s.start >= start: return None  # only empty lines before it: the beginning
            if s.end is None or s.end >= start: return s
    # to a place
    def measure(self):
        """What the window has room for"""
        W, H = self.viewport().width(), self.viewport().height(); d = self.devicePixelRatioF()
        px = max(14, min(LARGE, H / (self.wanted + (TOP + FOOT) / EM))) * self.grown  # as large as the height allows, and rather a little smaller than fewer letters
        px = max(6, int(px * d + .01)) / d; z = px / EM
        if abs(z - self.transform().m11()) > 1e-6: self.resetTransform(); self.scale(z, z)
        w, h = W / z, H / z; self.letters_ = max(6, min(self.wanted, int((h - TOP - FOOT) / EM + 1e-6))); self.high = self.letters_ * EM; lines = max(1, int((w - SIDE - RIGHT) / PITCH)); self.w = lines * PITCH; self.x0 = max(0, SIDE + (w - SIDE - RIGHT - self.w) / 2); self.y0 = TOP + max(0, (h - TOP - FOOT - self.high) / 2)
        self.room = min(NOTE * WIDE, max(NOTE * 8, self.w - CUT - PITCH)); self.most = lines; self.widest = max(1, min(int(lines * .4), int((self.w - self.room - CUT) / PITCH) - 2)); self.page.rect = pymupdf.Rect(0, 0, w, h); self.setSceneRect(0, 0, w, h); self.scene().setSceneRect(0, 0, w, h)
    def sized(self, size, now=True):
        """Another window, or other letters: the line that is read stays on the screen"""
        if not self.plan: return
        self.grown = size; now = W, H, *_ = self.viewport().width(), self.viewport().height(), size, self.wanted, self.devicePixelRatioF()
        if self.sizes == now and self.leaf or W < 40 or H < 40: return
        self.sizes = now; on = self.marked if self.marked in self.areas else None; self.measure(); self.trail.clear(); self.here and self.show_at(self.here); on and self.bring(on)  # what is chosen stays in view too
    def place(self, at):
        """(sentence, how many letters into it, below zero) -> where a screen begins with it"""
        i, j = at; k = self.plan.piece.get(i)
        if k is None: return None
        S = self.piece(k); l = S.line(i, max(0, -j) if isinstance(j, int) else 0) if i in S.first else 0
        return k, l - 1 - x[1] if l and (x := self.picture((k, l - 1))) else l  # what is said of a picture, with the picture
    def hold(self, at):
        """at: as top() says, or a sentence and a distance as the other views count it"""
        if not at or not self.plan or at[0] not in self.plan.piece: return
        at = at[0], at[1] if isinstance(at[1], int) and at[1] <= 0 else 0
        if at == self.here and self.leaf and not self.soon.isActive(): return
        self.here = at; self.trail.clear(); self.room and self.show_at(at)
    def show_at(self, at): p = self.place(at); p and self.lay(self.fill(p), at)
    def lay(self, s, at=None):
        self.low = self.low if self.leaf and self.leaf.start == s.start else 0; self.leaf = s; k, l = s.start; b = self.piece(k).begins(l) or (self.piece(k + 1).begins(0) if k + 1 < len(self.plan.starts) else None); self.here = at or (b and (b[0], -b[1])) or self.here; self.clear(); self.gather(); self.render_page(); self.told(); self.bring_note(self.marked); self.fresh.emit(); self.next_.start()
    def top(self): return self.here
    def go(self, d):
        """One screen on (1) or back (-1) -> whether there is one"""
        if not self.leaf: return False
        if d > 0:
            if not self.leaf.end: return False
            self.trail.append(self.leaf); del self.trail[:-200]; self.lay(self.fill(self.leaf.end))
        else:
            s = self.trail.pop() if self.trail else self.back(self.leaf.start)
            if not s: return False
            self.lay(s)
        return True
    def prepare(self):
        """The next piece is set before it is wanted"""
        if self.leaf and self.leaf.end and self.isVisible(): self.piece(self.leaf.end[0]); k = self.leaf.end[0] + 1; k < len(self.plan.starts) and self.piece(k)
    def ensure(self, i): return bool(self.plan) and i in self.plan.piece
    def bring(self, i):
        """The next sentence stands on the next screen, more often than not: then it is only turned"""
        if not self.ensure(i) or not self.leaf: return
        if i in self.areas: return self.bring_note(i)
        s, at = self.leaf, self.place((i, 0))
        if s.end and s.end <= at and (t := self.fill(s.end)) and (t.end is None or at < t.end): self.go(1)
        elif self.trail and self.trail[-1].start <= at < s.start: self.go(-1)
        else: k, l = at; t = self.fill((k, max(0, l - self.most // 4))); self.trail.clear(); self.lay(t if t.end is None or at < t.end else self.fill(at))
        self.bring_note(i)
    def share(self, i):
        """How much of a sentence stands on this screen, if it goes on on the next one; else 0"""
        if not self.leaf or not self.leaf.end or i not in self.areas: return 0
        for x, o, a, k in self.body[-1:]:
            for b, e, j in x.spans:
                z = x.lay[k].char_end
                if j == i and b < z < e: return (z - b) / (e - b)
        return 0
    def bring_note(self, i):
        """The column of the notes is moved until this one is in view"""
        for x, y, m in self.leaf.notes:
            for a, b, j in x.spans:
                if j == i: a, b = y + x.line_of(a) * ROW, y + (x.line_of(max(a, b - 1)) + 1) * ROW; z = self.transform().m11(); a < self.low - .5 and self.bar.setValue(int(a * z)); b > self.low + self.high + .5 and self.bar.setValue(int(min(a, b - self.high) * z) + 1); return
    def roll(self, v):
        """The notes stand v pixels further up"""
        self.low = v / self.transform().m11()
        if self.leaf: self.clear(); self.gather_notes(); self.show_notes(); self.mark(self.marked); self.speak(self.voice); self.fresh.emit()
    def told(self):
        if not self.here: return
        i = self.here[0]; X = self.plan.over(self.plan.section(i)); T = [" ".join(e["text"].split()) for e in X]; self.strip.say(T[0] if T else "", T[-1] if len(T) > 1 else "")
        if i != self.first_seen: self.first_seen = i; self.came.emit(i)
    # what stands on it
    def rows(self):
        """[(line of the screen, piece, its line)]"""
        out, at = [], self.leaf.start
        for n in range(self.leaf.n): out.append((n, self.piece(at[0]), at[1])); at = self.after(*at)
        return out
    def gather(self):
        """Where everything stands: paragraphs [(text, where its first line would begin, first and last line shown)], notes, signs, numbers of pages, sentences"""
        self.body, self.signs, self.feet, self.areas, self.chars, self.spots, self.flows, self.numbers = [], [], {}, {}, None, None, None, []; right = self.x0 + self.w; P = self.plan.P; low = self.y0 + self.high; self.pieces = []
        for n, S, l in self.rows():
            S in self.pieces or self.pieces.append(S)
            if S.lines[l] is None: continue
            x, k = S.lines[l]; c = right - (n + .5) * PITCH; o = ts.Point(c + k * PITCH, self.y0 + S.inset[x])
            if self.body and self.body[-1][0] is x: self.body[-1][3] = k
            else: self.body.append([x, o, k, k])
            a, z = x.lay[k].char_start, x.lay[k].char_end
            for j, t in x.turns:
                if a <= j < z: self.feet[c] = self.feet[c] + "・" + t if c in self.feet else t
            for j, L in S.beside.get(l, []):
                r = next(iter(x.lay.rects_for(j, j + 1, o)), None)
                if not r: continue
                L = [(w, m, *tate.small(w, t), t) for w, t, m in L]; y = max(self.y0, r.y + r.h - sum(q[3] for q in L)); y = max(TOP * .3, min(y, low + EM - sum(q[3] for q in L)))
                for w, m, lay, long, t in L:
                    self.signs.append((lay, c + EM * .78, y, long)); goal = m["sentences"][0]["id"] if w == "note" else None
                    if w == "again": goal = next((N[0]["id"] for v in P.by[m]["links"] if str(v["note"]) == t and (N := P.notes.get(P.goal(v)))), None) if m in P.by else None
                    if goal: self.numbers.append((QRectF(c + EM * .5, y, EM * .56, long), goal))
                    y += long
        for x, o, a, z in self.body:
            for s, e, i in x.spans:
                for r in x.lay.rects_for(s, e, o):
                    k = round((o.x - r.x - r.w / 2) / PITCH)
                    if a <= k <= z: m = o.x - k * PITCH; self.areas.setdefault(i, []).append((m - EM * .62, r.y, m + EM * .62, r.y + r.h))
        s = self.leaf; self.cut = self.x0 + self.room + CUT * .48 if s.notes else None; self.fixed = dict(self.areas), list(self.numbers); z = self.transform().m11(); more = s.long - self.high
        self.bar.blockSignals(True); self.bar.setRange(0, int(more * z) + 1 if more > .5 else 0); self.bar.setPageStep(int(self.high * z)); self.bar.setSingleStep(round(ROW * z)); self.bar.setValue(round(self.low * z)); self.low = self.bar.value() / z; self.bar.blockSignals(False)
        w = self.bar.sizeHint().width(); self.bar.setGeometry(round((self.x0 + self.room) * z) + 2, round((self.y0 - ROW * .1) * z), w, round((self.high + ROW * .1) * z)); self.bar.setVisible(more > .5); self.gather_notes()
    def gather_notes(self):
        """Which notes are in view, and where"""
        P, low, high = self.plan.P, self.y0 - 1, self.y0 + self.high + 1; self.areas, self.numbers = dict(self.fixed[0]), list(self.fixed[1]); self.chars, self.spots, self.flows, self.side = None, None, None, []
        for x, y, m in self.leaf.notes:
            o = ts.Point(self.x0, self.y0 + y - self.low + ROW * .5); top = lambda k: o.y + (k - .5) * ROW; seen = [k for k in range(len(x.lay)) if top(k) >= low and top(k) + ROW <= high]
            for b, e, i in x.spans:
                R = self.areas.setdefault(i, [])  # empty: it is on this screen, but one has to scroll
                for r in x.lay.rects_for(b, e, o):
                    k = round((r.y + r.h / 2 - o.y) / ROW)
                    if k in seen: R.append((r.x, o.y + k * ROW - NOTE * .62, r.x + r.w, o.y + k * ROW + NOTE * .62))
            if not seen: continue
            self.side.append((x, o, seen[0], seen[-1] + 1)); home = P.home.get(m.get("par"))
            if seen[0] == 0 and home: q = x.lay.rects_for(0, len(str(m["n"])), o)[0]; self.numbers.append((QRectF(q.x - 2, o.y - ROW / 2, q.w + 4, ROW), home))
    def sentences(self): return dict(paragraphs=[g for S in self.pieces for g in S.content["paragraphs"]]) if self.leaf else dict(paragraphs=[])
    def letters(self):
        if self.chars is None:
            self.chars, line = [], 0
            for x, o, a, z in [*getattr(self, "body", []), *((x, o, a, z - 1) for x, o, a, z in getattr(self, "side", []))]:
                for k in range(a, z + 1):
                    for c in x.lay.char_boxes(k, o):
                        r = c.rect; t = x.said[c.char_index] if c.char_index < x.n else ""
                        if t: self.chars.append(((r.x, r.y, r.x + r.w, r.y + r.h), (r.x, r.y), t, line))
                    line += 2
        return self.chars
    # the picture
    def render_page(self):
        self.sharp.stop(); self.setBackgroundBrush(night.colour("#fff", night.PAPER)); self.strip.update()
        if not self.leaf: return
        if self.viewport().width() < 1: self.sizes = None; return  # it has not got its place yet: drawn when it has
        d = self.devicePixelRatioF(); z = self.transform().m11() * d; I = QPixmap(round(self.viewport().width() * d), round(self.viewport().height() * d)); I.fill(night.colour("#fff", night.PAPER)); p = QPainter(I)
        def put(lay, o, x0, y0, x1, y1):
            """Only this part of what is set, at its place on the screen"""
            a, b = int(x0 * z), int(y0 * z); w, h = int(x1 * z) - a + 1, int(y1 * z) - b + 1
            if w < 1 or h < 1: return
            W, H, data = lay.render(ts.Size(w / z, h / z), ts.Point(o.x - a / z, o.y - b / z), 72 * z, ts.Color(255, 255, 255, 0)); p.drawImage(QPointF(a, b), night.letters(data, W, H))
        for x, o, a, k in self.body:
            if not isinstance(x, tate.Picture): continue
            wide = len(x.lay) * PITCH; r = QRectF((o.x + PITCH / 2 - (wide + x.w) / 2) * z, self.y0 * z, x.w * z, x.h * z); p.setRenderHint(QPainter.SmoothPixmapTransform); p.setOpacity(.85 if night.on else 1); p.drawImage(r, x.image(round(x.w * z))); p.setOpacity(1)
        for x, o, a, k in self.body: isinstance(x, tate.Picture) or put(x.lay, o, o.x - k * PITCH - EM * .7, self.y0 - EM, o.x - a * PITCH + EM * 1.18, self.y0 + self.high + EM)
        for lay, x, y, long in self.signs: put(lay, ts.Point(x, y), x - EM * .3, y, x + EM * .3, y + long)
        f = QFont("Palatino Linotype"); f.setPixelSize(max(1, round(EM * .75 * z))); p.setFont(f); p.setPen(night.colour("#444", "#a09d97"))
        for x, t in self.feet.items(): p.drawText(QRectF((x - EM * 4) * z, (self.y0 + self.high + EM * .35) * z, EM * 8 * z, EM * 1.2 * z), Qt.AlignHCenter | Qt.AlignTop, t)
        if self.cut is not None: p.setPen(QPen(night.colour("#aaa", "#555"), max(1, round(d)))); x = round(self.cut * z); p.drawLine(x, round(self.y0 * z), x, round((self.y0 + self.high) * z))
        p.end(); self.pic.setPixmap(I); self.pic.setScale(1 / z); self.pic.setZValue(-1); self.draw_notes(); self.mark(self.marked); self.speak(self.voice)
    def draw_notes(self):
        """All the notes of the screen on one long picture, of which a part is shown"""
        s, z = self.leaf, self.transform().m11() * self.devicePixelRatioF(); self.all = None
        if s.notes:
            w, h = int((self.room + NOTE * 1.5) * z), int((s.long + ROW) * z); self.all = QPixmap(w, h); self.all.fill(night.colour("#fff", night.PAPER)); p = QPainter(self.all)
            for x, y, m in s.notes: t = int(y * z); W, H, data = x.lay.render(ts.Size(w / z, (len(x.lay) + .3) * ROW), ts.Point(4, ROW * .5 + y - t / z), 72 * z, ts.Color(255, 255, 255, 0)); p.drawImage(QPointF(0, t), night.letters(data, W, H))
            p.end()
        self.show_notes()
    def show_notes(self):
        """Only whole lines"""
        self.beside.setVisible(bool(self.all and self.side))
        if not self.beside.isVisible(): return
        z = self.transform().m11() * self.devicePixelRatioF(); (_, a, k, _), (_, b, _, q) = self.side[0], self.side[-1]; top, end = a.y + (k - .5) * ROW, b.y + (q - .5) * ROW; t = round((top - self.y0 + self.low) * z); self.beside.setPixmap(self.all.copy(0, t, self.all.width(), round((end - top) * z))); self.beside.setScale(1 / z); self.beside.setPos(round((self.x0 - 4) * z) / z, round(top * z) / z)
    # news
    def news(self, ids=None):
        """New translations, or (None) everything may read otherwise"""
        if not self.plan: return
        self.plan.forget(ids); K = None if ids is None else {self.plan.piece.get(i) for i in ids}
        for key in [key for key in self.sets.all if K is None or key[0] in K]: del self.sets.all[key]
        if self.leaf and (K is None or any(k in K for k in range(self.leaf.start[0], (self.leaf.end or (len(self.plan.starts),))[0] + 1))): self.trail.clear(); self.soon.start()
    def renew(self, now=False):
        if not now and (self.start is not None or self.range): return self.soon.start(300)  # words are just being chosen
        if self.plan and self.here and self.room: self.show_at(self.here)
    def again(self): self.news(); self.soon.stop(); self.renew(True)
    def zoom(self, k, now=False): now and self.render_page()
    # the mouse and the keys
    def nearest(self, p, among=None):
        L = self.letters(); among = range(len(L)) if among is None else among; x, y = p.x(), p.y(); side = self.cut is not None and x < self.cut
        def far(k):
            a, b, c, d = L[k][0]; notes = self.cut is not None and c < self.cut; across, along = max(a - x, x - c, 0), max(b - y, y - d, 0); return (notes != side, *((along * 20 + across,) if notes else (across * 20 + along,)))
        return min(among, key=far) if L and among else None
    def beyond(self, pos): return 0
    def rule(self, r): a, b, c, d = r; return (c, b, c, d) if self.cut is None or a > self.cut else (a, d, c, d)  # beside the words where they run downwards
    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier: return self.zoomed.emit(1.0015 ** e.angleDelta().y())
        if self.bar.isVisibleTo(self) and self.cut is not None and self.mapToScene(e.position().toPoint()).x() < self.cut: self.bar.setValue(self.bar.value() - round(e.angleDelta().y() / 120 * 1.5 * ROW * self.transform().m11())); return e.accept()
        d, now = e.angleDelta().y(), time.monotonic(); s, t = self.rolled; e.accept()
        if now < self.rest: return  # a wheel that is still running does not turn a second time
        s = d + (s if now - t < 1 and s * d > 0 else 0)
        if abs(s) >= TURN: self.go(1 if s < 0 else -1); s = 0; self.rest = now + REST
        self.rolled = s, now
    def keyPressEvent(self, e):
        """The text runs to the left, so the arrow to the left goes on"""
        k, back = e.key(), bool(e.modifiers() & Qt.ShiftModifier)
        if k in (Qt.Key_Return, Qt.Key_Enter): super().keyPressEvent(e)
        elif k in (Qt.Key_Left, Qt.Key_Down, Qt.Key_Right, Qt.Key_Up): self.go(1 if k in (Qt.Key_Left, Qt.Key_Down) else -1)
        elif k == Qt.Key_Space: self.go(-1 if back else 1)
        else: QGraphicsView.keyPressEvent(self, e)
