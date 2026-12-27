"""How the left side of an EPUB is set: the rules of English and of German books, which are not those of Japanese ones.

Both: lines of 60-70 letters, even on both sides, with words divided where that saves wide gaps; two letters stay, three go over, at most three such lines in a row;
a paragraph begins 1em further in (about 4 mm), the first one after a heading does not; the gap after a full stop is that of any other; headings are not divided;
a dash between two spaces, and the points of an ellipsis, do not begin a line; what belongs together is not torn apart (p. 12, § 5, J. L. Austin); in the notes the number stands on the line.
English: names are not divided; "1." before a note, whose first line is further in. German: "z. B." with a narrow gap; "1" before a note, whose lines hang from it.
After Bringhurst (The Elements of Typographic Style), Willberg/Forssman as given in "typokurz", and the Chicago Manual for the numbers of notes.
What the words of a language are divided by comes from Typst, which sets the other side; without it (python epub.py) words stay whole."""
import json, os, re, struct
from bisect import bisect_right
import pymupdf

ITALIC, BOLD, RAISED, BREAK, TIE, THIN = 1, 2, 4, 8, 16, 32
WORD = re.compile(r"[^\W\d_]+")

# ---------- letters ----------

def kerning(path):
    """{(glyph, glyph): how much closer, in parts of the size}; the older table of a TrueType file"""
    try:
        f = open(path, "rb").read(); at = {f[12 + 16 * i:16 + 16 * i]: struct.unpack(">L", f[20 + 16 * i:24 + 16 * i])[0] for i in range(struct.unpack(">H", f[4:6])[0])}
        em, = struct.unpack(">H", f[at[b"head"] + 18:at[b"head"] + 20]); p = at[b"kern"]; kind, n = struct.unpack(">HH", f[p + 8:p + 12])
        return {(a, b): v / em for a, b, v in struct.iter_unpack(">HHh", f[p + 18:p + 18 + 6 * n])} if kind == 1 else {}
    except (OSError, KeyError, struct.error, IndexError): return {}

class Fonts:
    """Upright, italic, bold, both; and one that has every other letter"""
    def __init__(self):
        there = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", n + ".ttf") for n in ("pala", "palai", "palab", "palabi")]; own = all(map(os.path.exists, there))
        self.f = ([pymupdf.Font(fontfile=n) for n in there] if own else [pymupdf.Font(n) for n in ("tiro", "tiit", "tibo", "tibi")]) + [pymupdf.Font("cjk")]; self.near = [kerning(n) for n in there] if own else [{}] * 4; self.near.append({}); self.known, self.names = {}, ""
    def of(self, c, look):
        """-> which font, how wide, which of its glyphs"""
        k = c, look & 3
        if k not in self.known: n = ord(c); f = k[1] if self.f[k[1]].has_glyph(n) or c == " " else 4; self.known[k] = f, self.f[f].glyph_advance(n), self.f[f].has_glyph(n)
        return self.known[k]
    def kern(self, a, b):
        """a, b: [letter, look, ...]; how much nearer b stands to a than its width says"""
        f, _, g = self.of(a[0], a[1]); f2, _, g2 = self.of(b[0], b[1]); return self.near[f].get((g, g2), 0) if f == f2 and not (a[1] ^ b[1]) & RAISED else 0
    def into(self, pdf, page):
        if not self.names: self.names = "<<" + "".join(f"/F{k} {page.insert_font(fontname=f'F{k}', fontbuffer=f.buffer)} 0 R" for k, f in enumerate(self.f)) + ">>"
        return self.names
    def spell(self, pdf):
        """What every glyph means when words are taken from the page: one that serves for "-" and for a soft hyphen is "-" here"""
        for k, x in enumerate(re.findall(r"/F\d (\d+) 0 R", self.names)):
            means = {}
            for (c, _), (f, _, g) in self.known.items():
                if f == k and (g not in means or c < means[g]): means[g] = c
            kind, at = pdf.xref_get_key(int(x), "ToUnicode"); L = sorted(means.items())
            if kind != "xref" or not L: continue
            rows = "".join(f"{len(L[i:i + 100])} beginbfchar\n" + "".join(f"<{g:04x}><{c.encode('utf-16-be').hex()}>\n" for g, c in L[i:i + 100]) + "endbfchar\n" for i in range(0, len(L), 100))
            pdf.update_stream(int(at.split()[0]), ("/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n1 begincodespacerange\n<0000><ffff>\nendcodespacerange\n" + rows + "endcmap\nend\nend\n").encode())

# ---------- where words may be divided ----------

def divide(texts):
    """texts: {language: [text]} -> {language: {word: [places]}}, asked of Typst by letting it set every word in a column that is too narrow"""
    try: import typst
    except ImportError: return {}
    out = {}
    for lang, L in texts.items():
        words = sorted({w for t in L for w in WORD.findall(t) if len(w) > 4 and all(c < "\u0250" for c in w) and not w.isupper()}); out[lang] = {}
        if not words: continue
        page = '#set page(width: 200pt, height: 1500pt, margin: 2pt)\n#set text(size: 4pt, hyphenate: true, ligatures: false, lang: sys.inputs.lang)\n#set par(leading: 1pt, spacing: 1pt)\n#for w in json(bytes(sys.inputs.words)) { block(width: .1pt, w) }'
        try:
            with pymupdf.open(stream=typst.compile(page.encode(), sys_inputs=dict(lang=lang, words=json.dumps(words)))) as pdf: parts = iter([x.strip() for p in pdf for x in p.get_text().splitlines() if x.strip()])
        except Exception: continue
        for w in words:
            got, at = "", []
            while len(got) < len(w):
                x = next(parts, None)
                if x is None: break
                got += x.rstrip("\u00ad-\u2010"); at.append(len(got))
            if got != w: break  # out of step: the rest stays whole
            if at := [k for k in at if 2 <= k <= len(w) - 3]: out[lang][w] = at
    return out

NUMBERED = {"en": r"[Pp]p?|[Vv]ols?|[Nn]os?|[Cc]h(?:ap)?s?|[Ss]ecs?|[Ff]igs?|[Nn]n?|[Bb]k|[Pp]t|ll?|ca?|fol", "de": r"S|Bde?|Nr|Kap|Abs|Art|Anm|Abb|Tab|Sp|Aufl|H|Z|Bl|Fn|ca"}
TIES = {"en": [r"\b(?:Dr|Mr|Mrs|Ms|Prof|St)\. (?=[A-Z])", r"\b[A-Z]\. (?=[A-Z])", r"\b[a-z]\. (?=[a-z]\.)", r"\d (?=ff?\.)"],
        "de": [r"\b(?:Dr|Prof|Hr|Fr|St)\. (?=[A-ZÄÖÜ])", r"\d\. (?=(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|Jahrhundert|Jh|Aufl)\b)"]}
SLIM = [r"\b[^\W\d_]\. (?=[^\W\d_]{1,2}\.)", r"\d (?=ff?\.)"]  # German: z. B., u. a. O., J. L., S. 12 f.
ALL = [r"§§? ", r" (?=[–—](?:[ ,.;:]|$))", r" (?=(?:\. ?){2,}|…)", r"(?<=\.) (?=\.)"]

def tie(chars, lang):
    """Marks the spaces at which no line ends, and those that are narrow"""
    t = "".join(c[0] for c in chars)
    for look, L in ((TIE, ALL + TIES.get(lang, []) + ([rf"\b(?:{NUMBERED[lang]})\. (?=\d)"] if lang in NUMBERED else [])), (TIE | THIN, SLIM if lang == "de" else [])):
        for r in L:
            for m in re.finditer(r, t): k = t.index(" ", m.start()); chars[k][1] |= look

# ---------- lines ----------

def lines(chars, F, size, width, first, lead=0, parts=None, lang="", even=True, on=False):
    """chars: [letter, look, number in the block or None] -> [([(letter, look, number, x, wide)], how much wider its gaps are)]
    The whole paragraph is weighed at once, not one line after the other. parts: where words may be divided, as from divide(). on: it goes on, on the next page, so its last line is as wide as the others."""
    out = []; tie(chars, lang); a = 0; N = len(chars)
    for k in range(N + 1):
        if k == N or chars[k][1] & BREAK and chars[k][0] == " ":
            if k > a: out += _lines(chars[a:k], F, size, width, first if a == 0 else lead, lead, parts, lang, even, on and k == N)
            a = k + 1
    return out

def _lines(C, F, size, width, first, lead, parts, lang, even, on):
    N = len(C); wide = [0.0] * N; at = [0.0] * (N + 1); gaps = [0] * (N + 1); hyphen = F.of("-", 0)[1] * size
    for k, c in enumerate(C):
        v = F.of(c[0], c[1])[1] * (.68 if c[1] & RAISED else 1)
        if c[0] == " " and c[1] & THIN: v *= .6
        elif k + 1 < N and c[0] != " " and C[k + 1][0] != " ": v += F.kern(c, C[k + 1])
        wide[k] = v * size; at[k + 1] = at[k] + wide[k]; gaps[k + 1] = gaps[k] + (c[0] == " " and not c[1] & THIN)
    text = "".join(c[0] for c in C); room = lambda i: width - (lead if i else first)
    ends = []  # (end of the line, begin of the next, divided: by a hyphen of ours (True), or at one that is there (2))
    for k, c in enumerate(text):
        if c == " ":
            if k and not C[k][1] & TIE: ends.append((k, k + 1, 2 if text[k - 1] == "-" else False))
        elif k + 1 < N and text[k + 1] != " " and (c in "-–" and k and text[k - 1].isalpha() and text[k + 1].isalpha() or c == "—" or c == "/" and text[k + 1].isalnum() or ord(c) > 0x2e7f and text[k + 1] not in "、。，．」』）】〉》"): ends.append((k + 1, k + 1, 2 if c == "-" else False))
    def long(ends):
        """What is wider than a line may be broken anywhere"""
        more, a = [], 0
        for e, z, _ in ends + [(N, N, False)]:
            if at[e] - at[a] > width - max(first, lead):
                b = a
                for k in range(a + 1, e):
                    if at[k + 1] - at[b] > width - max(first, lead) - hyphen: more.append((k, k, False)); b = k
            a = z
        return sorted(ends + more) if more else ends
    ends = long(ends); done = _weigh(at, gaps, ends, N, room, size, hyphen, even)
    if even and done[1] and parts:
        for m in WORD.finditer(text):
            w = m[0]; a, z = m.span()
            if w not in parts or lang == "en" and w[0].isupper() or a and text[a - 1] in "-/.@_" or z < N and text[z] in "-/@_" or z + 1 < N and text[z] == "." and text[z + 1].isalpha(): continue
            ends += [(a + k, a + k, True) for k in parts[w]]
        done = _weigh(at, gaps, sorted(ends), N, room, size, hyphen, even)
    out = []
    for a, z, cut in done[0]:
        x, row = lead if a else first, []
        while z > a and text[z - 1] == " ": z -= 1
        n = gaps[z] - gaps[a]; free = width - x - (at[z] - at[a]) - hyphen * (cut is True); last = z == len(text.rstrip()) and not on; add = free / n if n and even and (not last or free < 0) and free / n < (.3 if z == N else .8) * size else 0
        for k in range(a, z): row.append((*C[k][:3], x, wide[k])); x += wide[k] + (add if text[k] == " " and not C[k][1] & THIN else 0)
        if cut is True: row.append(("-", C[z - 1][1], None, x, hyphen))
        out.append((row, add))
    return out

def _weigh(at, gaps, ends, N, room, size, hyphen, even):
    """-> ([(from, to, divided)], whether a line is so loose or so tight that dividing words is worth a try)"""
    space = .25 * size; starts, pos, where = [0], [0.0], [None]; best = [[(0.0, None, 0, False)] + [None] * 3]; ends = [*ends, (N, N, False)]  # best[start][lines divided in a row] = (cost, start before, its row, wide gaps so far)
    for e, z, cut in ends:
        last = e == N; full = at[e] + hyphen * (cut is True); tight = -.2 * space * even; new = [None] * 4; tried = 0; i = len(starts) - 1 if last else bisect_right(pos, full - room(1 if len(starts) > 1 else 0) + 6 * size) - 1; near = i < len(starts) - 1  # from the shortest line that could do to the longest
        if i < 0: i, near = len(starts) - 1, False
        while i >= 0 or near and min((x[0] for x in new if x), default=1e13) >= 1e12:
            if i < 0: i, near, tried = len(starts) - 1, False, 0  # nothing that could do: whatever there is
            s = starts[i]; free = room(s) - (full - at[s]); n = gaps[e] - gaps[s]
            if s >= e: i -= 1; continue
            if free < tight * n - .01 and tried: i = -1; continue
            tried += 1; poor = False
            if free < tight * n - .01: cost, poor = 1e12 * (1 - free), True
            elif not even: cost = 0 if last else (free / size) ** 2
            elif last: cost = 1500 if room(0) - free < 2 * size and s else 0
            else:
                r = free / (n * space * (.8 if free > 0 else .2)) if n else (0 if free < .5 * size else 9); r = min(abs(r), 9); cost = (10 + 100 * r ** 3) ** 2; poor = r > .9
            if cut is True: cost += 3000
            for k, was in enumerate(best[i]):
                if not was: continue
                j = k + 1 if cut else 0
                if j > 3: continue
                c = was[0] + cost + (12000 * k if cut else 0) + (20000 if last and k else 0)
                if new[j] is None or c < new[j][0]: new[j] = (c, i, k, was[3] or poor)
            i -= 1
        if last: break
        if any(new):
            if z == starts[-1]: continue
            starts.append(z); pos.append(at[z]); best.append(new); where.append((e, cut))
    k = min((j for j in range(4) if new[j]), key=lambda j: new[j][0]); node, end, poor, out = new[k], (N, False), new[k][3], []
    while node[1] is not None: out.append((starts[node[1]], *end)); i, k = node[1], node[2]; end = where[i]; node = best[i][k]
    return out[::-1], poor
