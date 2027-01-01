"""Corrections to the reading from the window. The work is done by ../reader/fix.py in a program of its own; the window takes in the new reading when it is there."""
import json, os, subprocess, sys, threading
import pymupdf
from PySide6.QtCore import QObject, QProcess, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import QDialog, QLabel, QLineEdit, QTextBrowser, QVBoxLayout
import epub, night, pages, reread, slips, translate, upright_pdf, work
KINDS = {"body": "本文", "quote": "引用", "heading": "見出し", "note": "注", "literature": "文献", "figure": "図表", "front": "要旨・著者名など"}
FLAT = ("letters", "word", "ok", "label", "kind", "row")  # the sentences stay what they are
PLAIN = {"body", "quote", "heading", "literature", "figure", "front"}  # these stand in the same place of the page, whichever it is

class Mend(QObject):
    done, said = Signal(object, object), Signal(str)  # done: what was asked, what came of it
    def __init__(self, window):
        super().__init__(window); self.w, self.p, self.asked, self.rest, self.steps, self.stale = window, None, [], b"", {}, {}; self.soon = QTimer(self, singleShot=True, interval=2500, timeout=self.build)
        self.idle = QTimer(self, singleShot=True, interval=600000, timeout=self.rest_now)  # it holds the whole reading, two or three gigabytes of a book
        self.held, self.unread, self.unseen, self.turn = [], [], [], QTimer(self, singleShot=True, interval=300, timeout=self.go)  # unread: words chosen since the paper was read last; unseen: what is done, while the window still has the paper from before
    def working(self): return bool(self.asked or self.w.anew.then)  # until it is seen
    def busy(self): return bool(self.held) or self.working()
    def ask(self, op, s=None, **q):
        """A correction. What it makes of the page is shown at once where that is known; to read the paper again takes a while, so what is asked for meanwhile waits its turn."""
        P = self.w.paper
        if P.doc.get("epub"): return
        if op == "build": self.send(dict(folder=P.folder, op=op)); return self.said.emit("文字認識を直しています…")
        self.hold(dict(folder=P.folder, op=op, **(dict(id=s["id"], text=P.coming.get(s["id"], s["text"])) if s else {}), **q))
    def letters(self, s, new, mine):
        """Letters put right: written once more before it was sent, it takes the place of what was written first"""
        P = self.w.paper; L = [x for x in self.held if x["folder"] == P.folder and x.get("id") == s["id"]]
        if L and L[-1]["op"] == "letters": L[-1].update(new=new, mine=mine); self.show(P); self.said.emit("文字認識を直しています…")
        else: self.ask("letters", s, new=new, mine=mine)
    def word(self, w, text):
        """Which reading holds. It is kept at once and does not wait for anything, unless something else waits before it; the paper is read again when no more come"""
        P = self.w.paper; s = P.by.get(w["id"]); x = dict(folder=P.folder, op="word", id=w["id"], word=dict({k: w[k] for k in ("page", "x", "y", "old")}, text=text))
        if s and w["now"] and (t := P.coming.get(s["id"], s["text"])).count(w["now"]) == 1: x["shows"] = " ".join(t.replace(w["now"], text).split())
        if self.held: self.hold(x)
        else: self.send(x); self.show(P); self.w.renew()
    def hold(self, x):
        self.held.append(x); self.show(self.w.paper); self.w.renew(); self.turn.start(300 if self.working() else 0); self.said.emit("文字認識を直しています…")
    def pending(self, folder):
        """What the reader has done that is not in the paper yet, in the order in which it was done"""
        L = [x for x in self.unread if x["folder"] == folder]
        for q in self.unseen + self.asked:
            if q["folder"] == folder: L += q.get("words", []) + (q.get("list") or [q])
        return L + [x for x in self.held if x["folder"] == folder]
    def seen(self, P): self.unseen = [q for q in self.unseen if q["folder"] != P.folder]; self.show(P)
    def show(self, P):
        """The paper as it will be, as far as that is known: letters, words, what is right, the numbers of pages, kinds"""
        for undo in reversed(P.__dict__.pop("before", [])): undo()
        P.coming, P.before = {}, []
        def put(d, k, v): old = d[k]; P.before.append(lambda: d.__setitem__(k, old)); d[k] = v
        for x in self.pending(P.folder):
            op, s = x["op"], P.by.get(x.get("id"))
            if op == "label": put(P.doc["pages"][x["page"] - 1], "label", x["label"] or None)
            elif not s: pass
            elif op == "letters": P.coming[s["id"]] = x["new"]
            elif op == "word" and "shows" in x: P.coming[s["id"]] = x["shows"]
            elif op == "ok": put(s, "checked", True)
            elif op == "kind" and {x["kind"], s["kind"]} <= PLAIN:
                for y in P.paragraph(s): put(y, "kind", x["kind"])
    def typed(self, folder): return {x["id"]: x["new"] for x in self.pending(folder) if x["op"] == "letters"}
    def batch(self):
        """-> what can be sent next: corrections that leave the sentences as they are go together, any other goes alone"""
        folder, L, new = self.held[0]["folder"], [], {x["id"] for x in self.unread if x["folder"] == self.held[0]["folder"] and x["id"]}
        if self.held[0].get("id") in new and self.held[0]["op"] != "word": self.stale.pop(folder, 0); return dict(folder=folder, op="build")  # it was made to the words as they read since then
        for x in self.held:
            if x["folder"] != folder or x["op"] != "word" and x.get("id") in new: break
            if x["op"] not in FLAT:
                if L and not x["op"] == L[0]["op"] == "undo": break
                L.append(x)
                if x["op"] != "undo": break
            elif L and L[0]["op"] not in FLAT: break
            else:
                L.append(x)
                if x["op"] in ("letters", "word"): new.add(x["id"])
        del self.held[:len(L)]; return dict(folder=folder, op="several", list=L)
    def go(self):
        if not self.held: return
        if self.working(): return self.turn.start(300)
        self.send(self.batch()); self.said.emit("文字認識を直しています…")
        if self.held: self.turn.start(300)
    def later(self, folder, said=""): self.stale[folder] = said; self.soon.start()
    def catch_up(self, folder):
        """Something was corrected or read again, and the window was closed before the paper was built with it"""
        at = lambda n: os.path.getmtime(os.path.join(folder, n)) if os.path.exists(os.path.join(folder, n)) else 0
        if max(at("edits.json"), at("reading.json")) > at("doc.json") and self.w.letters.folder != folder or self.w.paper.folder == folder and self.old(self.w.paper.doc): self.later(folder, QUIET if self.w.paper.epub else "")
    def old(self, doc):
        """Read before the words, or the lines of a rough scan, were put right that are put right now"""
        if doc.get("epub") and doc.get("set") != epub.SET: return os.path.exists(doc["epub"])
        if doc.get("upright"): return doc.get("made") != upright_pdf.version()
        parts = [s["text"] for s in doc["sentences"] if s["kind"] == "body" and s["first"]]
        if not doc.get("epub") and "straight" not in doc and sum(t[:1].islower() for t in parts) > max(9, .15 * len(parts)): return True  # paragraphs torn up on a rough scan
        if not doc.get("epub") and "straight" not in doc and slips.quotes(doc["sentences"]): return True  # "Habermas4 These"
        return "righted" not in doc and slips.paper(doc["sentences"]) or not doc.get("epub") and "cases" not in doc and any(slips.INSIDE.search(s["text"]) for s in doc["sentences"] if s["kind"] not in ("literature", "figure"))
    def build(self):
        if self.busy(): return self.soon.start()
        if self.stale: folder = next(iter(self.stale)); self.send(dict(folder=folder, op="build", said=(s := self.stale.pop(folder)))); s == QUIET or self.said.emit("文字認識を直しています…")
        if self.stale: self.soon.start()
    def rest_now(self):
        """The program ends when nothing has been corrected for a while. What comes next starts a new one, even if this one is not gone yet"""
        if self.asked or self.held or self.stale: return self.idle.start()
        p, self.p = self.p, None
        if p: p.readyReadStandardOutput.disconnect(); p.finished.disconnect(); p.finished.connect(p.deleteLater); p.closeWriteChannel()
    def send(self, q):
        self.asked.append(q); self.idle.start()
        if not self.p or self.p.state() == QProcess.NotRunning:
            self.rest = b""; self.p = QProcess(self); self.p.readyReadStandardOutput.connect(self.read); self.p.finished.connect(self.gone); self.p.errorOccurred.connect(lambda e: self.gone() if e == QProcess.FailedToStart else None); self.p.setStandardErrorFile(QProcess.nullDevice()); self.p.start(sys.executable, ["-X", "utf8", os.path.join(pages.ROOT, "reader", "fix.py")])
        if q["op"] != "word": self.unread, q["words"] = [x for x in self.unread if x["folder"] != q["folder"]], [x for x in self.unread if x["folder"] == q["folder"]]  # it is read with these
        plain = lambda x: {k: v for k, v in x.items() if k not in ("mine", "shows", "words", "list")}
        self.p.write((json.dumps({**plain(q), **({"list": [plain(x) for x in q["list"]]} if "list" in q else {})}, ensure_ascii=False) + "\n").encode())
    def count(self):
        """How many corrections of this paper can be taken back, those still on their way too"""
        P = self.w.paper; L = [x["op"] for q in self.asked if q["folder"] == P.folder for x in q.get("list") or [q] if x["op"] != "build"] + [x["op"] for x in self.held if x["folder"] == P.folder]
        return self.steps.get(P.name, 0) + len(L) - 2 * L.count("undo")
    def undoable(self): return self.count() > 0
    def undo(self):
        """The last correction; one that still waits is not even sent"""
        if not self.undoable(): return
        P = self.w.paper; k = next((k for k in reversed(range(len(self.held))) if self.held[k]["folder"] == P.folder), None)
        if k is None or self.held[k]["op"] == "undo": return self.ask("undo")
        x = self.held.pop(k); self.show(P); self.w.taken_back(x); self.said.emit("取り消しました" if not self.busy() else "文字認識を直しています…")
    def read(self):
        self.rest += bytes(self.p.readAllStandardOutput())
        while b"\n" in self.rest: line, self.rest = self.rest.split(b"\n", 1); self.answer(json.loads(line))
    def answer(self, a):
        if not self.asked: return
        q = self.asked.pop(0); name = os.path.basename(q["folder"]); self.idle.start()
        L = q.get("list") or [q]; A = a.get("list") or [a] * len(L); back = [(x, y) for x, y in zip(L, A) if not y.get("ok")]
        for x, _ in back:  # what was written is not lost
            if x["op"] == "letters" and not any(y.get("id") == x["id"] and y["op"] == "letters" for y in self.pending(q["folder"])): self.w.below.raw[name, x["id"]] = x["new"]; self.w.save.start()
        self.steps[name] = max(0, self.steps.get(name, 0) + sum({"undo": -1, "build": 0}.get(x["op"], 1) for x, y in zip(L, A) if y.get("ok")))
        if a.get("ok"):
            if q["op"] == "word": self.unread.append(q); return self.later(q["folder"])
            if q.get("words") and self.stale.get(q["folder"]) == "": del self.stale[q["folder"]]  # they are in it already
            self.unseen.append(q); q["list"], a["list"] = L, A; q["told"] = "{n}件は直せませんでした".format(n=len(back)) if back else "取り消しました" if L[-1]["op"] == "undo" else "文字認識を補完しました" if L[-1]["op"] == "lines" else "削除しました" if L[-1]["op"] == "delete" or L[-1].get("kind") == "excluded" else q.get("said") or "文字認識を直しました"; self.done.emit(q, a)
        else:
            self.unread += q.get("words", [])
            if q["folder"] == self.w.paper.folder: self.show(self.w.paper); self.w.again()
            self.said.emit("文字認識が変わりました。もう一度選択してください" if a.get("why") == "stale" else "抜けた行はありません" if a.get("why") == "nothing" else "直せませんでした")
    def gone(self, *_):
        while self.asked: self.answer(dict(why="gone"))
    def close(self, wait=True):
        """wait: not when the computer shuts down. What is missing then is made up for when the paper is opened again"""
        self.soon.stop(); self.turn.stop(); self.idle.stop()
        if not wait: return
        while self.held: self.send(self.batch())
        for folder in self.stale: self.send(dict(folder=folder, op="build"))
        self.stale.clear()
        if self.p and self.p.state() != QProcess.NotRunning: self.p.closeWriteChannel(); self.p.waitForFinished(20000)  # what is being written is finished

READ, QUIET = "文字認識完了", " "  # an EPUB is read again without a word: nothing was recognised in it
class Letters(QObject):
    """Reading a scan again with Surya, in ../reader/letters.py. PLaMo and Surya do not fit into the memory together: translations wait meanwhile."""
    COMMAND = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reader", "letters.py")]
    said, changed, heard = Signal(str), Signal(), Signal(object)
    def __init__(self, window):
        super().__init__(window); self.w, self.running, self.p, self.folder, self.done, self.total, self.stopping = window, False, None, None, 0, 0, False
        self.scans = {}; self.turn = QTimer(self, interval=300, timeout=self.go); self.heard.connect(self.hear)
    def left(self):
        """How many pages of the open paper can still be read; none if it is no scan"""
        P, pdf = self.w.paper, self.w.pdf
        return len(pdf) - (P.doc.get("reading") or {}).get("pages", 0) if self.scanned() else 0
    def scanned(self):
        P = self.w.paper
        if P.name not in self.scans: self.scans[P.name] = reread.scan(self.w.pdf)
        return self.scans[P.name]
    def text(self): return None if not self.running else "このページで止めます…" if self.stopping else "文字認識中… {done}／{total}ページ".format(done=self.done, total=self.total)
    def tell(self): self.said.emit(self.text() or ""); self.changed.emit()
    def start(self):
        if self.running: return
        self.running, self.stopping, self.folder, self.first, self.done, self.total = True, False, self.w.paper.folder, self.w.n, 0, self.left(); self.turn.start(); self.tell(); self.w.watch.start(400)
    def go(self):
        """Once the paragraph being translated is finished"""
        if self.stopping: self.turn.stop(); return self.over("")
        if not translate.TURN.acquire(blocking=False): return
        self.turn.stop()
        try: self.p = subprocess.Popen([sys.executable, "-X", "utf8", *self.COMMAND, self.folder, str(self.first)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError as e: translate.TURN.release(); return self.over(str(e))
        threading.Thread(target=self.listen, args=(self.p,), daemon=True).start()
    def listen(self, p):
        q = {}
        for line in p.stdout: q = json.loads(line); self.heard.emit(q) if not q.get("end") else None
        p.wait(); self.heard.emit(q if q.get("end") else dict(end=True, done=q.get("done", 0), error="文字認識が止まりました"))
    def hear(self, q):
        self.done, self.total = q["done"], q.get("total", self.total)
        if q.get("end"): translate.TURN.release(); self.p = None; self.over(q["error"])
        else: self.tell()
    def over(self, error):
        folder, self.folder, self.running = self.folder, None, False; self.tell()
        if self.done: self.w.mend.later(folder, error if error else READ)
        else: self.said.emit(error if error else "停止しました")
    def stop(self):
        self.stopping = True
        if self.p: self.p.stdin.close() if not self.p.stdin.closed else None
        self.tell()
    def close(self):
        """The page being read is finished and kept without the window"""
        self.turn.stop()
        if self.p: self.stop()

class Choose(QDialog):
    """The PDF has one reading of a word, Surya another: the printed word is shown, and one of them is taken"""
    def __init__(self, window):
        super().__init__(window); self.w, self.made, self.list, self.k, self.name = window, {}, [], 0, None; self.setWindowTitle("綴りを選ぶ"); self.setMinimumWidth(520); box = QVBoxLayout(self)
        self.count, self.pic, self.why = QLabel(), QLabel(), QLabel(); self.pic.setAlignment(Qt.AlignCenter); self.pic.setMinimumHeight(110); self.pic.setAccessibleName("紙面のこの語")
        self.pdf, self.surya, self.none = (work.button("", f) for f in (lambda: self.take(self.word()["old"]), lambda: self.take(self.word()["new"]), lambda: self.take(""))); self.none.setText("消す")
        for b in (self.pdf, self.surya): b.setCheckable(True)
        self.other = QLineEdit(); self.other.setPlaceholderText("ほかの綴り"); self.other.setAccessibleName("ほかの綴り"); self.other.returnPressed.connect(lambda: self.other.text().strip() and self.take(self.other.text().strip()))
        self.prev, self.next = work.button("前", lambda: self.step(-1)), work.button("次", lambda: self.step(1))
        for x in (self.count, self.pic, self.why): box.addWidget(x)
        box.addLayout(work.row(self.pdf, self.surya, self.none)); box.addWidget(self.other); box.addLayout(work.row(self.prev, self.next, work.button("閉じる", self.close)))
        for key, f in (("1", self.pdf.click), ("2", self.surya.click), ("Left", self.prev.click), ("Right", self.next.click)): QShortcut(QKeySequence(key), self, f)
    place = staticmethod(lambda w: (w["page"], w["x"], w["y"], w["old"]))
    def word(self): return self.words.get(self.list[self.k]) if self.list else None
    def state(self, w): t = self.made.get(self.place(w)); return w["state"] if t is None else "kept" if t == w["old"] else "chosen"
    def open_ones(self): return [k for k, w in self.words.items() if self.state(w) == "open"]
    def start(self, w=None, bring=True):
        """From the word asked for, or the first undecided one from here on"""
        self.read(); L = self.open_ones(); P = self.w.paper
        if w and self.place(w) not in L: L = sorted(L + [self.place(w)], key=list(self.words).index)
        self.list = L; self.k = L.index(self.place(w)) if w else next((i for i, k in enumerate(L) if k[0] >= self.w.n), 0); self.show_word(bring)
    def read(self):
        P = self.w.paper
        if P.name != self.name: self.made.clear(); self.list, self.k, self.name = [], 0, P.name
        self.words = {self.place(w): w for w in P.doc.get("words", [])}
    def fill(self):
        """The paper was read again: the word at hand stays"""
        at = self.list[self.k] if self.list else None; other = self.w.paper.name != self.name; self.read()
        if other: return self.start(bring=False)
        self.list = [k for k in self.list if k in self.words]; self.k = self.list.index(at) if at in self.list else min(self.k, max(0, len(self.list) - 1)); self.show_word(False)
    def show_word(self, bring=True):
        w = self.word(); n = len(self.open_ones()); self.count.setText("残り{n}".format(n=n)); state = self.state(w) if w else None; free = bool(w) and state != "gap"
        for b in (self.pdf, self.surya, self.none, self.other): b.setEnabled(free)
        self.prev.setEnabled(self.k > 0); self.next.setEnabled(self.k < len(self.list) - 1)
        if not w: self.pic.clear(); self.why.clear(); self.pdf.setText("PDF"); self.surya.setText("Surya"); self.other.clear(); return
        now = self.made.get(self.place(w), w["now"]); name = lambda t: t or "（なし）"
        self.why.setText({"auto": "自動で直した語", "gap": f"PDF：{name(w['old'])}\nSurya：{name(w['new'])}"}.get(state, "")); self.why.setWordWrap(True)
        self.pdf.setText("1　PDF：" + name(w["old"])[:40]); self.surya.setText("2　Surya：" + name(w["new"])[:40]); self.pdf.setChecked(state in ("kept", "chosen", "auto") and now == w["old"]); self.surya.setChecked(state in ("kept", "chosen", "auto") and now == w["new"]); self.none.setVisible(bool(w["old"] and w["new"]))
        if bring: self.other.setText(now if state == "chosen" and now != w["new"] else "")
        self.pic.setPixmap(self.printed(w))
        if bring and w["id"] in self.w.paper.by: self.w.show_sentence(w["id"])
    def printed(self, w):
        """The printed word with what stands around it, underlined"""
        src = self.w.pdf; f = self.w.printed(w["page"]); x0, y0, x1, y1 = f.rect(w["box"]) if f else w["box"]; b = pymupdf.Rect(x0 - 70, y0 - 9, x1 + 70, y1 + 9) & src[w["page"] - 1].rect; out = pymupdf.open(); sheet = out.new_page(width=b.width, height=b.height)
        sheet.show_pdf_page(sheet.rect, src, w["page"] - 1, clip=b); sheet.draw_line((x0 - b.x0, y1 - b.y0 + 1.5), (x1 - b.x0, y1 - b.y0 + 1.5), width=1)
        z = self.devicePixelRatioF(); pix = night.tint(sheet.get_pixmap(matrix=pymupdf.Matrix(*[min(2.4, 760 / b.width) * z] * 2), alpha=False), False); i = QPixmap.fromImage(QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()); i.setDevicePixelRatio(z); return i
    def take(self, text):
        w = self.word()
        if not w or self.state(w) == "gap": return
        self.made[self.place(w)] = " ".join(text.split()); self.w.mend.word(w, text); self.setFocus()
        L = [i for i, k in enumerate(self.list) if self.state(self.words[k]) == "open"]  # on to the next undecided one
        if L: self.k = next((i for i in L if i > self.k), L[0]); self.show_word()
        else: self.show_word(False)
    def step(self, d): self.k = max(0, min(len(self.list) - 1, self.k + d)); self.show_word()

class Reading(QDialog):
    """What the reading is not sure of, the lines it left out, and one's own translations whose sentence is gone"""
    def __init__(self, window):
        super().__init__(window); self.w = window; self.setWindowTitle("文字認識の確認"); self.resize(760, 620); box = QVBoxLayout(self); self.list = QTextBrowser(); self.list.setAccessibleName("文字認識の確認"); self.list.setOpenLinks(False); f = self.list.font(); f.setFamilies(["Palatino Linotype", "Noto Serif JP", "Yu Mincho"]); f.setPointSize(11); self.list.setFont(f); box.addWidget(self.list); self.list.anchorClicked.connect(self.go); self.again, self.choose = work.button("", self.reread), work.button("", lambda: window.choose_words()); box.insertLayout(0, work.row(self.again, self.choose)); window.letters.changed.connect(self.buttons); self.fill()
    def fill(self):
        self.buttons(); P = self.w.paper; esc, link = pages.esc, night.link; S = P.doc["sentences"]
        doubt = [s for s in S if P.doubts(s)]; out = P.doc["excluded"]; lost = [m for i, m in P.store.mine.items() if i not in P.by]; self.counts = len(doubt), len(out), len(lost)
        row = lambda to, page, t, why: f'<tr><td width="8%">{link(to, page)}</td><td width="56%">{link(to, esc(t))}</td><td width="36%">{link(to, esc(why))}</td></tr>'
        part = lambda name, L: f"<h3>{name}　{len(L)}</h3><table width='100%' cellpadding='4'>" + "".join(L) + "</table>"
        b = self.list.verticalScrollBar(); at = b.value()
        self.list.setHtml(part("行き先のない私訳", [f"<tr><td>{esc(m['ja'])}<br>{esc(m['source'])}</td></tr>" for m in lost]) * bool(lost) + part("自信のない文", [row(s["id"], P.labels(s), s["text"][:160], "／".join(P.doubts(s))) for s in doubt]) + part("除外した行", [row(f"p{e['page']}", P.label(e["page"]), e["text"], e["why"]) for e in sorted(out, key=lambda e: (e["page"], e["y"]))])); b.setValue(at)
    def buttons(self):
        L = self.w.letters; n = L.left(); w = sum(x["state"] == "open" for x in self.w.paper.doc.get("words", [])); self.choose.setText("綴りを選ぶ（残り{n}）".format(n=w)); self.choose.setVisible(bool(w))
        self.again.setVisible(L.running or n > 0); self.again.setEnabled(not L.stopping or not L.running); self.again.setText((L.text() if L.stopping else "文字認識を停止する") if L.running else "文字認識をやり直す（{n}ページ、約{m}分）".format(n=n, m=-(-n * 40 // 60)))
    def reread(self): self.w.letters.stop() if self.w.letters.running else self.w.letters.start()
    def go(self, u): t = u.toString(); self.w.jump(int(t[1:])) if t[:1] == "p" else self.w.show_sentence(t)
