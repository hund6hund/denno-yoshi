"""The translation read aloud by VoiSona Talk, which the reader has installed and pays for or not. An experiment: off until it is switched on, and offered only where the program is.
Address and password are the reader's own, in voisona.ini beside places.json; they go to this computer only and are never shown.
One sentence is one sound: made a few ahead in a thread, played here, with a silence of our own between them."""
import array, base64, configparser, glob, html, http.client, json, os, queue, re, shutil, subprocess, tempfile, threading, time, wave, winsound
from PySide6.QtCore import QObject, QTimer, Signal
import pages
EXE = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Techno-Speech", "VoiSona Talk", "VoiSona Talk.exe")
INI = os.path.join(os.path.dirname(pages.where.PLACES), "voisona.ini"); BASE = "/api/talk/v1/"
SPEEDS = .8, .9, 1.0, 1.1, 1.2, 1.3, 1.5; AHEAD, MOST, BACK, LATE = 3, 480, 1.5, .5  # sentences made before they are needed; letters in one request (500 is the limit); seconds heard again after a pause; a sound is heard later than it is begun, by less than this
TEXT = "body", "quote", "heading"
BLANK = """[voisona]
; VoiSona Talkの「環境設定」→「API」で決めたもの
mail =
password =
port = 32766
voice = tanaka-san_ja_JP
; 抑揚（1が標準）、ですます調での抑揚、文の間、段落の間（秒）
intonation = 1.2
intonation_desumasu = 1.0
sentence = 1.2
paragraph = 2.0
; 声の高さ（100で半音、-600から600）、声の年齢感（-1から1）、かすれ（-20から20）、音量（-8から8）。0が標準
pitch = 0
alp = 0
huskiness = 0
volume = 0
; 声のスタイル（例：Calm、または Calm 0.5, Normal 0.5）。空なら標準
style =
"""
SOUND = dict(pitch=600, alp=1, huskiness=20, volume=8)

# what is said
LATIN = "A-Za-zÀ-ÖØ-öø-ÿ"; KATA = "ァ-ヶー"
REF = "[" + LATIN + r"]{2,}|S\.|\d\s*(?:頁|ページ)|\d{4}\s*[a-z]?\s*[,、:：]\s*\d|^\s*(?:同書|同上|前掲)"  # a year alone, or a remark in Japanese, is the author's text
def spoken(t):
    """Without the numbers of notes, references, and words of the original that only stand beside the translation"""
    t = re.sub(r"[\[［〔]\s*(\d+|[^\]］〕]*[" + LATIN + r"][^\]］〕]*)\s*[\]］〕]", "", t); old = None
    while old != t: old = t; t = re.sub(r"[（(]([^（()）]*)[）)]", lambda m: "" if re.search(REF, m[1]) else "\1" + m[1] + "\2", t)
    t = t.replace("\1", "（").replace("\2", "）")
    return re.sub(r"[ \u3000]+", " ", re.sub(r"(?<=[。、」』])\s*\d{1,3}(?=\s|$)|[¹²³⁰-⁹]+", "", t)).strip()
def smooth(t):
    """Signs as they are heard. VoiSona Talk halts after every closing bracket, even before a particle, and at the dot in a name; after a dash it reads は as "ha"; a half-width < or & makes it fail."""
    t = re.sub(r"§+\s*(\d+)", r"\1節", t); t = re.sub(r"(?<=\d)\s*[–—-]\s*(?=\d)", "から", t); t = re.sub(r"\s*[&＆]\s*", "アンド", t); t = re.sub(r"[<>＜＞|｜*＊_@{}©‚~～]", "", t)
    t = re.sub(f"(?<=[{KATA}{LATIN}])[・＝=](?=[{KATA}{LATIN}])", "", t)
    t = re.sub(r"[\[\]［］〔〕]", "", t)  # what the translator put in belongs to the sentence
    t = re.sub(r"[―—–]+|…+|\.{3,}", "\2", t); t = re.sub(r"[：；:;](?!\d)", "、", t); t = re.sub(r"[（(]", "、", t); t = re.sub(r"[）)]", "\2", t)
    t = re.sub(r"[」』〉》”»›］\]〕]+(?=[「『〈《“«‹［\[〔])", "、", t); t = re.sub(r"(?<=[一-龥々" + KATA + r"])[「『〈《“«‹［\[〔]", "、", t); t = re.sub(r"[「『〈《“«‹［\[〔]", "", t); t = re.sub(r"[」』〉》”»›］\]〕]", "\3", t)
    t = re.sub("[\2\3]+(?=[ぁ-ん、。？！?!]|$)", lambda m: "" if "\3" in m[0] or t[m.end():m.end() + 1] in tuple("はがをにのもでとへや") else "、", t); t = re.sub("[\2\3]+", "、", t)
    return re.sub(r"^[、\s]+", "", re.sub(r"、+(?=[。？！?!])", "", re.sub(r"(?:、\s*)+", "、", t))).strip()
def pieces(t):
    """A sentence too long for one request, cut after a stop or a comma"""
    out = []
    while len(t) > MOST: k = max(t.rfind("。", 0, MOST), t.rfind("、", 0, MOST)) + 1 or MOST; out.append(t[:k]); t = t[k:]
    return out + [t] * bool(t)
# where a breath is taken: without a comma VoiSona Talk goes on to the end, seventy morae if need be
def words(tsml):
    """-> the words of every breath group in its analysis"""
    return [[dict(re.findall(r'(\w+)="([^"]*)"', w), s=html.unescape(x)) for w, x in re.findall(r"<word ([^>]*)>([^<]*)</word>", p)] for p in re.findall(r"<acoustic_phrase>(.*?)</acoustic_phrase>", tsml, re.S)]
def mora(w): return len(w["phoneme"].split("|")) if w.get("phoneme") else 0
BREATH, LEAST = 34, 9  # morae in one breath; and what must stand on both sides of a cut
def weight(a):
    """How well one can halt after this word"""
    g = a.get("pos_group1"); p = a["pos"]
    if p == "助詞": return 5 if g == "係助詞" and a["s"] in ("は", "も") else 4 if g == "接続助詞" else {"が": 3, "に": 2.5, "で": 2.5, "へ": 2, "から": 2.5, "を": 2, "と": 1}.get(a["s"], 0) if g in ("格助詞", "副詞化") else 0
    return 3.5 if a.get("cform") == "連用形" and p == "動詞" else 0
def close(p, k):
    """The word before is taken up at once by what begins at k: a verb, a noun made one with する, 可能に"""
    if p[k]["pos"] in ("動詞", "形容詞", "助動詞"): return True
    while k < len(p) and p[k]["pos"] in ("名詞", "接頭詞") and p[k].get("pos_group1") != "代名詞": k += 1
    return k < len(p) and (p[k]["pos"] == "動詞" or p[k]["s"] == "に" and p[k - 1].get("pos_group1") == "形容動詞語幹" or p[k]["pos"] == "助動詞")
def cut(p):
    """-> the text of a group, with commas"""
    n = [mora(w) for w in p]; total = sum(n)
    if total <= BREATH: return "".join(w["s"] for w in p)
    best, at = 0, 0; L = []
    for k in range(len(p) - 1):
        at += n[k]
        if p[k + 1].get("chain") != "0" or min(at, total - at) < LEAST or p[k + 1]["pos"] == "助詞" or p[k + 1].get("pos_group1") == "非自立" or p[k + 1]["s"] in ("する", "し", "よる", "よっ", "よって", "より", "おける", "おい", "つい", "対する", "対し", "関する", "いう", "なる", "なっ", "ある", "あっ", "あたっ", "基づく", "伴う", "いる", "用い", "と", "それ"): continue
        if weight(p[k]) < 5 and close(p, k + 1): continue
        L.append((weight(p[k]) - 6 * abs(at / total - .5), k + 1, weight(p[k])))
    L = [x for x in L if x[2]]
    if not L: return "".join(w["s"] for w in p)
    k = max(L)[1]; return cut(p[:k]) + "、" + cut(p[k:])
def quotes(t):
    """A long quotation is set off by a short halt before it"""
    return re.sub(r"(?<=[^、。])([「『〈“«])(?=[^」』〉”»]{12,})", r"、\1", t)
def heard(t): return bool(re.search(r"[^\W_]", t))

# the program
class Trouble(Exception): """The text is for the reader"""
# である調 said as ですます調: only the end of a sentence, by the inflection VoiSona Talk names; what fits no rule stays
ROW = dict(zip("うくぐすつぬぶむる", "いきぎしちにびみり"))
def stem(w):
    """The form before ます, or None"""
    o, c = w["original"] if w["cform"] != "基本形" else w["s"], w.get("ctype", "")
    if c.startswith("一段"): return o[:-1]
    if c.startswith("五段・ラ行特殊"): return o[:-1] + "い"  # くださる
    if c.startswith("五段"): return o[:-1] + ROW[o[-1]] if o[-1] in ROW else None
    if c.startswith("サ変"): return o[:-2] + {"する": "し", "ずる": "じ"}[o[-2:]] if o[-2:] in ("する", "ずる") else None
    if c.startswith("カ変"): return "来" if o == "来る" else o[:-2] + "き"
def ending(w):
    """The words of a sentence without its stop -> (its end as it is, as it is said politely), or None"""
    w = list(w); s = lambda k: "".join(x["s"] for x in w[k:]); t = s(0)
    for a, b in (("であろうか", "でしょうか"), ("だろうか", "でしょうか"), ("であろう", "でしょう"), ("だろう", "でしょう"), ("かもしれない", "かもしれません")):
        if t.endswith(a): return a, b
    n = len(w); k = n - 1
    if k < 0: return
    past = w[k].get("ctype") == "特殊・タ" and w[k].get("cform") == "基本形"; k -= past
    if k < 0: return
    x = w[k]; o = x.get("original")
    if x["pos"] == "助動詞" and o == "ある" or o == "ある" and k and w[k - 1].get("ctype") == "特殊・ダ":
        if k and w[k - 1]["s"] == "で": return s(k - 1), "でした" if past else "です"
    if x.get("ctype") == "特殊・ダ" and x["s"] in ("だ", "だっ"): return s(k), "でした" if past else "です"
    if o == "ない" and x["pos"] in ("助動詞", "形容詞"):
        if x["pos"] == "助動詞" and k and w[k - 1]["pos"] == "動詞":
            v = stem(w[k - 1]); return v and (s(k - 1), v + "ません" + "でした" * past)
        return s(k), "ありません" + "でした" * past
    if x["pos"] == "動詞" and (past or x.get("cform") == "基本形"): v = stem(x); return v and (s(k), v + ("ました" if past else "ます"))
    if o == "たい" and not past: return s(k), "たいと思います"
    if x["pos"] == "形容詞" or o in ("たい", "らしい"): return s(k), s(k) + "です"
def polite(t, tsml):
    """t with its ends changed; tsml = its analysis"""
    W, S = [[]], re.split(r"(?<=。)", t); S = [x for x in S if x]
    for p in words(tsml):
        for w in p: W.append([]) if w["s"] == "。" else W[-1].append(w)
    W = [w for w in W if w]
    if len(W) != len(S): return t
    for k, (x, w) in enumerate(zip(S, W)):
        e = x.endswith("。") and not (k + 1 < len(S) and S[k + 1][0] == "と" and W[k + 1][0]["pos"] == "助詞" and not S[k + 1].startswith("というのも")) and ending(w)
        if e and x[:-1].endswith(e[0]): S[k] = x[:-1 - len(e[0])] + e[1] + "。"
    return "".join(S)
def settings():
    c = configparser.ConfigParser(interpolation=None); c.read_string(BLANK)
    try: c.read(INI, encoding="utf-8-sig"); s = c["voisona"]; x = dict(mail=s["mail"].strip(), password=s["password"].strip(), port=int(s["port"]), voice=s["voice"].strip(), speed=min(5, max(.2, float(s.get("speed", "1")))), intonation=min(2, max(0, float(s["intonation"]))), softer=min(2, max(0, float(s["intonation_desumasu"]))), sentence=max(0, float(s["sentence"])), paragraph=max(0, float(s["paragraph"])), **{k: min(m, max(-m, float(s[k]))) for k, m in SOUND.items()}, style={n.strip().lower(): float(x or 1) for n, x in re.findall(r"([^\d,、]+?)\s*(\d*\.?\d+)?\s*(?:[,、]|$)", s["style"].strip())})
    except (configparser.Error, OSError, ValueError): raise Trouble("読み上げの設定ファイルに誤りがあります") from None
    if not x["mail"] or not x["password"]: raise Trouble("読み上げの設定ファイルにメールアドレスとパスワードがありません")
    return x
class Talk:
    def __init__(self, s): self.s = s; self.auth = "Basic " + base64.b64encode((s["mail"] + ":" + s["password"]).encode()).decode(); self.voice = None
    def call(self, method, path, body=None):
        """-> status, answer"""
        c = http.client.HTTPConnection("127.0.0.1", self.s["port"], timeout=30)
        try: c.request(method, BASE + path, None if body is None else json.dumps(body), {"Authorization": self.auth, "Content-Type": "application/json"}); r = c.getresponse(); d = r.read(); return r.status, json.loads(d) if d and "json" in (r.getheader("Content-Type") or "") else {}
        finally: c.close()
    def ready(self, wanted, starting, most=60):
        """The program answers and has the voice; it is started if it does not run"""
        if self.voice: return
        end, begun = time.time() + most, False
        while wanted():
            try: status, a = self.call("GET", "voices")
            except (OSError, http.client.HTTPException): status = 0
            if status == 200 and a.get("items"): break
            if status in (401, 403): raise Trouble("VoiSona Talk：メールアドレスかパスワードが違います")
            if not status and not begun:
                begun = True; starting()
                try: subprocess.Popen([EXE], cwd=os.path.dirname(EXE))
                except OSError: raise Trouble("VoiSona Talkを起動できません") from None
            if time.time() > end: raise Trouble("VoiSona Talkに声がありません" if status == 200 else "VoiSona Talkにつながりません。環境設定の「API」を確認してください")
            time.sleep(.3)
        else: return
        L = [v for v in a["items"] if v["voice_name"] == self.s["voice"]]
        if not L: raise Trouble("VoiSona Talkに声「{name}」がありません".format(name=self.s["voice"]))
        v = max(L, key=lambda v: [int(x) for x in re.findall(r"\d+", v["voice_version"])]); self.weights = None
        if self.s["style"]:
            names = self.call("GET", f"voices/{v['voice_name']}/{v['voice_version']}")[1].get("style_names") or []; known = [n.lower() for n in names]
            for n in self.s["style"]:
                if n not in known: raise Trouble("この声にスタイル「{style}」はありません（{names}）".format(style=n, names="、".join(names)))
            self.weights = [self.s["style"].get(n, 0) for n in known]
        self.voice = v
    def analysis(self, text, wanted):
        """-> what the program makes of it, "" if it cannot say"""
        status, d = self.call("POST", "text-analyses", dict(text=text, language="ja_JP", force_enqueue=True))
        if status != 201: return ""
        try:
            end = time.time() + 10
            while wanted() and time.time() < end:
                a = self.call("GET", "text-analyses/" + d["uuid"])[1]
                if a.get("state") == "succeeded": return a.get("analyzed_text", "")
                if a.get("state") in ("failed", "canceled", "cancelled"): break
                time.sleep(.02)
            return ""
        finally: self.call("DELETE", "text-analyses/" + d["uuid"])
    def polite(self, text, wanted): t = polite(text, self.analysis(text, wanted)); return t if len(t) <= 500 else text
    def breathe(self, text, wanted):
        """The text with a comma more where a breath would be too long; as it was if the program cannot say"""
        if max(map(len, re.split("[、。]", text))) <= BREATH // 3: return text
        t = "".join(map(cut, words(self.analysis(text, wanted)))); return t if heard(t) and len(t) <= 500 else text
    def say(self, text, file, wanted):
        """-> whether there is a sound now"""
        status, d = self.call("POST", "speech-syntheses", dict(text=text, language="ja_JP", voice_name=self.voice["voice_name"], voice_version=self.voice["voice_version"], destination="file", output_file_path=file, can_overwrite_file=True, force_enqueue=True, global_parameters=dict({k: self.s[k] for k in ("speed", "intonation", *SOUND)}, **dict(style_weights=self.weights) if self.weights else {})))
        if status != 201: return False
        try:
            end = time.time() + 120
            while wanted() and time.time() < end:
                state = self.call("GET", "speech-syntheses/" + d["uuid"])[1].get("state")
                if state == "succeeded": return True
                if state in ("failed", "canceled", "cancelled"): return False
                time.sleep(.05)
            return False
        finally: self.call("DELETE", "speech-syntheses/" + d["uuid"])  # they are kept there otherwise, and the queue is full one day
def rest(file, to, at):
    """What is left of a sound after so many seconds -> seconds"""
    with wave.open(file) as w: par = w.getparams(); w.setpos(min(w.getnframes(), int(at * par.framerate))); a = w.readframes(w.getnframes())
    with wave.open(to, "wb") as w: w.setparams(par); w.writeframes(a)
    return len(a) / par.nchannels / par.sampwidth / par.framerate
def bare(files, to):
    """The sounds in one file, without the silence at the ends -> seconds"""
    out = array.array("h")
    for f in files:
        with wave.open(f) as w: par = w.getparams(); a = array.array("h", w.readframes(w.getnframes()))
        c, few = par.nchannels, par.framerate * par.nchannels // 50; n = len(a)
        i = next((k for k in range(0, n, c) if abs(a[k]) > 328), 0); j = next((k for k in range(n - c, 0, -c) if abs(a[k]) > 328), n); i, j = max(0, i - few), min(n, j + few); out += a[i - i % c:j - j % c]
    with wave.open(to, "wb") as w: w.setparams(par); w.writeframes(out.tobytes())
    return len(out) / par.nchannels / par.framerate

class Aloud(QObject):
    made, told, failed = Signal(int, str, float, str), Signal(int, str), Signal(int, str); changed = Signal()
    def __init__(self, window):
        super().__init__(window); self.w, self.turn, self.running, self.line, self.next, self.now, self.asked, self.folder, self.jobs = window, 0, False, [], None, None, 0, None, queue.Queue(); self.rest = self.last = self.held = self.tail = None
        self.made.connect(self.take); self.told.connect(lambda n, t: n == self.turn and self.w.status.setText(t)); self.failed.connect(lambda n, t: n == self.turn and (self.stop(), self.w.status.setText(t)))
        self.end = QTimer(self, singleShot=True, timeout=self.over); self.wait = QTimer(self, singleShot=True, interval=700, timeout=self.fill); self.thread = None
    views = property(lambda self: (self.w.left, self.w.right))
    there = staticmethod(lambda: os.path.exists(EXE))
    def may(self): return self.there() and bool(self.w.places.get("aloud"))
    def switch(self, on):
        self.w.places["aloud"] = on; self.w.save.start()
        if not on: self.stop()
        elif not os.path.exists(INI): self.write()
    def speed(self):
        """What was chosen in the menu; before that, what an older file of settings may say"""
        if "aloud_speed" not in self.w.places:
            try: return settings()["speed"]
            except Trouble: return 1.0
        return self.w.places["aloud_speed"]
    def pace(self, x):
        """Heard at once: the sentence that is being read begins again"""
        self.w.places["aloud_speed"] = x; self.again()
    def style(self, on): self.w.places["aloud_polite"] = on; self.again()
    def again(self):
        self.w.save.start(); i = self.now or self.line and self.line[0][0]
        if self.running and i: here, held = self.first or self.seen(self.last), self.held is not None; self.start(i); self.first = here; self.mark(i); held and self.pause()
    def write(self):
        """The settings, to be filled in by the reader"""
        if not os.path.exists(INI):
            with open(INI, "w", encoding="utf-8-sig") as f: f.write(BLANK)
        else:  # what a newer reader can do is added below; what stands there stays as it is
            with open(INI, encoding="utf-8-sig") as f: t = f.read()
            more, said = "", ""
            for x in BLANK.splitlines(True)[1:]:
                if x[0] == ";": said = x
                elif not re.search(rf"(?mi)^\s*{x.split()[0]}\s*[=:]", t): more += (said if said not in t + more else "") + x
            if more:
                with open(INI, "a", encoding="utf-8") as f: f.write("\n" * (not t.endswith("\n")) + more)
        subprocess.Popen(["notepad.exe", INI])
    # which sentences
    def begin(self):
        """Where it was stopped, if nothing was chosen since; the sentence that is chosen; or the first one in view"""
        w = self.w; P = w.paper
        if self.rest and self.rest[0] == P.name and self.rest[2] == w.on and self.rest[1] in P.by and any(i in w.right.areas for i in self.rest[1::2]): return self.rest[1]
        if w.on: return w.on
        seen = w.right.top(); i = seen and seen[0]; L = [s["id"] for s in P.on.get(w.n, []) if s["kind"] in TEXT and s["pages"][0] == w.n]
        return i if i in L else L[0] if L else None
    def after(self, i):
        P = self.w.paper; L = P.doc["sentences"]; s = P.by[i]
        for x in L[P.at[i] + 1:]:
            if self.alone: return x["id"] if x["par"] == s["par"] and x["kind"] == s["kind"] else None
            if x["kind"] in TEXT: return x["id"]
    def toggle(self): self.stop() if self.running else self.start(self.begin())
    def start(self, i):
        self.stop(); P = self.w.paper
        if i not in P.by: return
        try: s = settings()
        except Trouble as e: return self.w.status.setText(str(e))
        s["speed"] = self.speed(); s["polite"] = bool(self.w.places.get("aloud_polite"))
        if s["polite"]: s["intonation"] = s["softer"]
        self.s, self.name, self.alone, self.next, self.first, self.why = s, P.name, P.by[i]["kind"] not in TEXT, i, True, ""; self.running, self.heard, self.tail = True, None, None; self.sweep(); self.folder = tempfile.mkdtemp(prefix="yoshi-aloud-"); self.talk = Talk(s)
        if not self.thread: self.thread = threading.Thread(target=self.make, daemon=True); self.thread.start()
        self.changed.emit(); self.fill()
    def stop(self):
        if not self.running: return
        i = self.now or self.line and self.line[0][0]; self.rest = (self.name, i, self.w.on, self.last) if i else None; self.mark(None)
        self.running, self.held = False, None; self.turn += 1; self.end.stop(); self.wait.stop(); winsound.PlaySound(None, 0); self.line, self.next, self.now = [], None, None; self.jobs.put((self.turn, None, self.folder, None, None)); self.changed.emit()
    def pause(self):
        """Halted, and on again from a little before. Halted again at once, it goes on from where it did the last time: what was not heard yet is never passed over"""
        w = self.w
        if not self.running: return
        if self.held is None:
            self.held = time.monotonic() - self.begun if self.now else 0; self.end.stop(); winsound.PlaySound(None, 0)
            return self.changed.emit()
        at, self.held = self.held, None; self.changed.emit()
        if not self.now: return self.play()
        if w.below.editing or self.now not in w.paper.by: return self.stop()
        if at < self.long + LATE:
            at = max(self.since, at - BACK); self.since = at
            self.asked += 1; new = os.path.join(self.folder, f"{self.asked}.wav")
            try: rest(self.heard, new, at)
            except (OSError, wave.Error, EOFError): return self.over()
            if not self.sound(new): return
            self.drop(self.tail); self.tail = new  # the whole sound is kept: it may be halted again
        self.begun = time.monotonic() - at; self.end.start(max(0, round(1000 * (self.long + self.gap - at)))); self.leaf(self.now, at)
    def leaf(self, i, at=0):
        """A sentence that goes on on the next screen: the screen is turned when the voice gets there"""
        w = self.w; t = self.long * w.right.share(i) - at
        if t > 0: QTimer.singleShot(round(1000 * t), lambda b=self.begun, s=w.right.leaf: self.begun == b and self.now == i and self.held is None and w.right is w.upright and s is w.upright.leaf and w.upright.go(1))
    def sound(self, file):
        try: winsound.PlaySound(file, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT); return True
        except RuntimeError: self.stop(); self.w.status.setText("音を出せません")
    def fill(self):
        """Sentences are asked for until enough are on their way. What is still being translated is waited for."""
        P = self.w.paper
        if not self.running or P.name != self.name: return self.stop()
        while self.next and len(self.line) < AHEAD:
            s = P.by.get(self.next)
            if not s: self.next = None; break  # read anew meanwhile, and gone
            if P.doc["language"] != "ja" and P.state(s) not in ("draft", "mine"):
                if self.w.work.auto or self.w.work.left():
                    if not self.line and not self.now: self.w.status.setText("翻訳を待っています…")
                    self.wait.start(); break
                if s["kind"] != "heading": self.next, self.why = None, "この先は未翻訳です"; break
            elif heard(t := smooth(quotes(spoken(P.said(s))))): self.asked += 1; self.line.append([s["id"], None, 0]); self.jobs.put((self.turn, s["id"], os.path.join(self.folder, f"{self.asked}.wav"), t, self.talk))
            self.next = self.after(s["id"])
        if not self.line and not self.now and not self.wait.isActive(): self.stop(); self.why and self.w.status.setText(self.why)
    # in the thread
    def make(self):
        mute = 0
        while True:
            turn, i, file, text, talk = self.jobs.get(); wanted = lambda: turn == self.turn
            if i is None: shutil.rmtree(file, ignore_errors=True); continue
            if not wanted(): continue
            try:
                talk.ready(wanted, lambda: self.told.emit(turn, "VoiSona Talkを起動しています…")); parts = []
                for k, t in enumerate(pieces(text)):
                    if wanted() and talk.say(talk.breathe(talk.polite(t, wanted) if talk.s.get("polite") else t, wanted), f := f"{file[:-4]}-{k}.wav", wanted): parts.append(f)
                long = bare(parts, file) if parts and wanted() else 0; [os.remove(f) for f in parts]
                mute = 0 if long else mute + 1
                if mute > 4 and wanted(): mute = 0; raise Trouble("VoiSona Talkで音声を作れません")
                if wanted(): self.made.emit(turn, i, long, file)
            except Trouble as e: self.failed.emit(turn, str(e))
            except Exception: self.failed.emit(turn, "VoiSona Talkとの接続が切れました")
    # here again
    def take(self, turn, i, long, file):
        if turn != self.turn: return
        for x in self.line:
            if x[0] == i: x[1:] = file, long
        if not self.now: self.play()
    def play(self):
        if self.held is not None: return
        while self.line and self.line[0][1] and not self.line[0][2]: self.line.pop(0)  # nothing to be heard in it
        if not self.line or not self.line[0][1]: return self.fill()
        w = self.w; i, file, long = self.line.pop(0)
        if w.paper.name != self.name or w.below.editing or i not in w.paper.by: return self.stop()
        if not self.sound(file): return
        self.begun, self.long, self.since = time.monotonic(), long, 0
        self.drop(self.heard); self.drop(self.tail); self.tail = None  # what was heard is not kept: an hour of it would be 300 MB
        self.heard = file
        if self.first: w.status.clear()
        self.show(i); self.now = i; self.fill(); self.leaf(i); following = self.line[0][0] if self.line else self.next; P = w.paper
        self.gap = 0 if not following or following not in P.by else self.s["sentence"] if P.by[following]["par"] == P.by[i]["par"] else self.s["paragraph"]; self.end.start(max(0, round(1000 * (self.begun - time.monotonic() + long + self.gap))))
    def show(self, i):
        """The mark goes along, whatever is chosen meanwhile. The pages go with it as long as it is in view: who has gone elsewhere is not fetched back, who comes back is taken along again."""
        along = self.first or self.seen(self.last) or self.seen(i); self.first, self.last = False, i; self.mark(i)
        if along: self.find()
    def mark(self, i): [v.speak(i) for v in self.views]
    def seen(self, i): return any(v.seen(i) for v in self.views)
    def forget(self, _=0): self.rest = None
    def find(self):
        """To the sentence that is being read"""
        w = self.w; i = self.last
        if not self.running or i not in w.paper.by: return
        n = w.paper.by[i]["pages"][0]
        if w.facing and (i not in w.right.areas or n > w.n): w.go(n)
        [v.bring(i) for v in self.views if v.isVisible()]
    def over(self): self.now = None; self.play()
    def drop(self, f):
        try: f and os.remove(f)
        except OSError: pass  # it goes with the folder
    def sweep(self):
        """What was left behind when the program was ended from outside; another window may be reading at this moment"""
        for d in glob.glob(os.path.join(tempfile.gettempdir(), "yoshi-aloud-*")):
            try: old = time.time() - os.path.getmtime(d) > 3600
            except OSError: continue  # that window has just taken it away
            if old: shutil.rmtree(d, ignore_errors=True)
    def close(self): self.stop(); self.folder and shutil.rmtree(self.folder, ignore_errors=True)
