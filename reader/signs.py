"""What a reader marks with a pencil: words that turn the argument, words that belong together, enumerations. German and English.
The words are chosen after two guides to academic German; see docs/taiyaku-forms.md. Verbs and "um … zu" are found by ../ner/verbs.py."""
import json, os, re, zlib
import cite

GROUPS = ("reason", "contrast", "result", "pair", "list", "verb", "name")
one = lambda words: r"(?<![\w-])(?:" + "|".join(words.split("|")) + r")(?![\w-])"
WORDS = {
    "de": [("list", one(r"[Aa]uf der (?:einen|anderen|andern) Seite|[Ee]inerseits|[Aa]nd(?:er|r)erseits|[Ee]rstens|[Zz]weitens|[Dd]rittens|[Vv]iertens|[Ff]ünftens|[Ss]echstens")),
           ("result", one(r"[Aa]lso|[Dd]aher|[Dd]eshalb|[Dd]eswegen|[Ff]olglich|[Ss]omit|[Mm]ithin|[Dd]emnach|[Ii]nfolgedessen|[Dd]emzufolge|[Dd]ementsprechend|[Ss]o da(?:ß|ss)|[Ss]oda(?:ß|ss)")),
           ("reason", one(r"[Ww]eil|[Dd]enn|[Nn]ämlich")),
           ("contrast", one(r"[Aa]ber|[Dd]och|[Jj]edoch|[Dd]ennoch|[Gg]leichwohl|[Tt]rotzdem|[Nn]ichtsdesto(?:weniger|trotz)|[Aa]llerdings|[Ff]reilich|[Ii]ndes(?:sen)?|[Hh]ingegen|[Dd]agegen|[Dd]emgegenüber|[Vv]ielmehr|[Ss]ondern|[Zz]war|[Oo]bwohl|[Oo]bgleich|[Oo]bschon|[Ww]enngleich|[Ww]iewohl|[Jj]edenfalls"))],
    "en": [("list", one(r"[Ff]irstly|[Ss]econdly|[Tt]hirdly|[Ff]ourthly|[Oo]n the (?:one|other) hand")), ("list", r"(?:^|(?<=[.;:—–(] )|(?<=[—–(])|(?<=[ ,] and )|(?<=[ ,] but ))(?:[Ff]irst|[Ss]econd|[Tt]hird|[Ff]ourth|[Ff]ifth)(?=,)"),
           ("result", one(r"[Tt]herefore|[Tt]hus|[Hh]ence|[Cc]onsequently|[Aa]ccordingly|[Aa]s a result(?! of)")),
           ("reason", one(r"[Bb]ecause(?! of)")),
           ("contrast", one(r"[Bb]ut|[Hh]owever|(?<!not )(?<!as )[Yy]et|[Nn]evertheless|[Nn]onetheless|[Nn]otwithstanding|[Aa]lthough|(?<!as )(?<!As )[Tt]hough|[Ee]ven so|[Ww]hereas|[Cc]onversely|[Aa]lbeit|[Aa]dmittedly|[Gg]ranted(?=,| that)|[Dd]espite|[Ii]n spite of|[Rr]ather(?! than)|[Ii]nstead(?! of)|[Ii]n contrast|[Bb]y contrast|[Oo]n the contrary|[Tt]o be sure|[Oo]f course"))]}
WORDS = {k: [(g, re.compile(p)) for g, p in L] for k, L in WORDS.items()}
NEAR = r"(?:(?![.;:!?] )[^;]){0,260}?"  # what may stand between the two: not the end of a sentence in a quotation
PAIRS = {"de": [r"\b([Ww]eder)\b%s\b(noch)\b", r"\b([Ee]ntweder)\b%s\b(oder)\b", r"\b([Ss]owohl)\b%s\b(als auch|wie auch)\b", r"\b([Ss]owohl)\b%s\b(als|wie)\b", r"\b([Nn]icht (?:nur|bloß|allein))\b%s\b(sondern(?: auch)?)\b", r"\b([Jj]e)\b%s, (desto|umso|um so)\b", r"\b([Ii]nso(?:fern|weit))\b%s, (als)\b"],
         "en": [r"\b([Nn]either)\b%s\b(nor)\b", r"\b([Ee]ither)\b%s\b(or)\b", r"\b([Nn]ot only)\b%s\b(but(?: also)?)\b"]}
PAIRS = {k: [re.compile(p % NEAR) for p in L] for k, L in PAIRS.items()}
TO = re.compile(r"(?<![\w-])([Zz]um) ([Ee]inen|[Aa]nder(?:e?n|em)|[Ee]rsten|[Zz]weiten|[Dd]ritten|[Vv]ierten)(?![\w-])")

DEGREE = re.compile(r"(?i)(?<![\w-])(?:an?|the|this|these|those|some|his|her|its|their|my|our|very|would|[Ii]’d|[Ii]'d) $")  # "these rather dusty questions", "would rather"

def tos(text):
    """"Zum zweiten geht es um …" counts, "zum zweiten Mal", "zum zweiten und entscheidenden Einwand" and "zum anderen Geschlecht" do not"""
    L = list(TO.finditer(text)); both = {m[2].lower()[:3] for m in L} >= {"ein", "and"}
    for m in L:
        rest = text[m.end():]; noun = re.match(r" [A-ZÄÖÜ]| (?:und|oder|,) ?[a-zäöüß]+e[nr] [A-ZÄÖÜ]| [a-zäöüß]+en [A-ZÄÖÜ]", rest); fixed = re.match(r" Male?\b", rest)
        if not fixed and (not noun or both and m[2].lower()[:3] in ("ein", "and") or m[2][0].isupper()): yield m.span()
def words(text, lang):
    """-> [(group, [(from, to)])]; what belongs together is one mark with two places"""
    out, taken = [], []; free = lambda a, b: not any(a < d and c < b for c, d in taken)
    def put(g, *L):
        L = [x for x in L if free(*x)]
        if L: out.append((g, L)); taken.extend(L)
    for g, p in WORDS.get(lang, ()):
        for m in p.finditer(text):
            if m[0] != "rather" or not DEGREE.search(text, 0, m.start()): put(g, m.span())
    if lang == "de": [put("list", x) for x in tos(text)]
    for p in PAIRS.get(lang, ()):
        for m in p.finditer(text):
            L = [x for x in (m.span(1), m.span(2)) if free(*x)]
            if len(L) == 2 or re.match("sondern|but", m[2]): put("pair", *L)
    return out

class Found:
    """What ../ner/verbs.py wrote for a paper"""
    def __init__(self, folder): self.path, self.stamp, self.data = os.path.join(folder, "verbs.json"), None, {}
    def news(self):
        """Is there more of it than before?"""
        try: t = os.stat(self.path).st_mtime_ns
        except OSError: t = None
        if t == self.stamp: return False
        try:
            with open(self.path, encoding="utf-8") as f: self.data = json.load(f)
        except (OSError, ValueError): return False
        self.stamp = t; return True
    def lacks(self, sentences, made): self.news(); seen = self.data.get("seen", {}) if self.data.get("made") == made else {}; return any(seen.get(s["id"]) != zlib.crc32(s["text"].encode("utf-8")) for s in sentences if s["kind"] in ("body", "quote", "note"))
    def of(self, s):
        L = self.data.get("marks", {}).get(s["id"], ()); return [("pair" if w == "zu" else "verb", [(a, b), (c, d)]) for w, a, b, c, d in L] if L and self.data["seen"].get(s["id"]) == zlib.crc32(s["text"].encode("utf-8")) else []

QUOTED = re.compile(r"(?<=[»„“])[^»„«”“]{25,}(?=[«”“])|(?<=»)[^«]{25,}$|(?<=“)[^”]{25,}$")
def tongues(text, language):
    """-> [(language, the text with blanks for what is in another one)]: a German sentence may quote an English one, whose "also" is another word. language: tells that of a text"""
    rest, out = text, []
    for m in QUOTED.finditer(text): rest = rest[:m.start()] + " " * len(m[0]) + rest[m.end():]
    own = language(rest) if len(rest.split()) > 3 else language(text); rest = text
    for m in QUOTED.finditer(text):
        l = language(m[0]) if len(m[0].split()) > 7 else own
        if l != own: rest = rest[:m.start()] + " " * len(m[0]) + rest[m.end():]; out.append((l, " " * m.start() + m[0] + " " * (len(text) - m.end())))
    return [(own, rest)] + out
def look(s, language, found=None, people=lambda text: ()):
    """All marks of a sentence. people: gives the places of the persons named in a text. In a note what only names a book is left as it is."""
    if s["kind"] not in ("body", "quote", "note"): return []
    t = s["text"]; T = tongues(t, language); out = [m for l, x in T for m in words(x, l)]
    if found: taken = {x for _, L in out for x in L}; out += [m for l, x in T if l == "de" for m in found.of(s) if not taken & {*m[1]} and all(x[a:b].strip() for a, b in m[1])]
    out += [("name", [x]) for x in people(t)]
    if s["kind"] == "note": books = cite.find(t); out = [m for m in out if not any(a < d and c < b for a, b in m[1] for c, d in books)]
    return out
