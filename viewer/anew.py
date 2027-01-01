"""The reading of the open paper was changed (a correction, another program): a book takes seconds to be read, so it is read beside the window and put in its place when it is there. Until then the paper stays as it was."""
import gc, subprocess, sys, threading
from PySide6.QtCore import QObject, QTimer, Signal
import contents

class Anew(QObject):
    ready = Signal(object, object)
    def __init__(self, window): super().__init__(window); self.w, self.at, self.then, self.own = window, None, [], False; self.ready.connect(self.finish)
    def begin(self, then=None, own=True):
        """then: what is to be done when the paper is there; it asks for itself which paper is open by now. own: the reader has corrected something and wants to see it"""
        self.own = self.own or bool(then and own)
        if then: self.then.append(then)
        if not self.at: self.at = self.w.paper; gc.disable(); threading.Thread(target=self.make, args=(self.at,), daemon=True).start()  # going through everything while it grows would stop the window again and again
    def make(self, P):
        try:
            c = None if P.epub else subprocess.Popen([sys.executable, "-X", "utf8", contents.__file__, P.folder], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)  # the parts of a book are looked for in the PDF, which only the window's thread may open here
            p = P.fresh(True); c and c.wait(30)
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired): p = None  # being written at this moment
        try: self.ready.emit(P, p)
        except RuntimeError: pass  # the window is gone
    def finish(self, P, p):
        V = (self.w.left, self.w.right)
        if P is self.w.paper and self.w.isVisible() and (any(v.pressing for v in V) or not self.own and not self.w.mend.held and any(v.some for v in V)):  # words are just being chosen: they would be gone. What the reader has corrected waits only for the mouse
            gc.isenabled() or (gc.freeze(), gc.enable()); return QTimer.singleShot(200, self, lambda: self.finish(P, p))
        self.at = None; gc.enable()
        if P is self.w.paper:
            if p and p.now()[0] != p.stamp[0]: return self.begin()  # changed once more
            if p: self.w.before = {s["text"] for s in P.doc["sentences"]}; self.w.look(p=p.join())
        L, self.then, self.own = self.then, [], False
        for f in L: f()
