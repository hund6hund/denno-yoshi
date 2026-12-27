"""Where the lines and words of a scan are printed, kept in a file of the paper (placed.db): measured once for each page. Measured anew when the PDF, the reading of the page or the way of measuring is another one.
Run as a program it measures the pages it is told of, so that the window does not stand still for it."""
import hashlib, json, os, sqlite3, sys, zlib
import pymupdf
import shiboken6
from PySide6.QtCore import QObject, QProcess, QTimer, Signal
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reader"))
import ink

def digest(*x): return hashlib.sha1(repr(x).encode()).hexdigest()
with open(ink.__file__, "rb") as f: WAY = digest(f.read(), pymupdf.__version__)

class Placed:
    def __init__(self, folder, pdf):
        s = os.stat(pdf); self.file, self.pdf = os.path.join(folder, "placed.db"), (s.st_size, s.st_mtime_ns)
    def do(self, what, x, again=True):
        """Opened only for a moment, so that the folder can be moved or deleted at any time. What cannot be kept is only measured once more."""
        try:
            d = sqlite3.connect(self.file, timeout=.05)
            try:
                with d: d.execute("PRAGMA synchronous=OFF"); d.execute("CREATE TABLE IF NOT EXISTS placed(kind, page, given, value, PRIMARY KEY(kind, page))"); return d.execute(what, x).fetchone()
            finally: d.close()
        except sqlite3.OperationalError: return None  # in use, or not to be written
        except sqlite3.DatabaseError:  # broken
            try: os.remove(self.file)
            except OSError: return None
            return self.do(what, x, False) if again else None
    def known(self, kind, n, given):
        """-> (what was measured,), or None"""
        r = self.do("SELECT value FROM placed WHERE kind=? AND page=? AND given=?", (kind, n, digest(WAY, self.pdf, given))); return r and (json.loads(zlib.decompress(r[0])),)
    def get(self, kind, n, given, make):
        r = self.known(kind, n, given); given = digest(WAY, self.pdf, given)
        if r: return r[0]
        x = make(); self.do("INSERT OR REPLACE INTO placed VALUES(?,?,?,?)", (kind, n, given, zlib.compress(json.dumps(x).encode()))); return x
    def fit(self, page, raw, rects):
        """-> ink.Fit or None. raw: gives the letters of the page"""
        L = self.get("lines", page.number, rects, lambda: (f := ink.fit(page, raw(), rects)) and f.rows); return L and ink.Fit([tuple(map(tuple, r)) for r in L])
    def snap(self, page, L, f):
        """L: the letters, already moved by f"""
        return ink.snap(page, L, self.get("words", page.number, f and f.rows, lambda: [w[:3] for w in ink.words(page, L)]))
    def lacks(self, page, rects):
        """Whether something of this page is still to be measured"""
        if not page.get_images(): return False
        r = self.known("lines", page.number, rects); L = r and r[0]; return not r or not self.known("words", page.number, L and [tuple(map(tuple, x)) for x in L])

def moved(L, f): return [((q := f.letter(b)), (q[0], o[1] + q[1] - b[1]), c, k) for b, o, c, k in L] if f else L

class Helper(QObject):
    """Measures the pages that are made ready, in a program of its own; that ends when there has been nothing to do for a while. If it fails, the window measures for itself."""
    done = Signal()
    def __init__(self, parent=None):
        super().__init__(parent); self.p, self.asked = None, 0; self.rest = QTimer(self, singleShot=True, interval=60000, timeout=self.close)
    def ask(self, placed, page, rects):
        if not self.p:
            self.p = p = QProcess(self); p.setStandardErrorFile(QProcess.nullDevice()); p.readyReadStandardOutput.connect(lambda: self.read(p)); p.finished.connect(lambda *_: self.gone(p)); p.errorOccurred.connect(lambda e: self.gone(p) if e == QProcess.FailedToStart else None); p.start(sys.executable, ["-X", "utf8", os.path.abspath(__file__)])
        if self.p: self.asked += 1; self.rest.stop(); self.p.write((json.dumps(dict(folder=os.path.dirname(placed.file), pdf=page.parent.name, page=page.number, rects=rects)) + "\n").encode())
    def read(self, p):
        if p is not self.p or not shiboken6.isValid(p): return  # the window is gone
        self.asked = max(0, self.asked - bytes(p.readAllStandardOutput()).count(b"\n"))
        if not self.asked: self.rest.start(); self.done.emit()
    def gone(self, p):
        if not shiboken6.isValid(self.rest): return  # the window is gone too
        if p is self.p: self.p, self.asked = None, 0; self.rest.stop(); self.done.emit()
        p.deleteLater()
    def close(self):
        p, self.p, self.asked = self.p, None, 0; self.rest.stop()
        if p: p.closeWriteChannel(); p.waitForFinished(500) or (p.kill(), p.waitForFinished(1000))

if __name__ == "__main__":
    import ctypes; ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)  # below what the reader is doing
    for line in sys.stdin:
        try:
            q = json.loads(line); P = Placed(q["folder"], q["pdf"])
            with pymupdf.open(q["pdf"]) as d: page = d[q["page"]]; L = ink.letters(page); f = P.fit(page, lambda: L, q["rects"]); P.snap(page, moved(L, f), f)
        except Exception: pass  # the window will come upon it itself
        print(flush=True)
