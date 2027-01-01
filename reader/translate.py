"""Draft translations by the local PLaMo model and the reader's own versions, kept next to doc.json.
Both hang on sentence ids; the reader's version is never overwritten by a new draft."""
import collections, contextlib, errno, functools, http.client, json, os, re, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import cite, clauses, disk, emphasis, keep, names, negation, participle, plamo_server, slips
from disk import alone

TURN = threading.Lock()  # PLaMo and the second reader (reread.py) do not fit into the memory together
FULL, LIGHT = "plamo-8b", "plamo-2b"; ENGINE, PORT = FULL, plamo_server.LLAMA_PORT  # past the proxy: its glossary is chosen per paper here, not guessed per request
SERVED = {FULL: FULL + "-fast"}  # what models.ini calls it for the reader: the same 8B, with the 0.8B drafting for it (results/speed)
VERBS = re.compile(r"\b(?:ist|sind|war|waren|sei|wäre|hat|haben|hatte|habe|hätte|wird|werden|wurde|würde|kann|können|könnte|muß|muss|müssen|soll|sollte|will|läßt|lässt|gibt|geht|"
                   r"steht|stellt|zeigt|bleibt|scheint|macht|findet|spricht|meint|heißt|ich|wir|is|are|was|were|has|have|had|can|could|must|should|would|does|I|we)\b")

REF_WORDS = {"dazu", "auch", "etwa", "ebenfalls", "besonders", "insbesondere", "hier", "sowie", "siehe", "eine", "einer", "einem", "über", "oder", "from", "with", "vols", "ders", "dies"}

def only_reference(s):
    """A note that merely names books and pages: stays as printed, is not sent."""
    t = s["text"]
    if s["kind"] == "note" and cite.alone(t): return True
    plain = [w for w in re.findall(r"(?<![\w-])[a-zäöüß]{4,}", t) if w not in REF_WORDS]  # titles are mostly capitalised; a remark is not
    if len(plain) > 5 and not re.match(r"(?:Vgl|Siehe|Cf|See|Ebd)\b", t): return False
    if s["kind"] == "note" and cite.said(t): return False  # a remark is translated, with the books in it left alone
    return s["kind"] in ("note", "literature") and not VERBS.search(t) and bool(re.search(r"\d|\b[Ee]bd\b|\b[Ii]bid|a\. ?a\. ?O", t))

def warnings(text, ja, terms, refs=()):
    out = []
    for r in refs: text, ja = text.replace(r, " ", 1), ja.replace(r, " ", 1)
    digits = ja.translate(str.maketrans("０１２３４５６７８９", "0123456789"))
    lost = [n for n in dict.fromkeys(re.findall(r"\d+", text)) if n not in digits and len(n) > 1]
    if lost: out.append("数字が訳にない：" + "、".join(lost))
    off = [f"{a} → {b}" for a, b in terms.items() if b not in ja]
    if off: out.append("用語集と異なる：" + "、".join(off))
    if len(text) > 60 and len(ja) < len(text) * .2: out.append("訳が短い：訳抜け？")
    if len(ja) > len(text) * 1.3 + 20: out.append("訳が長い：訳足し？")
    if not re.search(r"[ぁ-んァ-ヶ一-龥]", ja) and len(text.strip()) > 12: out.append("日本語に訳されていない")
    return out

@functools.lru_cache(50000)
def language(text, paper):
    """A German paper quotes English sentences; short ones cannot be told."""
    return (plamo_server.detect(text) if len(text.split()) > 7 else None) or paper

def request(text, context, terms, to="ja", **more):
    system = "\n".join(["[plamo-translate]", "target_lang=" + to] + ["form=plain"] * (to == "ja") + [f"glossary={a} => {b}" for a, b in terms.items()]) + "\n---\n" + context
    return dict(model=SERVED.get(ENGINE, ENGINE), temperature=0, max_tokens=2048, stop=["<|plamo:tag|>", "<|plamo:bos|>"],
                messages=[dict(role="system", content=system), dict(role="user", content=text)], **more)

def ask(text, context, terms, to="ja"):
    body = request(text, context, terms, to)
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=300)
    try:
        conn.request("POST", "/v1/chat/completions", json.dumps(body), {"Content-Type": "application/json"})
        r = conn.getresponse(); data = json.loads(r.read())
    finally: conn.close()
    if r.status != 200: raise RuntimeError(str(data.get("error", data))[:200])
    c = data["choices"][0]; ja = c["message"]["content"].strip()
    if not ja: raise RuntimeError("訳が空で返った")
    if c.get("finish_reason") == "length": raise RuntimeError("訳が途中で切れた")
    return ja

FULL_UP = re.compile(r"OutOf(?:Device|Host)Memory|out of memory|failed to allocate", re.I)
def why(e, engine):
    """What the reader is told: PLaMo's own words, but where the memory ran out what can be done about it"""
    if not FULL_UP.search(str(e)): return f"訳せなかった文があります：{e}"
    return "メモリが足りません。ほかのアプリを閉じ" + ("るか、高速（2B）にし" if engine == FULL else "") + "てください。"

def listen(text, context, terms):
    """The answer as it grows. Whoever stops listening closes the connection, and the model stops too."""
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=300); out = ""
    try:
        conn.request("POST", "/v1/chat/completions", json.dumps(request(text, context, terms, stream=True) | dict(max_tokens=4096)), {"Content-Type": "application/json"}); r = conn.getresponse()
        if r.status != 200: raise RuntimeError(r.read()[:200].decode("utf-8", "replace"))
        for line in r:
            if not line.startswith(b"data: {"): continue
            data = json.loads(line[6:])
            if "choices" not in data: raise RuntimeError(str(data)[:200])
            if new := data["choices"][0]["delta"].get("content"): out += new; yield out
    finally: conn.close()

# A paragraph goes to the model in one piece, every sentence between marks <s1>…</s1>: er and sie find what they stand for (results/unit).
UNIT, LEAD = 1800, 3  # so many letters at a time; so many sentences before the first one wanted go along
PIECE = re.compile(r"\s*<s(\d+)>(.*?)</s\1>", re.S)
class Broken(Exception): pass

def pieces(grown, count):
    """The sentences out of a growing answer, each as soon as its mark is closed. Broken: a mark is missing, out of turn, or something stands outside."""
    at, k = 0, 0
    for out in grown:
        while k < count and (m := PIECE.match(out, at)):
            if int(m[1]) != k + 1 or re.search(r"</?s\d+>", m[2]) or not m[2].strip(): raise Broken
            k += 1; at = m.end(); yield k - 1, m[2].strip()
        if k == count: return
        if not re.match(r"\s*(?:$|<(?:s(?:\d+(?:>|$)|$)|$))", out[at:]): raise Broken
    raise Broken

def strayed(k, texts, ja, warn):
    """Does sentence k of a paragraph seem to hold what belongs to its neighbour?"""
    if any(w.startswith(("訳が短い", "訳が長い", "日本語に")) for w in warn): return True
    n = lambda t: set(re.findall(r"\d\d+", keep.STRAY.sub("", t).translate(str.maketrans("０１２３４５６７８９", "0123456789"))))
    return k > 0 and bool((n(texts[k - 1]) - n(texts[k]) - n(ja[k - 1])) & n(ja[k]))

def write(path, data, had=None):
    """had: a dictionary of the caller, in which the text of every entry is kept: of a whole book only what is new is put into words. The file is the same, letter for letter. An entry must be replaced, not changed"""
    if had is None: text = json.dumps(data, ensure_ascii=False, indent=1)
    else:
        say = lambda x: json.dumps(x, ensure_ascii=False, indent=1).replace("\n", "\n ")
        for k in had.keys() - data.keys(): del had[k]
        for k, e in data.items():
            if k not in had or had[k][0] is not e: had[k] = e, say(k) + ": " + say(e)
        text = "{\n " + ",\n ".join([had[k][1] for k in data]) + "\n}" if data else "{}"
    disk.write(path, text)

def load(path):
    with open(path, encoding="utf-8") as f: return json.load(f)
def read(path): return disk.patient(lambda: load(path)) if path and os.path.exists(path) else {}

def forerunners(S):
    """-> for every sentence the two before it that a reader has just read; a note's context is its own beginning"""
    out, last = [], {}
    for s in S:
        k = (s.get("note"), s.get("part")) if s["kind"] == "note" else None; L = last.get(k, []); out.append(L)
        if s["kind"] != "heading": last[k] = [*L[-1:], s]
    return out

class Store:
    """One paper's translations. `log` lists the ids that changed, so that the page asks only for news."""
    def __init__(self, folder, shared=None, lang="de"):  # shared: file with the words kept in every paper
        self.files = os.path.join(folder, f"drafts-{FULL}.json"), os.path.join(folder, "mine.json"), os.path.join(folder, f"drafts-{LIGHT}.json")
        self.tables, self.seen, self.both, self.said = [{}, {}, {}], [None] * 3, (None, {}), ({}, {}, {})  # said: every entry as it stands in the file
        self.lock, self.log, self.calm = threading.RLock(), [], threading.local()
        self.sync(); self.log.clear()
        self.em, self.book = {}, {}  # sentence -> its text, the places that are stressed
        self.slips = {}  # sentence -> its text, the words put right before it is translated
        self.backs = {}  # what the shown translation says when put back into the original language; not kept on disk
        self.people, self.order, self.called, self.spelt = [], [], os.path.join(folder, "names.json"), (None, {}, {}); self.lookout = 0, None; self.known_full, self.known_common = (None, ()), (None, {})
        self.common_file, self.sentences, self.texts, self.blocks, self.unsure = shared and os.path.join(os.path.dirname(shared), "kana.json"), [], [], (), {}  # the reader's spellings for all papers, in whichever language
        self.told, self.spelled, self.met = (None, None), {}, {}  # what find() needs again when only the persons are other ones; the spellings in every draft; the persons of every sentence
        self.guesses, self.judged = os.path.join(folder, "found.json"), os.path.join(folder, "persons.json")  # persons the rules do not know: found by ../ner/find.py; what the reader said to them
        self.keeps, self.lang = [os.path.join(folder, "keep.json"), shared], lang or "de"

    mine = property(lambda self: self.tables[1])
    @contextlib.contextmanager
    def still(self):
        """While a page is put together, every file is looked at once only, and every sentence made ready once: a look at a file costs a fifth of a millisecond, and there were hundreds for a page. For this thread only."""
        c = self.calm
        if getattr(c, "seen", None) is not None: yield; return
        c.seen, c.made, c.spelt = {}, {}, None
        try: yield
        finally: c.seen = c.made = c.spelt = None
    def restless(self):
        """Something is written: what was looked at is looked at again"""
        c = self.calm
        if getattr(c, "seen", None) is not None: c.seen, c.made, c.spelt = {}, {}, None
    def written(self, path):
        """When the file was written; 0: there is none"""
        seen = getattr(self.calm, "seen", None)
        if seen is not None and path in seen: return seen[path]
        try: t = os.stat(path).st_mtime_ns if path else 0
        except OSError: t = 0
        if seen is not None: seen[path] = t
        return t
    @property
    def drafts(self):
        """What is shown: the draft of the large model, or else that of the small one; if the original was corrected between them, the later one. To be read only."""
        full, _, light = self.tables
        if not light: return full
        now = (self.seen[0], self.seen[2], len(full), len(light))
        if self.both[0] != now: self.both = now, {**light, **{i: d for i, d in full.items() if i not in light or d["source"] == light[i]["source"] or d.get("at", "") > light[i].get("at", "")}}
        return self.both[1]
    def lacks(self, i, text, engine):
        """Is there something to do for this model? What the large one has translated is good enough for the small one, not the other way round."""
        d = self.drafts.get(i); return not d or d["source"] != text or engine == FULL and d.get("engine") == LIGHT
    def stamp(self, k):
        try: t = os.stat(self.files[k]); return t.st_mtime_ns, t.st_size
        except OSError: return None
    def sync(self):
        """Take in what the other program has written since."""
        with self.lock:
            for k in range(3):
                t = self.stamp(k)
                if t == self.seen[k]: continue
                new, old = read(self.files[k]), self.tables[k]; self.tables[k], self.seen[k] = new, t
                self.log += [i for i in {*new, *old} if new.get(i) != old.get(i)]
    @contextlib.contextmanager
    def change(self, k):
        """The table as it is on the disk now, to be changed and written at once"""
        with self.lock, alone(self.files[k]): self.sync(); yield self.tables[k]; write(self.files[k], self.tables[k], self.said[k]); self.seen[k] = self.stamp(k); self.restless()

    def words(self):
        """-> the words of this paper, the words of all papers in its language"""
        seen = getattr(self.calm, "seen", None)
        if seen is None: return tuple(read(p).get(self.lang, []) for p in self.keeps)
        if "words" not in seen: seen["words"] = tuple(read(p).get(self.lang, []) for p in self.keeps)
        return seen["words"]
    def pattern(self): a, b = self.words(); return keep.pattern({*a, *b}, self.lang)
    def keep(self, word, everywhere=False, on=True):
        """word: one or a list of them, for this paper or for all"""
        words = [word] if isinstance(word, str) else list(dict.fromkeys(word))
        with self.lock:
            for k, path in enumerate(self.keeps):
                if not path: continue
                with alone(path):
                    table = read(path); old = table.get(self.lang, []); new = [w for w in old if w not in words] + (words if on and k == int(everywhere) else [])
                    if new != old: table[self.lang] = new; write(path, table)
            self.restless()

    def find(self, sentences):
        """What meet() has to know of the paper. For a book it takes a second; nothing is changed here, so it may be done beside"""
        same = [(s["id"], s["text"], s["kind"], bool(s.get("checked")), tuple(s.get("doubt", ()))) for s in sentences]; told = self.told
        if told[0] != same: told = self.told = same, (names.people(sentences), slips.paper(sentences), emphasis.count(sentences))
        given, wrong, body = told[1]; people = list(dict.fromkeys([*given, *(w for w, yes in read(self.judged).items() if yes)])); texts = {s["id"]: s["text"] for s in sentences}
        book = {i: (texts[i], L) for i, L in emphasis.titles(sentences, people, lambda t: language(t, self.lang), body).items()}; em, bad = {}, {}
        for s in sentences:
            lang = language(s["text"], self.lang) if s.get("em") else None; e = [(a, b) for a, b, _ in emphasis.stressed(s, people) if (a, b) not in book.get(s["id"], ("", []))[1]] if lang and s["kind"] not in ("literature", "figure") else []
            if e: em[s["id"]] = s["text"], e
            L = wrong.get(s["id"], [])
            if L and s["kind"] == "note": books = cite.find(s["text"]); L = [x for x in L if not any(a < x[1] and x[0] < b for a, b in books)]  # what is not translated stays as printed
            if L: bad[s["id"]] = s["text"], L
        return people, book, em, bad
    def meet(self, sentences, found=None):
        """Find the persons of the paper, so that each is written in one way"""
        self.people, self.book, em, bad = found or self.find(sentences); self.order, self.spelt = [s["id"] for s in sentences], (None, {}, {})
        self.restless(); self.sentences, self.texts = sentences, [s["text"] for s in sentences if s["kind"] not in ("literature", "figure")]
        for old, new in ((self.em, em), (self.slips, bad)):
            for i in self.order: old.pop(i, None)
            old.update(new)
        return self
    def fair(self, i, text):
        """-> the text for the model, with likely misreadings put right, and what was put right"""
        t, L = self.slips.get(i, ("", [])); return (slips.put_right(text, L), L) if t == text else (text, [])
    def books(self, i, text):
        """-> places where a book is named by its title"""
        t, e = self.book.get(i, ("", [])); return e if t == text and not emphasis.whole(text, e) else []
    def stress(self, i, text):
        """-> places stressed in the original"""
        t, e = self.em.get(i, ("", [])); return e if t == text else []
    @property
    def full(self):
        """Names of one person as spaCy found them, first name and all"""
        t = self.written(self.guesses)
        if self.known_full[0] != t: self.known_full = t, tuple(read(self.guesses).get("full", ()))
        return self.known_full[1]
    def named(self, text): return list(dict.fromkeys(w for w, _ in names.find(text, self.people, self.full)))
    def persons(self):
        """-> {name: katakana}, {name: {spelling in the drafts: how often}}. The reader's spelling for this paper, or that for all papers, or else the most frequent one, of equals the first; "" is no person.
        If "Jessica Benjamin" is here too and is read in another way than "Benjamin", then Benjamin alone is left open (unsure: the readings) until the reader decides for this paper."""
        c = self.calm
        if getattr(c, "spelt", None): return c.spelt
        with self.lock:
            t = self.written(self.called); full, common = self.full, self.common; now = (t, self.known_common[0], self.known_full[0], self.seen[0], self.seen[2], len(self.people))
            if self.spelt[0] != now:
                own, no = read(self.called), read(self.judged); all_ = [w for w in {**dict.fromkeys(self.people), **own}]; long = [w for w in {**common, **own} if " " in w and own.get(w) != "" and no.get(w) is not False]
                self.blocks = tuple(w for w in long if any(w in t and names.find(t, [w]) for t in self.texts)); self.unsure = {}
                for w in all_:
                    if w in own or w not in common: continue
                    more = [k for x in self.blocks if x.split()[-1] == w and (k := names.last(own.get(x) or common.get(x, ""))) and k != common[w]]
                    if more: self.unsure[w] = list(dict.fromkeys([common[w], *more]))
                found = names.table([*(w for w in all_ if own.get(w) != ""), *(w for w in self.blocks if w not in all_)], self.drafts, self.order, full, self.spelled)
                self.spelt = now, {w: own[w] if w in own else common[w] if w in common else found[w].most_common(1)[0][0] for w in all_ if w not in self.unsure and (w in own or w in common or w in found)}, found
            if getattr(c, "seen", None) is not None: c.spelt = self.spelt[1:]
            return self.spelt[1:]
    def unnamed(self, i, text, note=False):
        """Persons of the original that the draft does not name"""
        with self.lock:
            spell = self.persons()[0]
            if self.lookout[0] != self.spelt[0]: self.lookout = self.spelt[0], names.Missing([*dict.fromkeys([*self.people, *spell])], spell, lambda: [(d["source"], d["ja"]) for d in self.drafts.values()], self.full, self.met)
            if note: text = cite.remark(text, [text[a:b] for a, b in cite.find(text)])
            return self.lookout[1].look(text, self.drafts[i]["ja"])
    def meant(self, text):
        """-> [(name, form)] to be spelt in one way; the full names of others are among them, for nothing in these is to be changed"""
        return names.settled(text, [*dict.fromkeys([*(w for w, k in self.persons()[0].items() if k), *self.blocks])], self.full)
    def names_in(self, text, terms, pat):
        """{form in the text: katakana}, to be sent along with the glossary"""
        spell = self.persons()[0]; return {form: spell[w] for w, form in self.meant(text) if spell.get(w) and form not in terms and not keep.find(form, pat)} if spell else {}
    @property
    def common(self):
        """The reader's spellings for all papers"""
        t = self.written(self.common_file)
        if self.known_common[0] != t: self.known_common = t, read(self.common_file)
        return self.known_common[1]
    def own_names(self): return read(self.called)
    def call(self, name, kana, everywhere=False):
        """The reader's spelling of a name, for this paper or for all; None: no word of the reader for this paper. That it is no person ("") is said for this paper only."""
        kana = kana and kana.strip(); everywhere = bool(everywhere and kana and self.common_file); self.persons(); here = not everywhere or name in self.unsure
        if everywhere: self.call_all(name, kana)
        with self.lock, alone(self.called):
            table = read(self.called); table.pop(name, None)
            if kana is not None and here: table[name] = kana
            write(self.called, table); self.spelt = (None, {}, {}); self.restless()
        if everywhere and name not in self.people: self.judge(name, True, self.sentences)
    def call_all(self, name, kana):
        """The table for all papers; None takes the name out"""
        with self.lock, alone(self.common_file):
            table = read(self.common_file); table.pop(name, None)
            if kana: table[name] = kana.strip()
            write(self.common_file, table); self.spelt, self.known_common = (None, {}, {}), (None, {}); self.restless()

    def candidates(self):
        """Persons who may be missing from the list. They count for nothing until the reader takes them. First those whose spelling is known from other papers, then those of the running text."""
        known = {*self.people, *read(self.called), *read(self.judged)}
        new, full = [w for w in self.common if w not in known], self.full; n = collections.Counter(w for t in self.texts for w, _ in names.find(t, new, full)) if new else {}
        return sorted(n, key=lambda w: (-n[w], w)) + [w for w in read(self.guesses).get("names", {}) if w not in known and w not in n and not (w.endswith("s") and w[:-1] in known)]
    def judge(self, name, yes, sentences):
        """The reader's word on a candidate"""
        with self.lock, alone(self.judged): write(self.judged, {**read(self.judged), name: bool(yes)}); self.spelt = (None, {}, {}); self.restless()
        if yes: self.meet(sentences)
    def added(self, name):
        """Is it in the list only because the reader put it there?"""
        return bool(read(self.judged).get(name)) or name in read(self.called) and name not in self.people
    def forget(self, name, sentences):
        """Take out what the reader has added; a candidate is a candidate again"""
        for f in (self.called, self.judged):
            with self.lock, alone(f):
                table = read(f)
                if name in table: del table[name]; write(f, table)
        self.meet(sentences)

    def of(self, i, pat=None):
        made = getattr(self.calm, "made", None)
        if made is None: return self.make(i, pat)
        if (i, id(pat)) not in made: made[i, id(pat)] = pat, self.make(i, pat)
        return made[i, id(pat)][1]
    def make(self, i, pat=None, doubts=True):
        """doubts: whether it is also looked at with care, for the warnings"""
        d = self.drafts.get(i)
        if d:
            parts, missing, lost = keep.parts(d, pat or self.pattern()); d = {**d, "parts": parts, "missing": missing}
            spell = self.persons()[0]; found = list(dict.fromkeys(w for w, _ in self.meant(d["source"]))) if spell else []
            if found and (change := names.other(d["ja"], found, spell)): d["parts"] = [names.same(p, change) if isinstance(p, str) else p for p in parts]
            d["styled"] = d["parts"]
            if d.get("em") and not d.get("refs"):
                L = emphasis.style(parts, [e[:2] for e in d["em"]]); d["styled"] = [names.same(p, change) if isinstance(p, str) else [names.same(p[0], change), *p[1:]] if p[2:] == ["em"] else p for p in L] if found and change else L
            if lost: d["warn"] = d["warn"] + ["原語のままにできず：" + "、".join(lost)]
            if not doubts: return dict(draft=d, mine=self.mine.get(i), back=None)
            refs = [d["slots"][n] for n in d.get("refs", [])]; ja = d["ja"]
            for r in refs: ja = ja.replace(r, " ", 1)
            gone = [d["slots"][n] for n in d.get("lost", []) if n in d.get("refs", [])]
            if gone: d["warn"] = d["warn"] + ["書誌が崩れた：" + "、".join(gone)]
            said = cite.remark(slips.put_right(d["source"], d.get("slips", [])), refs), ja, language(d["source"], self.lang); d["warn"] = d["warn"] + list(negation.look(*said) + participle.look(*said))  # judged when shown, so older drafts are looked at too
        back = self.backs.get(i)
        return dict(draft=d, mine=self.mine.get(i), back=back if back and back["of"] == self.current(i) else None)
    def missing(self, i, pat):
        """Kept words this draft was not asked for"""
        return keep.parts(self.drafts[i], pat)[1]
    def current(self, i):
        """The translation on the page: the reader's own, or the draft."""
        m, d = self.mine.get(i), self.drafts.get(i)
        return m["ja"] if m and m["use"] else d["ja"] if d else None
    def put_back(self, i, back):
        with self.lock: self.backs[i] = back; self.log.append(i); self.restless()
    def all(self):
        with self.lock, self.still(): self.sync(); pat = self.pattern(); return {i: self.of(i, pat) for i in {*self.drafts, *self.mine}}
    def news(self, since):
        with self.lock, self.still(): self.sync(); pat = self.pattern(); return len(self.log), {i: self.of(i, pat) for i in self.log[since:]}
    def put_all(self, rows):
        """rows: [(sentence, draft, engine)]: the same as put() for each, written once"""
        for light in (False, True):
            L = [(i, d) for i, d, e in rows if (e == LIGHT) == light]
            if L:
                with self.change(2 if light else 0) as table:
                    for i, d in L: table[i] = dict(d, engine=LIGHT) if light else d; self.log.append(i)
            old = [i for i, d in L if not light and self.tables[2].get(i, d)["source"] != d["source"]]
            if old:
                with self.change(2) as table: [table.pop(i, None) for i in old]
    def put(self, i, draft, engine=FULL):
        light = engine == LIGHT
        with self.change(2 if light else 0) as table: table[i] = dict(draft, engine=engine) if light else draft; self.log.append(i)
        if not light and self.tables[2].get(i, draft)["source"] != draft["source"]:
            with self.change(2) as table: table.pop(i, None)  # it belongs to an older reading of the original
    def attach(self, sentences):
        """Joining and splitting sentences can give one of them a new id: a translation follows its original text.
        Returns the reader's versions that belong to no sentence now, so that they can be shown."""
        now = {s["id"]: s["text"] for s in sentences}; texts = list(now.values())
        def settle(table):
                stray, moved = {}, False
                for k, e in table.items():
                    if now.get(k) != e["source"]: stray.setdefault(e["source"], []).append(k)
                for i, text in now.items():
                    if len(stray.get(text, [])) != 1 or texts.count(text) != 1 or i in table and table[i]["source"] == text: continue
                    k = stray[text][0]; old = table.pop(i, None); table[i] = table.pop(k); moved = True
                    if old: table[k] = old; stray[old["source"]] = [k if x == i else x for x in stray.get(old["source"], [])]
                return moved
        same = {s["id"]: s for s in sentences if s.get("was")}
        def renew(table):
            """A misread word was put right in the original: what was translated from the right word, or written by the reader, goes on as it is"""
            hit = False
            for i, s in same.items():
                e = table.get(i)
                if not e or e["source"] != s["was"] or "warn" in e and not {a for a, _ in s["slips"]} <= {x[2] for x in e.get("slips", [])}: continue
                e = table[i] = {**e, "source": s["text"]}; e.pop("slips", None); hit = True
                if e.get("heard"): e["heard"] = [slips.words(t, s["slips"]) for t in e["heard"]]
                if e.get("em"): e["em"] = [[*x[:2], slips.words(x[2], s["slips"]), *x[3:]] for x in e["em"]]
            return hit
        with self.lock:
            self.sync()
            for k in range(3):
                if renew({**self.tables[k]}):
                    with self.change(k) as table: renew(table)
                if settle({**self.tables[k]}):
                    with self.change(k) as table: settle(table)
            return [dict(id=k, **e) for k, e in self.mine.items() if k not in now]

    def own(self, i, source, ja=None, use=True):
        """Save the reader's version, or (use=False) go back to the draft without losing it."""
        if ja is not None and not ja.strip(): raise ValueError("empty")
        with self.change(1) as mine:
            if ja is None: mine[i] = {**mine[i], "use": use}
            else: mine[i] = dict(ja=ja.strip(), source=source, use=True, at=time.strftime("%Y-%m-%d %H:%M"))
            self.log.append(i)

def tagged(text, spans): return [] if emphasis.whole(text, spans) else [(a, b) for a, b in spans if not emphasis.small(text[a:b])]
def stressed(text, ja, spans, sent, places):
    """What is kept of the stress: [from, to] in the translation, with the words of the original"""
    if not spans: return {}
    if emphasis.whole(text, spans): sent, places = [(spans[0][0], spans[-1][1])], [(0, len(ja))]
    return dict(em=[[*f, text[a:b]] for (a, b), p in zip(sent, places) if p for f in emphasis.fit(ja, [p])], heard=[text[a:b] for (a, b), p in zip(sent, places) if p])

def woven(store, i, source, right, text, start=0):
    """The text with its stressed places and its books marked for PLaMo, numbered from start on -> text, what heard() has to know of it"""
    e = store.stress(i, source); w = tagged(source, e); B = store.books(i, source); W = sorted(w + B)
    return emphasis.weave(text, [tuple(slips.shift(x, right) for x in y) for y in W], start) if W else text, (start, e, w, [x in B for x in W])
def heard(answer, wove): return emphasis.bind(*emphasis.untag(answer, len(wove[3]), wove[0]), wove[3])
def draft(source, ja, wove, places, terms, warn, called, right, kept, stamp, **more):
    """What is kept of a translation, alike for a sentence by itself and one of a paragraph. kept: (as it came, {number: original word}, what was lost, which of them are references)"""
    return dict(ja=ja, source=source, terms=terms, warn=warn, **more, **stressed(source, ja, *wove[1:3], places), **(dict(names=called) if called else {}), **(dict(slips=right) if right else {}), **(dict(zip(("marked", "slots", "lost", "refs"), kept)) if kept[1] else {}), at=stamp)
def owed(terms, pat): return {a: b for a, b in terms.items() if not keep.find(a, pat)}  # keeping the original goes before the glossary
def among(terms, text): return {a: b for a, b in terms.items() if re.search(rf"(?<!\w){re.escape(a)}(?!\w)", text)}

def before_of(S, at, par, fair):
    """The two sentences before a paragraph"""
    if not par: return ""
    k = at[par[0]["id"]]; return " ".join([fair(t["id"], t["text"])[0] for t in S[max(0, k - 12):k] if t["kind"] not in ("note", "heading", "figure", "literature")][-2:])

class Worker(threading.Thread):
    def __init__(self, ask=ask, listen=None):  # listen: how to ask for a whole paragraph
        super().__init__(daemon=True)
        self.ask, self.todo, self.now, self.error, self.wake = ask, [], None, "", threading.Condition(); self.owed = []  # owed: asked for by hand while PLaMo was not there
        self.listen, self.cut = listen or (globals()["listen"] if ask is globals()["ask"] else None), False  # cut: the reader pressed stop
        self.engine, self.engines = FULL, {}  # the model for what is asked without naming one; (store, sentence) -> the model asked for
        self.alone = set()  # (store, sentence): to be translated by itself
        self.whole = set()  # (store, sentence): asked for again after its dass-clause was put last: now in one piece
        self.down, self.auto, self.failed, self.hold = False, set(), set(), lambda: False  # PLaMo not reached; waiting only because the page was scrolled there; not tried again by scrolling; hold: true while the memory belongs to something else

    def add(self, store, doc, ids, force=False, auto=False, engine=None, anew=False):
        """The latest request goes first: it is what the reader is looking at.
        auto: asked by scrolling; what was asked so before and is out of view now is dropped.
        anew: the glossary has changed, so the paragraph may be asked as a whole again
        engine: which model; without it, once more by the one that made the draft, else the one in use"""
        with store.still(): jobs, by, single = self.jobs(store, doc, ids, force, auto, engine, anew)
        with self.wake:
            if force: self.alone -= {(id(store), i) for i in ids}  # asked for again: the paragraph gets another try
            self.alone |= single
            if force:
                again = {(id(store), i) for i in ids}; self.whole = self.whole - again | {k for k in again if not anew and (store.drafts.get(k[1]) or {}).get("ahead")}
            key = lambda j: (id(j[0]), j[1]); wait = {key(j) for j in self.todo} - self.auto  # asked for by hand
            self.engines.update({k: m for k, m in by.items() if not (auto and k in wait)})
            if auto:
                jobs = [j for j in jobs if not (self.now and not self.now[5] and key(self.now) == key(j))]; new = {key(j) for j in jobs}
                self.todo = [j for j in self.todo if j[5]] + jobs + [j for j in self.todo if not j[5] and key(j) not in new | self.auto]; self.auto = new - wait
            else: new = {key(j) for j in jobs}; self.todo = jobs + [j for j in self.todo if key(j) not in new]; self.auto -= new
            if jobs or not auto: self.settle()
            self.wake.notify()
        return len(jobs)
    def jobs(self, store, doc, ids, force, auto, engine, anew):
        """-> what add() puts into the queue, the models, and which sentences go by themselves"""
        S = doc["sentences"]; at = {s["id"]: k for k, s in enumerate(S)}; fore = forerunners(S); jobs, pat, pars, single, by = [], store.pattern() if force else None, {}, set(), {}
        for s in S:
            if s["kind"] in ("body", "quote"): pars.setdefault((s.get("par"), s["kind"]), []).append(s)
        for i in ids:
            s = S[at[i]]; old = store.drafts.get(i); model = engine or (old.get("engine", FULL) if force and old else self.engine)
            if not force and (only_reference(s) or not store.lacks(i, s["text"], model)): continue
            if auto and (s["kind"] in ("literature", "figure") or (id(store), i, s["text"]) in self.failed): continue
            par = pars.get((s.get("par"), s["kind"]), []) if s.get("par") is not None else []
            if force and not anew and old and old.get("engine", FULL) == model and old.get("unit") and old["source"] == s["text"] and not store.missing(i, pat): single.add((id(store), i))  # the same again would come out the same
            by[id(store), i] = model; jobs.append((store, i, s["text"], " ".join(store.fair(t["id"], t["text"])[0] for t in fore[at[i]]), doc["language"], False, s["kind"] == "note", par, before_of(S, at, par, store.fair)))
        return jobs, by, single

    def back(self, store, i, source):
        """Put the shown translation of one sentence back into the original language: at the front of the queue."""
        ja = store.current(i)
        if not ja: raise ValueError("nothing to put back")
        with self.wake:
            self.todo = [(store, i, source, ja, language(source, store.lang), True, False, [], "")] + [j for j in self.todo if not (j[0] is store and j[1] == i and j[5])]
            self.error = ""; self.wake.notify()

    def settle(self):
        """PLaMo gets another try, and what is owed waits behind what is asked now"""
        key = lambda j: (id(j[0]), j[1], j[5]); new = {key(j) for j in self.todo}; self.todo += [j for j in self.owed if key(j) not in new]; self.owed = []; self.error, self.down = "", False
    def again(self):
        with self.wake: self.settle(); self.wake.notify()
    def stop(self):
        with self.wake: self.todo, self.owed = [], []; self.cut = True
    def use(self, engine):
        """The reader has chosen the other model: what waits by itself is dropped, and it gets its own try at every paragraph"""
        if engine == self.engine: return
        with self.wake:
            self.engine = engine; self.todo = [j for j in self.todo if j[5] or (id(j[0]), j[1]) not in self.auto]; self.auto, self.alone, self.failed = set(), set(), set()
            if self.now and not self.now[5] and self.by(self.now) != engine: self.cut = True
    def by(self, j): return self.engines.get((id(j[0]), j[1]), self.engine) if not j[5] else self.engine

    def wanted(self, store, par):
        """Which sentences of this paragraph are waiting"""
        ids = {s["id"] for s in par}; return {j[1] for j in self.todo if j[0] is store and not j[5] and j[1] in ids and self.by(j) == ENGINE and (id(store), j[1]) not in self.alone}

    def paragraph(self, job):
        """Translate the waiting sentences of the paragraph of this job together; each one is kept as soon as it has come. -> False if they have to be translated one by one"""
        store, i, _, _, lang, _, _, par, context = job; ids = [s["id"] for s in par]; k = ids.index(i); need = self.wanted(store, par) | {i}; last, size = k, 0
        for x in range(k, len(par)):
            size += len(par[x]["text"])
            if size > UNIT and x > k: break
            if ids[x] in need: last = x
        first = max(0, k - LEAD); some = par[first:last + 1]
        if len(some) < 2: return False
        if first: context = " ".join(store.fair(s["id"], s["text"])[0] for s in par[max(0, first - 2):first])
        right = [store.fair(s["id"], s["text"]) for s in some]; texts = [t for t, _ in right]; whole = " ".join(texts); terms = plamo_server.select(whole, lang=language(whole, lang), authors=[]); pat = store.pattern(); called = store.names_in(whole, terms, pat)
        sent, slots, n, stress, ne, sizes = [], [], 0, [], 0, []
        for a, t in enumerate(texts, 1):
            m, sl = keep.mark(t, pat); m, wove = woven(store, some[a - 1]["id"], some[a - 1]["text"], right[a - 1][1], m, ne); stress.append(wove); ne += len(wove[3]); m = re.sub(r"<(/?)x(\d+)>", lambda q: f"<{q[1]}x{int(q[2]) + n}>", m); k0 = sum(sizes) + 1; at = self.ahead(store, some[a - 1]["id"], m, lang); sizes.append(2 if at else 1); sent.append(clauses.pair(m, at, k0) if at else f"<s{k0}>{m}</s{k0}>"); slots.append((n, sl)); n += len(sl)
        done, ja, stamp = [], [], time.strftime("%Y-%m-%d %H:%M"); old = {}
        try:
            with TURN, contextlib.closing(self.listen(" ".join(sent), context, {**{a: b for a, b in terms.items()}, **called})) as grown:
                for a, piece in clauses.together(pieces(grown, sum(sizes)), sizes):
                    s = some[a]; n, sl = slots[a]; piece, places = heard(piece, stress[a]); ja.append(piece); piece = re.sub(r"<(/?)x(\d+)>", lambda q: f"<{q[1]}x{int(q[2]) - n}>", piece); plain, shown, lost = keep.read(piece, sl)
                    own = among(terms, texts[a]); warn = warnings(texts[a], plain, owed(own, pat))
                    if strayed(a, texts, ja, warn): raise Broken
                    with self.wake:
                        want = self.wanted(store, par) | ({i} if i not in done and not self.cut else set()); mine = s["id"] in want
                        here = store.drafts.get(s["id"]); fresh = store.lacks(s["id"], s["text"], ENGINE)
                    if mine and lost: self.alone.add((id(store), s["id"])); done.append(s["id"]); self.later(job, s); continue  # a kept word was lost here: this one by itself
                    if mine or fresh and a + first >= k and not self.cut:
                        old.setdefault(s["id"], here); store.put(s["id"], draft(s["text"], plain, stress[a], places, own, warn, among(called, texts[a]), right[a][1], (shown, sl, lost, []), stamp, unit=True, **(dict(ahead=True) if sizes[a] == 2 else {})), ENGINE); done.append(s["id"])
                        with self.wake: self.todo = [j for j in self.todo if not (j[0] is store and j[1] == s["id"] and not j[5])]
                    with self.wake:
                        other = self.todo[0] if self.todo else None  # the reader asked for something else meanwhile: that goes first
                        if self.cut or i in done and other and other[1] not in ids and (id(other[0]), other[1]) not in self.auto or a + 1 < len(some) and i in done and not self.wanted(store, par) & {x["id"] for x in some[a + 1:]}: break
        except (Broken, RuntimeError, ValueError, KeyError, http.client.HTTPException):  # nothing of it is trusted
            again = [x for x in ids if x in old or x in need and x not in done and x in [s["id"] for s in some]]; self.alone |= {(id(store), x) for x in ids}
            with self.wake:
                self.engines.update({(id(store), x): ENGINE for x in again}); here = {j[1] for j in self.todo if j[0] is store and not j[5]}
                if (id(store), i) in self.auto: self.auto |= {(id(store), x) for x in again}
                if not self.cut: self.todo = [self.single(job, x) for x in again if x not in here] + self.todo
            return True
        return True
    def ahead(self, store, i, text, lang):
        """Where the long dass-clause of this sentence is parted from the rest, or None"""
        return clauses.cut(text, language(text, lang)) if (id(store), i) not in self.whole else None
    def single(self, job, x):
        par = job[7]; k = next(k for k, s in enumerate(par) if s["id"] == x); before = " ".join(job[0].fair(s["id"], s["text"])[0] for s in par[max(0, k - 2):k]) or job[8]
        return (job[0], x, par[k]["text"], before, job[4], job[5], False, par, job[8])
    def later(self, job, s):
        with self.wake: self.todo = [self.single(job, s["id"])] + [j for j in self.todo if not (j[0] is job[0] and j[1] == s["id"] and not j[5])]

    def run(self):
        while True:
            with self.wake:
                while not self.todo: self.wake.wait()
                job = self.todo.pop(0); self.now = job; self.cut = False
            globals()["ENGINE"] = self.by(job)  # there is one worker, and it asks for one thing at a time
            store, i, text, before, lang, back, note, par, _ = job  # back: asked for by back()
            try:
                while self.hold(): time.sleep(1)
                if not back and (id(store), i) in self.auto:  # translated in the other window meanwhile
                    store.sync()
                    if not store.lacks(i, text, ENGINE): continue
                if back:  # `before` is the translation
                    with TURN: again = self.ask(before, "", {}, lang)
                    store.put_back(i, dict(of=before, text=negation.split(again, lang), source=negation.split(text, lang))); continue
                if self.listen and len(par) > 1 and (id(store), i) not in self.alone and self.paragraph(job): continue
                source = text; text, right = store.fair(i, source); spans = cite.find(text) if note else []; books = [text[a:b] for a, b in spans]; said = cite.remark(text, books)
                terms = plamo_server.select(said, lang=language(said, lang), authors=[])
                pat = store.pattern(); called = store.names_in(said, terms, pat)
                given = {**terms, **called}; marked, slots = keep.mark(text, pat, spans)
                marked, wove = (marked, (0, [], [], [])) if spans else woven(store, i, source, right, marked); places = []
                at = self.ahead(store, i, marked, lang) if not spans else None; parted = []
                def answer(t, g):
                    if at:
                        try: out = "".join(p for _, p in pieces([self.ask(clauses.pair(t, at), before, g)], 2)); parted[:] = [True]; return out
                        except Broken: parted.clear()
                    return self.ask(t, before, g)
                def hear(t, g): a, p = heard(answer(t, g), wove); return (*keep.read(a, slots), p)
                refs = [str(k) for k, p in enumerate(keep.places(text, pat, spans), 1) if p in spans]
                with TURN:
                    ja, shown, lost, places = hear(marked, given)
                    if lost and refs:  # once more, with a short stand-in for each reference
                        short = keep.MARK.sub(lambda m: f"<x{m[1]}>Müller {1900 + int(m[1])}</x{m[1]}>" if m[1] in refs else m[0], marked)
                        again = hear(short, given)
                        if len(again[2]) < len(lost): ja, shown, lost, places = again
                    elif lost:  # once more, with the originals named in the glossary as well
                        again = hear(marked, {**given, **{x: x for x in slots.values()}})
                        if len(again[2]) < len(lost): ja, shown, lost, places = again
                if refs:
                    shown = keep.MARK.sub(lambda m: f"<x{m[1]}>{slots[m[1]]}</x{m[1]}>" if m[1] in refs else m[0], shown); ja = keep.MARK.sub(r"\2", shown)
                store.put(i, draft(source, ja, wove, places, terms, warnings(text, ja, owed(terms, pat), books), called, right, (shown, slots, lost, refs), time.strftime("%Y-%m-%d %H:%M"), **(dict(ahead=True) if parted else {})), ENGINE)
            except OSError as e:
                if isinstance(e, (PermissionError, FileNotFoundError, TimeoutError)) or e.errno == errno.ENOSPC: self.failed.add((id(store), i, job[2])); self.error = f"訳せなかった文があります：{e}"; continue  # a file, or this one sentence, not PLaMo
                with self.wake: self.owed = [j for j in [job] * (not self.cut) + self.todo if j[5] or (id(j[0]), j[1]) not in self.auto]; self.todo = []; self.down = True; self.error = "PLaMoにつながりません。start-plamo.cmd を開いてください。"
            except Exception as e:  # this sentence keeps its original text; the others go on
                self.failed.add((id(store), i, job[2])); self.error = why(e, ENGINE)
            finally: self.now = None
