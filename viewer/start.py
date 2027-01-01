"""The start of the program. First the gate and a picture of what is to come, then the rest is loaded; what Zotero asks for meanwhile is opened in place of the paper of last time."""
import ctypes, os, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for p in (ROOT, os.path.join(ROOT, "reader")):
    if p not in sys.path: sys.path.append(p)
import gate, where

class Start:
    def __init__(self, args):
        self.file = os.path.abspath(args.pop(0)) if args and gate.is_file(args[0]) else ""; self.args, self.asked, self.paper, self.why = args, None, None, ""; self.gate = gate.Gate(where.PORT)
        if not self.gate.server and gate.knock(where.PORT, args[0] if args else "", self.file): sys.exit()  # already open: that window comes to the front
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("yoshi.reader")  # its own place in the taskbar, not that of Python
        if where.INSTALLED: ctypes.windll.kernel32.CreateMutexW(None, False, where.MUTEX)  # the installer asks for this window to be closed first; it ends with the program
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication
        import front, veil
        QApplication.setStyle("windowsvista")  # as in app.py
        self.app = app = QApplication(sys.argv); app.setApplicationName(where.NAME); app.setWindowIcon(QIcon(os.path.join(HERE, "yoshi.ico"))); app.setQuitOnLastWindowClosed(False)
        self.front, self.veil_settle = front, veil.settle; self.places = veil.read(where.PLACES); self.veil = v = veil.Veil(dark=bool(self.places.get("night"))); v.setWindowTitle(where.TITLE)
        if self.places.get("last"):
            v.showMaximized(); app.processEvents(); args or self.file or self.gate.wanted or v.last(self.places["last"]); self.pump(lambda: True)
    def pump(self, over, longest=600):
        """The picture is kept alive until something is over"""
        end = time.monotonic() + longest
        while True:
            if (q := self.gate.wanted) is not self.asked: self.asked = q; self.veil.paper(q, places=self.places); self.front.come(self.veil)
            self.app.processEvents()
            if self.veil.shut: self.gate.shut(); os._exit(0)  # closed before anything was open
            if over() or time.monotonic() > end: return
            time.sleep(.02)
    def load(self):
        def go():
            try: import app
            except Exception: pass  # it is said below
        t = threading.Thread(target=go, daemon=True); t.start(); self.pump(lambda: not t.is_alive()); import app; return app
    def read(self, name):
        """The paper is read while the picture can still be moved: a book takes seconds"""
        import pages; name = next((n for n in (name, self.places.get("last")) if n in pages.names()), None)
        def go():
            try: pages.READY[name] = pages.Paper(name)
            except Exception: pass  # it is said when the window opens it
        if name: t = threading.Thread(target=go, daemon=True); t.start(); self.pump(lambda: not t.is_alive())
    def early(self, path, q):
        """Zotero asks before there is a window"""
        a = self.door.answered(q) if path == "/zotero" else (dict(paper=str(q.get("paper", ""))), 200)
        if a[0].get("paper"): self.paper = a[0]["paper"]
        self.why = a[0].get("say", "")
        return a
    def change(self, w):
        """The window takes the place of the picture. It draws itself unseen first, and neither of them moves: it looks like one window all the time."""
        f, v = self.front, self.veil; f.still(v); f.still(w); f.hidden(w, True); w.showMaximized(); begun = time.monotonic()
        place = lambda: v.at() if v.name in (None, w.paper.name) else None; at = place(); at and self.veil_settle(w, at)
        def ready(): w.near.stop(); at and w.pencil.soon.stop(); return time.monotonic() - begun > .1 and not w.wait.isActive() and not w.left.painter.busy()  # the pages after this one are made ready later
        self.pump(ready, 2)
        if at := place(): self.veil_settle(w, at)  # one may have gone on meanwhile
        f.hidden(w, False); self.asked and f.come(w); v.drop(); self.app.processEvents(); f.still(w, False); w.near.start(); at and w.pencil.soon.start()
    def run(self):
        A = self.load(); from PySide6.QtCore import Qt, QTimer; from PySide6.QtWidgets import QMessageBox; import backup, door, guide, pages
        app, args, file, self.door = self.app, self.args, self.file, door
        guide.once(A.PLACES); w = None; self.gate.open(self.early)
        if self.gate.pinged: self.pump(lambda: self.gate.wanted, 1.5)  # Zotero has started this and will say at once what for
        self.pump(lambda: not self.gate.inside)
        if self.paper: args = [self.paper]
        self.read(args[0] if args else None)
        while not w:
            at = self.veil.at() if len(args) < 2 and self.veil.name in (None, args[0] if args else self.places.get("last")) else None  # where one is reading by now
            try: w = A.Window(args[0] if args else None, int(args[1]) if len(args) > 1 else at and at[0]) if pages.names() else None
            except A.NoPaper as e: QMessageBox.warning(None, where.NAME, str(e))
            if w: break
            self.veil.hide(); one = door.First(self.gate).ask(file); file = ""  # the first paper, or one whose PDF is found again
            if not one: sys.exit()
            args = [one]
        w.door = door.Door(w, gate_=self.gate); w.behind.may = True; app.commitDataRequest.connect(w.behind.shut_down, Qt.DirectConnection); self.change(w); self.why and w.status.setText(self.why); app.setQuitOnLastWindowClosed(True)
        for x in [dict(paper=self.paper)] * bool(self.paper) + self.gate.later:  # who came while the window was made
            if x.get("paper"): w.door.show(str(x["paper"]))
            file = str(x.get("file") or "") or file
        if file: w.door.files.open(file)
        told, news = [], []
        def keep_twice():
            """The glossary and what the reader has made go to a second place and to Google Drive, if anything is new"""
            try: why = "" if backup.both() else "Google Driveに控えを置けませんでした"
            except OSError as e: why = "控えを取れませんでした（{why}）".format(why=e.strerror or type(e).__name__)
            if why and why not in told: told.append(why); news.append(why)  # once is enough: it is made up for later
        later = lambda: threading.Thread(target=keep_twice, daemon=True).start()  # a drive in the net may take its time
        show = QTimer(w, interval=1000, timeout=lambda: news and w.status.setText(news.pop(0))); show.start()  # only the window itself writes on the window
        twice = QTimer(w, interval=600000, timeout=later); twice.start(); QTimer.singleShot(3000, later); app.aboutToQuit.connect(keep_twice); return app.exec()
