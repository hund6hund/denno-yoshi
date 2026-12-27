"""The search as the index of a book: what is typed becomes an entry with its pages, and the reader sees the whole before going anywhere.
The word itself in all its forms comes first; compounds are only counted until they are asked for. Words that are merely related (verstehen beside Verständigung) are left out.
What is no word yet ("repräsent") gives the words it is in, to choose from. Japanese is looked for in the translations."""
import collections, re
from bisect import bisect_right
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QDockWidget, QTextBrowser, QToolTip
import keep, night, uses

WORD, KANA = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*"), re.compile(r"[ぁ-んァ-ヶ一-龥]")
MANY = 60  # so many places are not read as a row of numbers: they are put under the parts of the paper
esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")
short = lambda t: t if len(t) < 31 else t[:29].rstrip() + "…"

class Texts:
    """The letters of a paper as they are compared; made once for each reading of it"""
    def __init__(self, P): self.doc, self.L = P.doc, [(s, uses.bare(s["text"])) for s in P.doc["sentences"]]
    def near(self, k): return [s for s, t in self.L if k in t]

class Entry:
    """word: as it is listed; hits: [(sentence, from, to)]; more: {compound: hits}; words: [(word, how often)] to choose from; ja: the places are in the translation"""
    def __init__(self, word, hits=(), more=None, words=(), ja=False): self.word, self.hits, self.more, self.words, self.ja = word, list(hits), more or {}, words, ja

def entry(P, T, q):
    q = " ".join(q.split())
    if not q: return Entry("")
    if KANA.search(q): return Entry(q, [(s, m.start(), m.end()) for s in P.doc["sentences"] for m in re.finditer(re.escape(q), P.said(s))], ja=True)
    k, lang = uses.bare(q), P.store.lang; S = T.near(k); word = ""
    if " " in q: m = next((m for s in S if (m := re.search(re.escape(q), s["text"], re.I))), None); word = m[0] if m else ""
    else:
        C = collections.Counter(w for s in S for w in WORD.findall(s["text"]) if k in uses.bare(w)); same = [w for w in C if uses.bare(w) == k]
        if same: word = max(same, key=C.get)
        elif C: return Entry(q, words=sorted(C.items(), key=lambda x: (not uses.bare(x[0]).startswith(k), uses.bare(x[0]))))
    if word:
        N = T.near(uses.core(word)); listed = uses.base(word, N, lang)[0] or word; N = T.near(uses.core(listed)) if listed != word else N; pat = keep.pattern([listed], lang); own, more = [], collections.defaultdict(list); whole = uses.bare(listed)
        for s in N:
            for a, b, w in uses.places(listed, [s], lang).get(s["id"], []):
                if pat.fullmatch(keep.fold(w)): own.append((s, a, b))
                elif whole in uses.bare(w) and len(w) > len(listed) + 2 if lang == "de" else whole in uses.bare(w).split("-"): more[w].append((s, a, b))
        for w in sorted(more, key=len):  # Repräsentationsbegriffs belongs to Repräsentationsbegriff
            L = [x for x in more if len(w) < len(x) < len(w) + 4 and x.startswith(w[:-1])] if w in more else []
            if L: p = keep.pattern([w], lang); [more[w].extend(more.pop(x)) for x in L if p.fullmatch(keep.fold(x))]; more[w].sort(key=lambda h: (P.at[h[0]["id"]], h[1]))
        if own: return Entry(listed, own, dict(sorted(more.items(), key=lambda x: (-len(x[1]), x[0]))))
    return Entry(q, [(s, m.start(), m.end()) for s in S for m in re.finditer(re.escape(q), s["text"], re.I)])  # letters of any kind

def page(P, s, a, n):
    """On which page of the sentence the letter a of n stands"""
    return next((p for p, (_, b) in P.shares(s).items() if a / max(1, n) < b), s["pages"][-1]) if len(s["pages"]) > 1 else s["pages"][0]
def name(P, n): return P.doc["pages"][n - 1]["label"] or P.sheet(n, f"{n}" if P.epub else None)
def rows(P, hits, ja=False):
    """[(text, bold, [numbers of the hits])]: 7, 10–12, 36 注. Pages that follow one another are one; what stands in a note is said"""
    G = []
    for k, (s, a, _) in enumerate(hits):
        n, note = page(P, s, a, len(P.said(s)) if ja else len(s["text"])), s["kind"] == "note"; G.append((note, n, s["kind"] == "heading", k))
    out = []
    for note, n, head, k in sorted(G, key=lambda x: (x[1], x[0])):
        last = next((g for g in reversed(out) if g[0] == note), None)
        if last and (n == last[2] or n == last[2] + 1 and bool(P.doc["pages"][n - 1]["label"]) == bool(P.doc["pages"][last[2] - 1]["label"])): last[2] = n; last[3] |= head; last[4].append(k)
        else: out.append([note, n, n, head, [k]])
    text = lambda a, b: name(P, a) + ("" if a == b else "–" + (P.doc["pages"][b - 1]["label"] or str(b)))
    return [(text(a, b) + "\u2060注" * note, head, L) for note, a, b, head, L in out]

def parts(P):
    """[(first sentence, title)]: the parts the places are put under, as fine as they still can be taken in at a glance"""
    C = [e for e in P.contents() if e["id"] in P.at]; n = collections.Counter(e["level"] for e in C); level = max((l for l in n if 2 < sum(n[k] for k in n if k <= l) <= 40), default=min((l for l in n if n[l] > 2), default=None))
    return [(P.at[e["id"]], e["text"]) for e in C if level and e["level"] <= level]

class Index(QDockWidget):
    def __init__(self, window):
        super().__init__("検索", window); self.w, self.of, self.q, self.texts = window, Entry(""), None, None; self.open, self.unfolded, self.lists = None, set(), {}
        self.list = QTextBrowser(); self.list.setOpenLinks(False); self.list.anchorClicked.connect(lambda u: self.follow(u.toString())); self.list.highlighted.connect(lambda u: self.tell(u.toString())); f = self.list.font(); f.setFamilies(["Palatino Linotype", "Noto Serif JP", "Yu Mincho"]); f.setPointSize(11); self.list.setFont(f); self.list.setMinimumWidth(300); self.setWidget(self.list)
        self.soon = QTimer(self, singleShot=True, interval=400, timeout=lambda: self.ask(self.w.find.text()))
    def enter(self):
        """Enter: the index. Once more: from place to place"""
        q = " ".join(self.w.find.text().split())
        if q and (q != self.q or not self.isVisible()): self.show(); self.raise_(); self.ask(q)
        else: self.w.seek(1)
    def typed(self):
        """What is being typed is looked for when the hand rests, if the index is open"""
        if self.isVisible(): self.soon.start()
    def ask(self, q):
        self.soon.stop(); P = self.w.paper
        if not self.texts or self.texts.doc is not P.doc: self.texts = Texts(P)
        with P.store.still(): self.of = entry(P, self.texts, q)
        self.q, self.open, self.unfolded = " ".join(q.split()), None, set(); self.w.hits.clear(); self.w.said.clear(); self.q and self.mark(self.of.hits or [(s, 0, 0) for s in self.texts.near(uses.bare(self.q))] * bool(self.of.words)); self.fill_list(True)
    def fill(self):
        """Another paper, or the same read anew"""
        self.texts = None
        if self.isVisible() and self.q: hits, hit, said = self.w.hits, self.w.hit, self.w.said.text(); self.ask(self.q); (hits and all(i in self.w.paper.by for i in hits)) and (setattr(self.w, "hits", hits), setattr(self.w, "hit", hit), self.w.said.setText(said))
        elif self.q: self.q = None
    def mark(self, hits, k=None):
        """What F3 goes through"""
        self.w.hits, self.w.hit = list(dict.fromkeys(s["id"] for s, _, _ in hits)), -1
        if k is not None: self.w.hit = self.w.hits.index(hits[k][0]["id"]); self.w.said.setText(f" {self.w.hit + 1} / {len(self.w.hits)}")
        elif not hits: self.w.said.setText(" 0")
    def context(self, s, a, b, wide=45):
        """The words before and after"""
        t = self.w.paper.said(s) if self.of.ja else s["text"]; x, y = max(0, a - (wide if not self.of.ja else wide // 2)), min(len(t), b + (wide if not self.of.ja else wide // 2))
        if not self.of.ja:
            while 0 < x < a and t[x - 1] != " ": x += 1
            while b < y < len(t) and t[y] != " ": y -= 1
        return "…" * (x > 0) + esc(t[x:a]) + f"<b>{esc(t[a:b])}</b>" + esc(t[b:y]).rstrip() + "…" * (y < len(t))
    def numbers(self, key, hits, L=None):
        """A row of pages, each a link; the places on the one that was chosen stand below it"""
        P, out = self.w.paper, []; R = L if L is not None else rows(P, hits, self.of.ja); self.lists[key] = hits, R; a = lambda to, t: f'<a href="{to}" style="color:{night.ink()}; text-decoration:none">{t}</a>'
        text = ", ".join(a(f"p{key}:{j}", f"<b>{t}</b>" if bold else f"<u>{t}</u>" if self.open == (key, j) else t) for j, (t, bold, _) in enumerate(R)); more = ""
        if self.open and self.open[0] == key and self.open[1] < len(R):
            t, _, K = R[self.open[1]]; more = "".join(f'<p style="margin-left:16px; margin-top:3px; margin-bottom:3px">' + a(f"h{key}:{k}", f'<span style="font-size:10pt">{name(P, page(P, hits[k][0], hits[k][1], len(P.said(hits[k][0])) if self.of.ja else len(hits[k][0]["text"])))}　{self.context(*hits[k])}</span>') + "</p>" for k in K)
        return f'<p style="margin-left:12px; margin-top:2px; margin-bottom:4px">{text}</p>{more}'
    def places(self, key, hits):
        """All pages, or under the parts of the paper where they are too many"""
        P = self.w.paper; R = rows(P, hits, self.of.ja); C = parts(P) if len(R) > MANY else []
        if not C: return self.numbers(key, hits, R)
        G, at = collections.defaultdict(list), [k for k, _ in C]; out = []
        for h in hits: G[bisect_right(at, P.at[h[0]["id"]]) - 1].append(h)
        for g in sorted(G):
            x = f"{key}.{g}"; out.append(f'<p style="margin-left:12px; margin-top:2px; margin-bottom:2px">' + self.fold(x, esc(short(C[g][1]) if g >= 0 else "（冒頭）"), len(G[g])) + "</p>")
            if x in self.unfolded: out.append(self.numbers(x, G[g]))
        return "".join(out)
    def fold(self, x, t, n): return f'<a href="+{x}" style="color:{night.ink()}; text-decoration:none">{"▾" if x in self.unfolded else "▸"} {t}　{n}</a>'
    def fill_list(self, top=False):
        E, out = self.of, []; self.lists = {}
        if E.words:
            shown = E.words[:300]; out = [f'<p style="margin-top:2px; margin-bottom:2px"><a href="w{esc(w)}" style="color:{night.ink()}; text-decoration:none">{esc(w)}</a>　{n}</p>' for w, n in shown] + ["<p>…</p>"] * (len(shown) < len(E.words))
        elif E.word:
            out.append(f'<p style="margin-bottom:4px"><b>{esc(E.word)}</b>　{len(E.hits)}' + ("　　" + self.fold("m", "複合語", sum(map(len, E.more.values()))) if E.more else "") + "</p>")  # beside the word, where it is seen however long the list is
            if "m" in self.unfolded:
                for k, (w, H) in enumerate(E.more.items(), 1): out.append(f'<p style="margin-left:12px; margin-top:2px; margin-bottom:0px">{self.fold(f"c{k}", esc(w), len(H))}</p>' + (self.places(str(k), H) if f"c{k}" in self.unfolded else ""))
                out.append('<p style="font-size:4pt">&nbsp;</p>')
            if E.hits: out.append(self.places("0", E.hits))
        b = self.list.verticalScrollBar(); at = 0 if top else b.value(); self.list.setHtml("".join(out)); b.setValue(at)
    def read_link(self, u):
        key, _, j = u[1:].rpartition(":"); return key, int(j), *self.lists[key]
    def tell(self, u):
        """The words around, before one goes there"""
        if u[:1] != "p" or u[1:].rpartition(":")[0] not in self.lists: return QToolTip.hideText()
        key, j, hits, R = self.read_link(u); K = R[j][2]; QToolTip.showText(QCursor.pos(), "".join(f'<p style="margin:3px">{self.context(*hits[k], 60)}</p>' for k in K[:6]) + ("<p>…</p>" if len(K) > 6 else ""), self.list)
    def follow(self, u):
        what = u[:1]
        if what == "+": self.unfolded ^= {u[1:]}; return self.fill_list()
        if what == "w": self.w.find.setText(u[1:]); return self.ask(u[1:])
        key, j, hits, R = self.read_link(u); QToolTip.hideText()
        if what == "p":
            if self.open == (key, j) and len(R[j][2]) > 1: self.open = None; return self.fill_list()  # put away again
            self.open = key, j; k = R[j][2][0]; self.fill_list()
        else: k = j
        every = self.of.hits if key.split(".")[0] == "0" else list(self.of.more.values())[int(key.split(".")[0]) - 1]; self.mark(every, next(i for i, h in enumerate(every) if h is hits[k])); self.w.show_sentence(hits[k][0]["id"])
