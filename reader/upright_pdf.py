"""Japanese set upright, in lines from top to bottom, the first at the right: such a PDF with letters in it (NDLOCR in Zotero puts them into a scan) -> doc.json as extract.py makes it, language "ja".
Nothing of it is translated. It is there to be read as text and written out as an EPUB, so little is asked for: the lines in their order, paragraphs, headings, notes, the printed page numbers.
More than extract.py says: s["turns"] = [[at which letter, "73"]] where a printed page begins, doc["upright"] = True."""
import collections, difflib, hashlib, json, os, pickle, re, statistics
import numpy as np
import pymupdf
import disk

KANA = re.compile("[ぁ-んァ-ヶ一-龥々]"); DIGIT = str.maketrans("０１２３４５６７８９", "0123456789"); KAN = {c: k for k, c in enumerate("〇一二三四五六七八九")}
NUM = r"[0-9０-９]{1,3}|[〇一二三四五六七八九十]{1,3}"; MARK = re.compile(rf"(?<![注註掲])(?<![注註掲][（(].[)）])(?<![注註掲][（(]..[)）])[（(〔＾︵\[](?:原?[注註])?\s*({NUM})[)）〕\]]"); HEAD = re.compile(rf"(?:[（(〔\[]\s*(?:原?[注註])?\s*({NUM})?[^）)〕\]]{{0,2}}[)）〕\]]|[注註]\s*({NUM})(?!\d)|(?:[*＊☆※]\s*)({NUM}))[\s　]*")
PLACE = "\ue000"  # here a note is called, its number unknown
NOTES = re.compile(r"[\W_]*(?:原|訳|脚|後)?[注註](?:釈|記|解)?[\W_]*"); END = "。！？"; CLOSE = "」』）)〕】〉》"; OPEN = "「『（(〔【〈《"
RANK = [re.compile(p) for p in (r"第\s*(?:[0-9０-９]+|[一二三四五六七八九十百ⅠⅡⅢⅣⅤIVX]+)\s*部", r"第\s*(?:[0-9０-９]+|[一二三四五六七八九十百ⅠⅡⅢⅣⅤIVX]+)\s*[章講]|序[章論]|終章|補[章論]", r"第\s*(?:[0-9０-９]+|[一二三四五六七八九十百]+)\s*節",
    r"(?:[0-9０-９]{1,2}|[一二三四五六七八九十]{1,3}|[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩIVX]{1,4})(?:[\s　.．、・]|(?=[^\W\d]))|はじめに|おわりに|まとめ|むすび|結[語び論]|序[言文]?$", rf"[（(](?:{NUM})[)）]")]
UPRIGHT = str.maketrans("︵︶︷︸︹︺︻︼︽︾︿﹀﹁﹂﹃﹄︱︙︑︒", "（）｛｝〔〕【】《》〈〉「」『』―…、。")  # forms that some fonts have for upright lines
mid = lambda b: (b[0] + b[2]) / 2

def number(t):
    """１２, 12, 十二, 一二 -> 12"""
    t = t.translate(DIGIT)
    if t.isascii(): return int(t) if t.isdigit() else None
    if "十" in t: a, b = t.split("十", 1); return (KAN.get(a, 1) if a else 1) * 10 + (KAN.get(b, 0) if b else 0)
    return int("".join(str(KAN[c]) for c in t)) if t and all(c in KAN for c in t) else None

def version():
    """Of this way of reading: what was read in another one is read again"""
    with open(__file__, "rb") as f: return hashlib.sha256(f.read()).hexdigest()

def stands(doc):
    """Is this one of them? Asked of some pages only"""
    n = len(doc); up = all_ = 0
    for k in sorted({round(n * q) for q in (.15, .3, .45, .6, .75)} & set(range(n)) or {0}):
        for b in doc[k].get_text("dict", flags=0)["blocks"]:
            for l in b.get("lines", []): t = len(KANA.findall("".join(s["text"] for s in l["spans"]))); all_ += t; up += t if abs(l["dir"][doc[k].rotation % 180 == 0]) > .9 else 0
    return all_ > 100 and up > .6 * all_

class Column:
    """One line of print. L: [(letter, y0, y1)], box, step: how far it is from letter to letter"""
    def __init__(self, L, x0, x1, x):
        self.L, self.x0, self.x1, self.x = L, x0, x1, x; self.measure()
    def measure(self):
        self.y0, self.y1 = min(l[1] for l in self.L), max(l[2] for l in self.L); self.text = "".join(l[0] for l in self.L); J = [b[1] - a[1] for a, b in zip(self.L, self.L[1:]) if KANA.match(a[0]) and b[1] > a[1]]
        self.step = statistics.median(J) if len(J) > 2 or J and len(J) >= len(self.L) - 2 else None  # None: another language

def tiers(runs, R, em):
    """{half: y}: where a page is set in two tiers, the empty strip between them. For a spread each half of its own (0: the right one)"""
    out = {}
    for k in (0, 1) if R.width > 1.1 * R.height else (0,):
        C = [r for r in runs if len(r[0]) > 5 and (R.width <= 1.1 * R.height or (r[1] < R.width / 2) == bool(k))]; best = None
        if len(C) < 14: continue
        Y = np.array([(a, a + min(z - a, em)) for r in C for _, a, z in r[0]]); far = [(r[0][0][1], r[0][-1][1] + em) for r in C]
        for y in np.arange(.3 * R.height, .72 * R.height, 1.5):
            over = ((Y[:, 0] < y + .4 * em) & (Y[:, 1] > y - .4 * em)).sum(); high = ((Y[:, 1] <= y)).sum(); low = (Y[:, 0] >= y).sum()
            if over <= .17 * len(C) and min(high, low) > .2 * len(Y) and (best is None or over < best[0]): best = over, y
        if best: out[k] = best[1]
    return out

def split(r, cuts, em, R):
    """A line that runs on over the strip between two tiers -> its two parts, but not a title that is set across both"""
    y = cuts.get(int(R.width > 1.1 * R.height and r[1] < R.width / 2)); L = r[0]
    k = next((k for k in range(1, len(L)) if y and L[k - 1][1] + .5 * em <= y <= L[k][1] + .5 * em and L[k][1] - L[k - 1][1] > 1.7 * em), None) if L[-1][1] - L[0][1] < 1.3 * em * len(L) else None; return [L[:k], L[k:]] if k else [L]

def columns(page):
    """-> ([Column], [(box, text)] what is set across)"""
    runs, across = [], []; turn = page.rotation_matrix; was = 0
    for b in page.get_text("rawdict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)["blocks"]:
        for l in b.get("lines", []):
            up = abs(l["dir"][page.rotation % 180 == 0]) > .9
            for s in l["spans"]:
                C = [(c["c"].translate(UPRIGHT), pymupdf.Rect(c["bbox"]) * turn if page.rotation else c["bbox"]) for c in s["chars"]]
                if not C: continue
                if not up: across.append(((min(c[1][0] for c in C), min(c[1][1] for c in C), max(c[1][2] for c in C), max(c[1][3] for c in C)), "".join(c[0] for c in C), (runs[-1], runs[-1][0][-1]) if runs else None)); continue
                for t, q in C:
                    x = mid(q); r = runs[-1] if runs else None
                    on = r and abs(s["size"] - was) < .1 * was and abs(q[1] - r[0][-1][2]) < .5 * s["size"]; was = s["size"]  # the next letter of the same line: one of another language has a box that stands a little aside
                    if r and abs(x - r[1]) < (.7 if on else .3) * s["size"] and r[0][-1][1] - .3 * s["size"] <= q[1] < r[0][-1][2] + 2.2 * s["size"]: r[0].append((t, q[1], q[3])); r[1] = r[1] + (x - r[1]) / len(r[0]); r[2], r[3] = min(r[2], q[0]), max(r[3], q[2])
                    elif t.strip(): runs.append([[(t, q[1], q[3])], x, q[0], q[2]])
    # figures and brackets set across inside a line belong to it
    left, behind = [], {}
    for q, t, at in across:
        if at and 0 < len(t.strip()) <= 4 and abs(mid(q) - at[0][1]) < 6:  # it follows this letter in the PDF, whose order is right more often than the boxes are
            r, l = at; l = behind.get(id(l), l); k = next(k for k, x in enumerate(r[0]) if x is l); z = r[0][k + 1][1] if k + 1 < len(r[0]) else l[1] + (q[3] - q[1])
            if abs(q[1] - at[1][1]) < 1.3 * (q[3] - q[1]) * (1 + len(t.strip()) / 4) and l[1] < z: t = t.strip(); new = [(c, l[1] + (z - l[1]) * (i + 1) / (len(t) + 1), z) for i, c in enumerate(t)]; r[0][k + 1:k + 1] = new; behind[id(at[1])] = new[-1]; continue
        r = min((r for r in runs if abs(mid(q) - r[1]) < 6 and r[0][0][1] - (12 if len(t.strip()) < 3 else 2) < q[1] and q[3] < r[0][-1][2] + 3), key=lambda r: abs(mid(q) - r[1]), default=None) if len(t.strip()) <= 4 and t.strip() else None
        if r is None: left.append((q, t)) if t.strip() else None; continue
        h = q[3] - q[1]; k = next((k for k, l in enumerate(r[0]) if l[1] + min(l[2] - l[1], 12) / 2 > (q[1] + q[3]) / 2 + .5), len(r[0])); r[0][k:k] = [(c, q[1] + h * .1 * i, q[3]) for i, c in enumerate(t.strip())]
    out = []; J = [b[1] - a[1] for L, *_ in runs if len(L) > 8 for a, b in zip(L, L[1:]) if KANA.match(a[0]) and b[1] > a[1]]; em = statistics.median(J) if J else 9
    R = page.rect; cuts = tiers(runs, R, em); runs = [[part, *r[1:]] for r in runs for part in split(r, cuts, em, page.rect)]
    for r in runs:
        while len(r[0]) > 1 and not r[0][-1][0].strip(): r[0].pop()
    whole = []
    for r in sorted(runs, key=lambda r: -len(r[0])):  # what a scan gives in pieces: brackets and words of another language stand a little beside the line they are in
        L = r[0]; a, z = L[0][1], L[-1][1] + min(L[-1][2] - L[-1][1], em)
        def room(w):
            """Does it stand in a gap of this line, or close to an end of it?"""
            if abs(w[1] - r[1]) > (.55 if len(L) < 4 or L[0][0].isascii() else .3) * em or cuts and (half := int(R.width > 1.1 * R.height and r[1] < R.width / 2)) in cuts and (w[0][0][1] < cuts[half]) != (a < cuts[half]): return False
            up = max((min(l[2], l[1] + em) for l in w[0] if l[1] < a), default=None); down = min((l[1] for l in w[0] if l[1] >= a), default=None)
            return (up is None or up < a + .5 * em) and (down is None or down > z - .5 * em) and min(a - up if up is not None else 1e9, down - z if down is not None else 1e9) < 2.1 * em
        w = min((w for w in whole if room(w)), key=lambda w: abs(w[1] - r[1]), default=None)
        if w: w[0][:] = sorted(w[0] + L, key=lambda l: l[1]); w[2], w[3] = (min(w[2], r[2]), max(w[3], r[3])) if len(L) > 3 else w[2:]
        else: whole.append([list(L), *r[1:]])
    for r in whole:  # some fonts give their small signs wrongly: 0 for the dots beside a word, brackets only for the number of a note
        t = "".join(l[0] for l in r[0]).strip()
        if re.fullmatch("[0・]{2,}|[・﹅﹆●]", t): r[0] = []
        elif re.fullmatch(r"[（）()]\d?[（）()]{1,3}", t): r[0] = [(PLACE, *r[0][-1][1:])]
    whole = [r for r in whole if r[0]]; signs = [r for r in whole if len(r[0]) < 8 and (r[0][0][0] == PLACE or MARK.fullmatch("".join(l[0] for l in r[0]).strip()))]; whole = [r for r in whole if not any(r is o for o in signs)]
    for L, x, x0, x1 in signs:  # the number of a note beside its word, at the right
        z = L[-1][1] + min(L[-1][2] - L[-1][1], em); w = min((w for w in whole if len(w[0]) > 2 and abs(x - w[1]) < .9 * em and -.6 * em < w[0][0][1] - z < 2.5 * em), key=lambda w: abs(x - w[1]), default=None)
        if w: w[0][:0] = L; continue  # it stands before the line, as the number of a section or of the note itself
        w = min((w for w in whole if len(w[0]) > 3 and .2 * em < x - w[1] < 1.25 * em and w[0][0][1] < z and L[0][1] < w[0][-1][2] + 2 * em), key=lambda w: abs(x - w[1] - .6 * em), default=None)
        if w: k = min(range(len(w[0])), key=lambda k: abs(w[0][k][1] + em - z)) + 1; w[0][k:k] = [(t, w[0][k - 1][1] + .01 * i, w[0][k - 1][2]) for i, (t, *_) in enumerate(L, 1)]
        else: whole.append([L, x, x0, x1])
    for L, x, x0, x1 in sorted(whole, key=lambda r: (-round(r[1]), r[0][0][1])):
        y1 = [min(a[2], b[1]) if b[1] > a[1] else a[2] for a, b in zip(L, L[1:])] + [min(L[-1][2], L[-1][1] + 1.1 * em)]; out.append(Column([(t, a, z) for (t, a, _), z in zip(L, y1)], x0, x1, x))
    return out, left, cuts

def leaves(page, C, cuts):
    """The parts of a sheet in the order they are read: of a spread the right page first, of a page in tiers the upper first -> [[leaf, [Column]]]; within a part the lines from the right"""
    W = page.rect.width; wide = W > 1.1 * page.rect.height; out = []
    for k in range(1 + wide):
        D = sorted((c for c in C if not wide or (c.x < W / 2) == bool(k)), key=lambda c: (-c.x, c.y0)); y = cuts.get(k)
        out += [[k, [c for c in D if (c.y0 + c.y1) / 2 < y or c.y0 < y - 60 and c.y1 > y + 30]], [k, [c for c in D if not ((c.y0 + c.y1) / 2 < y or c.y0 < y - 60 and c.y1 > y + 30)]]] if y else [[k, D]]
    return [p for p in out if p[1]] or [[0, []]]

def numbers(P):
    """The printed page number of every leaf: read where it can be, counted on where not. P: [[(leaf, candidates)] of a sheet]"""
    flat = [(n, k, c) for n, S in enumerate(P) for k, c in S]; out = {}
    if not any(c for *_, c in flat): return out
    where = collections.defaultdict(list); [where[v - i].append(i) for i, (_, _, c) in enumerate(flat) for v in set(c)]
    worth = {d: len(w) * ((w[-1] - w[0] + 1) / len(flat)) ** .5 for d, w in where.items()}; best = max(worth.values())  # other small numbers agree by chance over a few pages only
    good = [d for d in sorted(worth, key=worth.get, reverse=True)[:4] if worth[d] >= .5 * best and len(where[d]) > 1 + (len(flat) > 30)]; seen = {i: next(d for d in good if v_in(c, i, d)) for i, (_, _, c) in enumerate(flat) if any(v_in(c, i, d) for d in good)}
    for i, (n, k, _) in enumerate(flat):
        near = min(seen, key=lambda j: abs(i - j), default=None)
        if near is not None and all(seen[j] == seen[near] for j in sorted(seen, key=lambda j: abs(i - j))[:2]) and i + seen[near] > 0: out[n, k] = str(i + seen[near])
    return out
v_in = lambda c, i, d: i + d in c

def look(doc, F):
    """Where the letters of a scan say no page number: Tesseract, if it is there, is asked for the margins of some sheets; the others are counted on from them"""
    import missing
    exe = missing.program()
    if not exe: return F
    from concurrent.futures import ThreadPoolExecutor
    some = sorted({round(k * (len(doc) - 1) / 15) for k in range(16)}); pix = {}
    for n in some:
        R = doc[n].rect
        for e, q in enumerate(((R.x0, R.y0, R.x1, R.y0 + .11 * R.height), (R.x0, R.y1 - .11 * R.height, R.x1, R.y1))): pix[n, e] = doc[n].get_pixmap(dpi=300, clip=pymupdf.Rect(q), colorspace=pymupdf.csGRAY, alpha=False).tobytes("png")
    def ask(k): r = missing.run(exe, "-", "-", "--psm", "11", "-l", "eng", "tsv", input=pix[k]); return [(int(w[6]) + int(w[8]) / 2, int(w[11])) for l in (r.stdout or b"").decode("utf-8", "replace").splitlines()[1:] if len(w := l.split("\t")) > 11 and re.fullmatch(r"\d{1,3}", w[11].strip())]
    with ThreadPoolExecutor(4) as pool: said = dict(zip(pix, pool.map(ask, pix)))
    out = []
    for n, have in enumerate(F):
        L = said.get((n, 0), []) + said.get((n, 1), []); half = doc[n].rect.width * 300 / 72 / 2; out.append([(k, [v for x, v in L if len(have) == 1 or (x > half) == (k == 0)]) for k, _ in have])
    return out

def blobs(g):
    """Connected black in a picture of 0 and 1 -> array of (x, y, w, h)"""
    H, W = g.shape; e = np.diff(np.pad(g.astype(np.int8), ((0, 0), (1, 1))), axis=1); y, a = np.nonzero(e == 1); b = np.nonzero(e == -1)[1]; n = len(y)  # the runs of each row
    if not n: return np.zeros((0, 4), int)
    key = y * (W + 2) + a; stop = y * (W + 2) + b; lo = np.searchsorted(stop, (y + 1) * (W + 2) + a, "left"); hi = np.searchsorted(key, (y + 1) * (W + 2) + b, "right"); m = np.maximum(0, hi - lo); i = np.repeat(np.arange(n), m); j = np.arange(m.sum()) - np.repeat(np.cumsum(m) - m, m) + np.repeat(lo, m); own = np.arange(n)
    while True:
        v = np.minimum(own[i], own[j]); new = own.copy(); np.minimum.at(new, own[i], v); np.minimum.at(new, own[j], v); new = new[new]
        while (new[new] != new).any(): new = new[new]
        if (new == own).all(): break
        own = new
    _, k = np.unique(own, return_inverse=True); q = k.max() + 1; x0, y0, x1, y1 = np.full(q, W), np.full(q, H), np.zeros(q, int), np.zeros(q, int); np.minimum.at(x0, k, a); np.minimum.at(y0, k, y); np.maximum.at(x1, k, b); np.maximum.at(y1, k, y + 1); return np.stack([x0, y0, x1 - x0, y1 - y0], 1)

def beside(page, C, pitch):
    """Small numbers between ︵ and ︶ at the right of a line, which the reading of a scan leaves out -> [(Column, y)]"""
    z = 100 / pitch; p = page.get_pixmap(matrix=pymupdf.Matrix(z, z), colorspace=pymupdf.csGRAY, alpha=False); g = np.frombuffer(p.samples, np.uint8).reshape(p.height, p.stride)[:, :p.width] < 168; s = z * pitch / 111; A = []; near = np.zeros(p.width, bool)
    for c in C: near[max(0, int((c.x + .12 * pitch) * z)):max(0, int((c.x + .95 * pitch) * z))] = True
    g = g & near
    for x, y, w, h in blobs(g):
        if 20 * s <= w <= 48 * s and 4 * s <= h <= 18 * s and w >= 1.9 * h:
            q = g[y:y + h, x:x + w]; r = np.arange(h)[:, None]; e = max(2, w // 5); m = lambda v: (v * r).sum() / max(1, v.sum()); A.append((x, y, w, h, m(np.hstack([q[:, :e], q[:, -e:]])) - m(q[:, w // 2 - e:w // 2 + e])))
    out = []
    for a in A:
        for b in A:
            if a[4] > .7 * s and b[4] < -.7 * s and abs(a[0] + a[2] / 2 - b[0] - b[2] / 2) <= 5 * s and 32 * s <= b[1] + b[3] / 2 - a[1] - a[3] / 2 <= 62 * s and abs(a[2] - b[2]) <= 14 * s:
                x, y = (a[0] + a[2] / 2) / z, (b[1] + b[3]) / z; c = min((c for c in C if .2 * pitch < x - c.x < .82 * pitch and c.y0 - .3 * pitch < y < c.y1 + .5 * pitch), key=lambda c: x - c.x, default=None)
                if c: out.append((c, y)); break
    return out

def tidy(L):
    """Letters of a paragraph -> the same without the blanks between Japanese letters; a blank between words of another language where two lines meet. L: [[letter, …]], changed in place"""
    out = []
    for k, l in enumerate(L):
        c = l[0]
        if ord(c[:1] or " ") < 32: continue  # some fonts have them between their letters
        if c in " \u00a0" or c == "\u3000" and out:
            a = out[-1][0] if out else ""; b = next((m[0] for m in L[k + 1:] if m[0].strip()), "")
            if not (a and b and ord(a) < 0x250 and ord(b) < 0x250 and a != " "): continue
            l = [" ", *l[1:]]
        elif c == "\u3000": continue
        elif out and l[4] and out[-1][0].isascii() and c.isascii() and c.isalpha():  # a new line of print
            if out[-1][0] in "-\u00ad" and c.islower() and len(out) > 1 and out[-2][0].isalpha(): out.pop()
            elif out[-1][0] not in " -/(": out.append([" ", *l[1:4], False, None])
        elif out and c in "-—─" and out[-1][0] in "-—─―": continue
        if c == "-" and out and "ァ" <= out[-1][0] <= "ヶ" and "ァ" <= next((m[0] for m in L[k + 1:]), "") <= "ヶ": l = ["ー", *l[1:]]
        elif c in "-—─" and (not out or KANA.match(out[-1][0]) or out[-1][0] in CLOSE): l = ["―", *l[1:]]
        out.append(l)
    return out

def parts(text):
    """Where sentences end: after 。 and the brackets that close behind it, not inside of brackets"""
    out, deep = [], 0
    for k, c in enumerate(text):
        deep = max(0, deep + (c in OPEN) - (c in CLOSE))
        if c in END and (deep == 0 or k - (out[-1] if out else 0) > 300) and text[k + 1:k + 2] not in [*CLOSE, *END]: out.append(k + 1); deep = 0
    return out + [len(text)] * (not out or out[-1] < len(text))

def read(doc):
    """-> (paragraphs, labels, {sheet: leaves}). A paragraph: dict(kind, L=[[letter, sheet, (x0, y0, x1, y1), leaf, new line?, marks]], n, turns)"""
    S = []
    for page in doc: S.append(columns(page))
    steps = [c.step for C, *_ in S for c in C if len(c.text) > 15 and c.step]; body = statistics.median(steps) if steps else 9
    lots = collections.Counter(); bare = lambda t: re.sub(r"[\W\d_〇一二三四五六七八九十]+", "", t)
    for C, *_ in S:
        for c in C: c.latin = c.step is None; c.step = c.step or body
    for C, A, _ in S: lots.update({bare(c.text) for c in C if len(c.text) < 45} | {bare(t) for _, t in A})
    P, F, scan = [], [], []
    for n, (C, A, cuts) in enumerate(S):
        page = doc[n]; H = page.rect.height; big = sorted((c for c in C if len(c.text) > 8), key=lambda c: -c.x); gaps = [a.x - b.x for a, b in zip(big, big[1:]) if a.x - b.x > .9 * body]; pitch = statistics.median(gaps) if gaps else 1.6 * body
        keep, outer = [], []
        for c in C:
            t = c.text.strip(); far = min((abs(c.x - o.x) for o in big if o is not c), default=0) > 1.35 * pitch; edge = not any(o.x > c.x for o in big if o is not c) or not any(o.x < c.x for o in big if o is not c)
            if not t: continue
            if re.fullmatch(r"\W*[0-9０-９]{1,3}\W*", t) and not .1 < c.x / page.rect.width < .9: A.append(((c.x0, c.y0, c.x1, c.y1), t)); outer.append(A[-1]); continue
            if lots[bare(t)] > 2 and len(bare(t)) > 1 and (edge and (far or c.step < .9 * body) or len(doc) > 5 and lots[bare(t)] > .4 * len(doc)): continue  # a running title, or what a library stamps on every page
            if edge and far and re.fullmatch(rf"\W*(?:{NUM})\W*", t): A.append(((c.x0, c.y0, c.x1, c.y1), t)); continue
            if not c.latin and c.step < .68 * body and any(.25 * pitch < c.x - o.x < .8 * pitch and o.y0 - body < c.y0 and c.y1 < o.y1 + body for o in big): continue  # the reading of a word, small beside it
            if len(t) < 3 and not re.search(r"[\w。、」）]", t): continue
            keep.append(c)
        L = leaves(page, keep, cuts); S[n] = keep; spread = page.rect.width > 1.1 * H; have = []
        for k in range(1 + spread):
            mine = [(q, t) for q, t in A if not spread or (mid(q) > page.rect.width / 2) == (k == 0)]; top, low = min((c.y0 for c in keep), default=0), max((c.y1 for c in keep), default=H)
            have.append((k, [v for q, t in mine if q[3] < top + 25 or q[1] > low - 25 or (q, t) in outer for m in re.findall(r"(?<![\d０-９])[0-9０-９]{1,3}(?![\d０-９])", t) if (v := number(m))] + [v for q, t in mine if re.fullmatch(rf"\W*(?:{NUM})\W*", t) and (v := number(re.sub(r"\W", "", t)))]))
        F.append(have); P.append((n, pitch, L)); scan.append(bool(page.get_images()))
    labels = numbers(F) or numbers(look(doc, F))
    # what kind of line it is
    out, notes, last = [], False, 0; seen = set()
    inline = sum(1 for _, _, L in P for _, C in L for c in C for m in MARK.finditer(c.text) if m.start() > 0)
    for n, pitch, L in P:
        pics = beside(doc[n], S[n], pitch) if scan[n] and S[n] and inline < len(doc) * .7 else []
        for leaf, C in L:
            if not C: continue
            long = [c for c in C if len(c.text) > 8] or C; tops = sorted(c.y0 for c in long); low = max(c.y1 for c in long)
            for i, c in enumerate(C):
                near = sorted(o.y0 for o in long if abs(o.x - c.x) < 7 * pitch); top = near[len(near) // 4] if len(near) > 3 else tops[len(tops) // 4]; t = c.text.strip(); ind = (c.y0 - top) / body + (len(c.text) - len(c.text.lstrip("\u3000")))
                before = C[i - 1].x - c.x if i else 9 * pitch; after = c.x - C[i + 1].x if i + 1 < len(C) else 9 * pitch; short = c.y1 < low - 2.5 * body or c.step > 1.25 * body and len(c.text) < 42; small = c.step < .94 * body; marks = {}
                for k, l in enumerate(c.L):
                    if l[0] == PLACE and k: marks[k - 1] = None
                pic = [y for d, y in pics if d is c]
                for y in pic: marks[max(0, min(range(len(c.L)), key=lambda k: abs(c.L[k][2] - y)))] = None
                tail = t[-1:] in "。、，" or t[-1:] in CLOSE and not RANK[4].match(t); rank = next((k for k, r in enumerate(RANK) if r.match(t)), None)
                apart = rank is not None and ind > .7 and before > 1.45 * pitch  # numbered and set off: it may be as long as the line, or end with a bracket
                head = (short or apart) and not (t[-1:] in "。、，" if apart else tail) and len(t) < 42 and (rank is not None or re.search("[ァ-ヶ一-龥]", t)) and (c.step > 1.12 * body and max(before, after) > 1.2 * pitch or ind > .5 and before > 1.45 * pitch and after > 1.3 * pitch or rank is not None and ind > .7 and before + after > 2.5 * pitch) and len(KANA.findall(t)) > .6 * len(re.sub(r'[\W\d]', '', t)) > .6 and not (notes and small)
                word = bool(NOTES.fullmatch(t)) and short and len(t) < 6
                if word: notes = True; kind = "heading"
                elif head: kind = "heading"; notes = notes and (rank is None or rank > 2) and c.step < 1.25 * body and small
                else: kind = "body"
                h = HEAD.match(t) if kind == "body" else None
                if h and not notes and small and number(h[1] or h[2] or h[3] or "") is not None: notes = True; last = 0 if number(h[1] or h[2] or h[3]) == 1 else last  # notes at the foot, or at the end without a word
                elif notes and kind == "body" and not small and c.step > 1.0 * body and C[i - 1].step < .9 * body and i: notes = False
                if notes and kind == "body":
                    kind = "note"; v = number(h[1] or h[2] or h[3] or "") if h else None; hang = min((o.y0 for o in long if o.step < (.97 if small else 1.02) * body and abs(o.x - c.x) < 9 * pitch), default=c.y0); new = bool(h) and (c.y0 < hang + .9 * body) and (v is None or v == 1 or last < v < last + 6 or v == last and bool(out) and out[-1]["kind"] == "note" and out[-1].get("shut", False))  # the same number once more: of 69 only the 9 was read
                    if new: last = v if v is not None else last + 1
                else: new = False
                letters = [[ch, n, (c.x0, a, c.x1, z), leaf, k == 0, "note" if k in marks else None] for k, (ch, a, z) in enumerate(c.L) if ch != PLACE]
                if new: cut = len(c.text) - len(c.text.lstrip()) + h.end(); letters = letters[cut:] or letters[-1:]; letters[0][4] = True
                prev = out[-1] if out else None; turned = i == 0 and prev and prev["leaf"] != (n, leaf)
                if kind == "heading":
                    if prev and prev["kind"] == "heading" and not turned and before < 1.9 * pitch and abs(c.step - prev["step"]) < .12 * body and not word and rank is None and not prev["word"]: prev["L"] += letters; continue
                    out.append(dict(kind=kind, L=letters, leaf=(n, leaf), step=c.step, rank=rank, word=word)); continue
                if kind == "note": start = new or not prev or prev["kind"] != "note"
                else:
                    block = ind > 1.5; last_ = next((p for p in reversed(out) if p["kind"] in ("body", "quote", "heading")), None); prev = last_ or prev
                    kind = "quote" if block and (prev and prev["kind"] == "quote" or i + 1 < len(C) and (C[i + 1].y0 - top) / body > 1.5) else "body"
                    start = not prev or prev["kind"] != kind or .55 < ind <= 1.5 or kind == "body" and ind > 1.5 or prev.get("shut", False) or t[0] in "「『" and .25 < ind
                    if start and prev and prev["kind"] == kind == "body" and prev.get("open") and ind <= 1.5: start = False  # the line before is full and ends in the middle of a sentence: something at the beginning of this one was not read
                if start or prev["kind"] != kind: out.append(dict(kind=kind, L=letters, leaf=(n, leaf), step=c.step, n=last if kind == "note" else None))
                else: prev["L"] += letters; prev["leaf"] = (n, leaf)
                out[-1 if out[-1]["kind"] == kind else next(-k for k in range(1, len(out) + 1) if out[-k]["kind"] == kind)].update(shut=short and t[-1:] in END + "」』", open=(not short or len(t) > 20) and t[-1:] not in END and not (t[-1:] in CLOSE and t[-2:-1] in END))
    return out, labels, {n: 1 + max(k for k, _ in L) for n, _, L in P}

def tie(paras):
    """Which place in the text belongs to which note: the numbers run on, so the places are taken in their order. Where some are missing, the numbers that can be read decide; what cannot be placed stays without."""
    blocks, text = [], []
    for p in paras:
        if p["kind"] == "note":
            if not text and blocks and p["n"] != 1: blocks[-1][1].append(p)
            else: blocks.append((text, [p])); text = []
        elif p["kind"] != "heading" or "note" in [l[5] for l in p["L"]]: text.append(p)
    foot = len(blocks) > 3 and sum(b[1][0]["n"] != 1 for b in blocks) > .5 * len(blocks)
    if foot:  # notes on every page, counted through: one long row of them
        groups = []
        for t, N in blocks:
            if groups and N[0]["n"] != 1: groups[-1][0].extend(t); groups[-1][1].extend(N)
            else: groups.append(([*t], [*N]))
        blocks = groups; blocks and blocks[-1][0].extend(text)
    k = 0
    for text, N in blocks:
        for p in N: p["ref"] = k; k += 1
        spots = []
        for p in text:
            t = "".join(l[0] for l in p["L"]); spots += [(p, i, i + 1, None) for i, l in enumerate(p["L"]) if l[5] == "note"] + [(p, m.start(), m.end(), number(m[1])) for m in MARK.finditer(t) if m.start() > 0]
        spots.sort(key=lambda s: (next(i for i, p in enumerate(text) if p is s[0]), s[1])); seen = [s for s in spots if s[3] is None]; by = {p["n"]: p for p in N}
        if seen and len(seen) == len(N): pairs = zip(seen, N)
        elif seen and abs(len(seen) - max(by)) < 2: pairs = [(s, by[k]) for k, s in enumerate(seen, 1) if k in by]  # some of the notes were misread, the places not
        else:
            want, pairs = min(by, default=1), []
            for s in spots:
                v = want if s[3] is None or want > 9 and want % 10 == s[3] else s[3]  # a broken font may leave out the first figure
                if v in by and want <= v < want + 4: pairs.append((s, by[v])); want = v + 1
        for (p, a, b, v), note in pairs: p.setdefault("links", []).append((a, b, v, note["ref"], note["n"]))
    return paras

def mended(sents, edits):
    """What the reader has put right: sentences taken out, then letters. An edit names the place where the sentence begins and how it was read. -> the sentences that are left"""
    def find(e): e["lost"] = True; s = next((s for s in sents if s["anchor"] == {k: e[k] for k in ("page", "x", "y")} and (s["text"] == e["text"] or difflib.SequenceMatcher(None, s["text"], e["text"], False).ratio() > .8)), None); e["lost"] = not s; return s
    own = [e for e in edits if e["op"] in ("delete", "letters")]; found = [(e, s) for e in own if (s := find(e))]; gone = {id(s) for e, s in found if e["op"] == "delete"}
    for a, b in zip(sents, sents[1:]):
        if id(a) in gone and a["first"] and b["par"] == a["par"]: b["first"] = True
    for e, s in found:
        if e["op"] != "letters" or id(s) in gone: continue
        M = difflib.SequenceMatcher(None, s["text"], e["new"], False).get_opcodes(); to = lambda k: next((m + min(k - i, n - m) for _, i, j, m, n in M if i <= k < j), len(e["new"]))
        for l in s["links"]: l["at"] = to(l["at"])
        for t in s["turns"]: t[0] = to(t[0])
        s["text"] = e["new"]
    return [s for s in sents if id(s) not in gone]

def build(doc, pdf, folder, sha, old=None, keep_ids=None, edits=()):
    """What was read is kept beside the paper, so that a correction need not wait for the whole book: that takes a minute or two"""
    made = version(); edits = [{k: v for k, v in e.items() if k != "lost"} for e in edits]; kept = os.path.join(folder, "upright.pkl")
    if old and old.get("made") == made and old["sha256"] == sha and old.get("mended", []) == edits: return dict(old, pdf=os.path.abspath(pdf))
    try:
        with open(kept, "rb") as f: known, raw = pickle.load(f)
    except (OSError, EOFError, ValueError, pickle.UnpicklingError): known = None
    if known != (made, sha):
        raw = sheets(doc); os.makedirs(folder, exist_ok=True); disk.keep(kept, pickle.dumps(((made, sha), raw), 5))
    return whole(raw, pdf, sha, made, old, keep_ids, edits)

def sheets(doc):
    """-> (sentences, headings {paragraph: level}, labels of the pages)"""
    paras, labels, halves = read(doc); paras = [p for p in paras if any(l[0].strip() for l in p["L"])]
    for p in paras: p["L"] = tidy(p["L"])
    paras = tie([p for p in paras if p["L"]]); sents, contents, turned = [], [], set()
    for n, p in enumerate(paras):
        L, links = p["L"], sorted(p.get("links", []), key=lambda l: l[0])
        for a, b, v, *_ in reversed(links):
            if v is not None: L[a - 1][5] = (L[a - 1][5], ); del L[a:b]  # the number itself is said by the link
        gone, at = 0, []
        for a, b, v, ref, num in links: at.append((a - gone if v is not None else b - gone, ref, num)); gone += b - a if v is not None else 0
        text = "".join(l[0] for l in L); a = 0
        for z in parts(text) if p["kind"] != "heading" else [len(text)]:
            M = L[a:z]
            if not M: continue
            rects, turns = [], []
            for l in M:
                if not l[0].strip(): continue
                x0, y0, x1, y1 = l[2]; r = rects[-1] if rects else None
                if r and r[0] == l[1] + 1 and abs(r[1] - x0) < 1 and y0 >= r[2]: r[4] = max(r[4], y1)
                else: rects.append([l[1] + 1, *(round(v, 1) for v in (x0, y0, x1, y1))])
            for k, l in enumerate(M):
                where = p["kind"] == "note", l[1], l[3]
                if where not in turned: turned.add(where); (v := labels.get(where[1:])) and turns.append([k, v])
            pages = sorted({l[1] + 1 for l in M}); s = dict(kind=p["kind"], note=p.get("n"), first=a == 0, text="".join(l[0] for l in M), doubt=[], hyphens=[], pages=pages, anchor=dict(page=pages[0], x=round(M[0][2][0], 1), y=round(M[0][2][1], 1)), at_line_start=bool(M[0][4]), rects=[[r[0], *(round(v, 1) for v in r[1:])] for r in rects], par=n,
                links=[dict(at=q - a, note=num, page=None, ref=ref) for q, ref, num in at if a < q <= z or q == a == 0], em=[], turns=turns)
            if p["kind"] == "note": s["ref"] = p["ref"]; s["endnote"] = True
            sents.append(s); a = z
    many = len(doc); name = [labels.get((n, 0)) and "–".join(labels[n, k] for k in range(halves[n]) if (n, k) in labels) for n in range(many)]
    ranks = sorted({p.get("rank") if p.get("rank") is not None else 3 for p in paras if p["kind"] == "heading" and not p["word"]})
    return sents, {n: 1 + ranks.index(p["rank"] if p["rank"] is not None else 3) for n, p in enumerate(paras) if p["kind"] == "heading" and not p["word"]}, name

def whole(raw, pdf, sha, made, old, keep_ids, edits):
    sents, levels, name = raw; done = [dict(e) for e in edits]; sents = mended(sents, done)
    for e in done:
        if e["op"] == "label": name[e["page"] - 1] = e["label"]
    first = {s["ref"]: s for s in sents if s["kind"] == "note" and s["first"]}
    for s in sents:
        s["links"] = [l for l in s["links"] if l["ref"] in first]
        for l in s["links"]: l["page"] = first[l["ref"]]["pages"][0]
    nxt, lost = keep_ids(sents, old) if keep_ids else (len(sents) + 1, [])
    for k, s in enumerate(sents): s.update(order=k, labels=[name[p - 1] for p in s["pages"]], checked=False); s.setdefault("id", f"s{k + 1:05}"); s.setdefault("from", [])
    of = {s["par"]: s for s in sents if s["kind"] == "heading"}
    contents = [dict(text=of[n]["text"], level=v, page=of[n]["pages"][0], id=of[n]["id"]) for n, v in levels.items() if n in of]
    return dict(version=1, made=made, mended=edits, pdf=os.path.abspath(pdf), sha256=sha, title=contents[0]["text"] if contents else os.path.splitext(os.path.basename(pdf))[0], language="ja", language_by="auto", upright=True, authors=None, body_size=10, next_id=nxt,
        pages=[dict(page=n + 1, label=name[n], how="印刷された番号" if name[n] else "不明") for n in range(len(name))], sentences=sents, contents=contents, emphasis="ink", excluded=[], note_problems=[], orphans=(old or {}).get("orphans", []) + [{k: v for k, v in s.items() if k in ("id", "text", "pages", "kind")} for s in lost], words=[], reading={}, righted=0, cases=True, straight=True, lost_edits=[e for e in done if e.get("lost")], characters=dict(total=sum(len(s["text"]) for s in sents), in_sentences=sum(len(s["text"]) for s in sents)))
