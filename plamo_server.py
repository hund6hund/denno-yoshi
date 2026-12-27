"""Starts llama-server and, in front of it, a small local proxy that replaces the
glossary in each request with only the terms that occur in the text being translated.
Delete or rename the `glossary` folder to go back to the glossary stored in Zotero."""
import ctypes, http.client, json, os, re, socket, subprocess, sys, threading, time
import where
from repair import load_words, repair
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
PORT, LLAMA_PORT = 18080, 18079
DE_SUFFIX = "(?:e|en|em|er|es|n|s|ns|se|sen|ern)?"
FUNCTION_WORDS = ("is|are|was|were|as|and|or|but|in|of|to|from|has|have|had|can|must|may|that|which|"
                  "with|by|for|on|at|does|cannot|itself|not|into|within|beyond|through|then|than")

WORDS = load_words()

GLOSSARY = where.glossary()
# glossary/authors/common.*.txt always applies; the others only when the author is named
# in the paper's title/abstract or in the selected text. The folder is optional.
AUTHORS = {"kant": r"\bkant(?!e\b|en\b|ig|ine|on)", "hegel": r"\bhegel", "heidegger": r"\bheidegger"}

def load_authors(lang, about, names=None):
    if names is None: names = [a for a, pat in AUTHORS.items() if re.search(pat, about, re.I)]
    def read(name):
        try: return load(lang, os.path.join("authors", name + "."))
        except FileNotFoundError: return []
    found = {}
    for name in names:
        for src, dst in read(name): found.setdefault(src.lower(), (src, set()))[1].add(dst)
    # two named authors, two translations (Dasein): leave the choice to the model
    clash = {k for k, (_, dsts) in found.items() if len(dsts) > 1}
    return [(src, dsts.pop()) for k, (src, dsts) in found.items() if k not in clash] + read("common"), clash

def load(lang, prefix=""):
    path = os.path.join(GLOSSARY, prefix + lang + ".txt")
    with open(path, encoding="utf-8-sig") as f:
        rows = [l.strip() for l in f if "=>" in l and not l.lstrip().startswith("#")]
    return [tuple(p.strip() for p in r.split("=>", 1)) for r in rows]

def fold(s):  # same length as the input, so match positions carry over
    return s.translate(str.maketrans("äöüÄÖÜ", "aouAOU"))

def detect(text):
    # "a. a. O.", "a. M.": an abbreviated "a" is not the English article ("in" is both languages)
    words = re.findall(r"[a-zäöüß]+", re.sub(r"\b[a-z]\.", " ", text.lower()))
    de = sum(w in {"der","die","das","und","ist","nicht","den","von","zu","mit","ein","eine","des","sich","auf",
              "vgl","ebd","hrsg","bd","kap","ders","siehe","dazu","im","dem","zur","zum","für","bei"} for w in words)
    en = sum(w in {"the","of","and","is","to","that","a","not","as","it","for","this","with","be"} for w in words)
    if de == en: return None  # e.g. a single word: search both lists
    return "de" if de > en else "en"

def word_pattern(word, lang):
    return re.sub("ß|ss", "(?:ß|ss)", _word_pattern(word, lang))

def _word_pattern(word, lang):
    w = fold(word)
    if len(w) <= 4 or not w[-1].isalpha() or w.isupper(): return re.escape(w)
    if lang == "de":
        stem = re.sub(r"(?:en|em|er|es|e)$", "", w)
        return re.escape(stem if len(stem) >= 4 else w) + DE_SUFFIX
    if w.endswith("y"): return re.escape(w[:-1]) + "(?:y|ies)"
    if w.endswith("ies"): return re.escape(w[:-3]) + "(?:y|ies)"
    return re.escape(w) + ("" if w.endswith("s") else "s?")

def term_pattern(src, l):
    """-> (how this word of the glossary is looked for in a folded text, flags)"""
    words = src.split(); exact = any(len(w) <= 4 and w[:1].isupper() for w in words) and len(words) < 3 and src != "alter Ego"
    return r"(?<!\w)" + r"\s+".join(word_pattern(w, l) for w in words) + r"(?!\w)", 0 if exact else re.I

def select(text, about="", lang=None, authors=None):  # the reader fixes language and authors for a whole paper
    folded, lang = fold(text), lang or detect(text)
    terms = []
    for l in [lang] if lang else ["de", "en"]:
        special, clash = load_authors(l, about + " " + text, authors)
        own = {s.lower() for s, _ in special} | clash  # author-specific terms override the general list
        terms += [(s, t, l) for s, t in special] + [(s, t, l) for s, t in load(l) if s.lower() not in own]
    used, out = [], {}
    for src, dst, l in sorted(terms, key=lambda x: -len(x[0])):
        pat, flags = term_pattern(src, l)
        if src.lower().startswith("the "):  # "the social", but not "the social order"
            pat += rf"(?=\s*(?:$|[^\w\s])|\s+(?:{FUNCTION_WORDS})\b)"
        for m in re.finditer(pat, folded, flags):
            if l == "de" and len(src.split()) == 1 and src[0].isupper() and not m[0][0].isupper(): continue
            if any(a < m.end() and m.start() < b for a, b in used): continue
            used.append(m.span())
            out.setdefault(re.sub(r"\s+", " ", text[m.start():m.end()]), dst)
    return out

# Interlinear appends this Chinese note (and its own glossary, if any) to every prompt.
INTERLINEAR_NOTE = re.compile(r"\s*^源语言：[^\n]*\n目标语言：.*", re.M | re.S)

def rewrite(raw):
    try:
        body = json.loads(raw)
        system, user = body["messages"][0], body["messages"][-1]
        head, sep, ctx = system["content"].partition("\n---")
        if system["role"] != "system" or not head.startswith("[plamo-translate]"): return raw
        ctx = INTERLINEAR_NOTE.sub("", ctx)
        if WORDS:
            user["content"], joins = repair(user["content"], WORDS)
            if joins: print("rejoined:", ascii([j for _, j in joins]), flush=True)
        terms = select(user["content"], ctx)
        lines = [l for l in head.split("\n") if not l.startswith("glossary=")]
        system["content"] = "\n".join(lines + [f"glossary={s} => {t}" for s, t in terms.items()]) + sep + ctx
        print("glossary:", ascii(terms), flush=True)
        return json.dumps(body).encode()
    except FileNotFoundError:  # no glossary folder: keep Zotero's glossary, still send the repaired text
        return json.dumps(body).encode()
    except (OSError, KeyError, IndexError, ValueError, TypeError, AttributeError) as e:
        print("glossary left unchanged:", ascii(e), flush=True)
        return raw

def preset():
    """models.ini, or where not every model was installed a copy of it with those that are there"""
    path = os.path.join(HERE, "models.ini"); have = lambda f: os.path.exists(os.path.join(HERE, f))
    with open(path, encoding="utf-8") as f: head, *parts = re.split(r"^(?=\[)", f.read(), flags=re.M)
    ok = [p for p in parts if all(have(m.strip()) for m in re.findall(r"^(?:model|spec-draft-model)\s*=(.*)$", p, re.M))]
    if ok == parts: return path
    if not any(re.search(r"^model\s*=", p, re.M) for p in ok): sys.exit("No PLaMo model is installed.")
    path = os.path.join(where.HOME, "models.ini")
    with open(path, "w", encoding="utf-8") as f: f.write(head + "".join(ok))
    return path

def reading():
    """Is a reader open, or still translating after its window was closed? It holds this name as long as its program runs (viewer/work.py)."""
    k = ctypes.windll.kernel32; k.OpenMutexW.restype = ctypes.c_void_p; h = k.OpenMutexW(0x100000, False, where.OPEN)
    if h: k.CloseHandle(ctypes.c_void_p(h))
    return bool(h)

def running():
    with socket.socket() as s: s.settimeout(.5); return s.connect_ex(("127.0.0.1", PORT)) == 0

def stay(step=2):
    """Opened by hand while the one the reader started is still there: this window keeps that one, as an open reader does, and takes over when it is gone"""
    k = ctypes.windll.kernel32; k.CreateMutexW.restype = ctypes.c_void_p; h = k.CreateMutexW(None, False, where.OPEN); print("PLaMo is already running. It stays as long as this window is open.", flush=True)
    while running(): time.sleep(step)
    k.CloseHandle(ctypes.c_void_p(h))

def unused(llama, rest=600, step=10):
    """Waits until no reader has been open and nobody else has asked for a translation for ten minutes -> True, or until the model server has ended -> False"""
    last = time.monotonic()
    while time.monotonic() - max(last, Proxy.last) < rest:
        try: llama.wait(step); return False
        except subprocess.TimeoutExpired: pass
        if Proxy.busy or reading(): last = time.monotonic()
    return True

class Proxy(BaseHTTPRequestHandler):
    busy, last, lock = 0, 0, threading.Lock()  # Zotero's translations now under way, and when the last one ended
    def forward(self, data=None):
        conn = http.client.HTTPConnection("127.0.0.1", LLAMA_PORT, timeout=600)
        try:
            headers = {k: v for k, v in self.headers.items()
                       if k.lower() not in ("host", "content-length", "connection", "accept-encoding")}
            try:
                conn.request(self.command, self.path, data, headers)
                r = conn.getresponse()
            except OSError:
                return self.send_error(503, "Model server is not ready")
            self.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() not in ("transfer-encoding", "connection", "content-length", "server", "date"): self.send_header(k, v)
            self.end_headers()
            while chunk := r.read1(65536):
                self.wfile.write(chunk); self.wfile.flush()
        except ConnectionError:
            pass  # Zotero cancelled the request
        finally:
            conn.close()
    def do_GET(self): self.forward()
    def do_POST(self):
        data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        with Proxy.lock: Proxy.busy += 1
        try: self.forward(rewrite(data) if self.path.endswith("/chat/completions") else data)
        finally:
            with Proxy.lock: Proxy.busy -= 1; Proxy.last = time.monotonic()
    def log_message(self, *a): pass

if __name__ == "__main__":
    if running():
        if sys.argv[1:] == ["reader"]: sys.exit()
        stay()
    models = preset(); server = ThreadingHTTPServer(("127.0.0.1", PORT), Proxy)
    llama = subprocess.Popen([os.path.join(HERE, "llama.cpp", "llama-server.exe"), "--models-preset",
        models, "--models-max", "1", "--host", "127.0.0.1", "--port", str(LLAMA_PORT)], cwd=HERE)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:  # started by the reader it ends after it; started by hand it stays until its window is closed
        if not (sys.argv[1:] == ["reader"] and unused(llama)): sys.exit(llama.wait())
    except KeyboardInterrupt: pass
    finally: llama.terminate()
