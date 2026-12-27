"""Where a word is used: in the paper that is open, or in all that are at hand. The text of the others is read once and kept as long as the window is open."""
import collections, json, os, re, time
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QTextBrowser, QVBoxLayout
import keep, night, pages, papers

bare = lambda t: keep.fold(t).replace("ß", "ss").lower()
ENDS = "ern sen ies ens en em er es ns se e n s y".split()
def core(word):
    """What every form of the word has in common, so that most sentences need not be looked at closely"""
    w = bare(word.split()[0]); return min([w] + [w[:-len(e)] for e in ENDS if w.endswith(e) and len(w) - len(e) > 2], key=len)
def near(word, sentences): k = core(word); return [s for s in sentences if k in bare(s["text"])]

def base(word, sentences, lang):
    """-> the word as it is listed, "" if it is none; its own forms here"""
    try: f = keep.look(word, near(word, sentences) if word.split() else [], lang)
    except ValueError: return "", set()
    return f["word"], {w for w, _ in f["forms"]}
def places(word, sentences, lang):
    """-> {sentence: [(from, to, form)]}, compounds too"""
    pat = keep.pattern([word], lang); stem = keep.fold(re.sub(r"(?:en|em|er|es|e)$", "", word) if len(word) > 6 else word).lower(); found = {}
    for s in near(word, sentences):
        L = [(a, b, s["text"][a:b]) for a, b in keep.find(s["text"], pat)]
        if " " not in word and len(stem) > 3: L += [(m.start(), m.end(), m[0]) for m in re.finditer(r"[^\W\d_]+(?:-[^\W\d_]+)*", s["text"]) if stem in keep.fold(m[0]).lower() and m[0][0].isupper() == word[0].isupper() and not any(a < m.end() and m.start() < b for a, b, _ in L)]
        if L: found[s["id"]] = sorted(L)
    return found
def forms(found, own):
    """[(form, how often)], the compounds after the word itself"""
    n = collections.Counter(x[2] for L in found for x in L); return sorted(n.items(), key=lambda x: (x[0] not in own, -x[1], x[0]))
def uses(P, word):
    """-> the word as it is listed, its forms, {sentence: [(from, to, form)]}"""
    word, own = base(word, P.doc["sentences"], P.store.lang); found = places(word, P.doc["sentences"], P.store.lang) if word else {}; return word, forms(found.values(), own), found

class Uses(QDialog):
    """Every sentence with this word: page, original, translation. It stays open while one reads; a line leads to its sentence.
    For all papers the number for each comes first; its sentences are set out when its name is clicked."""
    def __init__(self, window):
        super().__init__(window); self.w = window; self.setWindowTitle("用例検索"); self.resize(900, 620); box = QVBoxLayout(self); self.word, self.own, self.only, self.rows, self.first, self.shown = "", set(), None, [], None, 0
        self.texts, self.papers, self.found, self.unfolded, self.waiting = {}, {}, {}, set(), []; self.step = QTimer(self, interval=0, timeout=self.next)  # texts: {paper: (stamp, sentences, language, who, title)}; papers: those whose sentences are set out
        self.line = QLineEdit(); self.line.setPlaceholderText("原語"); self.line.returnPressed.connect(lambda: self.ask(self.line.text())); self.forms = QLabel(); self.forms.setWordWrap(True); self.forms.linkActivated.connect(self.narrow)
        self.scope = QComboBox(); self.scope.addItems(["この論文", "すべての論文"]); self.scope.setAccessibleName("範囲"); self.scope.setCurrentIndex(int(bool(window.places.get("uses_all")))); self.scope.activated.connect(self.widen)
        self.list = QTextBrowser(); self.list.setOpenLinks(False); self.list.anchorClicked.connect(lambda u: self.follow(u.toString())); f = self.list.font(); f.setFamilies(["Palatino Linotype", "Noto Serif JP", "Yu Mincho"]); f.setPointSize(11); self.list.setFont(f)
        top = QHBoxLayout(); top.addWidget(self.line, 1); top.addWidget(self.scope); box.addLayout(top); box.addWidget(self.forms); box.addWidget(self.list)
    wide = property(lambda self: self.scope.currentIndex() == 1)
    def ask(self, word):
        if word.strip() or not self.word: self.word, self.only = word.strip(), None
        self.search(); self.line.setFocus() if not self.word else self.list.setFocus()
    def widen(self, k): self.w.places["uses_all"] = bool(k); self.w.save.start(); self.only = None; self.search()
    def narrow(self, form): self.only = form or None; self.show_list(True)
    def fill(self):
        """The paper that is open is another one, or was read anew"""
        if self.wide: self.found.pop(self.w.paper.name, None); self.word and self.take(self.w.paper.name); self.show_list()
        else: self.search(False)
    def hideEvent(self, e): self.step.stop(); self.papers.clear(); super().hideEvent(e)
    def showEvent(self, e): super().showEvent(e); self.waiting and self.step.start()
    def search(self, top=True):
        P = self.w.paper; self.step.stop(); self.found, self.own, self.waiting, self.first = {}, set(), [], P.name; self.unfolded = set()
        if self.word:
            word, self.own, L = *base(self.word, P.doc["sentences"], P.store.lang), []; self.found[P.name] = L = places(word, P.doc["sentences"], P.store.lang) if word else {}
            if word: self.word = word; self.line.setText(word)
            if self.wide and word: away = self.w.places.get("away", []); self.waiting = [n for n in pages.names() if n != P.name and n not in away]; self.step.start()
        self.show_list(top)
    def next(self):
        """One paper after the other, so that the window never stands still for long"""
        if self.waiting and time.monotonic() - self.shown < .4:
            n = self.waiting[0]; f = self.stale(n)
            if f: return self.read(n, f)
            self.waiting.pop(0); return self.take(n)
        if not self.waiting:
            self.step.stop()
            if len(L := [n for n, f in self.found.items() if f]) == 1: self.unfolded = {*L}
        self.show_list()
    def text(self, n):
        P = self.w.paper
        if n == P.name: return P.doc["sentences"], P.store.lang
        if f := self.stale(n): self.read(n, f)
        return self.texts[n][1:]
    def stale(self, n):
        """The file of a paper that has to be read, or None"""
        f = os.path.join(pages.READER, "data", n, "doc.json"); return f if os.path.exists(f) and self.texts.get(n, (0,))[0] != os.stat(f).st_mtime_ns else None
    def read(self, n, f):
        t = os.stat(f).st_mtime_ns
        try:
            with open(f, encoding="utf-8") as x: doc = json.load(x)
            self.texts[n] = t, [dict(id=s["id"], text=s["text"]) for s in doc["sentences"]], doc["language"] or "de"
        except (OSError, ValueError, KeyError): self.texts[n] = t, [], "de"  # broken, or being written at this moment
    def take(self, n):
        try: S, lang = self.text(n)
        except (OSError, ValueError, KeyError): return  # being written at this moment
        if n not in self.found and not self.own: self.own = base(self.word, S, lang)[1]
        self.found[n] = places(self.word, S, lang)
    def paper(self, n):
        if n == self.w.paper.name: return self.w.paper
        P = self.papers.get(n)
        if not P or P.now() != P.stamp: P = self.papers[n] = pages.Paper(n)
        P.store.sync(); P.pattern = P.store.pattern(); return P
    def follow(self, link):
        """To a sentence, which may stand in another paper; or the sentences of a paper are set out or put away"""
        n, _, i = link.rpartition("#")
        if link.startswith("+"): self.unfolded ^= {link[1:]}; return self.show_list()
        if not n or n == self.w.paper.name: return self.w.show_sentence(i)
        s = self.paper(n).by.get(i)
        if s: self.w.visit(n, [(i, s["pages"][0])]); self.w.hits.clear(); self.w.said.clear()
    def table(self, n, F):
        """The sentences of one paper"""
        P, out = self.paper(n), []; esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;"); to = f"{n}#" if self.wide else ""
        for i, L in F.items():
            if i not in P.by: continue
            s = P.by[i]; t, k, line = s["text"], 0, ""
            for a, b, form in L:
                if self.only in (None, form): line += esc(t[k:a]) + f"<b><u>{esc(t[a:b])}</u></b>"; k = b
            state, parts = P.shown(s); page = P.label(s["pages"][0]) if len(s["pages"]) == 1 else P.labels(s); self.rows.append(to + i)
            cell = lambda x, w: f'<td width="{w}%"><a href="{to}{i}" style="color:{night.ink()}; text-decoration:none">{x}</a></td>'
            out.append("<tr>" + cell(page + ("<br>" + "注" if s["kind"] == "note" else ""), 8) + cell(line + esc(t[k:]), 46) + cell("" if state in ("raw", "ref") else esc(pages.plain(parts)) + (f"<sup>{'私訳'}</sup>" if state == "mine" else ""), 46) + "</tr>")
        return '<table width="100%" cellpadding="6" cellspacing="0" border="0">' + "".join(out) + "</table>"
    def show_list(self, top=False):
        esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;"); self.rows, out = [], []; F = {n: {i: L for i, L in f.items() if not self.only or any(x[2] == self.only for x in L)} for n, f in self.found.items()}; F = {n: f for n, f in F.items() if f}
        for n in sorted(F, key=lambda n: (n != self.first, -len(F[n]), n)):
            if self.wide:
                try: x = papers.about(n, self.w.places)
                except (OSError, ValueError, KeyError): continue
                out.append(f'<p style="margin-top:8px; margin-bottom:2px"><a href="+{n}" style="color:{night.ink()}; text-decoration:none">{"▾" if n in self.unfolded else "▸"} <b>{esc(x["who"])}</b>　{esc(x["title"][:60] + "…" * (len(x["title"]) > 60))}　{len(F[n])}文</a></p>')
            if not self.wide or n in self.unfolded:
                try: out.append(self.table(n, F[n]))
                except (OSError, ValueError, KeyError): pass
        link = lambda f, n: f"<b>{f}</b> {n}" if f == self.only else f'<a href="{f}">{f}</a> {n}'; all_ = forms([L for f in self.found.values() for L in f.values()], self.own); total = sum(map(len, F.values())); some = all_ if not self.wide or self.only else all_[:24]
        self.shown = time.monotonic(); self.forms.setText((f"{len(F)}論文　" if self.wide else "") + f"{total}文" + "　" + "　".join(link(f, n) for f, n in some) + ("　…" if len(some) < len(all_) else "") + (f'　<a href="">{"すべて"}</a>' if self.only else "") if self.word else "")
        b = self.list.verticalScrollBar(); at = 0 if top else b.value(); self.list.setHtml("".join(out)); b.setValue(at)
