"""A second reader for the letters. Surya (run on this computer, on demand) reads the page images; its words are laid
beside the words stored in the PDF. A word that the word list settles is corrected, the others are offered as a choice.
Places, line breaks, sentences and notes still come from extract.py; nothing in the PDF is changed.
reading.json next to doc.json keeps what Surya read, page by page."""
import atexit, base64, ctypes, difflib, html, http.client, json, os, re, subprocess, sys, time, unicodedata
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import pymupdf
from repair import load_words
import disk, slips
WORDS = load_words()
MODEL, PORT, NAME = os.path.join(ROOT, "models", "surya"), 18090, "Surya 2.5"
PROMPT = "OCR this image to HTML. Each block is a div with data-label and data-bbox (x0 y0 x1 y1, normalized 0-1000)."

def scan(pdf):
    """Most pages are pictures"""
    return sum(any(pymupdf.Rect(m["bbox"]).get_area() > .7 * abs(p.rect.get_area()) for m in p.get_image_info()) for p in pdf) > len(pdf) * .6

# ---------- 1. comparing ----------
QUOTES, DASHES = "»«›‹„“”‚‘’'\"<>´`", "-–—‐‑\u00ad¬"
SUP = {str(d): chr(0xE000 + d) for d in range(10)}; DOWN = {v: k for k, v in SUP.items()}  # raised digits keep a sign of their own
flat = lambda t: "".join("'" if c in QUOTES else "-" if c in DASHES else DOWN.get(c, c) for c in t)
def key(t):
    """What must differ for two readings to count as different: letters, digits, sentence marks. Not quotes, dashes, blanks."""
    t = unicodedata.normalize("NFKC", flat(t).replace("…", "..."))
    return "".join(c for c in t if c.isalnum() or c in ".,;:?!()[]§*&%")
show = lambda t: "".join(DOWN.get(c, c) for c in t)

def surya_words(raw):
    raw = re.sub(r"<\|im_end.*", "", raw, flags=re.S)
    raw = re.sub(r"<sup>(.*?)</sup>", lambda m: "".join(SUP.get(c, c) for c in unicodedata.normalize("NFKC", m[1]).strip()), raw, flags=re.S)
    raw = re.sub(r"<\|[A-Z][\w-]*\|>(?:<\|\d+\|>)*|</p>|</h\d>|<br\s*/?>|</li>|</t[dhr]>|<\|[^|]*\|>", " ", raw)
    out = []
    for w in html.unescape(re.sub(r"</?[A-Za-z][^>]*>", "", raw)).split():
        if out and re.search(r"[^\W\d]-$", out[-1]) and re.match(r"[a-zäöüß]", w): out[-1] = out[-1][:-1] + w
        else: out.append(w)
    return out

def pdf_words(rows):
    """Each word as a list of [character, row]; a word divided at a line end is one word (its hyphen stays out of it)."""
    out, broken = [], False
    for r in rows:
        start, word = True, []
        for c in r["chars"] + [None]:
            if c is not None and c[0] != " ": word.append((c, r)); continue
            if word:
                if start and broken and re.match(r"[a-zäöüß]", word[0][0][0]): out[-1] = [x for x in out[-1][:-1]] + word
                else: out.append(word)
                word, start = [], False
        last = out[-1] if out else []
        broken = len(last) > 1 and last[-1][0][0] in "-\u00ad¬" and last[-2][0][0].isalpha()
    return out
spell = lambda w: "".join(SUP.get(c[0], c[0]) if c[3] else c[0] for c, _ in w)

OLD_SPELLING = {("e", ""), ("h", ""), ("a", ""), ("d", ""), ("t", ""), ("y", "i"), ("c", "k"), ("c", "z"), ("ß", "s"), ("ß", "ss"), ("ss", "ß"), ("i", "j"), ("k", "c")}
def settled(a, b):
    """Does the word list decide for b? Never on digits or sentence marks, nor where b may only be the modern spelling."""
    letters = lambda t: re.findall(r"[^\W\d_]+", t); rest = lambda t: [c for c in key(t) if not c.isalpha()]
    n = lambda w: WORDS.get(w.lower(), 0)
    A, B = letters(a), letters(b)
    if not A or not B or difflib.SequenceMatcher(None, a, b).ratio() < .5: return False
    if len(A) == len(B):
        if rest(a) != rest(b): return False
        pairs = [(x, y) for x, y in zip(A, B) if x != y]
        for x, y in pairs:
            if len(y) < 3 or abs(len(x) - len(y)) > 2 or x.lower() == y.lower() or not (n(x) == 0 and n(y) >= 2 or n(y) >= 20 * max(1, n(x))): return False
            steps = [(x[i:j].lower(), y[k:l].lower()) for op, i, j, k, l in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes() if op != "equal"]
            if all(s in OLD_SPELLING for s in steps): return False
        return bool(pairs)
    if [c for c in a if c.isdigit()] != [c for c in b if c.isdigit()] or key(a)[-1:].isalpha() != key(b)[-1:].isalpha(): return False
    return any(n(x) == 0 and len(x) > 1 for x in A) and all(n(y) >= 2 and len(y) > 1 for y in B)

def compare(rows, raw):
    """-> (differences, share of the PDF's words found again)"""
    old, new = pdf_words(rows), surya_words(raw)
    a, b = [key(spell(w)) for w in old], [key(w) for w in new]
    m = difflib.SequenceMatcher(None, a, b, autojunk=False); found = []
    for op, i, j, k, l in m.get_opcodes():
        if op == "equal": continue
        steps = [(i + x, i + x + 1, k + x, k + x + 1) for x in range(j - i)] if j - i == l - k else [(i, j, k, l)]
        for i, j, k, l in steps:
            refs = []
            for w in old[i:j]:
                if refs: refs.append(gap(refs[-1], w[0]))
                refs += w
            was, now = " ".join(map(spell, old[i:j])), " ".join(new[k:l])
            if key(was) == key(now) and not (l - k > j - i and settled(was, now)): continue
            before = old[i - 1] if i else None
            found.append(dict(refs=refs, before=before, old=was, new=now, far=j - i > 6 or l - k > 6))
    return found, sum(s.size for s in m.get_matching_blocks()) / max(1, len(old))

def gap(a, b):
    """The blank between two words, if both stand on one line."""
    if a[1] is not b[1]: return None
    chars = a[1]["chars"]; i = next(i for i, c in enumerate(chars) if c is a[0])
    return (chars[i + 1], a[1]) if chars[i + 1][0] == " " else None

def put(d, new):
    """Write `new` in place of the old word. Letters that agree keep their places; the others share out the old ones."""
    place = lambda row, c: next(i for i, x in enumerate(row["chars"]) if x is c)
    solid = [r for _, r in filter(None, d["refs"]) if any(c[0].isalnum() for c, q in filter(None, d["refs"]) if q is r)]
    if solid and new:  # a speck on a line of its own goes; the word belongs on the line that has its letters
        for c, r in filter(None, d["refs"]):
            if not any(r is q for q in solid): del r["chars"][place(r, c)]
        d["refs"] = [x for x in d["refs"] if x is None or any(x[1] is q for q in solid)]
        while d["refs"][0] is None: d["refs"].pop(0)
        while d["refs"][-1] is None: d["refs"].pop()
    refs, was = d["refs"], [" " if r is None else SUP.get(r[0][0], r[0][0]) if r[0][3] else r[0][0] for r in d["refs"]]
    if not refs:  # words the PDF lacks: after the word before them
        if not d["before"]: return
        refs, was = d["before"], list(spell(d["before"])); new = "".join(was) + " " + new
    for op, i, j, k, l in reversed(difflib.SequenceMatcher(None, flat("".join(was)), flat(new), autojunk=False).get_opcodes()):
        if op == "equal": continue
        real = [r for r in refs[i:j] if r]; fresh = new[k:l]
        make = lambda x0, x1: [[DOWN.get(c, c), x0 + (x1 - x0) * n / len(fresh), x0 + (x1 - x0) * (n + 1) / len(fresh), c in DOWN] for n, c in enumerate(fresh)]
        if real:
            row = real[0][1]; here = [c for c, r in real if r is row]; at = place(row, here[0]); letters = make(here[0][1], here[-1][2])
            for c, r in real:
                del r["chars"][place(r, c)]
            row["chars"][at:at] = letters
        elif fresh.strip():
            near = next((r for r in reversed(refs[:i]) if r), None)
            if near: at = place(near[1], near[0]) + 1; near[1]["chars"][at:at] = make(near[0][2], near[0][2])
            else: near = next(r for r in refs if r); at = place(near[1], near[0]); near[1]["chars"][at:at] = make(near[0][1], near[0][1])
        elif fresh and (near := next((r for r in reversed(refs[:i]) if r), None)):  # only a blank
            at = place(near[1], near[0]) + 1; near[1]["chars"][at:at] = make(near[0][2], near[0][2])

def load(folder, sha=None):
    try: d = json.load(open(os.path.join(folder, "reading.json"), encoding="utf-8"))
    except (OSError, ValueError): return {}
    return d["pages"] if sha in (None, d["sha256"]) else {}

def apply(pages, folder, edits, sha, right=()):
    """Correct the rows in place. Returns every difference with its state: auto, open, chosen, kept, gap."""
    read, out, poor = load(folder, sha), [], []
    mine = [e for e in edits if e["op"] == "word"]
    for e in mine: e["lost"] = True
    for p, rows in pages.items():
        page = read.get(str(p))
        if not page: continue
        found, share = compare(rows, page["text"]) if page["ok"] else ([], 0)
        if share < .6 and sum(len(r["text"].split()) for r in rows) > 15: poor.append(p); continue
        for d in reversed(found):  # from the end, so that places further up stay valid
            seat = next((r for r in d["refs"] if r), None) or (d["before"][-1] if d["before"] else None)
            if not seat: continue
            c, row = seat; w = dict(page=p, x=round(c[1], 1), y=round(row["y"], 1), old=show(d["old"]), new=show(d["new"]))
            e = next((e for e in reversed(mine) if e["page"] == p and abs(e["x"] - w["x"]) < 1.5 and abs(e["y"] - w["y"]) < 2 and e["old"] == w["old"]), None)
            if e: e["lost"] = False
            own = [x for x, r in filter(None, d["refs"] or d["before"]) if r is row]; span = min(x[1] for x in own), max(x[2] for x in own)  # before anything moves
            pick = e["text"] if e else None; w["state"] = "gap" if d["far"] else "open"
            if pick is not None: w["state"] = "kept" if pick == w["old"] else "chosen"
            elif not d["far"] and settled(d["old"], d["new"]): w["state"] = "auto"
            raised = d["new"] if pick is None or pick == w["new"] else pick
            if w["state"] in ("auto", "chosen"): w["now"] = show(raised); put(d, raised)
            else: w["now"] = w["old"]
            where = [r for r in d["refs"] if r] + (d["before"] or [])
            alive = next(((x, r) for x, r in where if any(x is y for y in r["chars"])), None)
            near = alive or row["chars"] and (min(row["chars"], key=lambda y: abs(y[1] - c[1])), row)
            if not near: continue  # the line was nothing but dirt
            w["box"] = [round(v, 1) for v in (span[0], row["y0"], span[1], row["y1"])]
            w["_at"] = (p, near[0], near[1]); out.append(w)
        again(rows)
    return written(pages, [*right, *edits], out[::-1]), dict(pages=len(read), poor=poor)

BLANK = " -\u00ad¬"  # repairs drop these, so places inside a sentence are counted without them

def letters(s, new):
    """The words of a sentence that are written differently in new -> corrections: where their letters stand, how they read, how they are to read"""
    find = lambda t: [(m.start(), m.end()) for m in re.finditer(r"\S+", t)]; old, chars = s["text"], s["_chars"]; A, B = find(old), find(new); spots = [i for i, c in enumerate(chars) if c[0] not in BLANK]
    count = lambda t: sum(c not in BLANK for c in t); fit = [count(old[:a]) for a, _ in A] + [count(old)]
    if fit[-1] != len(spots): raise ValueError("letters")
    runs = []
    for op, i, j, k, l in difflib.SequenceMatcher(None, [old[a:b] for a, b in A], [new[a:b] for a, b in B], autojunk=False).get_opcodes():
        if op == "equal": continue
        while fit[i] == fit[j]:  # nothing stands there yet, or only a dash: the word beside it comes along
            if i: i, k = i - 1, k - 1
            elif j < len(A): j, l = j + 1, l + 1
            else: raise ValueError("letters")
        if runs and i < runs[-1][1]: runs[-1][1], runs[-1][3] = max(j, runs[-1][1]), max(l, runs[-1][3])
        else: runs.append([i, j, k, l])
    out = []
    for i, j, k, l in runs:
        a, b = spots[fit[i]], spots[fit[j] - 1] + 1
        while a and chars[a - 1][0] in BLANK[1:]: a -= 1
        while b < len(chars) and chars[b][0] in BLANK[1:]: b += 1
        at = [[c[4], round(c[1], 2), round(c[5], 2)] for c in chars[a:b] if c[0] != " "]
        out.append(dict(op="letters", page=at[0][0], x=at[0][1], y=at[0][2], old="".join(c[0] for c in chars[a:b]), text=" ".join(new[x:y] for x, y in B[k:l]), at=at))
    return out

def likely(sents, edits):
    """Words the recognition garbled in a way slips.py knows, as corrections of our own; edits: the reader's, which come after them"""
    out, hand, words = [], [e for e in edits if e["op"] == "letters"], [e for e in edits if e["op"] == "word"]
    chosen = lambda e, a: any(a in w["text"] and any(p == w["page"] and abs(x - w["x"]) < .1 and abs(y - w["y"]) < .1 for p, x, y in e["at"]) for w in words)  # of two readings the reader took this one: that holds, too
    for k, s in enumerate(sents): s["id"] = k
    for k, L in slips.paper(sents).items():
        s = sents[k]
        for e in letters(s, slips.put_right(s["text"], L)):
            if any(chosen(e, a) for *_, a, _ in L if a in e["old"]): continue
            first = next((h for h in hand if any(a[0] == b[0] and abs(a[1] - b[1]) < .02 and abs(a[2] - b[2]) < .02 for a in h["at"] for b in e["at"])), None)
            if not first or e["old"] not in first["old"]: out.append(dict(e, by="slips", words=[[a, b] for *_, a, b in L if a in e["old"]], line=s["text"], all=L))  # written by hand while the garbled word still stood there: that holds
    return out

def righted(sents, right, edits):
    """Note in each sentence which words were put right, and how it read before. A word the reader wrote is no question any more."""
    at = {(c[4], round(c[1], 2), round(c[5], 2)): s for s in sents for c in s["_chars"]}
    for e in right:
        s = at.get((e["page"], e["x"], e["y"]))
        if not s or e["lost"]: continue
        if new := [w for w in e["words"] if w[1] in s["text"] and w not in s.get("slips", [])]: s["slips"] = s.get("slips", []) + new
        if slips.put_right(e["line"], e["all"]) == s["text"]: s["was"] = e["line"]
    for e in edits:
        if e["op"] != "letters" or e["lost"]: continue
        for s in sents:
            if e["page"] in s["pages"] and e["text"] in s["text"]: s["doubt"] = [d for d in s["doubt"] if not ((m := slips.DOUBT.fullmatch(d)) and m[1] in e["text"])]

def again(rows):
    """Letters of these lines were changed: their text and their ends follow, and empty lines go"""
    rows[:] = [r for r in rows if r["chars"]]
    for r in rows: r["text"] = "".join(c[0] for c in r["chars"]); r["x0"], r["x1"] = r["chars"][0][1], r["chars"][-1][2]

def written(pages, edits, words):
    """Letters the reader has written anew, one correction after the other: each was made on what the last one left. -> the differences that are still a question"""
    mine = [e for e in edits if e["op"] == "letters"]; done = set()
    for e in mine:
        refs, used = [], set(); e["lost"] = True; at = iter(e["at"])
        for c in e["old"]:
            if c == " ": refs.append(None); continue
            p, x, y = next(at); hit = next(((k, r) for r in pages.get(p, []) if abs(r["y"] - y) < .02 for k in r["chars"] if abs(k[1] - x) < .02 and k[0] == c and id(k) not in used), None)
            if not hit: break
            used.add(id(hit[0])); refs.append(hit)
        else:
            refs = [gap(refs[k - 1], refs[k + 1]) if r is None else r for k, r in enumerate(refs)]; e["lost"] = False; done |= {(p, round(y, 1), x) for p, x, y in e["at"]}; put(dict(refs=refs, before=None), e["text"])
    for p in {e["page"] for e in mine} | {p for e in mine for p, *_ in e["at"]}:
        again(pages.get(p, []))
    return [w for w in words if not any(w["page"] == p and abs(w["y"] - y) < .2 and w["box"][0] - .1 <= x <= w["box"][2] + .1 for p, y, x in done)]

def attach(words, sents):
    """Tie each difference to its sentence; those in no sentence (page numbers, specks) need no decision."""
    if not words: return []
    at = {(c[4], round(c[1], 2), round(c[5], 2)): s for s in sents for c in s["_chars"]}
    mark = lambda s, why: why in s["doubt"] or s["doubt"].append(why)
    out = []
    for w in words:
        p, c, row = w.pop("_at"); s = at.get((p, round(c[1], 2), round(row["y"], 2)))
        if not s: continue
        w["_s"] = s; out.append(w)
        if w["state"] == "open": mark(s, f"文字の読みが二つある：「{w['old'] or '（なし）'}」と「{w['new'] or '（なし）'}」")
        if w["state"] == "gap": mark(s, f"二つの読みが大きく違う。PDF「{w['old'][:40]}」、{NAME}「{w['new'][:40]}」")
    return sorted(out, key=lambda w: (w["page"], w["y"], w["x"]))

# ---------- 2. reading the page images ----------
class Memory(ctypes.Structure): _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ("total", "free", "a", "b", "c", "d", "e")]
def free_memory():
    m = Memory(); m.size = ctypes.sizeof(m); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)); return m.free / 2 ** 30

def call(port, path, body=None, timeout=300):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request("POST" if body else "GET", path, json.dumps(body) if body else None, {"Content-Type": "application/json"})
        r = conn.getresponse(); data = r.read()
    finally: conn.close()
    if r.status != 200: raise RuntimeError(data[:200].decode("utf-8", "replace"))
    return json.loads(data)

def ask_surya(png, temperature=0):
    c = call(PORT, "/v1/chat/completions", dict(temperature=temperature, top_p=.1 if not temperature else .95, max_tokens=5000, messages=[dict(role="user", content=[
        dict(type="image_url", image_url=dict(url="data:image/png;base64," + base64.b64encode(png).decode())), dict(type="text", text=PROMPT)])]))["choices"][0]
    return c["message"]["content"], c["finish_reason"] == "stop"

class Surya:
    """The model runs only while a paper is being read; PLaMo leaves the memory first, both together are too much."""
    def __enter__(self):
        try:
            for m in call(18079, "/models", timeout=5)["data"]:
                if (m.get("status") or {}).get("value") == "loaded": call(18079, "/models/unload", dict(model=m["id"]), 30)
            time.sleep(3)
        except (OSError, RuntimeError, KeyError): pass  # PLaMo is not running
        if free_memory() < 2: raise RuntimeError(f"メモリが足りません（{free_memory():.1f}GB）。解放してください。")
        try: call(PORT, "/health", timeout=2)
        except (OSError, RuntimeError): pass
        else: raise RuntimeError(f"ポート{PORT}がほかのプログラムに使われています。")
        f = lambda n: os.path.join(MODEL, n)
        self.p = subprocess.Popen([os.path.join(ROOT, "llama.cpp", "llama-server.exe"), "-m", f("surya-2.5-Q8_0.gguf"), "--mmproj", f("surya-2.5-mmproj.gguf"), "-ngl", "99",
            "--host", "127.0.0.1", "--port", str(PORT), "--parallel", "1", "--ctx-size", "9216", "--jinja", "--special"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        atexit.register(self.p.terminate)
        for _ in range(120):
            if self.p.poll() is not None: raise RuntimeError("Suryaを起動できませんでした。models/surya の二つのファイルを確かめてください。")
            try: call(PORT, "/health", timeout=2); return ask_surya
            except (OSError, RuntimeError): time.sleep(.5)
        self.__exit__(); raise RuntimeError("Suryaの起動に時間がかかりすぎました。")
    def __exit__(self, *a): self.p.terminate(); self.p.wait(); atexit.unregister(self.p.terminate)

class Job:
    """Reads one paper, page by page, from the page in view onwards. Every page is saved, so it can be stopped and resumed."""
    def __init__(self, draw, model=Surya): self.draw, self.model, self.stopping, self.done, self.total, self.error = draw, model, False, 0, 0, ""  # draw(n) -> png
    def stop(self): self.stopping = True
    def run(self, folder, sha, count, first=1):
        pages = dict(load(folder, sha)); todo = sorted((n for n in range(1, count + 1) if str(n) not in pages), key=lambda n: (n < first, n)); self.total = len(todo)
        try:
            if todo and not self.stopping:
                with self.model() as ask:
                    for n in todo:
                        if self.stopping: break
                        png = self.draw(n); text, ok = ask(png)
                        if not ok: text, ok = ask(png, .2)  # ran on without an end: once more
                        pages[str(n)] = dict(text=text, ok=ok); path = os.path.join(folder, "reading.json")
                        disk.write(path, json.dumps(dict(model=NAME, sha256=sha, pages=pages), ensure_ascii=False)); self.done += 1
        except Exception as e: self.error = f"文字認識が止まりました：{e}"
