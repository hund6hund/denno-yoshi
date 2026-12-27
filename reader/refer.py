"""Which book a reference in a note means: "Habermas, Faktizität und Geltung, aaO. (FN 15), S. 228" -> the full title given in note 15.
Only what is certain is given; where two books are possible there is no answer.  shelf(): the same book among the items of Zotero; choices(): what it may be.
Works: what the reader has said about a book, for all papers: which item it is, and which one is the original of a translation."""
import difflib, functools, json, os, pickle, re, threading, unicodedata
import cite, disk
RULES = ["read with"] + [os.stat(os.path.join(os.path.dirname(os.path.abspath(__file__)), n)).st_mtime_ns for n in ("refer.py", "cite.py")]  # as they were when this program started: one that is still open after a change must not pass its reading off as the new one

VOL = re.compile(r"\b(?:Band|Bd\.|Bde\.|Vol\.|vol\.|Teil)\s?(\d+|[IVX]+)\b")
AGAIN = re.compile(r"(?<![\w.])(?:a\. ?a\. ?[O0]\b\.?|aaO\b\.?|op\. ?cit\.|loc\. ?cit\.)")
HERE = re.compile(r"(?<![\w.])(?:[Ee]bd\b\.?|[Ee]benda\b\.?|[Ii]bid\b\.?)")
BACK = re.compile(r"\s*,?\s*[\[(]\s*(?:s\. ?)?(?:\S?N|Fn\.?|Anm\.?|Fußn\.?|Fußnote)\s?(\d+)\s*[\])]")
HE = re.compile(r"(?:[Dd]ers|[Dd]ies|[Ii]dem)\b\.?")
CUT = re.compile(rf";\s*|\.\s+(?=(?:[Ss]ee|[Cc]f|Vgl|Siehe)\b)|(?<=[\d.)\]fF])\s+(?:u\.|und|and|sowie)\s+(?=(?:ders|dies)\.|{cite.ONE}(?:\s?/\s?{cite.ONE})?,)")
LEADIN = re.compile(r"(?:(?:vgl|cf|see|siehe|also|auch|dazu|hierzu|ferner|sowie|jetzt|zuerst|and|und|u|in|bei|so)\b\.?,?\s*)+(?=[A-ZÄÖÜÉ»„“\"‘>])", re.I)
IN = re.compile(r"(?:[»«”“\")\d<]|\s),?\s+[Ii]n\s?:?\s+(?=[A-ZÄÖÜÉ]|ders\.|dies\.)")
ENDS = re.compile(r"\s,|,\s*(?=\d|chap|aaO|a\. ?a|[Ee]bd|[Ii]bid|op\.|S\.|p\.|pp\.|[ivxl]+\b|(?:New York|Berlin|Frankfurt|Cambridge|London|München|Tübingen|Stuttgart|Paris|Wien)\b)|[(\[]|\s(?=aaO|a\. ?a\. ?O)")
QUOTED = re.compile(r"\s*(»[^»«]+[«<]|„[^„“”«]+[“”«]|“[^“”]+”|\"[^\"]+\"|»[^»]+?<\.[^«]+«|»>.+?«)")
PAGES = re.compile(r",?\s*(?:hier\s+)?(?:SS?|pp?)\.?\s?\d[\d\s]*(?:[-–]\s?\d+)?\s?f{0,2}\.?(?:\s*(?:u\.|und|,|and)\s*\d+\s?f{0,2}\.?)*\s*\.?\s*$")
OTHER = re.compile(r"[»«„“”\"]|(?<!\d)(?:1[5-9]|20)\d\d(?!\d)|\bS\. ?\d|\b(?:demselben|derselben|same volume)\b")
ARTICLE = re.compile(r"^(?:the|a|an|der|die|das|ein|eine|le|la|les) ")

@functools.lru_cache(50000)
def norm(t):
    t = unicodedata.normalize("NFKD", t.replace("ß", "ss")); t = " ".join(re.findall(r"[^\W_]+", "".join(c for c in t if not unicodedata.combining(c)).lower())); return ARTICLE.sub("", t)
def main(t): return norm(re.split(r"[:.?!](?:\s|$)|\s[-–—]\s", t.strip(" ,.:»«„“”\"<>"))[0])
def close(a, b): return bool(a and b) and (a == b or min(len(a), len(b)) > 11 and difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() > .9 and re.findall(r"\d+", a) == re.findall(r"\d+", b))
def starts(long, short): return bool(short) and (long == short or long.startswith(short + " ") or len(short) > 11 and close(long[:len(short)], short))

class Ref:
    """One reference: where it stands in its sentence, who, what; back: it only points to one that was given before"""
    who, title, vol, year, host, back, quoted = (), "", None, None, None, False, False
    def __init__(self, text, before=None):
        self.text = text; t = text; self.name = ""
        if m := HE.match(t): self.who = before.who if before else (); self.name = before.name if before else ""; t = t[m.end():]
        elif m := re.match(rf"((?:{cite.ONE})(?:\s?(?:/|,|und|and|&|u\.)\s?(?:{cite.ONE}))*?)(?:\s?\((?:Hg|Hrsg|Hgg|eds?)\.\))?\s?[,:]\s", t):
            self.name = m[1]; self.who = tuple(norm(n.split()[-1]) for n in re.split(r"\s?/\s?|\s?,\s?|\s(?:und|and|&|u\.)\s", m[1]) if n.strip()); t = t[m.end():]
        t = t.lstrip(" ,:"); again = min((m.start() for r in (AGAIN, HERE) if (m := r.search(t))), default=None)
        q = QUOTED.match(t); body = t
        if q: self.quoted = True; self.title = q[1].strip(" »«„“”\"<>,"); after = t[q.end():]
        else: e = ENDS.search(t); self.title = t[:e.start()] if e else t; after = t[e.start():] if e else ""
        if again == 0: self.title = ""
        inside = IN.search(t, max(0, (q.end() if q else len(self.title)) - 1)); own = t[:inside.start() + 1] if inside else t
        if inside and self.quoted: self.host = Ref(t[inside.end():], self)
        self.back = again is not None and not (inside and self.quoted and again > inside.end()); v = VOL.search(own); self.vol = v[1] if v else None
        self.same = bool(HERE.match(t)) or bool(self.back and HERE.search(own)); m = AGAIN.search(own); b = BACK.match(own, m.end()) if m else None; self.to = int(b[1]) if b else None
        y = re.findall(cite.YEAR, own if not self.quoted or not inside else t); self.year = y[0][:4] if y else None; self.full = not self.back and bool(y and self.title and self.who)
        s = re.match(rf"(.+?),?\s\(?((?:1[5-9]|20)\d\d)([a-z]?)(?![\d–-])\)?\s*(?:\[(\d{{4}})\])?\s*(?:$|[,:;)])", text)  # "Habermas 1987, S. 110": the rest is in the list of literature
        self.short = None
        if s and re.fullmatch(rf"(?:{cite.ONE})(?:\s?(?:/|,|und|and|&|u\.)\s?(?:{cite.ONE}))*(?: et al\.| u\. ?a\.)?|[Dd]ers\.|[Dd]ies\.", s[1]) and len(s[1].split()) < 7 and not self.quoted:
            self.short = s[2], s[3], s[4]; self.title, self.full, self.year = "", False, s[2]
            if not HE.match(s[1]): self.name = s[1]; self.who = tuple(norm(n.split()[-1]) for n in re.split(r"\s?/\s?|\s?,\s?|\s(?:und|and|&|u\.)\s", re.sub(r" et al\.| u\. ?a\.", "", s[1])) if n.strip())
    def book(self):
        """As it is shown: without the page this one place was after"""
        t = years(self.text.strip(" ,;"))
        if m := HE.match(t): t = self.name + t[m.end():]
        if self.host and self.host.found: t = t[:len(t) - len(self.host.text)] + (self.host.found.book() if self.host.found is not self.host else self.host.text)
        elif m := re.search(r",?\s*hier\s+S\.?[^;]*$", t): t = t[:m.start()]
        elif not self.quoted: t = PAGES.sub("", t)
        return re.sub(r"\s+([,.;])", r"\1", t).strip(" ,;")
    found = None  # the reference that gives the book in full; itself, if this is it

class Entry(Ref):
    """A line of the list of literature"""
    def __init__(self, text, name=""):
        self.text, self.full, self.name, self.same, self.to, self.short, self.letter = text, True, name, False, None, None, None; t = text
        q = re.search(r"[“„»\"]", t); y = re.search(r"\(\s*((?:1[5-9]|20)\d\d)[a-z]?[^)]*\)\.?", t); e = re.search(r"(?<=[^\W\d_]{2})\.\s|(?<=[A-Z]\.)\s(?=[A-Z][a-z]+ [a-z])|,?\s(?:eds?|Hg|Hrsg)\.\s", t)
        y0 = re.match(r"[^\d“„»\"]{3,160}?\s(?:1[5-9]|20)\d\d[a-z]?(?:\s*\[\d{4}\])?\s*[.:]\s", t)  # "Habermas, Jürgen 1990. Die nachholende Revolution. Frankfurt a. M."
        at = y0.end() if y0 else min(x for x in (q.start() if q else 10 ** 6, y.end() if y and y.start() < 160 else 10 ** 6, e.end() if e else 10 ** 6, len(t))); at = y.end() if y and at <= y.start() < at + 2 else at; lead = t[:at]; rest = t[at:].lstrip(" .:")  # "Goethe, J. W. von. (2009). The …"
        self.who = tuple(norm(w) for w in re.findall(r"[^\W\d_][\w'’-]+", re.sub(r"\([^)]*\)", "", lead))); q = QUOTED.match(rest); self.quoted = bool(q)
        self.title = q[1].strip(" “”„»«\"") if q else re.split(r"\.\s|(?<=[?!])\s|\s\(|\.$", rest)[0]; v = VOL.search(rest); self.vol = v[1] if v and not q else None
        years = re.findall(r"(?<!\d)(?:1[5-9]|20)\d\d(?!\d)", t); self.year = y[1] if y else years[-1] if years else None; self.found = self
        m = re.search(r"(?<!\d)((?:1[5-9]|20)\d\d)([a-z]?)(?!\w)\s*(?:\[(\d{4})\])?", t); self.letter = (m[1], m[2], m[3]) if m else None  # how it is called in the text
    def book(self): return self.text
    def inside(self):
        """(title, those who edited or translated it) of the book an essay is printed in"""
        m = self.quoted and re.search(r"[”“\"«»]\s*,?\s*[Ii]n:?\s+(.+?)(?:,\s(?:vol|edited|translated|ed\.|trans\.|\d)|\.\s|\s\(|$)", self.text)
        return (m[1], {norm(w) for w in re.findall(r"[^\W\d_][\w'’-]+", self.text[m.end(1):])} | set(self.who)) if m else None

class Sign(Ref):
    """"CES, 120": a book that is called by its letters, as the list of abbreviations says"""
    def __init__(self, text, sign, entry): self.text, self.sign, self.found, self.who, self.title, self.back, self.full, self.same, self.to, self.short, self.name = text, sign, entry, entry.who, sign, True, False, False, None, None, ""
def signs(doc, books):
    """-> {letters: [(author, Entry)]}, from the list of abbreviations; only what is found in the list of literature"""
    out, on, by, text = {}, False, "", []
    for s in doc["sentences"]:
        if s["kind"] == "heading" and (on or re.fullmatch(r"(?:list of )?abbreviations|siglen(?:verzeichnis)?|abkürzungen|abkürzungsverzeichnis|verzeichnis der (?:siglen|abkürzungen)", s["text"].strip(" .:"), re.I)):
            if on: break
            on = True
        elif on and s["kind"] in ("note", "literature"): break
        elif on:
            if m := re.fullmatch(r"(?:works|writings) (?:by|of) (.+)|(?:werke|schriften) von (.+)", s["text"].strip(" .:"), re.I): by = norm(m[1] or m[2]).split(" ")[-1]; text.append([by, ""])
            elif text or s["text"]: text = text or [["", ""]]; text[-1][1] += " " + s["text"]
    for by, t in text:
        L = list(re.finditer(r"(?<!\S)([A-ZÄÖÜ]{1,6}\d?(?:/[A-Z]{1,6}\d?)?)\s+(?=[“„»\"A-ZÄÖÜ])", t))
        L = [m for k, m in enumerate(L) if not (m[1] in ("A", "I") and k)]
        for m, z in zip(L, [*L[1:], None]):
            title = t[m.end():z.start() if z else len(t)].strip(); v = VOL.search(title); head = norm(re.split(r",? (?:vol|Bd|Band)\b|, by |[”“]$", title.strip("“”„»«\" "))[0])
            hit = [x for x in books if (not by or by in x.who) and (starts(norm(x.title), head) or starts(head, norm(x.title)) and len(norm(x.title)) > 8) and (not v or v[1] == x.vol)]
            if len(hit) == 1: out.setdefault(m[1], []).append((by, hit[0]))
    return out
def signed(t, known, taken=()):
    """-> [(from, to, letters)] in a sentence"""
    if not known: return []
    out = []
    for m in re.finditer(rf"(?<![\w/]){'(?:' + '|'.join(map(re.escape, sorted(known, key=len, reverse=True))) + ')'}(?![\w/’'])(?:,?\s(?:\d+|[ivxl]+\b)(?:\s?[-–]\s?\d+)?(?:n\d+)?(?:,\s\d+(?:\s?[-–]\s?\d+)?)*)?", t):
        s = re.match(r"[A-ZÄÖÜ]+\d?(?:/[A-Z]+\d?)?", m[0])[0]
        if (m.end() > m.start() + len(s) or len(s) > 1 and t[m.start() - 1:m.start()] == "(" and t[m.end():m.end() + 1] == ")") and not any(a < m.end() and m.start() < b for a, b in taken): out.append((m.start(), m.end(), s))
    return out

class Dated(Ref):
    """"(Beck, 2016, p. 116)": in the text itself, by the name and the year of the list of literature; mark: the year as it stands there, rest: what follows it"""
    def __init__(self, text, mark, rest, entry): self.text, self.mark, self.rest, self.found, self.who, self.title, self.back, self.full, self.same, self.to, self.short, self.name = text, mark, rest, entry, entry.who, "", False, False, False, None, None, ""
_N = r"(?:[A-ZÄÖÜØÅÉ]\.[\s-]?)*(?:(?:de|del|della|den|der|des|di|da|dos|du|la|le|van|von|zu|ten|ter)\s)*[A-ZÄÖÜØÅÉÁČŠŽ][\w’'-]*[\w](?:\s(?:(?:de|del|den|der|di|da|dos|du|la|van|von|on|of)\s)*[A-ZÄÖÜØÅÉÁČŠŽ][\w’'-]*[\w])*"
_NAMES = re.compile(rf"({_N}(?:(?:\s?[,;/]\s?(?:&|and|und)?\s?|\s(?:&|and|und|u\.|y|et)\s){_N})*)((?:,?\s(?:et\sal\b\.?|u\.\s?a\.))?)(?:['’]s?)?\s?,?\s*$")
_FIRST = re.compile(r"(?:(?:As|Thus|In|Like|For|While|When|And|But|Yet|Here|Although|Though|Following|With|From|To|See|Also|Both|Since|If|Indeed|However|Moreover|Wie|Nach|Bei|So|Für|Auch|Doch|Mit|Von|In|Im|Vgl|Siehe|Während|Schon|Aber|Und)\b[.,]?\s+)+")
_YEAR = re.compile(r"(?<![\w–-])(?:((?:1[5-9]|20)\d\d)/)?((?:1[5-9]|20)\d\d)([a-z]?)(?![\w–-])(?:\s?\[(\d{4})\])?")  # "1959/2000": first, and in this edition
_PAGE = re.compile(r"\s?[,:]\s?(?:(?:pp?|SS?)\.?\s?)?(?!(?:1[5-9]|20)\d\d[a-z]?(?!\w))[\divxl]+(?:\s?[-–]\s?\d+)?(?:\s?ff?\b\.?)?(?:,\s?(?!(?:1[5-9]|20)\d\d)\d+(?:\s?[-–]\s?\d+)?)*(?!\w)")
def dated(t, books):
    """-> [(from, to, Dated)] in a sentence. Only the one book of the list with these names and this year"""
    first = lambda x: re.split(r"\(?(?:1[5-9]|20)\d\d", x.text)[0]
    def who(name, x):
        """Is this name the first in that line?"""
        i = re.match(r"((?:[^\W\d_]\.[\s-]?)+)\s*", name); w = name[i.end() if i else 0:].split(); line = norm(x.text) + " "
        if re.fullmatch(r"[A-Z]{3,}", name) and name == "".join(c for c in first(x) if c.isupper()): return True  # "IPCC"
        for k in range(len(w)):
            n = norm(" ".join(w[k:]))
            if not n or not line.startswith(n + " "): continue
            given = i[1] if i and not k else w[0] if k else ""; own = re.match(r"[^,]+,\s*([^\W\d_])", x.text)
            return not given or not own or norm(own[1]) == norm(given[0])
        return False
    def book(names, others, y):
        L = [n for n in re.split(r"\s?[,;/]\s?(?:(?:&|and|und)\s)?|\s(?:&|and|und|u\.|y|et)\s", re.sub(r"['’]s?$", "", names)) if n.strip()]; more = lambda x: bool(re.search(r"&|;|\s(?:and|und|y|et)\s|/", first(x)))
        C = [x for x in books if x.letter and x.letter[:2] == (y[2], y[3]) and (not y[4] or x.letter[2] == y[4]) and (not y[1] or x.letter[2] in (None, y[1])) and who(L[0], x) and (more(x) if others or len(L) > 1 else not more(x)) and all(set(norm(re.sub(r"^(?:[^\W\d_]\.[\s-]?)+", "", n)).split()[-1:]) <= {w for q in x.who for w in q.split()} for n in L[1:])]
        if len(C) > 1 and not others: C = [x for x in C if len(x.who) == min(len(x.who) for x in C)]
        return C[0] if len(C) == 1 else None
    out = []
    for m in re.finditer(r"[(\[]((?:[^()\[\]]|\[[^\[\]]*\]){4,600})[)\]]", t):
        at = m.start(1)
        for part in re.split(r"(;)", m[1]):
            a = at; at += len(part); names = None; end = 0; start = a
            for y in _YEAR.finditer(part):
                n = _NAMES.search(part[end:y.start()]) if part[end:y.start()].strip(" ,&") else None
                if n: names = n[1], n[2]; start = a + end + n.start(1); k = _FIRST.match(names[0]); names = (names[0][k.end():], n[2]) if k else names; start += k.end() if k else 0
                elif names is None and not part[:y.start()].strip() and a == m.start(1) and (n := _NAMES.search(t[max(0, m.start() - 200):m.start()])): k = _FIRST.match(n[1]); k = k.end() if k else 0; names = n[1][k:], n[2]; start = max(0, m.start() - 200) + n.start(1) + k
                elif names is None or part[end:y.start()].strip(" ,&") not in ("", "and", "und"): names = None; end = y.end(); continue
                else: start = a + y.start()
                p = _PAGE.match(part, y.end()); end = p.end() if p else y.end(); x = book(*names, y)
                stop = a + end + (start < m.start() and t[a + end] in ")]")  # "Beck (2016)"
                if x: out.append((start, stop, Dated(t[start:stop], y[2] + y[3], part[y.end():end], x)))
    return out

def literature(doc):
    out, last = [], ""
    for s in doc["sentences"]:
        if s["kind"] != "literature": continue
        t = s["text"]
        if not s["first"] and out: out[-1] += " " + t; continue
        if m := re.match(r"[—–-]{2,}\s*[.,]?\s*", t): t = last + ". " + t[m.end():]
        else: last = re.split(r"\.\s|\s[“„\"»(]", t)[0]
        out.append(t)
    return [Entry(t) for t in out]

def years(t):
    """A year in which a scan has a letter for a figure, "19S1"; nothing moves"""
    return re.sub(r"(?<!\w)(1[5-9]|20)([\dSOoIlB]{2})(?!\w)", lambda m: m[1] + m[2].translate(str.maketrans("SOoIlB", "800118")), t)
SHORT = re.compile(rf"(?<![\w-]){cite.ONE}\s?\((?:1[5-9]|20)\d\d[a-z]?\)(?:,\s?(?:S\.\s?)?\d+(?:\s?[-–]\s?\d+)?(?:\s?ff?\b\.?)?)?")  # "R. Rorty (1981), 191": given in full in a note before
def pieces(t):
    """-> [(from, to)]: every single reference of a sentence"""
    out = []
    for a, b in cite.find(t):
        bare, at = cite._blank(t[a:b]), 0
        for m in [*CUT.finditer(bare), None]:
            x, y = a + at, a + (m.start() if m else b - a); at = m.end() if m else 0
            if k := LEADIN.match(t, x, y): x = k.end()
            while y > x and t[y - 1] in " ,;": y -= 1
            if y - x > 3: out.append((x, y))
    for m in SHORT.finditer(t):
        a, b = m.span(); k = LEADIN.match(t, a, b); a = k.end() if k else a; over = [x for x in out if x[0] < b and a < x[1]]
        if all(x[0] >= a and x[1] <= b for x in over): out = [x for x in out if x not in over] + [(a, b)]
    return sorted(out)

def read(doc):
    """-> {sentence: [(from, to, Ref)]}. Ref.found is the reference or the line that gives the book in full, or None"""
    out, notes, words, whole, order, books = {}, {}, {}, {}, [], literature(doc)
    for s in doc["sentences"]:
        if s["kind"] != "note": continue
        key = (s.get("part"), s["note"], s["par"]); L = notes.setdefault(key, [])
        if not L: order.append(L)
        words.setdefault(key, []); at = 0
        clean = years(s["text"]); whole[key] = whole.get(key, "") + " " + clean
        for a, b in pieces(clean):
            words[key].append(clean[at:a]); at = b  # what is said before each reference
            r = x = Ref(clean[a:b], L[-1] if L else None)
            while x: x.text = s["text"][b - len(x.text):b]; x = x.host  # shown as it stands there
            r.at = (order.index(L) if L else len(order) - 1, len(L), s.get("part")); r.L = L; r.said = words[key]; r.n = len(L); L.append(r); out.setdefault(s["id"], []).append((a, b, r)); words[key], r.said = [], " ".join(r.said)
        words[key].append(clean[at:])
    # the notes in their order, also those that name nothing
    rows, seen = [], {}
    for s in doc["sentences"]:
        if s["kind"] == "note" and (k := (s.get("part"), s["note"], s["par"])) not in seen: seen[k] = len(rows); rows.append((k, notes[k]))
    for k, (key, L) in enumerate(rows):
        for r in L: r.k = k
    fits = lambda r, x: (not r.who or bool(set(r.who[-1:] if isinstance(r, Entry) else r.who) & set(x.who))) and starts(norm(x.title), norm(re.sub(r"\(.*", "", r.title))) and (not r.vol or not x.vol or r.vol == x.vol)
    def one(L):
        L = [x.found for x in L if x.found]; L = [x for n, x in enumerate(L) if not any(x is y or same(x, y) for y in L[:n])]; return L[0] if len(L) == 1 else None
    def same(x, y): return bool(set(x.who) & set(y.who)) and close(main(x.title), main(y.title)) and x.vol == y.vol and bool(x.quoted) == bool(y.quoted)
    by, own = {}, {}  # who -> the references to them, and their books in the list: so that not all of a book are gone through for each one
    for n, x in enumerate(books):
        for w in set(x.who): own.setdefault(w, []).append((n, x))
    for k, (_, L) in enumerate(rows):
        for n, x in enumerate(L):
            for w in set(x.who): by.setdefault(w, []).append((k, n, x))
    def solve(r, k, L, depth=0):
        if r.found or depth > 6: return r.found
        if not r.back and (r.full or r.host): r.found = r
        elif r.short:
            r.found = one([x for x in books if x.letter == r.short and r.who and set(r.who) <= set(x.who) and x.who[0] == r.who[0]])
            if not books and r.who and not r.short[1]:  # given in full before; not if something of that year was named there that could not be made out
                X = [x for _, X in rows[:k] for x in X] + L[:next((n for n, x in enumerate(L) if x is r), 0)]; mine = [x for x in X if x.found is x and x.year == r.year and set(r.who) == set(x.who)]
                if not any(r.year in " ".join(words[key] + [x.text for x in X if not x.found and not SHORT.fullmatch(x.text)]) and set(r.who) & set(norm(whole[key]).split()) for key, X in rows[:k]): r.found = one([x.host if x.host and x.host.who else x for x in mine])  # the year of an essay is that of its book
        elif r.same:
            n = next((n for n, x in enumerate(L) if x is r or x.host is r), 0); back = L[n - 1] if n else rows[k - 1][1][0] if k and len(rows[k - 1][1]) == 1 and rows[k - 1][0][0] == rows[k][0][0] else None
            if back and OTHER.search(L[n].said if n else back.said + " " + " ".join(words[rows[k - 1][0]])): back = None  # something else was named there as well
            if back and not r.title: r.found = solve(back, back.k, rows[back.k][1], depth + 1)
        elif r.to:
            T = [(j, x) for j, (key, X) in enumerate(rows[:k + 1]) if key[1] == r.to and key[0] == rows[k][0][0] for x in X if x is not r]
            C = [(j, x) for j, x in T if (r.title and fits(r, x)) or (not r.title and (r.who and set(r.who) & set(x.who) or len(T) == 1))]
            for j, x in C: solve(x, j, rows[j][1], depth + 1)
            C = [x for _, x in C]; r.found = one(C) or (C[0] if len(C) == 1 and not C[0].back else None)
        elif r.title or r.who and r.back:
            n = next((n for n, x in enumerate(L) if x is r), 0); near = {(j, m): x for w in r.who for j, m, x in by.get(w, ()) if (j, m) < (k, n)}; old = [near[p] for p in sorted(near) if near[p].found is near[p]]  # who is named by r is asked for in any case
            ok = (lambda x: bool(r.who) and fits(r, x)) if r.title else (lambda x: bool(x.title) and " " in x.name.strip() and set(r.who) == set(x.who))
            theirs = {n: x for w in r.who for n, x in own.get(w, ())}; theirs = [theirs[n] for n in sorted(theirs) if ok(theirs[n])]
            r.found = one(theirs) or (None if theirs else one([x for x in old if ok(x)]))
        return r.found
    for k, (key, L) in enumerate(rows):
        for r in L:
            if r.host: solve(r.host, k, L)
            solve(r, k, L)
    listed = [x for x in books if x.letter]
    for s in doc["sentences"] if listed else ():
        if s["kind"] in ("body", "quote", "note") and (new := dated(s["text"], listed)):
            L = out.get(s["id"], []); free = lambda a, b: not any(r.found and x < b and a < y for x, y, r in L)
            new = [x for x in new if free(x[0], x[1])]; out[s["id"]] = sorted([x for x in L if x[2].found or not any(a < x[1] and x[0] < b for a, b, _ in new)] + new, key=lambda x: x[0])
            if not out[s["id"]]: del out[s["id"]]
    known = signs(doc, books)
    for s in doc["sentences"] if known else ():
        if s["kind"] not in ("body", "quote", "note"): continue
        L = out.get(s["id"], []); new = []
        for a, b, r in L:
            C = [x for by, x in known.get(r.title.strip(), []) if not r.who or by in r.who] if not r.found else []
            if len(C) == 1: r.found, r.sign, r.back = C[0], r.title.strip(), True
        for a, b, w in signed(s["text"], known, [(a, b) for a, b, r in L if r.found]):
            if len(known[w]) == 1: new.append((a, b, Sign(s["text"][a:b], w, known[w][0][1])))
        if new: out[s["id"]] = sorted([x for x in L if x[2].found or not any(a < x[1] and x[0] < b for a, b, _ in new)] + new, key=lambda x: x[0])
    return out

def kept(folder, doc=None):
    """read(), kept in the folder of the paper until its reading or these rules change: a whole book takes seconds"""
    f, d = os.path.join(folder, "refs.pkl"), os.path.join(folder, "doc.json"); stamp = [os.stat(d).st_mtime_ns, *RULES]
    try:
        with open(f, "rb") as h: old, out = pickle.load(h)
        if old == stamp: return out
    except Exception: pass  # not there yet, or of an older make
    if doc is None:
        with open(d, encoding="utf-8") as h: doc = json.load(h)
    out = read(doc)
    for x in [y for L in out.values() for *_, r in L for y in (r, r.found, r.host) if y is not None]: [x.__dict__.pop(k, None) for k in ("L", "said", "k", "at", "n")]  # only needed while reading
    part = f"{f}.{os.getpid()}-{threading.get_ident()}"
    try:
        with open(part, "wb") as h: pickle.dump((stamp, out), h)
        os.replace(part, f)
    except OSError:
        try: os.remove(part)
        except OSError: pass
    return out

def cited(r):
    """The pages a reference names, as they are printed: the one that is meant ("hier S. 626"), otherwise the first of every stretch"""
    t = r.text; here = re.search(r"\bhier:?\s+(?:SS?|pp?)\.?\s?(\d.*)$", t); unit = list(re.finditer(r"(?<![\w.])(?:SS?|pp?)\.?\s?(?=\d)", t))
    if isinstance(r, Dated): t = re.sub(r"^\s?[,:]\s?(?:(?:pp?|SS?)\.?\s?)?", "", r.rest)
    elif here: t = here[1]
    elif isinstance(r, Sign): t = t[len(r.sign):].lstrip(", ")
    elif unit: t = t[unit[-1].end():]
    elif not r.full and (m := re.search(r",[”“\"]?\s(\d+(?:\s?[-–]\s?\d+)?(?:,\s\d+(?:\s?[-–]\s?\d+)?)*)\s*$|[,”]\s([ivxl]+)(?:[-–][ivxl]+)?\s*$", t)): t = m[1] or m[2]
    elif r.full and (m := re.search(r"(?<!\d)(?:1[5-9]|20)\d\d,\s?(\d+(?:\s?[-–]\s?\d+)?)(?:\s?ff?\.?)?\s*$", t)): t = m[1]  # "Frankfurt am Main 1981, 287"
    else: return []
    m = re.match(r"\d+(?:\s?[-–]\s?\d+)?(?:\s?ff?\b\.?)?(?:\s*(?:,|u\.|und|and|&)\s*\d+(?:\s?[-–]\s?\d+)?(?:\s?ff?\b\.?)?)*|[ivxl]+", t)
    return list(dict.fromkeys(re.findall(r"(?<![\d–-])(?<![–-]\s)\d+|^[ivxl]+", m[0])))[:4] if m else []

# the shelf
def item(d):
    """What is needed of an item of Zotero"""
    return dict(key=d["key"], kind=d["itemType"], who={norm((c.get("lastName") or c.get("name") or "").split(" ")[-1]) for c in d.get("creators", []) if c.get("lastName") or c.get("name")} | {norm(c["lastName"]) for c in d.get("creators", []) if c.get("lastName")},
                title=main(d.get("title", "")), whole=norm(d.get("title", "")), vol=(re.findall(r"\d+|[IVX]+", d.get("volume") or "") or [None])[0] if d["itemType"] == "book" else None, year=(re.findall(r"(?:1[5-9]|20)\d\d", d.get("date", "")) or [None])[0],
                name=next((c.get("lastName") or c.get("name") or "" for c in d.get("creators", [])), ""), head=re.split(r":\s|\.\s|\s[–—]\s", d.get("title", ""))[0].strip(), lang=(d.get("language") or "").lower()[:2].replace("ge", "de").replace("jp", "ja"))
def called(i):
    """An item in a line of a list"""
    return " ".join(x for x in (i["name"], i["year"]) if x) + "　" + i["head"]
def alike(a, b): return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
def numbers(t): return re.findall(r"\d+|\b[ivx]+\b", t)
def equal(a, b):
    """The same title; a letter may be read wrongly, but Dialectics is not Dialektik"""
    return bool(a and b) and (a == b or min(len(a), len(b)) > 15 and alike(a, b) > .955 and numbers(a) == numbers(b))
def people(x): return {w for n in x.who for w in (n, n.split(" ")[-1])}
def source(b, i):
    """A translation into English is named, and this item is German: "Minima Moralia" is called so in both"""
    return i["lang"] == "de" and bool(re.search(r"\b[Tt]ranslat(?:ed|ion)\b|\b[Tt]rans\.", b.text))
def shelf(r, items):
    """-> the key of the one item that is this book, or the book this piece is printed in; None where that is not certain"""
    def look(x, kinds):
        who = people(x); full = norm(x.text); L = [i for i in items if kinds(i["kind"]) and i["who"] & who and equal(i["title"], main(x.title)) and not source(x, i)]
        if x.vol: L = [i for i in L if i["vol"] == x.vol or not i["vol"] and i["whole"] != i["title"] and i["whole"][len(i["title"]) + 1:][:25] in full]
        else: L = [i for i in L if not i["vol"]]  # one volume of several
        if len(L) > 1: L = [i for i in L if i["year"] == x.year]
        return L[0]["key"] if len(L) == 1 else None
    b = r.found
    if not b: return None
    if not b.quoted: return look(b, lambda k: k not in ("bookSection", "journalArticle") or isinstance(b, Entry) and k != "bookSection")
    if isinstance(b, Entry) and (own := look(b, lambda k: k != "book")): return own
    if isinstance(b, Entry): h = b.inside(); L = [i for i in items if h and i["kind"] == "book" and i["who"] & h[1] and equal(i["title"], main(h[0])) and not source(b, i)]; return L[0]["key"] if len(L) == 1 else None
    h = b.host and b.host.found; return look(b, lambda k: k != "book") or (look(h, lambda k: k == "book") if h else None)

def choices(r, items):
    """The items that may be this book, where shelf() could not say: two that are called the same, or a title that is close to it. The nearest first."""
    b = r.found
    if not b: return []
    who, text, t = people(b), " " + norm(b.text) + " ", main(b.title); out = []; h = b.inside() if isinstance(b, Entry) else b.quoted and b.host and b.host.found and (b.host.found.title, people(b.host.found)) or None
    for i in items:
        k = 0; book = i["kind"] == "book"
        if b.vol and i["vol"] and b.vol != i["vol"] or not h and numbers(i["title"]) != numbers(t): continue  # "Nachmetaphysisches Denken II" is another book
        if i["who"] & who and (b.quoted != book or isinstance(b, Entry) and not b.quoted):
            k = alike(i["title"], t) if min(len(i["title"]), len(t)) > 9 else i["title"] == t
            if not b.quoted and len(i["whole"].split()) > 3 and " " + i["whole"] + " " in text: k = max(k, .95)
        if h and book and i["who"] & h[1]: k = max(k, alike(i["title"], main(h[0])) if len(i["title"]) > 9 else 0)
        if k > .8 or h and book and k > .8 and i["who"] & (h[1] - who): out.append((-k, i["key"], i))
    return [i for _, _, i in sorted(out, key=lambda x: x[:2])][:6]
def translated(r, i):
    """Is this item, taken for the book, another book by its title: the original, not the one that is named?"""
    b = r.found; h = b.inside() if isinstance(b, Entry) else None
    return source(b, i) or not equal(i["title"], main(b.title)) and " " + i["whole"] + " " not in " " + norm(b.text) + " " and not (h and i["who"] & h[1] and alike(i["title"], main(h[0])) > .8)

def originals(r, items, words="", german=False):
    """What stands in the shelf by the author of this book, German first and Japanese last; or, with words, whatever has them. german: the book is in German itself, so its original is not"""
    W = norm(words).split(); L = [i for i in items if (all(w in " ".join([*i["who"], i["whole"], i["year"] or ""]) for w in W) if W else i["who"] & people(r.found))]
    return sorted(L, key=lambda i: ({"de": 1 if german else -1, "ja": 2}.get(i["lang"], 0), i["year"] or "", i["title"], i["key"]))

def one(a, b):
    """Do these two name the same book, as far as the words tell?"""
    x, y = a.found, b.found; return bool(people(x) & people(y)) and equal(main(x.title), main(y.title)) and x.vol == y.vol and bool(x.quoted) == bool(y.quoted)

class Works:
    """data/works.json: {"same": {book: item or ""}, "original": {book: item}}. "" : none of those that were offered"""
    def __init__(self, path): self.path = path; self.read()
    def read(self):
        self.d, self.bad = {}, False
        try:
            with open(self.path, encoding="utf-8") as f: self.d = json.load(f)
        except OSError: pass
        except ValueError: self.bad = True
    def name(self, r):
        b = r.found; w = b.who[0] if isinstance(b, Entry) and re.match(r"[^\s]+(?: [^\s]+)?,", b.text) else b.who[-1 if isinstance(b, Entry) else 0].split(" ")[-1] if b.who else ""
        return " | ".join(x for x in (w, main(b.title) or norm(b.text)[:120], b.vol) if x)  # without a title the whole line, so that no two are taken for one
    def get(self, what, r): return self.d.get(what, {}).get(self.name(r)) if r.found else None
    def put(self, what, r, key):
        """key None: forget it"""
        self.read(); self.bad and disk.aside(self.path); D = self.d.setdefault(what, {}); D.pop(self.name(r), None)
        if key is not None: D[self.name(r)] = key
        with open(self.path + ".tmp", "w", encoding="utf-8") as f: json.dump(self.d, f, ensure_ascii=False, indent=1)
        disk.replace(self.path + ".tmp", self.path)
