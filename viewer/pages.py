"""What stands on a page of a paper, from the reader's doc.json and translations"""
import difflib, functools, glob, json, os, pickle, re, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); CODE = os.path.join(ROOT, "reader")
for p in (ROOT, CODE):
    if p not in sys.path: sys.path.append(p)
import where
READER = os.path.join(where.HOME, "reader")  # what was read lies in its folder "data"
import cite, contents, disk, emphasis, given, indirect, refer, translate
import picture
CODE = sorted((e.name, e.stat().st_mtime_ns, e.stat().st_size) for e in os.scandir(CODE) if e.name.endswith(".py")), sys.version  # another version may find other things

LEFT = "last.pkl"

def soft(p): return isinstance(p, str) or p[2:] in (["em"], ["italic"], ["spaced"])  # running text, which can be cut anywhere; [text, "", "em"] is stressed
def text(p): return p if isinstance(p, str) else p[1] if len(p) == 3 and p[2].startswith("gloss") else p[0]
def printed(t, em):
    """The original as it is printed"""
    out, k = [], 0
    for a, b, how in em: out += [t[k:a]] * (a > k) + [[t[a:b], "", how]]; k = b
    return out + [t[k:]] * (k < len(t) or not out)

def gloss(parts, terms):
    """[original, translation, "gloss"] where a glossary word really stands in the translation: the first time in the sentence"""
    for o, t in sorted(terms.items(), key=lambda x: -len(x[1])):
        for k, p in enumerate(parts):
            if soft(p) and t in text(p): a, b = text(p).split(t, 1); same = lambda x: x if isinstance(p, str) else [x, *p[1:]]; parts = parts[:k] + [same(a)] * bool(a) + [[o, t, "gloss" if isinstance(p, str) else "gloss-em"]] + [same(b)] * bool(b) + parts[k + 1:]; break
    return parts

def cut(parts, a, b, words=False):
    """The share a–b of a translation, for a sentence that runs over the turn of a page: cut after the comma or stop nearest to that share.
    Where Japanese puts the words is not where German puts them, so this says where to look, not what stands on which page."""
    line = "".join(text(p) if soft(p) else "\0" * len(p[0]) for p in parts); size = len(line)
    ends = [k + 1 for k, c in enumerate(line) if c in "、。；：」』）,;:—―" and k + 1 < size and line[k + 1] not in "、。」』）\0—―"]
    if words: ends = [k + 1 for k, c in enumerate(line) if c == " "]  # not translated: the original can be cut between any two words
    def place(share): return 0 if share < .001 else size if share > .999 else min(ends or [round(share * size)], key=lambda k: abs(k - share * size))
    lo, hi, at, out = place(a), place(b), 0, []
    for p in parts:
        n = len(p) if isinstance(p, str) else len(p[0])
        if soft(p): q = text(p)[max(0, lo - at):max(0, hi - at)]; out += [q if isinstance(p, str) else [q, *p[1:]]] if q else []
        elif lo <= at < hi: out.append(p)
        at += n
    return out or [""]

def names(): return [os.path.basename(os.path.dirname(f)) for f in glob.glob(os.path.join(READER, "data", "*", "doc.json"))]
def plain(parts): return "".join(map(text, parts))
def esc(t): return t.replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")  # to be put into HTML
def still(f):
    """One look at the files is enough for all of this"""
    @functools.wraps(f)
    def g(self, *a, **k):
        with self.store.still(): return f(self, *a, **k)
    return g

READY = {}  # {name: Paper}: read beside the window that is being made (start.py)
def opened(name):
    """-> the paper; it was read already, or is read now"""
    p = READY.pop(name, None); return p if p and p.now() == p.stamp else Paper(name)

class Paper:
    def __init__(self, name, store=None, beside=False):  # store: the one in use, when only the reading is new; beside: it is not touched before join()
        self.name, self.folder = name, os.path.join(READER, "data", name); shared = os.path.join(READER, "data", "keep.json")
        self.files = [os.path.join(self.folder, "doc.json"), os.path.join(self.folder, "keep.json"), os.path.join(self.folder, "names.json"), shared, os.path.join(READER, "data", "kana.json")]
        self.stamp = self.now(); self.doc = given.onto(translate.read(self.files[0]), self.folder); self.pdf = self.doc["pdf"]; self.count = len(self.doc["pages"])
        if "emphasis" not in self.doc: import pymupdf; emphasis.add(self.doc, pymupdf.open(self.pdf))  # read before stress was looked for
        z = os.path.join(self.folder, "zotero.json"); self.zotero = json.load(open(z, encoding="utf-8")) if os.path.exists(z) else {}
        self.store = store or translate.Store(self.folder, shared, self.doc["language"])
        if not store: self.store.attach(self.doc["sentences"])  # read anew, the sentences have other ids: a translation follows its original
        self.small = True; self.pattern = self.store.pattern(); self.judged = self.judging(); self.found = (None if store else self.left()) or self.store.find(self.doc["sentences"]); beside or self.join(); self.at = {s["id"]: k for k, s in enumerate(self.doc["sentences"])}
        self.by, self.on, self.notes, self.target, self.home = {}, {}, {}, {}, {}
        for s in self.doc["sentences"]:
            self.by[s["id"]] = s
            for p in s["pages"]: self.on.setdefault(p, []).append(s)
            if s["kind"] == "note":
                self.notes.setdefault(s["par"], []).append(s)
                if s["first"]: self.target.setdefault((s["note"], s.get("part"), s["pages"][0]), s["par"])
        for s in self.doc["sentences"]:
            if s["kind"] != "note":
                for l in s["links"]:
                    if (p := self.goal(l)) is not None: self.home.setdefault(p, s["id"])  # the first place that points to a note
        wide = [sum(r[3] - r[1] for r in s["rects"]) / len(s["text"]) for s in self.doc["sentences"] if s["kind"] == "body" and len(s["text"]) > 80]
        if self.doc.get("upright"): wide = [r[3] - r[1] for s in self.doc["sentences"] if s["kind"] == "body" for r in s["rects"]]  # lines from top to bottom: as wide as a letter
        self.unit = statistics.median(wide) / (10.5 if self.japanese else 4.73) if wide else 1  # how wide a letter of the original is, against the paper facing.typ was drawn for
    def join(self):
        if self.judging() != self.judged: self.judged = self.judging(); self.found = self.store.find(self.doc["sentences"])  # a person was taken while this was read
        self.store.meet(self.doc["sentences"], self.found); self.found = None; return self
    def mark(self):
        s = os.stat(self.files[0]); return self.name, s.st_mtime_ns, s.st_size, self.judging(), CODE
    def left(self):
        """What find() said of this paper, if it was the last one open and nothing has changed since"""
        try:
            with open(os.path.join(READER, "data", LEFT), "rb") as f:
                if pickle.load(f) == self.mark(): self.store.told, found = pickle.load(f); return found
        except Exception: pass  # there is none, or it is broken: it is found out anew
    def leave(self):
        """Kept for the next start: one paper only, written over at each closing"""
        S = self.store
        if self.now()[0] == self.stamp[0] and self.judging() == self.judged: disk.keep(os.path.join(READER, "data", LEFT), pickle.dumps(self.mark()) + pickle.dumps((S.told, (S.people, S.book, S.em, S.slips))))
    def judging(self): return os.path.getmtime(self.store.judged) if os.path.exists(self.store.judged) else 0
    def changed(self):
        """-> "reading", or "words" if only the lists of words are other ones: for these the paper need not be read again; or None"""
        now = self.now(); return None if now == self.stamp else "words" if now[0] == self.stamp[0] and self.judging() == self.judged else "reading"
    def now(self): return [os.path.getmtime(f) if os.path.exists(f) else 0 for f in self.files]
    def fresh(self, beside=False):
        """The reading was corrected, or other words are kept -> the paper as it is now, else None"""
        return Paper(self.name, self.store, beside) if self.now() != self.stamp else None
    def refs(self):
        """{sentence: [(from, to, refer.Ref)]}: which books its notes name"""
        if not hasattr(self, "refs_"): self.refs_ = refer.kept(self.folder, self.doc) if self.now()[0] == self.stamp[0] else refer.read(self.doc)
        return self.refs_
    def contents(self):
        """Its parts, in the words of the original: [dict(text, level, page, id)]"""
        return contents.kept(self.folder, self.doc) if self.now()[0] == self.stamp[0] else contents.read(self.doc)
    def goal(self, l): return self.target.get((l["note"], l.get("part"), l["page"]))
    # an EPUB has the numbers of the printed pages, or none; then the name of the chapter stands for them
    epub = property(lambda self: bool(self.doc.get("epub")))
    mendable = property(lambda self: not self.epub)
    japanese = property(lambda self: self.doc["language"] == "ja")
    def foreign(self, s): return not self.japanese or not re.search("[ぁ-んァ-ヶ一-龥]", s["text"])  # it can be translated: also what a Japanese paper quotes
    def numbered(self, n): return not self.epub or bool(self.doc["pages"][n - 1]["label"])
    def label(self, n, long=False): p = self.doc["pages"][n - 1]; t = p.get("chapter") or ""; return p["label"] or (t if long or len(t) <= 24 else t[:23].rstrip() + "…") or "不明"
    def page(self, n): return self.label(n) + "ページ" * self.numbered(n)
    def place(self, L):
        """Where something is quoted from"""
        return "–".join(self.label(n) for n in L) + "ページ" if all(map(self.numbered, L)) else "–".join(dict.fromkeys(self.label(n, True) for n in L)) + "、ページ不明"
    def sheet(self, n, count=None):
        """Which of the pages it is, counted from the first. count="": only what is not known of it"""
        return f"PDF {n}" if not self.epub else count if count is not None else f"{n}" if self.numbered(n) else f"ページ不明　{n}"
    def labels(self, s): return "/".join(self.label(p) for p in s["pages"])
    def shares(self, s):
        """{page: (from, to)}: which share of the sentence stands on which page"""
        wide = {}
        for r in s["rects"]: wide[r[0]] = wide.get(r[0], 0) + r[3] - r[1]
        total, at, out = sum(wide.values()) or 1, 0, {}
        for p in sorted(wide): out[p] = (at / total, (at + wide[p]) / total); at += wide[p]
        return out
    def numbers(self, s, n):
        """The numbers of notes that stand on page n of the sentence"""
        w = self.shares(s); at = lambda l: l["page"] if l["page"] in s["pages"] else next((p for p, (a, b) in w.items() if l["at"] / max(1, len(s["text"])) <= b), n)
        return [l["note"] for l in s["links"] if at(l) == n]
    coming = {}  # {id: letters}: put right by the reader, while the paper is still being read again with them
    def shown(self, s):
        """-> state, parts"""
        e = self.store.of(s["id"], self.pattern); d, m = e["draft"], e["mine"]  # looked at once: a translation may come in at any moment
        if m and m["use"]: return "mine", [m["ja"]]
        if self.fits(d, s): return "draft", gloss(d["styled"], d["terms"]) if self.small else d["styled"]
        return ("ref" if s["kind"] == "note" and translate.only_reference(s) else "raw"), self.original(s)
    def said(self, s):
        """The words shown() shows, and nothing else of it: for looking through a whole book"""
        e = self.store.make(s["id"], self.pattern, doubts=False); d, m = e["draft"], e["mine"]
        return m["ja"] if m and m["use"] else plain(d["styled"]) if self.fits(d, s) else plain(self.original(s))
    def paragraph(self, s):
        """The sentences that stand in one paragraph with this one, and are of its kind"""
        return [x for x in self.doc["sentences"] if x["par"] == s["par"] and x["kind"] == s["kind"]]
    def original(self, s): return [self.coming[s["id"]]] if s["id"] in self.coming else printed(s["text"], s.get("em", []))
    def state(self, s):
        """What shown() shows, without making it: for asking about a whole book"""
        m = self.store.mine.get(s["id"])
        if m and m["use"]: return "mine"
        if self.fits(self.store.drafts.get(s["id"]), s): return "draft"
        return "ref" if s["kind"] == "note" and translate.only_reference(s) else "raw"
    def lacks(self, s, engine):
        """Is there something to translate here for this model?"""
        state = self.state(s); return state == "raw" or state == "draft" and engine == translate.FULL and self.light(s)
    def light(self, s): return self.state(s) == "draft" and self.store.drafts[s["id"]].get("engine") == translate.LIGHT
    def fits(self, d, s): return bool(d) and (d["source"] == s["text"] or difflib.SequenceMatcher(None, d["source"], s["text"], autojunk=False).ratio() > .85)
    @still
    def warn(self, s):
        """What to look at in the translation on the page"""
        e = self.store.of(s["id"], self.pattern); d, m = e["draft"], e["mine"]
        if m and m["use"]: return ["文字認識の更新：私訳を確認"] if m["source"] != s["text"] else []
        if not self.fits(d, s): return []
        return (["文字認識の更新：再翻訳する"] if d["source"] != s["text"] else []) + d["warn"] + (["人名が訳にない：" + "、".join(gone)] if s["kind"] != "literature" and (gone := self.store.unnamed(s["id"], d["source"], s["kind"] == "note")) else [])
    def doubts(self, s):
        """Why the reading of this sentence is not sure; nothing once the reader has said that it is right. Two rules say of the same sentence that its end is missing"""
        return [] if s["checked"] else list(dict.fromkeys("文末の記号がない" if d == "文末の印がない" else d for d in s["doubt"]))
    def righted(self, s):
        """Misread words that were put right, in the original or only for the translation on the page"""
        return list(dict.fromkeys([f"{a} → {b}" for a, b in s.get("slips", [])] + ([f"{x[2]} → {x[3]}" for x in self.store.drafts[s["id"]].get("slips", [])] if self.shown(s)[0] == "draft" else [])))
    def unsaid(self, s):
        """Stressed places of the original that cannot be shown in the translation"""
        if self.shown(s)[0] != "draft": return []
        heard = self.store.of(s["id"], self.pattern)["draft"].get("heard", []); return [t for a, b in self.store.stress(s["id"], s["text"]) if (t := s["text"][a:b]) not in heard and not any(t in h for h in heard)]
    def untitled(self, s):
        """Books whose title is not marked as one in the translation"""
        if self.shown(s)[0] != "draft": return []
        L = self.store.books(s["id"], s["text"]); return [s["text"][a:b] for a, b in L] if self.store.drafts[s["id"]]["ja"].count("『") < len(L) else []
    def marks(self, s):
        """-> the Konjunktiv I of a sentence that gives somebody's view, whether the draft says so, (pronouns, persons they became)"""
        d = self.store.of(s["id"], self.pattern)["draft"]
        if self.shown(s)[0] != "draft" or s["kind"] == "literature": return None, True, None
        books = cite.find(s["text"]) if s["kind"] == "note" else []; text = cite.remark(s["text"], [s["text"][a:b] for a, b in books]); lang = translate.language(text, self.doc["language"]); ja = plain(d["parts"])
        he = indirect.persons(text, ja, lang)
        if he and d.get("unit") and not indirect.doubtful(self.at[s["id"]], self.doc["sentences"], ja, self.known(), lang): he = None
        return indirect.verb(text) if lang == "de" else None, indirect.says(ja), he
    def second(self, s):
        """The Konjunktiv II of a German sentence; Japanese has no form for it"""
        if self.shown(s)[0] != "draft" or s["kind"] == "literature": return []
        books = cite.find(s["text"]) if s["kind"] == "note" else []; text = cite.remark(s["text"], [s["text"][a:b] for a, b in books]); return indirect.second(text) if translate.language(text, self.doc["language"]) == "de" else []
    def known(self): spell = self.store.persons()[0]; return [w for w in self.store.people if spell.get(w) != ""]
    @still
    def reports(self, s, ja=None):
        """{number: (what is added, the translation with it)} for a sentence that gives somebody's view while its draft does not say so"""
        verb, told, _ = self.marks(s)
        if not verb or told: return {}
        ja = ja or self.said(s); spell = self.store.persons()[0]; names = [spell[n] for n, _ in self.holders(s) if spell.get(n)]
        return {k: (t, new) for k, (t, new) in enumerate((("〜という。", indirect.report(ja, "という")), ("〜とされる。", indirect.report(ja, "とされる")), *(("{name}によれば、〜".format(name=n), f"{n}によれば、{ja}") for n in names))) if new}
    def holders(self, s): return indirect.holders(self.at[s["id"]], self.doc["sentences"], self.known(), self.store.full)
    def one(self, s):
        state, parts = self.shown(s); verb, told, he = self.marks(s); state = ("ref" if self.foreign(s) else "") if self.japanese and state in ("raw", "ref") else state  # a Japanese paper is not waiting for a translation: nothing of it is grey
        return dict(id=s["id"], state=state, view="" if not verb else "Konj.\u00a0I" if told else "Konj.\u00a0I？", second=bool(self.second(s)), he=bool(he), warn=state in ("draft", "mine") and bool(self.warn(s)), parts=parts, doubt=bool(s["doubt"]) and not s["checked"], across=self.labels(s) if len(s["pages"]) > 1 else None, notes=[], numbers=[])

    def pictures(self, n):
        """What is shown of the pictures on page n"""
        if not hasattr(self, "pictured"): self.pictured = {}
        if n not in self.pictured:
            import pymupdf
            with pymupdf.open(self.pdf) as d: self.pictured[n] = picture.on(d[n - 1], self.epub) if n <= len(d) else []  # not kept open: a paper can be deleted
        return [dict(kind="picture", first=True, n=None, sentences=[], pdf=self.pdf, page=n, rect=list(r), w=r[2] - r[0], h=r[3] - r[1]) for r in self.pictured[n]]

    @still
    def alone(self, n):
        """For through.typ, which flow.py puts together from the pages: a sentence stands whole on the page where it begins, its notes beside it wherever they are printed."""
        groups, rest = [], []
        def note(par):
            S = self.notes[par]; p = S[0]["pages"][0]; return dict(n=S[0]["note"] or "*", sentences=[self.one(s) for s in S], label=None if p == n else self.label(p))
        for s in self.on.get(n, []):
            end = s.get("endnote")
            if s["pages"][0] < n: continue
            if s["kind"] == "note" and not end:
                if s["par"] not in self.home and s is self.notes[s["par"]][0]: rest.append(note(s["par"]))
                continue
            x = self.one(s)
            for l in s["links"] if s["kind"] != "note" else ():
                p = self.goal(l)
                if p is not None and self.home[p] == s["id"] and all(y["par"] != p for y in x["notes"]): x["notes"].append(dict(note(p), par=p))
                else: x["numbers"].append(l["note"])
            key = s["par"], s["kind"]
            if not groups or groups[-1]["key"] != key: groups.append(dict(key=key, kind=s["kind"], first=s["first"], n=(s["note"] or "*") if end and s["first"] else None, sentences=[], top=min((r[2] for r in s["rects"] if r[0] == n), default=0)))
            groups[-1]["sentences"].append(x)
        if rest:
            if not groups: groups.append(dict(key=None, kind="body", first=False, n=None, sentences=[dict(id="", state="draft", warn=False, parts=[""], doubt=False, across=None, notes=[], numbers=[])]))
            groups[0]["sentences"][0]["notes"][:0] = rest
        for p in self.pictures(n):  # after the paragraph beside which it stands (JLREQ 4.3.4)
            k = next((k for k, g in enumerate(groups) if g["first"] and g.get("top", 0) > p["rect"][1]), len(groups)); groups.insert(k, dict(p, top=p["rect"][1]))
        for g in groups:
            g["key"] = None; g.pop("top", None)
            for x in g["sentences"]:
                for k, y in enumerate(x["notes"], 1): y["last"] = k == len(x["notes"]) and not x["numbers"]
        return dict(paragraphs=groups)

    def across(self, n, size):
        """facing for upright Japanese: where a paragraph stands says nothing about its height here, so they follow one another; of a spread each page where it is in the original. A sentence over the fold stays with the page where it begins"""
        w, h = size; spread = w > 1.1 * h; half = w / (1 + spread); groups = []
        for s in self.on.get(n, []):
            R = [r[1:] for r in s["rects"] if r[0] == n]; x = self.one(s); a, b = self.shares(s).get(n, (0, 1)); left = spread and (R[0][0] + R[0][2]) / 2 < half; key = (left, s["par"], s["kind"]); note = s["kind"] == "note"; begins = s["first"] and s["pages"][0] == n
            if not groups or groups[-1]["key"] != key: x0 = half * (spread and not left) + .1 * half; groups.append(dict(key=key, kind=s["kind"], foot=False, first=begins, n=(s["note"] or "*") if note and begins else None, sentences=[], center=False, col=int(left), x0=x0, x1=x0 + .8 * half, y=0))
            if x["across"]: x["parts"] = cut(x["parts"], a, b, x["state"] in ("raw", "ref"))
            x.update(before=a > .001, after=b < .999, numbers=[] if note else self.numbers(s, n), state="" if x["state"] in ("raw", "ref") else x["state"]); groups[-1]["sentences"].append(x)
        top = min((r[1] for s in self.on.get(n, []) for r in s["rects"] if r[0] == n), default=60); bottom = h - 30
        for g in groups: g.pop("key"); g["y"] = top
        return dict(page=n, label=self.label(n) if self.numbered(n) else "", even=False, language=self.doc["language"], w=w, h=h, x0=.1 * half, x1=w - .1 * half, top=top, unit=self.unit, body=groups, notes=[], foot=bottom, bottom=bottom)

    @still
    def facing(self, n, size):
        """For facing.typ: every paragraph and note with its place in the original. size: (width, height) of the original page"""
        if self.doc.get("upright"): return self.across(n, size)
        groups = []
        for s in self.on.get(n, []):
            x = self.one(s); a, b = self.shares(s).get(n, (0, 1)); note = s["kind"] == "note"; key = (s["par"], s["kind"])
            g = next((g for g in groups if g["key"] == key), None)  # a note may stand between two sentences of one paragraph
            begins = s["first"] and s["pages"][0] == n
            if not g: groups.append(dict(key=key, kind=s["kind"], foot=note and not s.get("endnote"), first=begins, n=(s["note"] or "*") if note and begins else None, sentences=[], rects=[])); g = groups[-1]
            g["rects"] += [r[1:] for r in s["rects"] if r[0] == n]
            if x["across"]: x["parts"] = cut(x["parts"], a, b, x["state"] in ("raw", "ref"))
            x.update(before=a > .001, after=b < .999, numbers=[] if note else self.numbers(s, n)); g["sentences"].append(x)
        R = [r for g in groups for r in g["rects"]] or [[50, 60, size[0] - 50, 70]]; T = [r for g in groups if g["kind"] != "figure" for r in g["rects"]] or R
        x0, x1 = max(10, min(r[0] for r in T)), sorted(r[2] for r in T)[int(len(T) * .97)]; x1 = max(x0 + 100, min(x1, size[0] - 20))  # one line read too long must not widen the page
        for g in groups:
            q = g.pop("rects"); g.pop("key"); l, r = min(v[0] for v in q), max(v[2] for v in q); g["y"] = min(v[1] for v in q)
            g["center"] = g["kind"] != "note" and l - x0 > 30 and abs((l - x0) - (x1 - r)) < 12
            g["x0"], g["x1"] = (l, r) if g["kind"] in ("quote", "list") and l - x0 > 8 and r - l > .35 * size[0] else (x0, x1)
        groups += [dict(p, foot=False, center=False, x0=p["rect"][0], x1=p["rect"][2], y=p["rect"][1]) for p in self.pictures(n)]
        body, notes = [g for g in groups if not g["foot"]], [g for g in groups if g["foot"]]; bottom = max(max(r[3] for r in R), size[1] - 40)
        foot = min((g["y"] for g in notes), default=bottom + 8) - 8
        if any(g["y"] > foot for g in body): foot = bottom if not notes else foot
        return dict(page=n, label=self.label(n) if self.numbered(n) else "", even=self.doc["pages"][n - 1].get("even", n % 2 == 1), language=self.doc["language"], w=size[0], h=size[1], x0=x0, x1=x1, top=min(g["y"] for g in [*groups, dict(y=min(r[1] for r in R))]), unit=self.unit,
                    body=sorted(body, key=lambda g: g["y"]), notes=sorted(notes, key=lambda g: g["y"]), foot=foot, bottom=bottom)
