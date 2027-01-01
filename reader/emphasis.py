"""Emphasis in the original: italics and spaced letters. Read from the PDF beside the reading itself, whose rules do not change;
kept in doc.json as s["em"] = [[from, to, "italic" or "spaced"], …], places in the text of the sentence."""
import functools, collections, difflib, re, statistics, sys, pymupdf
import ink
SPACED = re.compile(r"(?<!\S)(?:[^\W\d_] ){3,}[^\W\d_](?![^\W\d_])")
SLANT = re.compile("ital|obli|kursiv|slant|-(?:b?i|ib|(?:bd|bold)?it)$", re.I)  # also "AdvTimes-i"
COUNT = re.compile(r"(?:§\s?)?(?:\d+(?:\.\d+)*|[IVXivx]+|[a-z])[.)]?\s+(?:Kapitel\b\s*)?")  # the number before a heading

def slanted(s): return bool(s["flags"] & 2 or SLANT.search(s["font"]))

def letters(page):
    """Per printed line: (x, y, [letter, middle, "" / italic / spaced])"""
    out = []
    for b in page.get_text("rawdict", clip=pymupdf.INFINITE_RECT(), flags=pymupdf.TEXTFLAGS_RAWDICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]:
        for l in b.get("lines", []):
            C = [[c["c"], (c["bbox"][0] + c["bbox"][2]) / 2, "italic" if slanted(s) else "", c["bbox"], s["size"]] for s in l["spans"] for c in s["chars"]]
            t = "".join(c[0] if len(c[0]) == 1 else "?" for c in C)
            for m in SPACED.finditer(t):  # recognised as single letters
                for c in C[m.start():m.end()]: c[2] = c[2] or "spaced"
            words = [m.span() for m in re.finditer(r"[^\W\d_]{4,}", t)]; gap = {w: min(C[k + 1][3][0] - C[k][3][2] for k in range(w[0], w[1] - 1)) / C[w[0]][4] for w in words}
            if len(gap) > 3 and sorted(gap.values())[len(gap) // 2] < .05:
                for w, g in gap.items():
                    if g > .1:
                        for c in C[w[0]:w[1]]: c[2] = c[2] or "spaced"
            if C: out.append(((l["bbox"][1] + l["bbox"][3]) / 2, C))
    return out

def printed(page, rects, faint=False):
    """The same for a scan whose letters are all said to be upright: what is slanted in the picture. rects: the places of the sentences on the page"""
    L = ink.letters(page); F = ink.fit(page, L, rects); hit = ink.italics(page, [(F.letter(b), o, c, k) for b, o, c, k in L] if F else L, faint); out, j = [], 0
    for y, C in letters(page):
        for c in C:
            c[2] = "italic" if j in hit else c[2]; j += 1
            if F: q = F.move(c[3], 0, 1); c[1] = (q[0] + q[2]) / 2
        out.append((y + (statistics.median(ink.mid(F.move(c[3], 0, 1)) - ink.mid(c[3]) for c in C) if F else 0), C))
    return out

def of(s, lines):
    """The emphasised places of one sentence. lines: {page: letters(page)}"""
    text, L = s["text"], []
    for p, x0, y0, x1, y1 in s["rects"]:
        got = [c for y, C in lines.get(p, []) if y0 - 1 <= y <= y1 + 1 for c in C if x0 - 1 <= c[1] <= x1 + 1 and not c[0].isspace()]; L += sorted(got, key=lambda c: c[1])
    if not any(c[2] for c in L): return []
    at = [k for k, c in enumerate(text) if not c.isspace()]; how = [""] * len(text)
    for m in difflib.SequenceMatcher(None, "".join(c[0][:1] for c in L), "".join(text[k] for k in at), autojunk=False).get_matching_blocks():
        for j in range(m.size): how[at[m.b + j]] = L[m.a + j][2]
    marks = []
    for m in re.finditer(r"[^\W_]+(?:[-’'][^\W_]+)*", text):  # whole words
        n = collections.Counter(how[m.start():m.end()]); k = max(n, key=n.get)
        if not k or n[k] < .7 * len(m[0]) or m[0].isdigit(): continue
        if marks and marks[-1][2] == k and re.fullmatch(r"[\s,\-–»«„“”\"'’/]{1,3}|\. ", text[marks[-1][1]:m.start()]): marks[-1][1] = m.end()
        else: marks.append([m.start(), m.end(), k])
    return [m for m in marks if re.search(r"[^\W\d_]{2}", text[m[0]:m[1]]) and not re.fullmatch(r"\W*\w{2}\W*", text[m[0]:m[1]])]  # single letters are often taken for italic by mistake

def add(doc, pdf, seen=None, words=None):
    """Fill in s["em"] and doc["emphasis"]: "read", or "ink" where the picture of a scan had to tell it ("none" in papers read before that was tried). seen: a dict that keeps what was read of the pages; with "old" in it if the sentences were made by other rules then"""
    seen = {} if seen is None else seen; old = seen.pop("old", False); known = seen.setdefault("done", {}); pages = sorted({p for s in doc["sentences"] for p in s["pages"]})
    for p in pages:
        if p not in seen: L = letters(pdf[p - 1]); seen[p] = L if any(c[2] for _, C in L for c in C) else []; known[p] = any(pymupdf.Rect(i["bbox"]).get_area() > .7 * abs(pdf[p - 1].rect.get_area()) for i in pdf[p - 1].get_image_info())
    scans = sum(known[p] for p in pages) > .6 * len(pages); drawn = scans and not any(c[2] == "italic" for p in pages for _, C in seen[p] for c in C); lines = seen
    if drawn:
        at = {p: [] for p in pages}; [at[q[0]].append(q[1:]) for s in doc["sentences"] for q in s["rects"] if q[0] in at]
        if old:  # what a page gave depends on where its sentences stand: only where that is the same it still holds
            same = seen.get("of") == pages; stale = [p for p in pages if not same or seen.get(("at", p)) != repr(at[p])]; [seen.pop(("ink", p), None) for p in stale]; same or seen.pop("faint", None)
            if stale: [known.pop(k) for k in [k for k in known if isinstance(k, tuple)]]
        if "faint" not in seen: n = min(len(pages), 10); seen["faint"] = ink.faint([pdf[pages[(2 * k + 1) * len(pages) // (2 * n)] - 1] for k in range(n)]); seen["of"] = pages
        for p in pages:
            if ("ink", p) not in seen: L = printed(pdf[p - 1], at[p], seen["faint"]); seen["ink", p] = L if any(c[2] for _, C in L for c in C) else []; seen["at", p] = repr(at[p])
        lines = {p: seen["ink", p] for p in pages}
    def get(s):  # the paper is read again after every correction; most sentences are as they were
        if not any(lines[p] for p in s["pages"]): return []
        k = s["text"], repr(s["rects"]), drawn
        if k not in known: known[k] = of(s, lines)
        return [list(e) for e in known[k]]
    common = lambda w: len(w) > 3 and (not words or words.get(w.lower(), 0) >= 5)
    for s in doc["sentences"]: s["em"] = [e for e in get(s) if e[2] == "italic" or all(map(common, re.findall(r"[^\W\d_]+", s["text"][e[0]:e[1]])))]  # spaced letters are often badly recognised, and often a name
    par = {}
    for s in doc["sentences"]: par.setdefault((s["par"], s["kind"]), []).append(s)
    def whole(s):
        n = COUNT.match(s["text"]) if s["kind"] == "heading" else None; n = n.end() if n else 0; left = len(s["text"][n:].strip(" .,;:!?"))
        if n: s["em"] = [[max(a, n), b, k] for a, b, k in s["em"] if b > n]  # the number is often set upright
        return bool(left) and sum(b - a for a, b, _ in s["em"]) > (.6 if drawn and n else .85) * left  # a picture does not show every slanted letter
    for S in par.values():  # a heading or a whole paragraph in italics is set so, nothing in it is stressed
        if all(map(whole, S)) and (S[0]["kind"] != "body" or len(S) > 1): [s.update(em=[]) for s in S]
    doc["emphasis"] = "ink" if drawn else "read"; return doc

@functools.lru_cache(8)
def spelt(people): names = frozenset(w for p in people for w in re.findall(r"[^\W\d_]+", p)); return names, frozenset(n.rstrip("s") for n in names)  # once for all sentences: a book names hundreds
def stressed(s, people=()):
    """What a translation has to show: not the names of persons, which some print in italics throughout"""
    names, bare = spelt(tuple(people))
    person = lambda w: len(w) > 1 and w[-1].rstrip("s") in bare and len(w) < 4 and all(x[0].isupper() or x in ("de", "von", "van") for x in w)  # with the first name
    return [e for e in s.get("em", []) if not person(re.findall(r"[^\W\d_]+", s["text"][e[0]:e[1]])) and not all(w in names or w.rstrip("s") in names or re.fullmatch(r"(?:sche[nrsm]?|von|van|de|und|and|[A-Z])", w) for w in re.findall(r"[^\W\d_]+", s["text"][e[0]:e[1]]))]

def title(text, a, b, lang):
    """A book rather than a stress: the translation has 『』 for it"""
    w = re.findall(r"[^\W\d_]+", text[a:b]); inside = bool(re.search(r"[^\W\d_]", text[:a])) and not re.search(r"[.:!?]\W*$", text[:a])
    if lang == "en": return all(x[0].isupper() for x in w if len(x) > 3) and w[0][0].isupper() and (inside or len(w) > 1)
    return len(w) > 1 and inside and w[0] in ("Der", "Die", "Das", "Ein", "Eine", "Zur", "Zum", "Über", "The", "Vom", "Von")

CITED = re.compile(r".{0,90}?(?:\b(?:1[5-9]|20)\d\d\b|\baaO|\ba\. ?a\. ?O|\bop\. ?cit)")
def key(t): return tuple(w.lower().rstrip("s") for w in re.findall(r"[^\W\d_]+", t))
def count(sentences): return collections.Counter(w.lower() for s in sentences if s["kind"] == "body" for w in re.findall(r"[^\W\d_]+", s["text"]))
def titles(sentences, people, lang, body=None):
    """{sentence: [(from, to)]}: the books. What the notes give with a year is a book wherever it is named, also without its subtitle. lang: a function of the text"""
    known, out, one = set(), {}, set(); body = count(sentences) if body is None else body; E = [(s, stressed(s, people)) for s in sentences if s.get("em")]
    for s, L in E:
        if s["kind"] in ("note", "literature"): known |= {key(s["text"][a:b]) for a, b, how in L if how == "italic" and s["text"][a].isupper() and len(key(s["text"][a:b])) > 1 and CITED.match(s["text"][b:])}
        if s["kind"] == "note": one |= {key(t) for a, b, how in L if how == "italic" and " " not in (t := s["text"][a:b]) and re.search(r"[A-ZÄÖÜ][^\W\d_]+, $", s["text"][:a]) and re.match(r" ?,", s["text"][b:]) and CITED.match(s["text"][b:]) and body[t.lower()] < 5}  # a single word that is more than a title in this paper may be stressed
    heads = {k[:n] for k in known for n in range(2, len(k) + 1)} | one
    for s, L in E:
        t = s["text"]; got = [(a, b) for a, b, how in L if how == "italic" and (title(t, a, b, lang(t)) or t[a].isupper() and key(t[a:b]) in heads)]
        for k, (a, b) in enumerate(got):  # a word whose slant was missed belongs to the title too
            while (m := re.match(r"[\s,.:\-]{1,3}[^\W\d_]+", t[b:])) and key(t[a:b + m.end()]) in heads: b += m.end()
            got[k] = a, b
        got = [(a, b) for k, (a, b) in enumerate(got) if re.findall(r"[^\W\d_]+", t[a:b])[-1].lower() not in SMALL and not any(a < d for _, d in got[:k])]
        if got and s["kind"] not in ("literature", "figure"): out[s["id"]] = got
    return out
def bind(ja, places, books):
    """ja: a translation with the marks <xN>; places: as untag gives them; books: which of them are books. -> ja with 『』 around the books, the other places"""
    bits, at = [], 0; plain = TAG.sub("", ja)
    for t in TAG.split(ja):
        if TAG.fullmatch(t): bits.append([at, t])
        else: bits += [[at + k, c] for k, c in enumerate(t)]; at += len(t)
    put, cut = [], set()
    for p, book in zip(places, books):
        if not book or not p: continue
        a, b = p
        while a < b and plain[a] in " 、（": a += 1
        while a < b and plain[b - 1] in " 、。）": b -= 1
        if plain[a:a + 1] == "「" and plain[b - 1:b] == "」" and b - a > 2: cut |= {a, b - 1}
        elif plain[a - 1:a] == "「" and plain[b:b + 1] == "」": cut |= {a - 1, b}
        if a >= b or "。" in plain[a:b] or "『" in plain[max(0, a - 1):b]: cut -= {a - 1, a, b - 1, b}; continue
        put.append((a, b))
    out, new, done = [], {}, 0; opens, shuts = {a for a, _ in put}, {b for _, b in put}
    for at, t in bits + [[len(plain), ""]]:
        if len(t) > 1: out.append(t); continue
        if at in shuts:  # before the marks that open here, behind those that close
            k = len(out)
            while k and out[k - 1].startswith("<x"): k -= 1
            out.insert(k, "』"); done += 1
        new_at = done
        if at in opens:
            k = len(out)
            while k and out[k - 1].startswith("<x"): k -= 1
            out.insert(k, "『"); done += 1
        new[at] = (at + new_at, at + done)  # an end, a beginning
        if at in cut: done -= 1
        else: out.append(t)
    return "".join(out), [p and (new[p[0]][1], new[p[1]][0]) for p, book in zip(places, books) if not book]

SMALL = set("in an am im ins auf aus bei mit nach von vom vor zu zum zur über unter neben durch für gegen ohne um der die das den dem des ein eine einem einen einer als of to by from with on at the a for as into through".split())
def small(t):
    w = [x.lower() in SMALL for x in re.findall(r"[^\W\d_]+", t)]; return all(w) or w[0] and w[-1]  # a stressed "in" or "on the part of" has no words of its own in Japanese

# In the text sent to the model a stressed place stands between <e1>…</e1>, around the marks of kept words.
TAG = re.compile(r"(</?[ex]\d*>)")
def whole(text, spans): return sum(b - a for a, b in spans) > .85 * len(text.strip(" .,;:!?»«"))
def weave(marked, spans, n=0):
    """marked: the text with the marks <xN> of keep.mark; spans: places in the text without them"""
    out, at, x = [], 0, None; bits = []  # x: where the kept word around this place begins
    for t in TAG.split(marked):
        if TAG.fullmatch(t): bits.append((at, t)); continue
        bits += [(at + k, c) for k, c in enumerate(t)]; at += len(t)
    keep = []; open_ = None
    for p, t in bits:
        if t.startswith("<x") and len(t) > 1: open_ = p
        elif t.startswith("</x") and open_ is not None: keep.append((open_, p))
    spans = [(min([a] + [c for c, d in keep if c < a < d]), max([b] + [d for c, d in keep if c < b < d])) for a, b in spans]
    rank = lambda t: 0 if t.startswith("</x") else 1 if t.startswith("</e") else 2 if t.startswith("<e") else 3 if len(t) > 1 else 4
    bits += [q for k, (a, b) in enumerate(spans, n + 1) for q in ((a, f"<e{k}>"), (b, f"</e{k}>"))]
    return "".join(t for _, t in sorted(bits, key=lambda q: (q[0], rank(q[1]))))
def untag(answer, count, n=0):
    """-> the answer without these marks, [(from, to) in the text without any marks, or None]"""
    out, at, a, b = [], 0, {}, {}
    for t in TAG.split(answer):
        if not TAG.fullmatch(t): out.append(t); at += len(t)
        elif "x" in t: out.append(t)
        else: (b if t[1] == "/" else a).setdefault(t.strip("</e>"), []).append(at)
    good = lambda k: len(a.get(k, [])) == len(b.get(k, [])) == 1 and a[k][0] < b[k][0]
    return "".join(out), [(a[k][0], b[k][0]) if good(k) else None for k in map(str, range(n + 1, n + count + 1))]
def style(parts, spans):
    """Parts of a translation as keep.parts gives them -> the stressed text as [text, "", "em"], a stressed kept word as [original, translation, "kept-em"]"""
    out, at = [], 0
    for p in parts:
        t = p if isinstance(p, str) else p[1]; n = len(t); S = [(max(a - at, 0), min(b - at, n)) for a, b in spans if a < at + n and b > at]
        if not S: out.append(p)
        elif not isinstance(p, str): out.append([p[0], p[1], "kept-em"])
        else:
            k = 0
            for a, b in sorted(S): out += [x for x in (t[k:a], [t[a:b], "", "em"] if t[a:b] else "") if x]; k = max(k, b)
            out += [t[k:]] if t[k:] else []
        at += n
    return out
def fit(ja, spans):
    """Quotation marks and stops stay outside; a title in 『』 is marked already"""
    out = []
    for a, b in spans:
        if ja[max(0, a - 1):a + 1].count("『") or "『" in ja[a:b]: continue
        while a < b and ja[a] in " 「（、": a += 1
        while a < b and ja[b - 1] in " 」）、。": b -= 1
        if a < b: out.append([a, b])
    return out

if __name__ == "__main__":  # look: emphasis.py paper …
    import json, os, time; import names as N; sys.stdout.reconfigure(encoding="utf-8")
    for n in sys.argv[1:]:
        d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", n, "doc.json"), encoding="utf-8")); t = time.time(); add(d, pymupdf.open(d["pdf"])); t = time.time() - t; people = N.people(d["sentences"])
        E = [(s["kind"], s["text"][a:b], k) for s in d["sentences"] for a, b, k in stressed(s, people)]; print("##", n, d["emphasis"], round(t, 1), "s", len(E), collections.Counter((x[0], x[2]) for x in E)); print("  ", [x[1][:60] for x in E if x[0] == "body"][:60]); print("   note", [x[1][:50] for x in E if x[0] == "note"][:14])
