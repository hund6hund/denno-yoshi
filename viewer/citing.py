"""Which papers at hand name the same book. Only those that were opened here are known; nothing is asked outside."""
import json, os, threading
from PySide6.QtCore import QObject, Signal
import pages, refer

class Citing(QObject):
    _read = Signal(object)
    def __init__(self, window): super().__init__(window); self.w, self.papers, self.busy = window, {}, False; self._read.connect(self.came)
    def look(self):
        """Every paper is read once, in the background"""
        if not self.busy: self.busy = True; threading.Thread(target=self.run, args=({n: x["stamp"] for n, x in self.papers.items()}, dict(self.papers)), daemon=True).start()
    def run(self, had, old):
        out = {}
        for n in pages.names():
            d = os.path.join(pages.READER, "data", n)
            try:
                stamp = os.stat(os.path.join(d, "doc.json")).st_mtime_ns
                if had.get(n) == stamp: out[n] = old[n]; continue
                with open(os.path.join(d, "doc.json"), encoding="utf-8") as f: doc = json.load(f)
                order, books = {s["id"]: (k, s["pages"][0]) for k, s in enumerate(doc["sentences"])}, {}
                for i, L in sorted(refer.kept(d, doc).items(), key=lambda x: order.get(x[0], (0,))):
                    for *_, r in L:
                        if r.found and i in order: b = books.setdefault(id(r.found), (r, [])); (i, order[i][1]) in b[1] or b[1].append((i, order[i][1]))
                out[n] = dict(stamp=stamp, title=doc["title"] or "", books=list(books.values()), order={i: k for i, (k, _) in order.items()})
            except (OSError, ValueError, KeyError): continue  # being written at this moment
        try: self._read.emit(out)
        except RuntimeError: pass  # the window was closed meanwhile
    def came(self, out): self.papers, self.busy = out, False
    def marks(self, r):
        """The items of Zotero this reference stands for: the book itself and its original. An essay is not the book it is printed in."""
        k = self.w.key_of(r); i = k and self.w.item(k); return {x for x in (None if i and r.found.quoted and i["kind"] == "book" else k, self.w.works.get("original", r)) if x}
    def find(self, same):
        """[(paper, [(sentence, page)])] with every place where a book is named for which same() holds"""
        out = []
        for n, x in self.papers.items():
            if n in self.w.places.get("away", []): continue
            L = {p for r, P in x["books"] if same(r) for p in P}
            if L: out.append((n, sorted(L, key=lambda p: x["order"][p[0]])))
        return sorted(out, key=lambda x: (x[0] == self.w.paper.name, x[0]))
    def of(self, r):
        """Where the book of this reference is named; nothing if it is only here"""
        name, mine = self.w.works.name(r), self.marks(r); L = self.find(lambda x: self.w.works.name(x) == name or refer.one(x, r) or bool(mine & self.marks(x)))
        return L if len(L) > 1 or L and len(L[0][1]) > 1 else []
    def self(self):
        """Where the paper that is open is named itself"""
        P = self.w.paper; key = self.w.shelf.homes.get(P.zotero.get("key")); who = refer.norm(self.w.called[0]).split(" "); title = refer.main(P.doc["title"] or "")
        return [x for x in self.find(lambda r: bool(key and key in self.marks(r)) or bool(title and refer.people(r.found) & set(who) and refer.equal(refer.main(r.found.title), title))) if x[0] != P.name]
