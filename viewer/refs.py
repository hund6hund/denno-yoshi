"""The numbers of notes and the references on both pages: where they stand, what they show, where a click on them leads"""
import difflib, html, re
from PySide6.QtCore import QRectF, QUrl
from PySide6.QtGui import QCursor, QDesktopServices, QFontMetrics
from PySide6.QtWidgets import QApplication, QMenu, QToolTip
import found, match, pages, papers, refer, work

class Refs:
    """A part of the window (app.py)"""
    def citers(self, m, L):
        for n, P in L: x = papers.about(n, self.places); a = m.addAction(" ".join((x["who"] + "　" + (x["title"][:50] + "…" * (len(x["title"]) > 50))).split(" ")).replace("&", "&&") + f"\t{len(P)}か所", lambda n=n, P=P: self.visit(n, P)); a.setEnabled(n != self.paper.name or len(P) > 1)
    def note_of(self, s, l): N = self.paper.notes.get(self.paper.goal(l)); return N[0]["id"] if N else None
    def note_spots(self, v):
        """[(place, sentence)]: the numbers of notes on this page, in the text and before the notes"""
        P = self.paper; goals = {i: [(l, g) for l in P.by[i]["links"] if (g := self.note_of(P.by[i], l))] for i in v.areas if i in P.by and P.by[i]["kind"] != "note"}; goals = {i: G for i, G in goals.items() if G}
        starts = {i: P.home[P.by[i]["par"]] for i, R in v.areas.items() if R and i in P.by and P.by[i]["kind"] == "note" and P.by[i]["first"] and P.by[i]["pages"][0] == self.n and P.by[i]["par"] in P.home}
        return self.spots_left(v, goals, starts) if v is self.left else self.spots_right(v, goals, {i: h for i, R in v.areas.items() if R and i in P.by and P.by[i]["kind"] == "note" and P.by[i]["first"] and (h := P.home.get(P.by[i]["par"]))})
    def spots_left(self, v, goals, starts):
        """In a scan the number itself is often read wrongly, so its place is the one after the letter it follows in the sentence."""
        P, out = self.paper, []
        for i, L in match.owned(v, {*goals, *starts}).items():
            at = {k: x[1] for k, x in match.aligned(L, P.by[i]["text"], 2).items()}
            if i in starts:
                if (k := min(at, default=99)) < 12: b = at[k]; x = b[0] if k < 2 else b[0] - 4 * k; out.append((QRectF(x - 14, b[1] - 1, 13.5, b[3] - b[1] + 2), starts[i]))
                continue
            for l, g in goals[i]:
                k = next((l["at"] - d for d in range(1, 5) if l["at"] - d in at), None)
                if k is None: continue
                b, z = at[k], at.get(next((x for x in range(l["at"], l["at"] + 4) if x in at), None)); w = 4.6 * len(str(l["note"])) + 2
                if z and abs(z[1] - b[1]) < 5 and z[0] > b[2]: w = max(5, min(w, z[0] - b[2]))
                out.append((QRectF(b[2] - .5, b[1] - 1, w, b[3] - b[1] + 2), g))
        return out
    def spots_right(self, v, goals, starts):
        """Here the numbers are set by this program"""
        P, runs, out = self.paper, [], []
        for b, _, c, k in v.letters():
            if not c.isdigit() or not c.isascii(): runs.append(None); continue
            if runs and runs[-1] and runs[-1][2] == k and -1 < b[0] - runs[-1][0][2] < 2: r = runs[-1]; r[0] = (r[0][0], min(r[0][1], b[1]), b[2], max(r[0][3], b[3])); r[1] += c
            else: runs.append([b, c, k])
        gap = lambda b, r: max(r[0] - b[2], b[0] - r[2], 0) + 3 * max(r[1] - b[3], b[1] - r[3], 0)
        for r in filter(None, runs):
            b, t, _ = r; y = (b[1] + b[3]) / 2; found = [(abs(b[0] - v.areas[i][0][0]), h) for i, h in starts.items() if str(P.by[i]["note"]) == t and -2 < v.areas[i][0][0] - b[2] < 14 and v.areas[i][0][1] - 3 < y < v.areas[i][0][3] + 3]
            for i, G in goals.items() if not found else ():
                q = min(v.areas[i], key=lambda q: gap(b, q), default=None)
                if q and b[3] - b[1] < .8 * (q[3] - q[1]): found += [(gap(b, q), g) for l, g in G if str(l["note"]) == t and gap(b, q) < 4 + 12 * len(G)]
            if found: out.append((QRectF(b[0] - 1.5, b[1] - 1.5, b[2] - b[0] + 3, b[3] - b[1] + 3), min(found)[1]))
        return out
    # references: the book is shown where the mouse rests, and stands in Zotero, the shelf, if it is clicked
    def refs_on(self, v):
        """[(place, reference)] on this page, one place for every line"""
        P, R, out = self.paper, self.paper.refs(), []; have = {i for i in v.areas if i in R}
        if not have: return []
        texts = {s["id"]: pages.plain(s["parts"]) for s in match.sentences(self.content)} if v is self.right else {}
        for i, L in match.owned(v, have).items():
            text = texts.get(i, "") if v is self.right else P.by[i]["text"]; where = match.aligned(L, text); at = 0
            signs = 0; year = lambda r: r.mark if isinstance(r, refer.Dated) else r.short and r.short[0] + r.short[1]
            for a, b, r in R[i]:
                if v is self.right:  # in a translation the reference stands as it is printed, but elsewhere in the sentence; at the turn of a page only a part of it
                    m = re.compile(r"\s*".join(map(re.escape, r.text.split()))).search(text, at)
                    if m: a, b = m.span(); at = b
                    elif y := year(r):  # "ベック（2016、116頁）": its year, if no other book of that year is named there
                        L = list(re.finditer(rf"(?<!\d){re.escape(y)}(?![\da-z]|\s?年(?!\s?[）)、,；;]))", text)); mine_ = [x for *_, x in R[i] if year(x) == y]; k = next(k for k, x in enumerate(mine_) if x is r)
                        if any(x.found is not r.found for x in mine_) or k >= len(L): continue
                        a, b = L[k].span()
                    elif isinstance(r, refer.Sign):
                        m = re.compile(rf"(?<![A-Za-z]){re.escape(r.sign)}(?![A-Za-z\d])").search(text, signs)
                        if not m: continue
                        a, b = m.span(); signs = b
                    else:
                        m = difflib.SequenceMatcher(None, text, r.text, autojunk=False).find_longest_match()
                        if m.size < max(12, len(r.text) / 3): continue
                        a, b = m.a, m.a + m.size
                rows = match.lines((where[k][3], where[k][1]) for k in range(a, b) if k in where)
                out += [(QRectF(q[0], q[1] - 1, q[2] - q[0], q[3] - q[1] + 2), r) for q in rows.values()]
        return out
    def key_of(self, r):
        if r is None or not r.found: return None
        if r not in self.keys: k = self.works.get("same", r); self.keys[r] = k if k and self.item(k) else refer.shelf(r, self.shelf.items)
        return self.keys[r]
    def item(self, key): return next((i for i in self.shelf.items if i["key"] == key), None)
    def original(self, r):
        """The original of this translation, as the reader has said"""
        k = self.works.get("original", r); return k if k and k != self.key_of(r) and self.item(k) else None
    def maybe(self, r):
        """What this book may be, as long as nothing is known"""
        if not r or not r.found or self.key_of(r) or self.original(r): return []
        if (r, 0) not in self.keys: self.keys[r, 0] = refer.choices(r, self.shelf.items)
        return self.keys[r, 0]
    def leads(self, r): return bool(r and r.found and (self.key_of(r) or self.original(r) or self.maybe(r)))
    def bind(self, what, r, key): self.works.put(what, r, key); self.keys.clear()
    def take(self, r, i): self.bind("original" if refer.translated(r, i) else "same", r, i["key"]); self.to_item(i["key"])
    def offer(self, m, r):
        for i in self.maybe(r): m.addAction((refer.called(i) + "　PDF" * (i["key"] in self.shelf.pdfs)).replace("&", "&&") + "？", lambda i=i: self.take(r, i))
    def to_item(self, key): QDesktopServices.openUrl(QUrl("zotero://select/library/items/" + key))
    def to_shelf(self, r):
        if k := self.key_of(r) or self.original(r): return self.to_item(k)
        m = QMenu(self); self.offer(m, r); m.exec(QCursor.pos())
    def to_page(self, pdf, n, page):
        if n: self.status.clear(); QDesktopServices.openUrl(QUrl(f"zotero://open-pdf/library/items/{pdf}?page={n}"))
        else: self.status.setText(f"{page}ページが見つかりません")
    def quoted(self, key):
        """[(page, words)]: what this paper quotes from the book, with the page it gives. It shows how the pages of that PDF are counted."""
        P, out = self.paper, []
        for s in P.doc["sentences"]:
            if s["kind"] == "note": continue
            for l in s["links"]:
                R = [r for x in P.notes.get(P.goal(l), []) for _, _, r in P.refs().get(x["id"], [])]
                if len(R) == 1 and self.key_of(R[0]) == key and len(p := refer.cited(R[0])) == 1 and p[0].isdigit(): out += [(int(p[0]), q[1:-1]) for q in re.findall(r"»[^»«]{25,}«|“[^“”]{25,}”|„[^„“”]{25,}[“”]", s["text"])]
        return out
    def ref_menu(self, m, v, pos, s):
        """pos: None if a key opened the menu. The reference under the mouse; or the only one in the note, or in the note whose number is under the mouse"""
        P = self.paper; r = v.ref(pos)[0] if pos else None; n = P.by.get(v.spot(pos)) if pos else None; n = n if n and n["kind"] == "note" else s
        if not r and n and n["kind"] == "note": R = [r for x in P.notes[n["par"]] for _, _, r in P.refs().get(x["id"], [])]; r = R[0] if len(R) == 1 else None
        if not r or not r.found: return
        k = self.key_of(r)
        for p in refer.cited(r) if k in self.shelf.pdfs else (): m.addAction(f"Zoteroで{p}ページを開く", lambda p=p: self.shelf.page(k, p, self.quoted(k)))
        if o := self.original(r): m.addAction("原著：" + refer.called(self.item(o)).replace("&", "&&"), lambda: self.to_item(o))
        self.offer(m, r)
        m.addAction("書誌をコピー", lambda: QApplication.clipboard().setText(r.found.book()))
        if L := self.citing.of(r): self.citers(m.addMenu("引いている論文"), L)
        if self.shelf.items: m.addAction("原著を指定…", lambda: work.Original(self, r).exec())
        if k and k == self.works.get("same", r): m.addAction("文献の指定を外す", lambda: self.bind("same", r, None))
        m.addSeparator()
    def tell(self, v, x):
        """What appears where the mouse rests: on the number of a note the note, on a reference the book in full. x: a sentence or a refer.Ref"""
        P = self.paper; wide = QFontMetrics(QToolTip.font()).horizontalAdvance; line = lambda t: f'<table width="{min(560, wide(t) + 14)}"><tr><td>{html.escape(t)}</td></tr></table>'; bare = lambda t: "".join(t.split())
        if isinstance(x, refer.Ref):
            b = x.found and x.found.book(); o = self.original(x) if b else None
            return (line(b) if b and bare(b) not in bare(x.text) else "") + (line("原著：" + refer.called(self.item(o))) if o else "")
        s = P.by.get(x)
        if not s or s["kind"] != "note": return ""
        N = P.notes[s["par"]]; t = " ".join(y["text"] if v is self.left else P.said(y) for y in N); books = [r.found.book() for y in N for _, _, r in P.refs().get(y["id"], []) if r.found and r.back and (not r.title or isinstance(r, refer.Sign))]
        return line(t[:900] + "…" * (len(t) > 900)) + "".join(map(line, dict.fromkeys(books)))
