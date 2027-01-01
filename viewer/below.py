"""Under the pages: what they cannot show of the marked sentence, and where it is written anew"""
import html, re
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QApplication, QMenu, QPlainTextEdit, QVBoxLayout, QWidget
import menus, pages, pencil, work, zot

class Line(QPlainTextEdit):
    """One sentence is written here, so Enter means: done. (Enter that settles a Japanese conversion never arrives here.)"""
    done = Signal()
    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) : return None if e.isAutoRepeat() else self.done.emit()
        super().keyPressEvent(e)

class Below(QWidget):
    """Under the pages: what they cannot show of the marked sentence, and the place to write one's own translation and to put the letters of the original right"""
    def __init__(self, window):
        super().__init__(); self.w, self.editing, self.id, self.wants = window, False, None, None; box = QVBoxLayout(self); box.setContentsMargins(menus.EDGE, 0, menus.EDGE, 0); box.setSpacing(4); self.text, self.source, self.area, self.raw, self.texts = pencil.Text(window), Line(), Line(), {(n, i): t for n, L in window.places.get("typed_source", {}).items() for i, t in L.items()}, {}; [x.done.connect(self.save) for x in (self.source, self.area)]; self.text.setOpenLinks(False); self.text.setAccessibleName("選んだ文"); self.text.anchorClicked.connect(lambda u: self.report(int(u.fragment()))); self.given = None; self.text.setContextMenuPolicy(Qt.CustomContextMenu); self.text.customContextMenuRequested.connect(self.show_menu)
        for x in (self.text, self.source, self.area): f = x.font(); f.setFamilies(["Palatino Linotype", "Noto Serif JP", "Yu Mincho"]); f.setPointSize(12); x.setFont(f); x.document().setDocumentMargin(10); box.addWidget(x)
        self.source.setContextMenuPolicy(Qt.CustomContextMenu); self.source.customContextMenuRequested.connect(lambda p: self.show_menu(p, self.source)); self.source.setAccessibleName("原文"); self.source.setPlaceholderText("原文"); self.area.setPlaceholderText("訳"); self.source.textChanged.connect(self.typed_source); [x.setTabChangesFocus(True) for x in (self.source, self.area)]
        self.area.setAccessibleName("訳"); self.area.textChanged.connect(self.typed); self.tools = QWidget(); h = work.row(*(b := [work.button("保存", self.save), work.button("", self.other), work.button("再翻訳", lambda: window.work.again([self.id])), work.button("逆翻訳", lambda: self.back(self.id)), work.button("キャンセル", self.drop), work.button("用語集に追加", lambda: window.add_term(window.paper.by[self.id], self.chosen(), ja=self.area.textCursor().selectedText().strip()))])); h.setContentsMargins(0, 0, 0, 6); self.tools.setLayout(h); box.addWidget(self.tools); self.keepb, self.otherb = b[0], b[1]; self.compare = b[3]
        a = QAction(self); a.setShortcut(QKeySequence("Ctrl+S")); a.setShortcutContext(Qt.WidgetWithChildrenShortcut); a.triggered.connect(self.save); self.addAction(a); self.keepb.setToolTip("Enter"); b[4].setToolTip("Esc")
    def chosen(self, at=None, v=None):
        """The words of the original that are chosen here, or the one under the mouse: [word] or []"""
        v = v or (self.source if self.editing else self.text); c = v.textCursor(); t = c.selectedText()
        if not t.strip() and at is not None:
            c = v.cursorForPosition(at); t = c.block().text(); k = c.positionInBlock(); r = v.cursorRect(c); k -= bool(k and at.x() < r.x())
            m = next((m for m in re.finditer(r"[^\W\d_]+(?:-[^\W\d_]+)*", t) if m.start() <= k < m.end()), None); t = m[0] if m else ""
        t = " ".join(re.sub(r"[\u2028\u2029]", " ", t).split()).strip(" .,;:!?»«„“”()"); return [t] if t and len(t) < 61 and self.id and t in self.w.paper.by[self.id]["text"] else []
    def show_menu(self, at, v=None):
        v = v or self.text; m = QMenu(self); words = self.chosen(at, v)
        if self.id: self.w.word_menu(m, self.w.paper.by[self.id], words, [w for w in self.w.paper.store.named(self.w.paper.by[self.id]["text"]) if words and w in words[0]])
        if v is self.source: m.addSeparator(); [m.addAction(t, f).setEnabled(on) for t, f, on in (("切り取り", v.cut, v.textCursor().hasSelection()), ("コピー", v.copy, v.textCursor().hasSelection()), ("貼り付け", v.paste, v.canPaste()))]
        elif v.textCursor().hasSelection(): m.addSeparator(); m.addAction("コピー", v.copy)
        if m.actions(): m.exec(v.viewport().mapToGlobal(at))
    def notes(self): return self.w.typed_.setdefault(self.w.paper.name, {})
    def remember(self):
        """Which sentence the text that is not saved belongs to; to be called before the paper is read anew or left"""
        P = self.w.paper
        for i in [*self.notes(), *(i for n, i in self.raw if n == P.name)]:
            if i in P.by: self.texts[P.name, i] = P.by[i]["text"]
    def follow(self):
        """Read anew, a sentence may have another id: what was typed goes with it. If the sentence is gone, it waits until it is there again."""
        P, notes = self.w.paper, self.notes(); now = {}
        for n, i in [k for k, t in self.raw.items() if k[0] == P.name and k[1] in P.by and t == P.by[k[1]]["text"]]: del self.raw[n, i]  # it was put right after all, and the window closed before that was seen
        for s in P.doc["sentences"]: now.setdefault(s["text"], []).append(s["id"])
        for i in {*notes, *(i for n, i in self.raw if n == P.name)}:
            t = self.texts.get((P.name, i)); L = now.get(t, [])
            if i in L or len(L) != 1 or L[0] in notes or (P.name, L[0]) in self.raw: continue
            if i in notes: notes[L[0]] = notes.pop(i)
            if (P.name, i) in self.raw: self.raw[P.name, L[0]] = self.raw.pop((P.name, i))
            self.texts[P.name, L[0]] = t
    def typed(self):
        if self.editing and not self.filling: self.notes()[self.id] = self.area.toPlainText(); self.w.save.start()
    def fill(self):
        P = self.w.paper; s = P.by[self.id]; state, parts = P.shown(s); t = self.notes().get(self.id)
        t = t if t is not None else "" if state in ("raw", "ref") else pages.plain(parts)
        self.filling = True
        if t != self.area.toPlainText(): self.area.setPlainText(t)
        t = self.raw.get((P.name, self.id), self.now(s))
        if t != self.source.toPlainText(): self.source.setPlainText(t)
        self.filling = False
    def typed_source(self):
        if not self.editing or self.filling: return
        P, t = self.w.paper, self.source.toPlainText(); self.raw[P.name, self.id] = t; self.w.save.start()
        if t == self.now(P.by[self.id]): del self.raw[P.name, self.id]
    def unsaved(self, s):
        """Something was typed for this sentence that is neither saved nor thrown away"""
        P = self.w.paper; state, parts = P.shown(s); t = self.notes().get(s["id"]); r = self.raw.get((P.name, s["id"]))
        return t is not None and t.strip() != ("" if state in ("raw", "ref") else pages.plain(parts).strip()) or r is not None and " ".join(r.split()) != " ".join(self.now(s).split())
    def now(self, s): return self.w.paper.coming.get(s["id"], s["text"])
    filling = False
    def edit(self, source=False): self.editing = True; self.source.setReadOnly(self.w.paper.epub); self.fill(); self.show_sentence(self.id); (self.source if source else self.area).setFocus()
    def report(self, k):
        """The translation with "という。" and the like added is put into the field, to be looked at and saved there. A second choice takes the place of the first."""
        P = self.w.paper; s = P.by[self.id]; now = self.area.toPlainText() if self.editing else self.notes().get(self.id); g = self.given
        if g and g[0] == self.id and now == g[2]: now = g[1]
        L = P.reports(s, now)
        if k not in L: return
        if not self.editing: self.w.edit(self.id)
        old, new = now or P.said(s), L[k][1]; self.given = self.id, old, new; c = self.area.textCursor(); c.select(c.SelectionType.Document); c.insertText(new); self.area.setFocus()
    def whose(self):
        """From the menu: "X によれば、", one of those who are named nearby"""
        P = self.w.paper; L = {k: t for k, (t, _) in P.reports(P.by[self.id]).items() if k > 1}
        if len(L) < 2: return [self.report(k) for k in L]
        m = QMenu(self); [m.addAction(t, lambda k=k: self.report(k)) for k, t in L.items()]; m.exec(self.w.right.mapToGlobal(self.w.right.rect().center()))
    def leave(self):
        self.editing = False; self.show_sentence(self.id)
        if self.w.isVisible(): self.w.right.setFocus()
    def drop(self): self.notes().pop(self.id, None); self.raw.pop((self.w.paper.name, self.id), None); self.w.save.start(); self.leave()
    def save(self):
        t = self.area.toPlainText().strip(); P = self.w.paper
        if not self.editing: return
        s = P.by[self.id]; new = " ".join(self.source.toPlainText().split())
        if new and new != " ".join(self.now(s).split()): return self.save_both(s, new, t)
        if not new and (P.name, self.id) in self.raw and P.mendable: return self.w.delete(s)
        if not t: return
        P.store.own(self.id, P.by[self.id]["text"], t); self.notes().pop(self.id, None); self.w.save.start(); self.leave(); self.w.look(); self.w.status.setText("保存しました")
    def save_both(self, s, new, t):
        """The letters go to the reading; a translation of one's own goes with the sentence as it will read then"""
        P, i = self.w.paper, self.id
        state, parts = P.shown(s)
        if t and t != ("" if state in ("raw", "ref") else pages.plain(parts)): P.store.own(i, s["text"], t)
        self.notes().pop(i, None); self.raw.pop((P.name, i), None); self.w.save.start(); m = P.store.of(i, P.pattern)["mine"]; self.w.mend.letters(s, new, dict(ja=m["ja"], use=m["use"]) if m and m["source"] == s["text"] else None); self.leave(); self.w.look(); self.w.renew(); self.w.status.setText("文字認識を直しています…")
    def other(self): P = self.w.paper; self.notes().pop(self.id, None); self.w.use(self.id, P.shown(P.by[self.id])[0] != "mine"); self.fill()
    def back(self, i):
        self.w.pick(i, False); P = self.w.paper
        if not P.store.of(i, P.pattern)["back"]: self.w.work.worker.back(P.store, i, P.by[i]["text"]); self.w.watch.start(400)
        self.wants = i; self.show_sentence(i)
    def show_sentence(self, i):
        """The original, if only the translation is on the page; all of a sentence cut by the turn of the page; notes printed elsewhere; what to look at in the translation"""
        P = self.w.paper; s = P.by.get(i); out = []
        if i != self.id: self.editing = False; self.wants = self.wants if self.wants == i else None
        self.id = i if s else None; self.editing = self.editing and bool(s)
        if s:
            esc = pages.esc; o = P.store.of(i, P.pattern); state = P.shown(s)[0]
            ja = lambda x: (lambda st, p: "" if st in ("raw", "ref") else esc(pages.plain(p)))(*P.shown(x)); small = lambda t: f'<p style="font-size:10pt">{esc(t)}</p>'
            whole = "".join(esc(p) if isinstance(p, str) else f"<i>{esc(p[0])}</i>" for p in P.original(s))
            if self.editing: pass  # it stands in its own field
            elif len(s["pages"]) > 1: out.append("".join(f"<p>{t}</p>" for t in (whole, ja(s)) if t))
            elif not self.w.facing: out.append(f"<p>{whole}</p>")
            if not self.editing and self.unsaved(s): out.append(small("未保存"))
            if self.wants == i:
                b = o["back"]; line = lambda l: "".join(f"<u><b>{esc(x[0])}</b></u>" if isinstance(x, (list, tuple)) else esc(x) for x in l)
                out.append(small("原文") + f"<p>{line(b['source'])}</p>" + small("逆翻訳") + f"<p>{line(b['text'])}</p>" if b else small("逆翻訳中…"))
            out += [small("線（{colour}）".format(colour=zot.COLOURS.get(l["colour"], l["colour"])) + (f"　{l['memo']}" if l["memo"] else "")) for l in self.w.lines.on.get(i, []) if l["memo"] or l["colour"] != "#ffd400"]
            out += [small("？：" + "、".join(q))] if (q := P.doubts(s)) else []; out += [small(t) for t in P.warn(s)]; out += [small("文字認識の自動修正：" + "、".join(q))] if (q := P.righted(s)) else []; out += [small("強調：" + "、".join(q))] if (q := P.unsaid(s)) else []; out += [small("書名：" + "、".join(q))] if (q := P.untitled(s)) else []; verb, told, he = P.marks(s)
            if verb:
                out.append(small("Konj. I（{verb}）".format(verb=verb) + ("" if told else "：訳抜け？")))
                if L := P.reports(s): out.append('<p style="font-size:10pt">' + "　".join(f'<a href="#{k}">{esc(t)}</a>' for k, (t, _) in L.items()) + "</p>")
                for name, x in P.holders(s): q = x["text"]; at = max(0, q.find(name) - 90); out.append(small("誰の説：{name}？".format(name=name) + ("" if x is s else f"〔{P.label(x['pages'][0])}〕 " + ("…" if at else "") + q[at:at + 200] + ("…" if at + 200 < len(q) else ""))))
            if q := P.second(s): out.append(small("Konj. II（{verb}）".format(verb="、".join(q))))
            if he: out.append(small("、".join(he[0]) + " → " + "、".join(he[1]) + "：人以外？"))
            if self.editing:
                d = o["draft"]
                if state == "mine" and P.fits(d, s): out.append(small("下訳") + f"<p>{esc(pages.plain(d['parts']))}</p>")
                if d and d["terms"]: out.append(small("用語集：" + "、".join(f"{a} → {b}" for a, b in d["terms"].items())))
                self.otherb.setVisible(bool(o["mine"])); self.otherb.setText("下訳に戻す" if state == "mine" else "私訳を使う"); self.compare.setVisible(state in ("draft", "mine"))
                if self.id not in self.notes() or (P.name, self.id) not in self.raw: self.fill()
            elif self.w.facing and s["kind"] != "note":
                for l in s["links"]:
                    N = P.notes.get(P.goal(l), [])
                    if N and not set(N[0]["pages"]) & set(s["pages"]): out.append(f"<p><b>{l['note']}</b>〔{P.label(N[0]['pages'][0])}〕 {esc(' '.join(x['text'] for x in N))}</p>" + "".join(f"<p>{ja(x)}</p>" for x in N if ja(x)))
        html = "".join(out); size = (html, self.editing)
        there = bool(out) or self.editing
        if size == getattr(self, "last", None) and self.isVisible() == there: return
        self.last = size; old = self.isVisible(); self.text.setHtml(html); self.text.setVisible(bool(out)); [x.setVisible(self.editing) for x in (self.source, self.area, self.tools)]; self.setVisible(there); a = self.w.all
        if there:
            self.text.document().setTextWidth(a.width() - 24); h = min(round(self.text.document().size().height()) + 8, a.height() // 3) if out else 0
            if self.editing: m = self.source.fontMetrics(); k = min(round(m.boundingRect(0, 0, max(200, a.width() - 60), 10 ** 6, Qt.TextWordWrap, s["text"]).height() / m.lineSpacing()) + 0, 5); f = max(1, k) * m.lineSpacing() + 28; self.source.setFixedHeight(f); h += f + 154
            a.setSizes([a.height() - h, h])
        if there != old and i: QApplication.processEvents(); self.w.right.bring(i)
