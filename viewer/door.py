"""The way in from outside: the button in Zotero and a second start hand over a paper here, or a file. Only this computer can knock."""
import json, os, subprocess, sys, threading, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from PySide6.QtCore import QEvent, QEventLoop, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QInputDialog, QLabel
import pages, library
PORT = pages.where.PORT; DATA = os.path.join(pages.READER, "data")

def knock(name, file=""):
    """-> True if a window is open already; it shows itself (and the paper, or opens the file)."""
    try: urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/show", json.dumps(dict(paper=name, file=file)).encode(), {"X-Reader": "1"}), timeout=5).read(); return True
    except OSError: return False

ONE = threading.Lock()
def take(q):
    """A PDF from Zotero -> {"ask"}, {"say"} or {"paper"}. A paper known already is only opened; a new one is read by library.take, in a program of its own: for a book that needs gigabytes, and the window would stand still meanwhile."""
    library.adopt(DATA, q); old = library.known(DATA, q["key"], int(q.get("library") or 0))
    for f, part in old.items():
        if not library.ready(f): continue  # to be read again
        if part is None or q.get("pages") and "-".join(map(str, part)) == str(q["pages"]).replace(" ", ""): return dict(paper=os.path.basename(f))
    with ONE: r = subprocess.run([sys.executable, "-X", "utf8", library.__file__, DATA], input=json.dumps(q).encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    a = json.loads(r.stdout or b'{"bad": "reading"}')
    if "bad" in a: raise ValueError(a["bad"])
    return a

def is_file(path): return path.lower().endswith((".pdf", ".epub"))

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

class Door(QObject):
    came, file = Signal(str), Signal(str)
    def __init__(self, window, say=None):
        super().__init__(window); self.window = window; self.came.connect(self.show); door = self
        self.files = Files(window, self.show, say or window.status.setText); self.file.connect(self.files.open)
        class Handler(BaseHTTPRequestHandler):
            def reply(self, d, code=200):
                b = json.dumps(d, ensure_ascii=False).encode(); self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            def do_GET(self): self.reply({"viewer": 1} if self.path == "/ping" else {}, 200 if self.path == "/ping" else 404)
            def do_POST(self):  # other web pages cannot set this header without permission
                if self.headers.get("X-Reader") != "1" or self.headers.get("Host") != f"127.0.0.1:{PORT}": return self.reply({}, 403)
                try:
                    q = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                    a = take(q) if self.path == "/zotero" else dict(paper=str(q.get("paper", "")))
                    if "paper" in a: door.came.emit(a["paper"])
                    if self.path == "/show" and q.get("file"): door.file.emit(str(q["file"]))
                    self.reply(a)
                except library.Say as e: self.reply({"say": str(e)})
                except (KeyError, ValueError, TypeError) as e: self.reply({"error": repr(e)}, 400)
            def log_message(self, *a): pass
        class Server(ThreadingHTTPServer): allow_reuse_address = False; daemon_threads = True
        try: self.server = Server(("127.0.0.1", PORT), Handler); threading.Thread(target=self.server.serve_forever, daemon=True).start()
        except OSError: self.server = None
    def shut(self):
        if self.server: self.server.shutdown(); self.server.server_close()
    def show(self, name):
        w = self.window
        if name in pages.names() and name != w.paper.name: w.open(name)
        w.setWindowState(w.windowState() & ~Qt.WindowMinimized); w.show(); w.raise_(); w.activateWindow()

class First(QLabel):
    """No paper yet, on a new computer: waits for the first one, from Zotero or a file. -> its name, or None if this was closed"""
    def __init__(self):
        words = "Zoteroから論文を開くか、ここにPDFかEPUBを落としてください"; super().__init__(words); self.setWindowTitle(pages.where.NAME); self.setWordWrap(True); self.setAlignment(Qt.AlignCenter); self.resize(420, 140)
        self.paper, self.got, self.loop, self.door = SimpleNamespace(name=None), None, QEventLoop(), Door(self, lambda t: self.setText(t or words))
    def ask(self, file=""): self.show(); file and self.door.files.open(file); self.loop.exec(); self.door.shut(); self.hide(); return self.got
    def open(self, name): self.got = name; self.loop.quit()
    def closeEvent(self, e): self.loop.quit(); super().closeEvent(e)
