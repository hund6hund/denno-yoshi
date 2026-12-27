"""Right-hand pages: sentences -> Typst -> PDF bytes, and where every sentence lies on them."""
import json, os, re, threading, typst
from PySide6.QtCore import QObject, Signal
import ahead, night, pages
HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGES = os.path.join(pages.ROOT, "packages"); PACKAGES = PACKAGES if os.path.isdir(PACKAGES) else None  # they come along where 余師 was installed; elsewhere Typst fetches them once
FONTS = typst.Fonts().families()
PT = lambda s: float(s[:-2])  # "12.3pt"

def height(pdf): x = re.search(rb"/MediaBox\s*\[([^\]]*)\]", pdf)[1].split(); return float(x[3]) - float(x[1])  # MuPDF is for the thread of the window only

class Setter(QObject):
    """Keeps one compiler: fonts and the package are read once. What was set lately is kept, and a page can be set while the window goes on (Typst lets the other threads run)."""
    ready = Signal(object)
    def __init__(self, design): super().__init__(); self.c = typst.Compiler(os.path.join(HERE, design), root=HERE, package_path=PACKAGES); self.kept, self.busy, self.turn, self.now, self.later, self.thread = ahead.Kept(16), threading.Lock(), threading.Condition(), None, [], None
    def key(self, page): return json.dumps({**page, "marks": dict(mine="私訳", doubt="？", warn="訳？", he="人称？"), "pale": night.pale(), "fonts": FONTS}, ensure_ascii=False)
    def look(self, key):
        with self.turn: return self.kept.get(key, None) if key in self.kept else None
    def has(self, page): return self.look(self.key(page)) is not None
    def set(self, page):
        """-> (pdf bytes, {id: [(x0, y0, x1, y1)]}: the lines of each sentence)"""
        key = self.key(page)
        if x := self.look(key): return x
        with self.turn: self.later = []  # nobody waits for these
        return self.make(page, key)
    def make(self, page, key):
        with self.busy:
            if not (x := self.look(key)):
                x = self.compose(page, key)
                with self.turn: self.kept.get(key, lambda: x)
        return x
    def ahead(self, page, tell=None):
        """Set it on the side. With tell it goes first, in place of what was asked for so before, and ready says when it is there."""
        with self.turn:
            if tell is None: self.later.append((page, self.key(page), None))
            else: self.now = page, self.key(page), tell
            self.turn.notify()
        if not self.thread: self.thread = threading.Thread(target=self.work, daemon=True); self.thread.start()
    def work(self):
        while True:
            with self.turn:
                while not self.now and not self.later: self.turn.wait()
                if self.now: (page, key, tell), self.now = self.now, None
                else: page, key, tell = self.later.pop(0)
            try: self.make(page, key); tell and self.ready.emit(tell)
            except Exception: pass  # it is said when the page is wanted; or the window is gone
    def compose(self, page, key):
        pdf, m = self.once(key, 0)
        if "paragraphs" in page:  # notes longer than the text: the page is set again, long enough for them
            low = max((PT(a["y"]) for a in m), default=0) + 6
            if low > height(pdf) - 28: pdf, m = self.once(key, low)
        out, first = {}, {}
        for a in m:  # a sentence fills its lines from its begin mark to its end mark; y is where the letters stand
            x, y, g = PT(a["x"]), PT(a["y"]), a["g"]
            if not a["end"]: first[a["id"]] = x, y; continue
            fx, fy = first[a["id"]]; z, pitch = g["size"], g["size"] * (1 + g["lead"]); n = round((y - fy) / pitch)
            out[a["id"]] = [r for i in range(n + 1) if (r := (fx if i == 0 else g["x0"], fy + i * pitch - .97 * z, x if i == n else g["x1"], fy + i * pitch + .25 * z))[2] - r[0] > .5]
        return pdf, out
    def once(self, key, low):
        pdf = self.c.compile(format="pdf", sys_inputs={"data": key[:-1] + f', "low": {low}}}'})
        return pdf, json.loads(self.c.eval('query(<at>).map(x => { let p = x.location().position(); (id: x.value.id, end: x.value.end, g: x.value.g, x: p.x, y: p.y) })', format="json"))
