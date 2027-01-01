"""The table of contents of a paper, in the words of the original: [dict(text, level, page, id)]
page: sheet of the PDF; id: the sentence with which the part begins, None if only the page is known.
What it is made from: what the paper brings along itself (doc["contents"], for formats that name their parts); else the printed
page of contents or the bookmarks of the PDF, whichever tells more; else the headings that were seen in the text.
The reading (extract.py) is not touched by any of this."""
import difflib, json, os, re, statistics, sys
import pymupdf
import disk

HEAD = re.compile(r"\W*(?:[\divxlc]+\s+)?(?:(?:table of |detailed |analytical )?contents|inhalt|inhaltsverzeichnis|inhaltsübersicht|table des matières|sommaire)(?:\s+[\divxlc]+)?\W*", re.I)
COVER = re.compile(r"\W*(front |back )?(cover|title|half.?title|series|copyright|imprint|dedication|frontispiece|titel|titelseite|umschlag|impressum|widmung)( page| ?seite)?s?\W*", re.I)
BOOKS = (r"literatur(?:verzeichnis|angaben|hinweise|liste|nachweise?|auswahl|empfehlungen)?|(?:quellen|literatur|abkürzungs|siglen)-? und (?:literatur|quellen)\w*|(?:quellen|schriften)verzeichnis|schrifttum(?:sverzeichnis)?|verzeichnis der (?:\w+ )?(?:literatur|schriften|quellen)|(?:primär|sekundär|auswahl)literatur"
    r"|(?:zitierte|verwendete|benutzte|benützte|angeführte|ausgewählte|weiterführende|weitere) literatur|(?:auswahl|kurz)?bibliogra(?:ph|f)ie|literature cited|(?:list of |selected |select )?(?:references|bibliography)|reference list|works consulted|(?:suggest\w+ (?:for )?|recommended )?(?:further )?readings?(?: list)?(?=\W*$)|(?:(?:primary|secondary) )?sources(?=\W*$)|quellen(?=\W*$)")
FRONT = re.compile(r"\W*(list of |select(ed)? )?(preface|foreword|acknowledge?ments?|abbreviations|introduction|conclusion|epilogue|afterword|postscript|appendix|notes?|endnotes|bibliography|references|works cited|index|contributors|glossary|"
    r"vorwort|vorbemerkung|geleitwort|einleitung|einführung|schluss|schluß|nachwort|anhang|anmerkungen|" + BOOKS + r"|abkürzungen|abkürzungsverzeichnis|siglen|drucknachweise|nachweise|register|(personen|namen|sach)-?(und sach)?register|autorenverzeichnis|zu den autoren)\b", re.I)
BACK = re.compile(r"\W*(notes|endnotes|bibliography|references|works cited|(name |subject )?index|anmerkungen|" + BOOKS + r"|(personen|namen|sach)-?(und sach)?register|register)\b", re.I)
NTH = "erste[rs]?|zweite[rs]?|dritte[rs]?|vierte[rs]?|fünfte[rs]?|sechste[rs]?|siebte[rs]?|achte[rs]?|neunte[rs]?|zehnte[rs]?"; COUNT = "one|two|three|four|five|six|seven|eight|nine|ten"
KINDS = [(k, re.compile(p)) for k, p in (  # how a title is numbered
    ("part", rf"(?i:(?:part|teil|book|buch|abteilung)\s+(?:[ivx]+|\d+|{COUNT})\b|(?:{NTH})\s+(?:teil|buch|abteilung|abschnitt)\b)[.:]?"),
    ("chapter", rf"(?i:(?:chapter|kapitel)\s+(?:[ivxl]+|\d+|{COUNT})\b|(?:\d+\.|{NTH})\s+kapitel\b)[.:]?"),
    ("section", r"§+\s*\d+[.,:]?"), ("deep", r"(?:\d{1,2}|[IVX]{1,5}|[A-H])\.\d{1,2}(?:\.\d{1,2})*[.:]?(?=\s|$)"),
    ("roman", r"[IVX]{1,5}(?:[.:)]|(?=\s+[^\Wa-z\d_]|$))"), ("number", r"\d{1,2}(?:[.:)](?!\d)|(?=\s+[^\Wa-z\d_]|$))"), ("letter", r"[A-H][.)](?=\s|$)"), ("small", r"(?:[a-h][.)]|[^\W\d_]\)|0\))(?=\s|$)"),
    ("(A)", r"\([A-H]\)"), ("(i)", r"\([ivx]+\)"), ("(1)", r"\(\d{1,2}\)"))]
VALUE = dict(I=1, V=5, X=10)

def tidy(t): return " ".join(t.replace("ﬁ", "fi").replace("ﬂ", "fl").split())
def bare(t): return re.sub(r"[\W\d_]+", "", tidy(t).casefold())
def kind(t):
    """-> (how it is numbered, the number as it stands there)"""
    for k, p in KINDS:
        if m := p.match(t): return k, m[0]
    return None, ""
def roman(t):
    v = [VALUE.get(c, 0) for c in re.sub(r"\W", "", t)]; return sum(-a if a < b else a for a, b in zip(v, v[1:] + [0])) if v and all(v) else 0
def as_roman(n): return "X" * (n // 10) + ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX"][n % 10]

# the printed page of contents
def whole(r):
    """Words set with spaces between their letters, and numbers read in pieces, are put together"""
    gaps = [b[0] - a[2] for a, b in zip(r, r[1:])]; wide = sum(len(w[4]) == 1 for w in r) > .7 * len(r) and len(r) > 6; usual = statistics.median(gaps) if gaps else 0; out = r[:1]
    for g, w in zip(gaps, r[1:]):
        a = out[-1]; h = w[3] - w[1]
        if wide and g < 1.6 * usual + .05 * h or g < .45 * h and w[4].isdecimal() and a[4].isdecimal() and len(a[4] + w[4]) < 4 and w is r[-1] and len(out) > 1: out[-1] = (a[0], a[1], w[2], w[3], a[4] + w[4])
        else: out.append(w)
    return out
def rows(page):
    """-> [(from the right edge of the numbers, height, y, title, number or None)]"""
    out = []
    for w in sorted(page.get_text("words"), key=lambda w: (w[3], w[0])):
        h = w[3] - w[1]
        if out and abs(out[-1][0] - w[3]) < .45 * h: out[-1][1].append(w)
        else: out.append([w[3], [w]])
    rows, edge = [], max((w[2] for _, r in out for w in r if re.fullmatch(r"\d{1,3}", w[4])), default=page.rect.x1)
    for y, r in out:
        r = whole(sorted(r, key=lambda w: w[0])); h = statistics.median(w[3] - w[1] for w in r); num = None; glued = re.fullmatch(r"(.*[^\W\d_]{2}[)?!]?)[.·…_]+(\d{1,3})", r[-1][4])
        if glued and r[-1][2] > edge - 2 * h: a = r[-1]; r[-1:] = [(*a[:4], glued[1]), (a[2] - h, a[1], a[2], a[3], glued[2])]
        last = re.fullmatch(r"[.·…_]*(\d{1,3}|[ivxlc]{1,7})", r[-1][4])
        if last and (len(r) > 1 or r[0][2] > edge - 2 * h): num = last[1]; r = r[:-1]
        k = next((k for k in range(1, len(r)) if r[k][0] - r[k - 1][2] > 1.8 * h and sum(len(w[4]) > 2 for w in r[:k])), len(r))  # what stands between the title and its number is dots, however they were read
        t = tidy(" ".join(w[4] for w in r[:k])); t = re.sub(r"(?:\s*[.·…_]){3,}.*$|(?:\s+[.·…_]+)+$", "", t)
        if not t.isupper(): t = re.sub(r"(?:(?:\s+[eErRsSnNKTH]{2,})*\s+[ERKNTH]{2,}|\s+\d+[a-z]+|\s+\d+[.,]\d{3})+$", "", t)
        if re.search(r"https?:|www\.|doi\.org", t): continue  # printed by the publisher at the foot
        if t or num: rows.append((edge - r[0][0] if r else 0, h, y, t, num))
    return rows
def ordered(nums):
    """How many of the numbers stand in rising order"""
    best = []
    for k, n in enumerate(nums): best.append(1 + max((b for m, b in zip(nums, best) if m <= n), default=0))
    return max(best, default=0)
def printed(pdf):
    """-> [dict(text, number, x)] of the fullest table of contents among the first pages"""
    runs, R, near = [], None, min(len(pdf), 40) if len(pdf) >= 60 else 0  # an article has none
    for n in range(near):
        L = rows(pdf[n]); head = any(HEAD.fullmatch(f"{t} {num or ''}".strip()) for _, _, _, t, num in L[:6]); T = [r for r in L if not HEAD.fullmatch(f"{r[3]} {r[4] or ''}".strip())]; N = [int(r[4]) for r in T if r[4] and r[4].isdecimal()]
        full = len([1 for *_, num in L if num]) >= 3 and len(L) < 4 * max(1, len([1 for *_, num in L if num])) and ordered(N) >= .7 * len(N)
        if not full and not (head and len(L) < 45): R = None; continue
        if head and (R is None or R["last"] and N and N[0] < .5 * R["last"]) : R = dict(rows=[], at=[], last=0); runs.append(R)
        if R is not None: R["rows"].append(T); R["at"].append(n + 1); R["last"] = max(N, default=R["last"])
    return max((joined(R["rows"], R["at"]) for R in runs), key=len, default=[])
def joined(sheets, seen):
    """Titles that run over several lines are put together; a title without a number begins where the next one does"""
    out, buf = [], []
    def close(num=None):
        if buf:
            t = buf[0][3]
            for r in buf[1:]:
                k, at = kind(t); lone = k in ("part", "chapter") and at == t
                t = t[:-1] + r[3] if re.search(r"[a-zäöüß]-$", t) and re.match(r"[a-zäöüß]", r[3]) else t.rstrip(".:") + ": " + r[3] if lone else t + " " + r[3]
            if len(bare(t)) > 1: out.append(dict(text=tidy(t), number=num, x=buf[0][0], edge=edge, seen=seen))
        buf.clear()
    was = None
    for L in sheets:
        edge = max((r[0] for r in L), default=0)  # how far out the titles of this page begin
        step = statistics.median([b[2] - a[2] for a, b in zip(L, L[1:])] or [12])
        for r in L:
            x, h, y, t, num = r; k, _ = kind(re.sub(r"^(?:§&|8|&)\s?(?=\d{1,2}\.\s)", "§ ", t))
            if t:
                fresh = buf and (k or was and y > was[2] and y - was[2] > 1.7 * step or abs(h - buf[-1][1]) > .2 * h) and not (len(buf) == 1 and kind(buf[0][3])[0] in ("part", "chapter") and kind(buf[0][3])[1] == buf[0][3] and not k)
                if fresh: close()
                if not buf and not k and not num and out and out[-1]["number"] and re.match(r"[a-zäöüß]", t): out[-1]["text"] = tidy(out[-1]["text"] + " " + t); was = r; continue
                buf.append(r)
            if num: close(num)
            was = r
    close(); signs(out)
    N = [int(e["number"]) if e["number"] and e["number"].isdecimal() else None for e in out]
    for k, e in enumerate(out):  # a number that fits neither what comes before nor what comes after was misread
        a, b = next((n for n in reversed(N[:k]) if n), None), next((n for n in N[k + 1:] if n), None)
        if N[k] is not None and (not N[k] or a and (b and a <= b and not a <= N[k] <= b or not b and N[k] < a)): e["number"] = N[k] = None
    # names of authors on a line of their own below the title
    out[:] = [e for k, e in enumerate(out) if e["number"] or kind(e["text"])[0] or not 0 < k < len(out) - 1 or not (out[k - 1]["number"] and e["x"] < min(out[k - 1]["x"], out[k + 1]["x"]) - 4)]
    return out
def signs(E):
    """§ is often read as 8: put right where the numbers run on"""
    n = 0
    for k, e in enumerate(E):
        m = re.match(r"(§&|§|8|&)\s?(\d{1,2})[.,]\s", e["text"])
        if m and int(m[2]) == n + 1 and (m[1][0] == "§" or n or any(re.match(rf"(§&|§|8|&)\s?{n + 2}[.,]\s", x["text"]) for x in E[k + 1:])): e["text"] = f"§ {m[2]}. {e['text'][m.end():]}"; n += 1

# how deep
COUNTED = ("roman", "number", "letter", "small")
def first(k, at): return roman(at) if k == "roman" else int(re.sub(r"\D", "", at)) if k == "number" else ord(at[0].lower()) - 96
def deepen(E):
    """e["level"], from how the titles are numbered and, where e["x"] is known, how far they are set in"""
    stack, below, wide = [], set(), max((e.get("x") or 0 for e in E), default=0)  # [(kind, x)]
    tail = next((n for n in range(len(E), -1, -1) if n == 0 or not FRONT.match(E[n - 1]["text"]) or kind(E[n - 1]["text"])[0]), 0)  # notes, literature, index
    for n, e in enumerate(E):
        k, at = kind(e["text"]); x = e.get("x"); near = lambda s: x is not None and s[1] is not None and s[1] <= x + 5  # not set in further than this one
        if k == "deep": k = f"deep{at.count('.') + (at[-1] != '.')}"
        kinds = [s[0] for s in stack]
        if k is None and FRONT.match(e["text"]) and (x is None or x > min(wide - 12, e["edge"] - 4) or not stack or n >= tail): stack = []
        elif k == "part": stack = []
        elif k in kinds:
            same = [i for i, z in enumerate(kinds) if z == k]; i = same[-1]
            if x is not None and None not in [stack[j][1] for j in same]:  # I. below I., told apart by how far they are set in
                i = min(same, key=lambda j: abs(stack[j][1] - x)); i = len(stack) if k in COUNTED and first(k, at) == 1 and stack[same[-1]][1] > x + 8 else i
            stack = stack[:i]
        elif k in COUNTED and kinds and kinds[-1] in COUNTED and first(k, at) != 1 and (kinds[-1], k) not in below: k, stack = kinds[-1], stack[:-1]  # smaller parts begin with 1: this one goes on where the last one stopped, read or printed in another way
        elif k == "chapter": stack = [s for s in stack if s[0] == "part"]
        elif k is None and x is None: stack = []
        elif k is None:
            while stack and near(stack[-1]) and not (stack[-1][0] in ("part", "chapter") and x < wide - 12): stack.pop()
        else:
            while stack and stack[-1][0] is None and near(stack[-1]): stack.pop()
        e["level"] = len(stack) + 1
        if stack: below.add((stack[-1][0], k))
        if k or x is not None and not (e.get("number") and FRONT.match(e["text"]) and not stack): stack.append((k, x))
    # one roman number read wrongly between two that were read well
    for k, e in enumerate(E):
        if kind(e["text"])[0] != "roman": continue
        a = next((x for x in reversed(E[:k]) if x["level"] <= e["level"]), None); b = next((x for x in E[k + 1:] if x["level"] <= e["level"]), None)
        v = [roman(kind(z["text"])[1]) if z and z["level"] == e["level"] and kind(z["text"])[0] == "roman" else 0 for z in (a, b)]
        if v[1] == 2 and not v[0]: v[0] = 0
        elif not v[0] or v[1] != v[0] + 2: continue
        at = kind(e["text"])[1]
        if roman(at) != v[0] + 1: e["text"] = as_roman(v[0] + 1) + "." + e["text"][len(at):]
    return E

# where it leads
def sheets(doc):
    """-> a function: printed number -> sheet of the PDF, or None"""
    by = {}; [by.setdefault(p["label"].lower(), p["page"]) for p in doc["pages"] if p["label"]]; off = {int(l): p for l, p in by.items() if l.isdecimal()}
    def to(num):
        if num in by or not num.isdecimal() or not off: return by.get(num)
        n = min(off, key=lambda m: abs(m - int(num))); p = off[n] + int(num) - n
        return p if abs(n - int(num)) < 12 and 1 <= p <= len(doc["pages"]) else None
    return to
def place(E, doc):
    """e["id"]: the sentence with which it begins. -> how many were found"""
    on, used, found = {}, set(), 0; [on.setdefault(s["pages"][0], []).append(s) for s in doc["sentences"]]
    for n, e in enumerate(E):
        k, at = kind(e["text"]); full = bare(e["text"]); b = bare(e["text"][len(at):]) or full; e["id"] = None
        def same(s):
            t = bare(s["text"]); return len(t) > 3 and (t in full or b in t[:len(b) + 12] or difflib.SequenceMatcher(None, b, t, False).quick_ratio() > .85 and difflib.SequenceMatcher(None, b, t, False).ratio() > .85)
        for p in [e["page"], e["page"] + 1, e["page"] - 1] + ([] if e.get("sure", True) else list(p for p in range(E[n - 1]["page"] if n else 1, e["page"] - 1) if p not in e["seen"])):
            S = [s for s in on.get(p, []) if s["id"] not in used and s["kind"] not in ("note", "literature")]
            hit = next((s for s in S if s["kind"] == "heading" and same(s)), None) or next((s for s in S if same(s) and (len(bare(s["text"])) > 7 or len(b) < 8)), None)
            if hit: e["id"], e["page"] = hit["id"], p; found += 1; break
        S = [s for s in on.get(e["page"], []) if s["kind"] == "heading" and s["id"] not in used and len(s["text"]) < 8]
        if not e["id"] and k in ("roman", "number", "letter") and S: e["id"] = next((s for s in S if kind(s["text"])[1].strip(".") == at.strip(".")), S[0])["id"]  # the text has only the number
        if e["id"]:
            used.add(e["id"]); L = on[e["page"]]; n = next(n for n, s in enumerate(L) if s["id"] == e["id"])
            for s in L[n + 1:]:  # the rest of a title that was taken for several
                if s["kind"] != "heading" or bare(s["text"]) not in full: break
                used.add(s["id"])
            while n and L[n - 1]["kind"] == "heading" and L[n - 1]["id"] not in used and (bare(L[n - 1]["text"]) and bare(L[n - 1]["text"]) in full or kind(L[n - 1]["text"])[1] == L[n - 1]["text"]): n -= 1; e["id"] = L[n]["id"]; used.add(e["id"])
    return found, used
def more(E, doc, used):
    """Smaller headings which the table of contents does not name go below the part in which they stand"""
    at = {s["id"]: k for k, s in enumerate(doc["sentences"])}; first = {}
    for k, s in enumerate(doc["sentences"]): first.setdefault(s["pages"][0], k)
    begin = lambda e: at[e["id"]] if e["id"] else first.get(e["page"], 0); out = [(begin(e), 0, e) for e in E]; host = sorted(((begin(e), n) for n, e in enumerate(E)))
    names = {bare(e["text"]) for e in E}
    for s in doc["sentences"]:
        t = s["text"]
        if s["kind"] != "heading" or s["id"] in used or s["doubt"] and not s.get("checked") or len(bare(t)) < 4 or t[0].islower() or t[-1] in ",;-" or HEAD.fullmatch(t): continue
        n = max((n for k, n in host if k <= at[s["id"]]), default=None)
        if n is None or BACK.match(E[n]["text"]) or any(BACK.match(e["text"]) for e in E[:n + 1] if e["level"] == 1 and e["page"] > .6 * len(doc["pages"])) or bare(t) in bare(E[n]["text"]) or bare(t) in names: continue
        out.append((at[s["id"]], 1, dict(text=tidy(t), level=E[n]["level"] + 1, page=s["pages"][0], id=s["id"])))
    return [e for _, _, e in sorted(out, key=lambda x: x[:2])]

def marks(pdf):
    """The bookmarks of the PDF, without those that only count its pages or lead out of it"""
    L = [(l, tidy(re.sub(r"[\x00-\x1f]", " ", t)), p) for l, t, p in pdf.get_toc() if p > 0]
    L = [x for x in L if x[1] and not re.fullmatch(r"(?i)\W*(p|s|page|seite)?\W*[\divxlc]+\W*", x[1])]
    return [dict(text=t, level=l, page=p) for l, t, p in L] if len(L) > 2 and len({p for *_, p in L}) > 2 else []
def headings(doc):
    """Only what was seen in the text: the depth from the numbers, nothing guessed for the rest"""
    H = [s for s in doc["sentences"] if s["kind"] == "heading"]; at = {s["id"]: k for k, s in enumerate(doc["sentences"])}; E = []
    for s in H:
        t = tidy(s["text"]); a = E[-1] if E else None
        if a and kind(a["text"])[1] == a["text"] and kind(a["text"])[0] and not kind(t)[0] and at[s["id"]] == at[a["id"]] + 1 and s["pages"][0] == a["page"]: a["text"] = a["text"].rstrip(".:") + ": " + t if kind(a["text"])[0] in ("part", "chapter") else a["text"] + " " + t; continue
        E.append(dict(text=t, page=s["pages"][0], id=s["id"]))
    deepen(E); big = [e["text"].isupper() for e in E]
    if not any(kind(e["text"])[0] for e in E) and sum(big) > 2 and big[-1] and sum(big) < len(E) - 1:  # "LINKED ECOLOGIES", under it "Definitions": told apart by the capitals alone
        for k, e in enumerate(E): e["level"] = 1 if big[k] or not any(big[:k]) else 2
    return E

def kept(folder, doc):
    """read(), kept in the folder of the paper until its reading or these rules change"""
    f = os.path.join(folder, "contents.json"); d = os.path.join(folder, "doc.json"); stamp = [os.stat(d).st_mtime_ns, os.stat(__file__).st_mtime_ns]
    try:
        with open(f, encoding="utf-8") as h: x = json.load(h)
        if x["stamp"] == stamp: return x["contents"]
    except (OSError, ValueError, KeyError, TypeError): pass  # not there yet, or damaged
    out = read(doc); disk.keep(f, json.dumps(dict(stamp=stamp, contents=out), ensure_ascii=False).encode()); return out

def read(doc, pdf=None):
    if doc.get("contents") is not None: return doc["contents"]
    entries = lambda E: [dict(text=e["text"], level=e["level"], page=e["page"], id=e["id"]) for e in E]
    if doc.get("epub"): return entries(headings(doc))  # read before its parts were kept; its PDF was made here and names none
    try: pdf = pdf or pymupdf.open(doc["pdf"]); P, B = printed(pdf), marks(pdf)
    except Exception: P, B = [], []  # the PDF is not there or is damaged: the headings remain
    if sum(bool(e["number"]) for e in P) < .6 * len(P): P = []  # hardly to be read
    to = sheets(doc); whole = len(P); after = None
    for e in reversed(P): n = to(e["number"]) if e["number"] else None; e["page"], e["sure"] = n or after, bool(n); after = e["page"]
    P = deepen([e for e in P if e["page"]]); inner = lambda E: [e for e in E if not COVER.fullmatch(e["text"]) and not HEAD.fullmatch(e["text"])]
    for E in sorted((P, B), key=lambda E: len(inner(E)), reverse=True):
        E = inner(E)
        if len(E) < 3: continue
        found, used = place(E, doc); E = [e for e in E if e.get("sure", True) or e["id"] or not e["number"]]  # it stands in a part of the book that is not here
        if found >= max(2, .2 * len(E)) and ("number" not in E[0] or len(P) >= .6 * whole): return entries(more(E, doc, used))
    return entries(headings(doc))

if __name__ == "__main__":  # contents.py FOLDER: looked for and kept, so that the window finds it there
    with open(os.path.join(sys.argv[1], "doc.json"), encoding="utf-8") as h: kept(sys.argv[1], json.load(h))
