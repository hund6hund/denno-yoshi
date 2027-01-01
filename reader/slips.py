"""Letters the recognition mixed up ("Sdiule"). The likely word goes into the original as well (reread.likely); the PDF stays as it is.
Only for letters that look alike. Where the likely word merely has a letter less, it is wrong as often as right (Sachsen -> Sachen, Humbert -> Hubert): that stays a doubt."""
import re
DOUBT = re.compile(r"「(.+)」は「(.+)」の読み違いらしい")
INSIDE = re.compile(r"(?<![^\W\d_])[a-zß-öø-ÿ][^\W\d_]*[A-ZÄÖÜ][^\W\d_]*[a-zß-öø-ÿ](?![^\W\d_])")  # "deSire"
FIGURE = re.compile(r"(?<!\w)([^\W\d_]{3,}[a-zß-öø-ÿ])([49])(?=[\s.,;:!?)]|$)")  # what ‘ and ’ look like
FRENCH = re.compile(r"(?:le|la|les|une|qui|que|qu|dans|ne|pas|pour|sur|elle|lors|avec|sont)", re.I)

def alike(a, b):
    if a.replace("di", "ch") == b or a.lower() == b != a: return True
    return any(a[:i] + new + a[i + 1:] == b for i, c in enumerate(a) for new in {"c": ["e"], "m": ["rn"]}.get(c, []))
def of(s):
    """-> [[from, to, as read, likely], …] in the text of the sentence. What the reader has found right is left alone."""
    if s.get("checked"): return []
    out, t = [], s["text"]
    for a, b in dict.fromkeys((m[1], m[2]) for d in s.get("doubt", []) if (m := DOUBT.fullmatch(d)) and alike(m[1], m[2])):
        for m in re.finditer(rf"(?<![^\W\d_]){re.escape(a)}(?![^\W\d_])", t):
            near = re.findall(r"[^\W\d_]+", t[:m.start()])[-2:] + re.findall(r"[^\W\d_]+", t[m.end():])[:2]
            if not any(FRENCH.fullmatch(w) for w in near) and not any(x < m.end() and m.start() < y for x, y, *_ in out): out.append([m.start(), m.end(), a, b])  # "le mardi 5 janvier"
    return sorted(out)
def quotes(sentences):
    """-> as paper(…): a small raised quotation mark read as the figure it looks like, "Habermas‘ These" -> "Habermas4 These", "‚Dritten Welt‘" -> ",Dritten Welt4".
    Only if it cannot be a note number: the reference to that note is found elsewhere, or the paper has no notes; nor a name of its own ("type4" beside "type2")."""
    out = {}; notes = any(s["kind"] == "note" for s in sentences); linked = {l["note"] for s in sentences for l in s.get("links", ())}; all_ = None
    for s in sentences:
        if s["kind"] in ("literature", "figure") or s.get("checked"): continue
        for m in FIGURE.finditer(t := s["text"]):
            word, n = m[1], int(m[2])
            if notes and n not in linked or any(f"注番号{n}が見つからない" in d for d in s.get("doubt", ())): continue
            whose = re.search(r"[sßxz]$", word) and re.match(r"\s+\(?[^\W\d_]", t[m.end():]); shut = re.search(r"(?<![^\W\d_])[,‚‘’'](?=[^\W\d_])[^,‚‘’'\d.!?]*$", t[:m.end(1)])
            if not whose and not shut: continue
            if all_ is None: all_ = "\n".join(x["text"] for x in sentences)
            if re.search(rf"(?<!\w){re.escape(word)}(?!{n})\d", all_) or whose and not shut and not re.search(rf"(?<!\w){re.escape(word)}(?!\w)", all_): continue
            out.setdefault(s["id"], []).append([m.start(), m.end(), m[0], word + ("‘" if shut else "'")])
    return out
def paper(sentences):
    """-> {sentence: what of(…) gives}. A confusion of letters comes back in other words of the same scan; a single word that looks like one may be Latin ("sedis")."""
    all_ = {s["id"]: L for s in sentences if s["kind"] not in ("literature", "figure") and (L := of(s))}; seen = {}
    how = lambda a, b: "case" if a.lower() == b else "di" if a.replace("di", "ch") == b else "m" if len(b) > len(a) else "c"
    for L in all_.values():
        for _, _, a, b in L: seen.setdefault(how(a, b), set()).add(a.lower())
    out = {i: L for i, M in all_.items() if (L := [x for x in M if how(*x[2:]) in ("m", "case") or len(seen[how(*x[2:])]) > 1])}
    for i, L in quotes(sentences).items(): out[i] = sorted(out.get(i, []) + L)
    return out
def put_right(t, L):
    for a, b, _, new in reversed(L): t = t[:a] + new + t[b:]
    return t
def words(t, pairs):
    """The same in a few words by themselves"""
    for a, b in pairs: t = re.sub(rf"(?<![^\W\d_]){re.escape(a)}(?![^\W\d_])", b, t)
    return t
def shift(k, L):
    """A place in the text as read -> in the text put right"""
    d = 0
    for a, b, _, new in L:
        if k >= b: d += len(new) - (b - a)
        elif k > a: return a + d + min(k - a, len(new))
    return k + d
