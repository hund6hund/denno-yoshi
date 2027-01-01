"""Scans whose letters lie beside the print. A line has three places: where its letters are said to stand (the text layer, which may run far
off the page), where the reading put it (doc.json: such lines squeezed to the margins), and where it is printed. The window shows the last one."""
import itertools, operator, re, statistics
import pymupdf
Z = 1.5  # dots per point
mid = lambda b: (b[1] + b[3]) / 2

def letters(page):
    """[(box, origin, letter, line)] of the text layer, with what lies outside the page"""
    B = page.get_text("rawdict", clip=pymupdf.INFINITE_RECT(), flags=pymupdf.TEXTFLAGS_RAWDICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]
    return [(c["bbox"], c["origin"], c["c"], k) for k, l in enumerate(l for b in B for l in b.get("lines", [])) for s in l["spans"] for c in s["chars"]]

def line(x, a, b, c, d): return c + (x - a) * (d - c) / ((b - a) or 1)

class Fit:
    """rows: [(text layer, reading, print)], each (x0, y0, x1, y1), for one printed line"""
    def __init__(self, rows): self.rows, self.near = rows, {}; self.down = statistics.median(mid(p) - mid(t) for t, _, p in rows)
    def move(self, b, a, z):
        m = a, mid(b); r = self.near.get(m)  # the letters of a line stand equally high
        if r is None: r = self.near[m] = min(self.rows, key=lambda r: abs(mid(r[a]) - m[1]))
        f, t = r[a], r[z]; d = mid(t) - mid(f)
        if abs(mid(f) - mid(b)) > 5: d = self.down if (a, z) == (0, 2) or (a, z) == (1, 2) else 0; return b[0], b[1] + d, b[2], b[3] + d  # belongs to no line
        return line(b[0], f[0], f[2], t[0], t[2]), b[1] + d, line(b[2], f[0], f[2], t[0], t[2]), b[3] + d
    def letter(self, b): return self.move(b, 0, 2)
    def rect(self, b): return self.move(b, 1, 2)
    def back(self, x, y): b = self.move((x, y, x, y), 2, 1); return b[0], b[1]
    def drawn(self, R):
        """Places of a line in Zotero -> on the print. Drawn there with the mouse it follows the text layer; drawn here it follows the print."""
        far = lambda k: sum(min(abs(mid(row[k]) - mid(r)) for row in self.rows) for r in R) / len(R)
        out = any(r[2] > max(row[2][2] for row in self.rows) + 6 for r in R); return [self.letter(r) for r in R] if out or far(0) < far(2) else R

def fit(page, L, rects):
    """L: letters(page); rects: the places of the sentences on it. -> Fit, or None if everything stands where it is printed (or it cannot be told)"""
    if not page.get_images(): return None
    rows = {}
    for b, _, c, k in L:
        if not c.isspace(): r = rows.get(k, b); rows[k] = (min(r[0], b[0]), min(r[1], b[1]), max(r[2], b[2]), max(r[3], b[3]))
    joined = []
    for r in sorted(rows.values(), key=mid):  # a printed line may come in pieces
        if joined and abs(mid(r) - mid(joined[-1])) < 3: q = joined[-1]; joined[-1] = (min(q[0], r[0]), min(q[1], r[1]), max(q[2], r[2]), max(q[3], r[3]))
        else: joined.append(r)
    if len(joined) < 5: return None
    # what the reading made of these lines: only some are squeezed, all by one measure
    own = {}
    for q in rects:
        r = min(joined, key=lambda r: abs(mid(r) - mid(q)))
        if abs(mid(r) - mid(q)) < 5: a = own.get(r, q); own[r] = (min(a[0], q[0]), min(a[1], q[1]), max(a[2], q[2]), max(a[3], q[3]))
    W = page.rect.width; wide = [(r, q) for r, q in own.items() if r[2] > W + 5 and q[2] < W + 5]
    k = statistics.median((q[2] - q[0]) / (r[2] - r[0]) for r, q in wide) if wide else 1; dx = statistics.median(q[0] - r[0] for r, q in wide) if wide else 0
    read = []
    for r in joined:
        s = (r[0] + dx, r[1], r[0] + dx + (r[2] - r[0]) * k, r[3]); q = own.get(r); squeezed = bool(wide) and (abs(q[2] - s[2]) < abs(q[2] - r[2]) if q else r[2] > W + 5)
        m = s if squeezed else r; read.append((r, (m[0], q[1], m[2], q[3]) if q else m))
    p = page.get_pixmap(matrix=pymupdf.Matrix(Z, Z), colorspace=pymupdf.csGRAY, alpha=False); w, H, S = p.width, p.height, p.stride; D = p.samples.translate(bytes(1 if v < 110 else 0 for v in range(256)))
    left, right = max(0, int((min(m[0] for _, m in read) - 12) * Z)), min(w, int((max(m[2] for _, m in read) + 12) * Z))
    ink = [D.count(1, y * S + left, y * S + right) for y in range(H)]; half = 2 * Z; mids = [mid(r) * Z for r in joined]
    def fits(d): return sum(sum(ink[max(0, int(m + d - half)):max(0, int(m + d + half) + 1)]) for m in mids)
    dy = max(range(round(-7 * Z), round(7 * Z) + 1), key=lambda d: (fits(d), -abs(d)))
    def ends(r):
        a, b = max(0, int(r[1] * Z + dy + 2)), min(H, int(r[3] * Z + dy - 2))
        if b - a > 255 or right <= left: many = {x: D[a * S + x:b * S + x:S].count(1) for x in range(left, right)}; col = many.get
        else: many = sum(int.from_bytes(D[y * S + left:y * S + right], "little") for y in range(a, b)).to_bytes(right - left, "little"); col = lambda x: many[x - left]  # all columns at once
        cols = [x for x in range(left, right) if col(x) > 1]
        if not cols: return None
        end = cols[-1]; thin = [x for x in range(end + 1, min(right, end + int(6 * Z))) if col(x)]  # the hyphen at the end of a line is a single row of dots
        return cols[0] / Z, ((thin[-1] if len(thin) > 1 else end) + 1) / Z
    found = {}
    for r, m in read:
        if m[2] - m[0] > 60 and (e := ends(r)) and abs(e[0] - m[0]) < 14 and (.3 if m[2] > W else .75) < (e[1] - e[0]) / (m[2] - m[0]) < 1.25: found[r] = e
    sure = [(m, found[r]) for r, m in read if r in found]
    over = any(m[2] > W + 5 for _, m in read)
    if not over and len(sure) < max(5, len([1 for _, m in read if m[2] - m[0] > 60]) / 2): return Fit([(r, m, m) for r, m in read]) if wide else None
    if over and not sure: return None
    if not wide and not over and statistics.median(abs(e[1] - m[2]) for m, e in sure) < 4: return None
    def usual(off):
        """How the lines of this sort lie on the average"""
        A = [(e[0] - m[0], (e[1] - e[0]) / (m[2] - m[0])) for m, e in sure if (m[2] > W + 5) == off]; return [statistics.median(v) for v in zip(*A)] if A else (0, 1)
    how, out = {off: usual(off) for off in (False, True)}, []
    for r, m in read:  # a line whose print cannot be measured goes with the others
        x, z = how[m[2] > W + 5]; a, b = found.get(r, (m[0] + x, m[0] + x + (m[2] - m[0]) * z)); out.append((r, m, (a, r[1] + dy / Z, b, r[3] + dy / Z)))
    return Fit(out)

def split(L):
    """L: letters of one line -> [[place in L, ...] per word]"""
    out, cur = [], []
    for j, x in enumerate(L):
        if not x[2].isspace(): cur.append(j)
        elif cur: out.append(cur); cur = []
    return out + [cur] * bool(cur)

def joined(L, words):
    """The same with "Demokratien ," and "Geltung ,93" as one word: some text layers have a space there that is not printed"""
    one = []
    for w in words:
        if one and re.fullmatch(r"[,.;:!?)\]»“”]+\d{0,3}", "".join(L[j][2] for j in w)): one[-1] = one[-1] + w
        else: one.append(w)
    return one

SHEARS = [k * .05 for k in range(-2, 8)]
def words(page, L, slant=False):
    """Where each word is printed, found by the gaps between them. L: letters(page), already moved by Fit where that is needed.
    -> [(places in L, x0, x1, how much better it stands when it is set upright by a fifth, best slant)]; the last two only with slant"""
    if not page.get_images(): return []
    z = 4 if slant else 3; p = page.get_pixmap(matrix=pymupdf.Matrix(z, z), colorspace=pymupdf.csGRAY, alpha=False); D = p.samples.translate(bytes(1 if v < 130 else 0 for v in range(256))); W = p.stride; lines, out, late, usual = {}, [], [], []
    for j, x in enumerate(L): lines.setdefault(x[3], []).append(j)
    def measure(w, I, seg, a, C):
        if not C: return (None, None)
        q = [X[min(seg[1] + 35, len(X) - 1)] - X[seg[0] + 29] for X in C]; return q[6] / max(1, q[2]), SHEARS[q.index(max(q))]
    for js in lines.values():
        r = [L[j] for j in js]; ws = split(r); ways = [ws]; one = joined(r, ws); ways += [one] * (len(one) < len(ws))
        if not ws: continue
        y0, y1 = int(statistics.median(x[0][1] for x in r) * z) + z - 1, int(statistics.median(x[0][3] for x in r) * z) - z + 1; a, b = max(0, int((r[ws[0][0]][0][0] - 8) * z)), min(p.width, int((r[ws[-1][-1]][0][2] + 8) * z))
        if y0 < 0 or y1 > p.height or not 4 <= y1 - y0 <= 40 * z or b - a < 8: continue
        I = [int.from_bytes(D[y * W + a:y * W + b], "little") for y in range(y0, y1)]; occ = 0
        for v in I: occ |= v
        runs = [m.span() for m in re.finditer(rb"\x01+", occ.to_bytes(b - a, "little"))]
        if not runs: continue
        gaps = [runs[i + 1][0] - runs[i][1] for i in range(len(runs) - 1)]; order = sorted(range(len(gaps)), key=lambda i: -gaps[i])
        def cut(at):
            seg, s = [], 0
            for i in sorted(at) + [len(runs) - 1]: seg.append((runs[s][0], runs[i][1])); s = i + 1
            return seg
        C = []
        if slant:
            for h in SHEARS: C.append(sum(v << 8 * (32 - round(h * ((y1 - y0) / 2 - y))) for y, v in enumerate(I)).to_bytes(b - a + 70, "little"))  # the columns counted along a slanted line
            C = [list(itertools.accumulate(map(operator.mul, X, X), initial=0)) for X in C]  # their squares, added up from the left: what lies between two places is one minus the other
        width = lambda w: r[w[-1]][0][2] - r[w[0]][0][0] - sum(r[j][0][0] - r[i][0][2] for i, j in zip(w, w[1:]) if j > i + 1); fits = []
        for ws in ways:
            if len(gaps) < len(ws) - 1: continue
            seg = cut(order[:len(ws) - 1]); off = [abs((s[1] - s[0]) / z - width(w)) for s, w in zip(seg, ws)]
            if max(off) < 9: fits.append((sum(off) / len(off), len(fits), seg, ws))
        if fits:  # as many words as gaps; the way of counting that agrees better with the print
            _, _, seg, ws = min(fits); usual += [gaps[i] / z for i in order[:len(ws) - 1]]
            out += [([js[j] for j in w], (s[0] + a) / z, (s[1] + a) / z, *measure(w, I, s, a, C)) for s, w in zip(seg, ws)]
        else: late.append((js, r, ways, runs, gaps, cut, I, a, C, width))
    least = statistics.median(usual) * .6 if usual else 2
    for js, r, ways, runs, gaps, cut, I, a, C, width in late:  # not as many words as gaps: those that stand where they should
        seg = cut([i for i, g in enumerate(gaps) if g / z >= least]); ws = ways[-1]; got = set()
        both = [v + w for v, w in zip(ws, ws[1:]) if r[v[-1]][2] == "f"]  # a slanted f leans over the gap after it: "of Representation" is printed as if it were one word
        for w in (w for ws in (*ways, both) for w in ws):
            if not got.isdisjoint(w): continue
            x0, x1 = r[w[0]][0][0], r[w[-1]][0][2]; far = lambda s: abs((s[0] + a) / z - x0) + abs((s[1] + a) / z - x1); s = min(seg, key=far)
            if far(s) < 12 and -3 < (s[1] - s[0]) / z - width(w) < (6 if w in both else 3): got |= set(w); out.append(([js[j] for j in w], (s[0] + a) / z, (s[1] + a) / z, *measure(w, I, s, a, C)))
    return out

def snap(page, L, found=None):
    """The letters of a scan where their words are printed. found: what words() gave for them, if it is known"""
    L = list(L)
    for js, x0, x1, *_ in words(page, L) if found is None else found:
        less, out = {}, 0  # the space before a comma that is not printed
        for i, j in zip([js[0] - 1, *js], js): out += L[j][0][0] - L[i][0][2] if j > i + 1 else 0; less[j] = out
        a, b = L[js[0]][0][0], L[js[-1]][0][2] - out
        for j in js: q, o, c, k = L[j]; m = (line(q[0] - less[j], a, b, x0, x1), q[1], line(q[2] - less[j], a, b, x0, x1), q[3]); L[j] = (m, (m[0], o[1]), c, k)
    return L

def faint(pages):
    """Whether the italics of this scan lean only a little, as in some older types. pages: some of its pages"""
    F = []
    for page in pages:
        L = letters(page); W = [w for w in words(page, L, True) if sum(L[j][2].isalpha() for j in w[0]) > 3]; usual = statistics.median(w[3] for w in W) if W else 0
        F += [w[4] for w in W if w[4] > .08 and w[3] > usual + .045] if len(W) > 40 else []
    return len(F) > 11 and sum(x < .16 for x in F) > .6 * len(F)

def italics(page, L, faint=False):
    """-> the places in L of the letters that are printed slanted, for a scan whose text layer does not say so"""
    out = set(); R = sorted(words(page, L, True), key=lambda w: w[0][0]); size = [sum(L[j][2].isalpha() for j in w[0]) for w in R]  # in the order of reading, on from line to line
    if faint:  # against the upright words of the page
        usual = [w[3] for w, n in zip(R, size) if n > 3]; usual = statistics.median(usual) if len(usual) > 20 else .9; R = [(*w[:3], w[3] + (1.04 - usual - .045 if w[4] > .04 else -.1), w[4] + .05) for w in R]
    sure = [n >= 4 and w[3] > 1.04 and w[4] >= .14 for w, n in zip(R, size)]; near = lambda k: any(0 <= q < len(R) and sure[q] for q in (k - 1, k + 1))
    both = lambda k: all(any(0 <= q < len(R) and sure[q] for q in (k + d, k + 2 * d)) for d in (-1, 1))
    for k, w in enumerate(R):
        if sure[k] or near(k) and w[3] > (.97 if size[k] < 4 else .99) or both(k) and w[3] > .93: out |= set(w[0])
    return out
