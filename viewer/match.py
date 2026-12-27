"""Which sentence a letter on the page belongs to, and where in the sentence it stands. Clicks on numbers and references, chosen words, copying and lines all go by this."""
import difflib

class Print:
    """The letters of a page and its sentences, without a sheet that shows them"""
    def __init__(self, areas, letters): self.areas, self.letters = areas, lambda: letters

def owned(v, ids=None):
    """{sentence: [(which letter of the page, its place, the letter, its line)]}, for all sentences on this sheet or only these"""
    ids = {i for i in v.areas if ids is None or i in ids}; boxes = [(i, *q) for i, R in v.areas.items() for q in R]; out, rows = {}, {}
    for k, (b, _, c, line) in enumerate(v.letters()):
        if c.isspace(): continue
        x, y = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2; row = rows.get(y)
        if row is None: row = rows[y] = [(i, p, q) for i, p, u, q, d in boxes if u - 1 <= y <= d + 1]  # the letters of a line stand equally high
        i = next((i for i, p, q in row if p <= x <= q), None)
        if i not in ids: i = next((i for i, p, q in row if i in ids and p - 1 <= x <= q + 1), None)  # just outside of its line
        if i: out.setdefault(i, []).append((k, b, c, line))
    return out

def aligned(L, text, least=1):
    """{place in the text: which of these letters stands there}. Letters read twice or wrongly, and numbers in between, are passed over; least: how many in a row must agree"""
    bare = [(k, c) for k, c in enumerate(text) if not c.isspace()]; M = difflib.SequenceMatcher(None, "".join(x[2] for x in L), "".join(c for _, c in bare), autojunk=False).get_matching_blocks()
    return {bare[m.b + j][0]: L[m.a + j] for m in M if m.size >= least for j in range(m.size)}

def lines(L):
    """L: [(line, a place on it)] -> {line: the whole place}"""
    out = {}
    for k, b in L: a = out.get(k, b); out[k] = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
    return out

def sentences(content):
    """All sentences set on the right, those of the notes beside the text too"""
    S = [s for g in content.get("paragraphs") or content.get("body", []) + content.get("notes", []) for s in g["sentences"]]
    return S + [x for s in S for m in s.get("notes", []) if isinstance(m, dict) for x in m["sentences"]]

def chosen(v, texts):
    """[(sentence, the part of its text that is chosen)] in the order of texts, {sentence: text}"""
    a, b = v.range; mine = owned(v, texts); out = []
    for i, text in texts.items():
        if any(a <= x[0] <= b for x in mine.get(i, [])) and (hit := [t for t, x in aligned(mine[i], text).items() if a <= x[0] <= b]): out.append((i, text[min(hit):max(hit) + 1]))
    return out
