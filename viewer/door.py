"""The way in from outside: the button in Zotero and a second start hand over a paper here, or a file. Only this computer can knock."""
import json, os, subprocess, sys, threading, time
from types import SimpleNamespace
from PySide6.QtCore import QEvent, QEventLoop, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QFileDialog, QInputDialog, QLabel, QPushButton, QVBoxLayout
import front, gate, library, night, pages, veil, zot
from gate import is_file
PORT = pages.where.PORT; DATA = os.path.join(pages.READER, "data")

def knock(name, file=""): return gate.knock(PORT, name, file)

def beside(q):
    """The other PDFs of the same item in Zotero, the newest first: text recognition puts its own beside the scan, and the button hands over the older one"""
    z = zot.Zotero(); data = lambda p: z.call("users/0/items/" + p)[0]
    try:
        up = data(q["key"])["data"].get("parentItem"); L = [x["data"] for x in data(up + "/children?limit=100")] if up else []
        for x in sorted(L, key=lambda x: x.get("dateAdded", ""), reverse=True):
            if x.get("contentType") == "application/pdf" and x["key"] != q["key"] and x.get("linkMode") != "linked_url" and not x.get("deleted"):
                try: f = z.file(x["key"])
                except zot.Off: continue
                if os.path.exists(f): yield {**q, "key": x["key"], "path": f}
    except (zot.Off, zot.No, OSError, ValueError, KeyError, TypeError): return

ONE = threading.Lock()
def take(q):
    """As take_; for a scan without letters the one beside it that has them"""
    a = take_(q)
    if not a.pop("bare", False) or not int(q.get("library") or 0): return a
    for x in beside(q):
        b = take_(x)
        if not b.pop("bare", False) and "say" not in b: return b
    return a
def take_(q):
    """A PDF from Zotero -> {"ask"}, {"say"} or {"paper"}. A paper known already is only opened; a new one is read by library.take, in a program of its own: for a book that needs gigabytes, and the window would stand still meanwhile."""
    library.adopt(DATA, q); old = library.known(DATA, q["key"], int(q.get("library") or 0))
    for f, part in old.items():
        if not library.ready(f): continue  # to be read again
        if part is None or q.get("pages") and "-".join(map(str, part)) == str(q["pages"]).replace(" ", ""): return dict(paper=os.path.basename(f))
    with ONE: r = subprocess.run([sys.executable, "-X", "utf8", library.__file__, DATA], input=json.dumps(q).encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    a = json.loads(r.stdout or b'{"bad": "reading"}')
    if "bad" in a: raise ValueError(a["bad"])
    return a

class Files(QObject):
    """A PDF or an EPUB from anywhere: dropped on the window, or on the icon. Told what is going on by say, what is to be shown by show."""
    came = Signal(str, object)
    def __init__(self, window, show, say):
        super().__init__(window); self.window, self.show, self.say, self.busy, self.ask = window, show, say, False, None; self.came.connect(self.done); window.setAcceptDrops(True); window.installEventFilter(self)
    def eventFilter(self, o, e):
        if e.type() in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop):
            L = [u.toLocalFile() for u in e.mimeData().urls() if is_file(u.toLocalFile())]
            if L and e.type() == QEvent.Drop: QTimer.singleShot(0, lambda: self.open(L[0]))  # where it comes from is not kept waiting
            if L: e.setDropAction(Qt.CopyAction); e.accept(); return True
        return super().eventFilter(o, e)
    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self.window, "ファイルから開く", "", "PDF・EPUB (*.pdf *.epub)")
        if path: self.open(path)
    def open(self, path, pages=None):
        if self.busy: return
        self.busy = True; self.say("読み取り中…"); threading.Thread(target=self.run, args=(path, pages), daemon=True).start()
    def run(self, path, pages):
        try: q = library.handed(DATA, path); a = q if "paper" in q else take({**q, "pages": pages})
        except library.Say as e: a = dict(say=str(e))
        except Exception as e: a = dict(say="この論文を開けませんでした（{why}）".format(why=type(e).__name__))
        try: self.came.emit(path, a)
        except RuntimeError: pass  # the window was closed meanwhile
    def done(self, path, a):
        self.busy = False; self.say(a.get("say", ""))
        if "paper" in a: self.ask = None; return self.show(a["paper"])
        if "ask" in a: self.ask = path, a["ask"]
        if not self.ask or self.ask[0] != path: return
        x = self.ask[1]; which, yes = QInputDialog.getText(self.window, pages.where.NAME, "\n".join(filter(None, (a.get("say"), "読む範囲（全{n}枚）".format(n=x["total"])))), text=x["last"]); self.say("")
        if yes and which.strip(): self.ask = path, {**x, "last": which.strip()}; self.open(path, which.strip())
        else: self.ask = None

def answered(q):
    """-> (what Zotero is told, code)"""
    try: return take(q), 200
    except library.Say as e: return {"say": str(e)}, 200
    except (KeyError, ValueError, TypeError) as e: return {"error": repr(e)}, 400

FAILED = "この論文を開けませんでした"
class Door(QObject):
    came, file, coming, over = Signal(str), Signal(str), Signal(object), Signal(str)
    def __init__(self, window, say=None, gate_=None):
        """gate_: the one the program was started with"""
        super().__init__(window); self.window, self.asked = window, 0; self.came.connect(self.show); self.coming.connect(self.veil); self.over.connect(self.ended)
        self.say = say or window.status.setText; self.files = Files(window, self.show, self.say); self.file.connect(self.files.open); self.own = not gate_; self.gate = gate_ or gate.Gate(PORT); self.gate.open(self.answer)
    def answer(self, path, q):
        """Not on the thread of the window"""
        self.asked = time.monotonic()
        if path == "/zotero":
            self.coming.emit(q)
            try: a = answered(q)
            except Exception: self.over.emit(FAILED); raise
        else: a = dict(paper=str(q.get("paper", ""))), 200
        if "paper" in a[0]: self.came.emit(a[0]["paper"])
        elif path == "/zotero": self.over.emit(a[0].get("say") or (FAILED if "error" in a[0] else ""))
        if path == "/show" and q.get("file"): self.file.emit(str(q["file"]))
        return a
    def shut(self): self.gate.shut() if self.own else self.gate.open(None)
    def veil(self, q):
        """The original is there at once, over the paper that is open; what takes time goes on behind it"""
        w = self.window; name = veil.known(DATA, q)
        if not hasattr(w, "all") or name and name == w.paper.name: return
        self.unveil(); v = veil.Veil(w.all, night.on); v.paper(q, DATA, w.places)
        if not name and v.count > library.WHOLE and not q.get("pages"): return v.drop()  # Zotero asks first which part
        w.veil = v; v.show(); v.raise_(); self.front(); v.repaint()
    def ended(self, why):
        """Nothing came of it; why is said here too, where the paper was seen for a moment"""
        self.unveil(); why and self.say(why)
    def unveil(self):
        if getattr(self.window, "veil", None): self.window.unveil()
    def front(self):
        """In front of Zotero, which asked for it. When a book has been read for minutes the reader may be typing elsewhere: then only the taskbar says so."""
        w = self.window; w.setWindowState(w.windowState() & ~Qt.WindowMinimized); w.show()
        if time.monotonic() - self.asked < 10: front.come(w)
        else: w.raise_(); w.activateWindow()
    def show(self, name):
        w = self.window
        try:
            v = getattr(w, "veil", None); at = v and v.name in (None, name) and v.at()  # one was reading it already
            if name in pages.names() and name != w.paper.name and w.open(name, *(at or ())[:1]) and at: veil.settle(w, at)
        finally: self.unveil(); self.front()

class First(QLabel):
    """No paper yet, on a new computer: waits for the first one, from Zotero or a file. -> its name, or None if this was closed"""
    def __init__(self, gate_=None):
        words = "Zoteroから論文を開くか、ここにPDFかEPUBを落としてください"; super().__init__(words); self.setWindowTitle(pages.where.TITLE); self.setWordWrap(True); self.setAlignment(Qt.AlignCenter); self.resize(420, 180)
        self.paper, self.got, self.loop, self.door = SimpleNamespace(name=None), None, QEventLoop(), Door(self, lambda t: self.setText(t or words), gate_)
        b = QPushButton("ファイルから開く"); b.clicked.connect(lambda _=0: self.door.files.choose()); box = QVBoxLayout(self); box.addStretch(1); box.addWidget(b, 0, Qt.AlignHCenter); self.setContentsMargins(0, 0, 0, 40)
    def ask(self, file=""): self.show(); file and self.door.files.open(file); self.loop.exec(); self.door.shut(); self.hide(); return self.got
    def open(self, name): self.got = name; self.loop.quit()
    def closeEvent(self, e): self.loop.quit(); super().closeEvent(e)
