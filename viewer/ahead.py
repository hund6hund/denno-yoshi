"""What was made for a page is kept for a while, and the pages around the one being read are made ready while nothing else is to be done: so turning the page does not have to wait for it.
Only the last few of everything are kept; what does not fit any more (another size, a new translation, night) has another key and is made anew."""
from collections import OrderedDict
import pymupdf
from PySide6.QtCore import QObject, QTimer
import placed

class Kept:
    """The last few of something"""
    def __init__(self, most): self.most, self.all = most, OrderedDict()
    def get(self, key, make):
        if key in self.all: self.all.move_to_end(key); return self.all[key]
        x = self.all[key] = make()
        while len(self.all) > self.most: self.all.popitem(last=False)
        return x
    def put(self, key, x): self.all.pop(key, None); self.get(key, lambda: x)
    def __contains__(self, key): return key in self.all
    def clear(self): self.all.clear()

class Ahead(QObject):
    def __init__(self, window):
        super().__init__(window); self.w, self.way, self.todo, self.timer = window, 1, [], QTimer(self, singleShot=True, timeout=self.step); self.helper = placed.Helper(self); self.helper.done.connect(lambda: self.todo and self.timer.start(0))
    def start(self, way=0):
        """way: in which direction the page was turned last"""
        self.way = way or self.way; self.todo = None; self.timer.start(30)
    def stop(self): self.timer.stop(); self.todo = []
    def step(self):
        """One small piece at a time, so that a key or the mouse never waits long"""
        w = self.w
        if not w.paper or w.isMinimized() or not w.isVisible(): return
        if self.todo is None:  # to set the next page takes longest, and needs hardly anything of this thread: at once. The rest when no other page has been asked for
            L = [self.pieces(n, abs(n - w.n) == 1) for n in (w.n + self.way, w.n - self.way, w.n + 2 * self.way) if 1 <= n <= w.paper.count]; self.todo = [f for a, _ in L for f in a] + [self.measured] + [f for _, b in L for f in b]
            if self.todo: self.todo.pop(0)()
            return self.timer.start(250)
        while self.todo:
            if self.todo[0] == self.measured and self.helper.asked: return  # it goes on when that is done
            if self.todo.pop(0)(): return self.timer.start(15)
        pymupdf.TOOLS.store_shrink(75)  # MuPDF keeps every scan it has opened, up to 256 MB
    def measured(self): return False
    def pieces(self, n, near):
        """-> what is to be done for a page, before and after a scan is measured; each says whether it had anything to do"""
        w = self.w; P = w.paper
        def right():
            c = w.content_of(n)
            if not w.setter.has(c): w.setter.ahead(c)
            return True
        def measure():
            new = w.facing and n not in w.prints and w.now.placed.lacks(w.sheet(n), w.rects_on(n))
            if new: self.helper.ask(w.now.placed, w.sheet(n), w.rects_on(n))
            return new
        def fit(): new = w.facing and n not in w.prints; w.facing and w.printed(n); return new
        def letters(): return w.facing and w.pencil.wanted() and w.letters_new(n)
        def marks(): return w.pencil.wanted() and w.pencil.prepare(n)
        def picture(): return w.facing and w.picture_new(w.sheet(n))
        return [right] + [picture] * near + [measure], [fit, letters, marks]
