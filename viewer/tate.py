"""Vertical setting: the paragraphs of a piece -> lines. The setting itself (where a line may end, the room around 、and 「, the words above a word, the dots) is done by jtypeset; here it is only told what stands in a paragraph.
EM is the size of a letter in the units of the scene; the picture is made as large as it is wanted."""
import math, os, re
import night, picture
from PySide6.QtGui import QImage
try: import jtypeset as ts
except ImportError: ts = None  # it is not signed, and Smart App Control may stop it: then 通読 is written across
HERE = os.path.dirname(os.path.abspath(__file__)); EM = 18.0; PITCH = EM * 1.8; NOTE = EM * .68; ROW = NOTE * 1.5  # a letter, from line to line; the same of the notes
DOWN, ACROSS = (ts.WritingMode.VERTICAL_RL, ts.WritingMode.HORIZONTAL_TB) if ts else (None, None)
UPRIGHT = str.maketrans("0123456789", "０１２３４５６７８９"); JAPANESE = re.compile(r"[ぁ-んァ-ヶ一-龥、。「」『』]")
RUNS = re.compile(r"([0-9]+(?:[-–,.][0-9]+)*|[^\W\d_\u3000-\u9fff\uf900-\uffef(]?[(]?(?:(?![\u2014\u2015\u2025\u2026])[\x21-\x2f\x3a-\u2fff])(?:(?![\u2014\u2015\u2025\u2026])[\x20-\x2f\x3a-\u2fff])*(?<! )|[\x21-\x2f\x3a-\x7e])")  # figures; foreign words with the blanks between them
LAST = re.compile(r"[ぁ-んァ-ヶー一-龥]{2}[、。」』）\u3000 ]*$"); ASKED = re.compile(r"[？！?!]$"); AGAIN = re.compile(r"[ぁ-んァ-ヶ一-龥「『（]")
PAIR = re.compile(r"[、。，．」』）〕］｝〉》】](?=[「『（〔［｛〈《【])")

_fonts = None
def fonts():
    """The Japanese typeface comes along with 余師 (viewer/fonts); it is not put into Windows. Read as bytes: jtypeset cannot open a path with Japanese letters in it"""
    global _fonts
    if _fonts is None:
        _fonts = ts.FontSet(); W = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
        for key, f in (("ja", os.path.join(HERE, "fonts", "GenEiKoburiMin6-R.ttf")), ("yu", os.path.join(W, "yumin.ttf")), ("la", os.path.join(W, "pala.ttf")), ("la-i", os.path.join(W, "palai.ttf")), ("la-b", os.path.join(W, "palab.ttf"))):
            if os.path.exists(f):
                with open(f, "rb") as x: _fonts.load_bytes(key, x.read())
    return _fonts
def ink(pale=False): return ts.Color(*[(150, 146, 139) if night.on else (120, 120, 120), (210, 206, 198) if night.on else (17, 17, 17)][not pale])
def style(size, foreign=False, italic=False, bold=False, pale=False):
    s = ts.TextStyle((["la-i"] if italic else ["la-b"] if bold else ["la"]) * foreign + ["ja", "yu"] + ["la"] * (not foreign), size); s.fake_bold = bold and not foreign; s.fill = ts.Paint(ink(pale)); return s
def how(pitch, justify=True, first=0.0):
    p = ts.ParagraphStyle(); p.align = ts.Align.JUSTIFY if justify else ts.Align.START; p.first_line_indent = first; p.line_pitch = pitch
    s = p.spacing; s.hanging_punctuation = False; s.latin_gap = justify; p.spacing = s
    b = p.line_break; b.justify = justify; b.strategy = ts.LineBreakStrategy.KNUTH_PLASS; p.line_break = b; return p  # line by line it would take the room after 、 and 。 away nearly everywhere

class Rows(list):
    """The lines a picture takes the place of"""
    char_start = char_end = 0
    def rects_for(self, *a): return []
    def char_boxes(self, *a): return []

class Picture:
    """A picture among the lines. It takes whole lines, so the text after it stands where it would stand without it (JLREQ 4.5.3)"""
    n, spans, beside, turns, said, under = 0, (), (), (), (), 1  # under: so many lines after it stay with it
    def __init__(self, g, long, most): k = min(EM / 10, long / g["h"], most * PITCH / g["w"]); self.g, self.w, self.h = g, g["w"] * k, g["h"] * k; self.lay = Rows([Rows()] * max(1, math.ceil(self.w / PITCH - .01))); self.kept = None
    def image(self, wide):
        if not self.kept or self.kept[0] != wide: p = picture.drawn(self.g, wide); self.kept = wide, QImage(p.samples, p.width, p.height, p.stride, QImage.Format_RGB888).copy()
        return self.kept[1]

class Text:
    """One paragraph. Places in it are counted as jtypeset does (UTF-16); said: which letter of the sentence stands there, for what is copied and looked up"""
    def __init__(self, down, size, style_, bold=False): self.down, self.size, self.bold, self.pale = down, size, bold, False; self.p = ts.Paragraph(); self.p.style = style_; self.said, self.shown = [], []; self.spans, self.beside, self.turns = [], [], []; self.lay = None; self.held = []
    n = property(lambda self: len(self.said))
    def add(self, t, foreign=False, italic=False, said=None):
        a = self.n
        self.p.add_run(t, style(self.size, foreign, italic, self.bold, self.pale), True)
        for c, d in zip(t, said or t): k = 1 + (ord(c) > 0xffff); self.shown += [c] * k; self.said += [d] + [""] * (k - 1)
        for m in re.finditer(r"»\w", t) if foreign else (): self.note(ts.Annotation.ruby(a + m.start(), a + m.end(), "\u3000", ts.RubyMode.GROUP))  # » opens in German, but a line would end with it: held together by nothing above it
        return a, self.n
    def note(self, x): self.p.annotate(x); self.held.append((x.start, x.end))
    def japanese(self, t, italic=False, bare=True):
        """-> where it stands, and the parts of it that are not foreign. Two figures stand beside each other, one or up to four upright, anything longer lies on its side"""
        a, own = self.n, []
        for x in RUNS.split(t):
            if not x: continue
            if x[0].isascii() and x[0].isdigit():
                if self.down and len(x) == 2 and x.isdigit(): i, j = self.add(x); self.note(ts.Annotation.tate_chu_yoko(i, j)); own.append((i, j))
                elif self.down and x.isdigit() and len(x) < 5:
                    own.append(self.add(x.translate(UPRIGHT), said=x))
                    if bare and len(x) > 1: self.note(ts.Annotation.ruby(*own[-1], "\u3000", ts.RubyMode.GROUP))  # nothing above it, but 1992 is not divided at the end of a line
                else: self.add(x, True)
            elif RUNS.fullmatch(x): self.add(x, True, italic)
            else: own.append(self.add(x))
        return a, self.n, own
    def above(self, a, b, t, lies, off=0.0):
        """Small words beside a word; far longer than it they follow in brackets"""
        base, small = self.wide(a, b), wide(t, lies) * .5
        if small > base + 7 or small > 16: self.add("（"); self.add(t, True) if lies else self.japanese(t); self.add("）"); return
        if small < base - (.3 if lies else 1): k = int((base - small) / (wide("\u00a0") if lies else 1.0)); t = (x := ("\u00a0" if lies else "\u3000") * k) + t + x  # in the middle, not drawn apart; the blanks are half as large as the letters, and there are as many on either side
        r = ts.Annotation.ruby(a, b, t, ts.RubyMode.GROUP); r.offset = off; self.note(r)
    def wide(self, a, b): return wide("".join(self.shown[a:b]), not JAPANESE.search("".join(self.shown[a:b])))
    def dots(self, own):
        for a, b in own:
            for m in re.finditer(r"[^\W_]+|[ー々]+", "".join(c or "\u3000" for c in self.shown[a:b])): self.note(ts.Annotation.emphasis(a + m.start(), a + m.end(), ts.EmphasisMark.SESAME, scale=.36))
    def part(self, p, small):
        """A part of a sentence, as pages.py gives it"""
        if isinstance(p, str): return self.japanese(p) if JAPANESE.search(p) else self.add(p, True)
        t, over, kind = (list(p) + ["", ""])[:3]
        if kind == "em": self.dots(self.japanese(t, True, False)[2])
        elif kind.startswith("gloss"):
            a, b, own = self.japanese(over, kind == "gloss-em", False)
            if kind == "gloss-em": self.dots(own)
            if b > a: self.above(a, b, t, True, self.size * .32 if kind == "gloss-em" else 0.0)
        elif kind in ("italic", "spaced"): self.add(t, True, True)
        elif t:
            a, b = self.add(t, True, kind == "kept-em")
            if over and small and kind != "ref": self.above(a, b, over, False)
    def sentence(self, s, small, marks):
        a = self.n; self.pale = s["state"] == "raw"
        for p in s["parts"]: self.add(p, True) if isinstance(p, str) and s["state"] in ("raw", "ref") else self.part(p, small)
        z = self.n; self.pale = False
        if self.down:
            if s.get("turn"): self.turns.append((a, s["turn"]))
            L = [("sign", marks[k], None) for k in ("doubt", "warn") if s[k]] + [("note", str(m["n"]), m) for m in s["notes"]] + [("again", str(n), s["id"]) for n in s["numbers"]]
            if L:
                k = z - 1
                while k > a and (self.shown[k] in ("", "。", "、", " ")): k -= 1
                if k < a: self.add("\u3000"); k = a; z = self.n
                self.beside.append((k, L))
        else:
            for k in ("doubt", "warn"):
                if s[k]: self.pale = True; self.add(marks[k]); self.pale = False
        if s["id"]: self.spans.append((a, z, s["id"]))
        if s["state"] in ("raw", "ref"): self.add(" ", True)
    def set(self, long):
        t = "".join(c or "\u3000" for c in self.shown)
        for m in PAIR.finditer(t) if self.down else (): self.note(ts.Annotation.jidori(m.start(), m.start() + 2, 1.5))  # half a letter of room between them (JLREQ), which jtypeset leaves out
        lay = lambda: ts.layout_paragraph(fonts(), self.p, DOWN if self.down else ACROSS, default_length=long); self.lay = lay()
        if self.down and len(self.lay) > 1 and (m := LAST.search(t)) and m.start() + 1 >= self.lay[len(self.lay) - 1].char_start > m.start() and not any(a < m.start() + 2 and b > m.start() for a, b in self.held): self.note(ts.Annotation.ruby(m.start(), m.start() + 2, "\u3000", ts.RubyMode.GROUP)); self.lay = lay()  # a single letter does not stand alone in the last line (JLREQ 3.5.4)
        return self
    def line_of(self, j): return next((k for k in range(len(self.lay)) if j < self.lay[k].char_end), len(self.lay) - 1)

_wide = {}
def wide(t, foreign=True):
    """How long it is, in letters"""
    if (t, foreign) not in _wide:
        if len(_wide) > 20000: _wide.clear()
        _wide[t, foreign] = ts.measure_text(fonts(), t, style(100, True), ACROSS).advance / 100 if foreign else float(len(t))
    return _wide[t, foreign]
_small = {}
def small(kind, t):
    """A sign or the number of a note, half as large, running downwards: （57） -> (its setting, how long it is)"""
    key = kind, t, night.on
    if key not in _small:
        x = Text(True, EM * .5, how(EM)); x.pale = kind == "sign"
        if kind == "sign": x.add(t)
        else:
            x.add("（"); a, b = x.add(t); x.add("）")
            if b - a > 1: x.note(ts.Annotation.tate_chu_yoko(a, b))
        x.lay = ts.layout_paragraph(fonts(), x.p, DOWN, default_length=EM * 9); _small[key] = x.lay, max(c.inline_end for c in x.lay.char_boxes(0))
    return _small[key]

HEAD, SIZE = ((2, 1), (1, 1), (1, 0)), (1.3, 1.15, 1.0)  # chapter, section and below: empty lines before and after, how large (JLREQ 4.1.3, 4.1.6); a heading stands nearer to what it is over
SMALL, HANG = .88, 1  # lists of books and notes are a little smaller, and their second line begins lower (JLREQ 4.2.4)

class Set:
    """A piece, set with so many letters in a line. lines: [(paragraph, its line)], None: an empty one"""
    def __init__(self, content, letters, marks, room, most=9):
        self.content, self.lines, self.first, self.notes, self.beside, self.room = content, [], {}, {}, {}, room; self.marks = marks; self.sides = {}; self.inset = {}; self.head = set()
        for g in content["paragraphs"]:
            kind = g["kind"]; head = kind == "heading"; before, after = HEAD[g["rank"]] if head else (int(g["gap"]), 0)
            if g["after"] is None or head and g["after"] == "heading" and not self.lines: before = 0
            full = len(self.lines)
            while full and not self.lines[full - 1]: full -= 1
            self.lines += [None] * (before - len(self.lines) + full)  # those after a heading count too
            if kind == "picture": x = Picture(g, letters * EM, most); self.inset[x] = 0
            else: x = self.paragraph(g, kind, letters)
            if kind == "figure" and self.lines and self.lines[-1] and isinstance(self.lines[-1][0], Picture): self.lines[-1][0].under = min(5, len(x.lay))
            at = len(self.lines); self.lines += [(x, k) for k in range(len(x.lay))]
            if head: self.head |= set(range(at, len(self.lines))); self.lines += [None] * after
            for a, z, i in x.spans: self.first[i] = x, a, at
            for k, L in x.beside:
                l = at + x.line_of(k); self.beside.setdefault(l, []).append((k, L))
                for what, t, m in L:
                    if what == "note": self.notes.setdefault(l, []).append(m); self.first.update({y["id"]: (x, k, at) for y in m["sentences"]})
        self.lines = self.lines or [None]
    def paragraph(self, g, kind, letters):
        head = kind == "heading"; raw = all(s["state"] in ("raw", "ref") for s in g["sentences"]); room = letters > 12; hang = HANG * room if kind in ("literature", "note") else 0
        inset = (3 + g["rank"] if head else 1 if hang else 2 if kind in ("quote", "list", "figure") else 0) * room; size = EM * (SIZE[g["rank"]] if head else SMALL if kind in ("literature", "note", "figure") else 1); close = set()
        while True:  # where a line ends with ？ there is no room after it: the next one would begin with it
            p = how(PITCH, not head and not raw, 1.0 if g["indent"] else 0.0); p.hanging_indent = float(hang); x = Text(True, size, p, head); gaps = []
            if g["n"] is not None: x.japanese(str(g["n"])); x.add("\u3000")
            for k, s in enumerate(g["sentences"]):
                x.sentence(s, self.content["small"], self.marks); t = "".join(x.shown[-1:]); y = g["sentences"][k + 1:k + 2]
                if s["state"] not in ("raw", "ref") and ASKED.search(t) and y and y[0]["state"] not in ("raw", "ref") and y[0]["parts"] and AGAIN.match((lambda p: p if isinstance(p, str) else (p[1] or p[0]))(y[0]["parts"][0])):
                    if k not in close: gaps.append((x.n, k)); x.add("\u3000")
            if not x.n: x.add("\u3000")
            x.set((letters - inset) * EM); starts = {l.char_start for l in (x.lay[j] for j in range(len(x.lay)))}; bad = {k for a, k in gaps if a in starts}
            if not bad: break
            close |= bad
        self.inset[x] = inset * EM; return x
    def line(self, i, j=0):
        """The line in which this letter of a sentence stands"""
        x, a, at = self.first[i]; return at + x.line_of(a + j)
    def begins(self, l):
        """-> the sentence with which a line begins, and which of its letters that is"""
        for x, k in filter(None, self.lines[l:]):
            c = x.lay[k].char_start; z = x.lay[k].char_end; i = next(((i, max(0, c - a)) for a, b, i in x.spans if b > c and a < z), None)
            if i: return i
    def side(self, m):
        """A note, set across: beside the text at its left"""
        if m["k"] not in self.sides:
            x = Text(False, NOTE, how(ROW, False)); x.bold = True; x.add(str(m["n"])); x.bold = False; x.add("\u3000")
            for s in m["sentences"]: x.sentence(s, self.content["small"], self.marks)
            if m["label"] is not None: x.pale = True; x.japanese(f"〔{m['label']}〕"); x.pale = False
            self.sides[m["k"]] = x.set(self.room)
        return self.sides[m["k"]]
