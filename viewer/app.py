"""The reader in its own window: the PDF on the left, its translation set by Typst on the right.  app.py [paper] [page]
Papers and translations are kept in ../reader/data. places.json: where each paper was left, and what was typed but not saved."""
import ctypes, gc, os, sys, threading, time
import pymupdf
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QDockWidget, QHeaderView, QInputDialog, QLabel, QMainWindow, QMenu, QMessageBox, QPushButton, QSplitter, QTreeWidget, QTreeWidgetItem
import pages  # knows where the reader is
import ahead, anew, backup, behind, below, citing, disk, door, found, guide, index, ink, keep, library, match, mend, menus, names, night, paint, papers, pencil, placed, refer, refs, translate, typeset, words, work, zot
from sheet import Sheet, read_letters
HERE = os.path.dirname(os.path.abspath(__file__)); PLACES = pages.where.PLACES
QApplication.setStyle("windowsvista")  # the plain look of Windows, nothing of our own on it; "windows11" fills a pressed button with the accent colour
WIDEST = 1.75  # the translation alone is not blown up to the whole width of a large window

class NoPaper(Exception): """None of the papers can be opened; the text is for the reader"""

class Now:
    """All that belongs to the paper on the screen. Another paper is another Now, so nothing of the one before can stay behind."""
    def __init__(self, paper=None, pdf=None):
        self.placed = placed.Placed(paper.folder, paper.pdf) if paper else None; self.pdf, self.on, self.content, self.keys, self.heard, self.called = pdf, None, {}, {}, 0, ("", ""); self.read(paper)  # on: the marked sentence; content: what stands on the right; keys: books found in Zotero; heard: how much of what was translated is shown
    def read(self, paper): self.paper, self.prints, self.hits, self.hit, self.letters, self.sheets, self.marked, self.raw = paper, {}, [], -1, *(ahead.Kept(6) for _ in range(3)), ahead.Kept(2)
    # also when the same paper is read anew; prints: where the lines of a scan are printed; hits: what was searched for; of the last few pages: letters, sheets (of the PDF), marked (where the letters of its sentences stand), raw (the letters as the PDF says)
def held(name): return property(lambda w: getattr(w.now, name), lambda w, v: setattr(w.now, name, v))

class Window(refs.Refs, words.Words, QMainWindow):
    store = property(lambda self: self.paper.store)
    paper, pdf, on, content, keys, heard, called, prints, hits, hit = map(held, ("paper", "pdf", "on", "content", "keys", "heard", "called", "prints", "hits", "hit"))
    def __init__(self, name=None, n=None):
        super().__init__(); self.now = Now(); self.places = self.read_places(); night.set(bool(self.places.get("night"))) if night.on != bool(self.places.get("night")) else None; have = pages.names(); self.n = 1; self.watch = QTimer(self, interval=1500, timeout=lambda: self.look(True)); self.save = QTimer(self, singleShot=True, interval=1000, timeout=self.write_places); self.typed_ = self.places.setdefault("typed", {}); self.mend = mend.Mend(self); self.mend.said.connect(lambda t: self.status.setText(t)); self.mend.done.connect(self.mended); self.finder = found.Finder(self); self.pencil = pencil.Pencil(self); self.finder.said.connect(lambda t: self.status.setText(t)); self.letters = mend.Letters(self); self.letters.said.connect(lambda t: self.status.setText(t)); self.lines = zot.Lines(self); self.lines.printed = self.printed; self.lines.changed.connect(self.show_lines); self.lines.said.connect(lambda t: self.status.setText(t)); self.shelf = zot.Shelf(self); self.shelf.changed.connect(lambda: self.keys.clear()); self.shelf.found.connect(self.to_page); self.citing, self.were, self.fixed = citing.Citing(self), {}, []; self.others = QTimer(self, singleShot=True, interval=1000, timeout=self.citing.look); self.behind = behind.Behind(self); self.work = work.Work(self); self.work.said.connect(lambda t: self.status.setText(t))
        self.setters = {True: typeset.Setter("facing.typ"), False: typeset.Setter("page.typ")}; [x.ready.connect(self.arrived) for x in self.setters.values()]; self.near, self.anew, self.turns = ahead.Ahead(self), anew.Anew(self), 0; self.facing, self.k, self.whole, self.back, self.ahead, self.last, self.moving, self.reading, self.choosing = True, {True: 1.0, False: 1.0}, False, [], [], None, False, None, None
        self.left, self.right, self.below = Sheet(), Sheet(), below.Below(self); [x.setAcceptDrops(False) for v in (self.left, self.right) for x in (v, v.viewport())]; self.left.painter = paint.Painter(self); self.left.painter.drawn.connect(self.left.painted); self.left.letters_of = lambda page, fit: self.now.letters.get((page, fit), lambda: read_letters(page, fit, self.raw(page), self.now.placed)); self.pair, self.all = QSplitter(), QSplitter(Qt.Vertical); self.below.hide()
        for v in (self.left, self.right):
            self.pair.addWidget(v); v.picked.connect(self.pick); v.leap.connect(self.leap); v.find_spots = self.note_spots; v.find_refs, v.tell, v.leads = self.refs_on, self.tell, self.leads; v.shelf.connect(self.to_shelf); v.zoomed.connect(self.zoom); v.turn.connect(self.turn); v.opened.connect(lambda i, v=v: self.edit(i, bool(i) and v is self.left)); v.menu.connect(self.show_menu); v.verticalScrollBar().valueChanged.connect(lambda _: self.work.auto and self.work.settle.start()); v.used.connect(lambda v: setattr(self, "last", v))
        for a, b in ((self.left, self.right), (self.right, self.left)): a.verticalScrollBar().valueChanged.connect(lambda v, b=b: self.together(v, b))
        self.all.addWidget(self.pair); self.all.addWidget(self.below); self.all.setSizes([760, 160]); self.all.setCollapsible(0, False); self.setCentralWidget(self.all)
        self.toc = QTreeWidget(); self.toc.setHeaderHidden(True); self.toc.header().setStretchLastSection(False); self.toc.header().setSectionResizeMode(QHeaderView.ResizeToContents); self.toc.setAutoScroll(False); self.toc.setExpandsOnDoubleClick(False); self.dock = QDockWidget("目次", self); self.dock.setWidget(self.toc); self.addDockWidget(Qt.LeftDockWidgetArea, self.dock); self.dock.hide(); self.index = index.Index(self); self.addDockWidget(Qt.RightDockWidgetArea, self.index); self.index.hide(); self.toc.itemClicked.connect(self.to_part)
        self.bars = menus.Bars(self); self.wait = QTimer(self, singleShot=True, interval=60, timeout=self.refit); [v.wider.connect(self.wait.start) for v in (self.left, self.right)]; self.watch.start()
        self.status = QLabel(); self.statusBar().setContentsMargins(menus.EDGE, 0, menus.EDGE, 0); self.statusBar().addWidget(self.status, 1); self.halt = QPushButton("停止"); self.halt.clicked.connect(self.stop); self.plain = QLabel("斜体は読み取れません"); self.small = QLabel(); self.naming = QLabel("人名認識中…"); self.naming.setContentsMargins(0, 0, 12, 0); self.naming.hide(); self.statusBar().addPermanentWidget(self.naming); self.naming.hide(); self.statusBar().addPermanentWidget(self.small); self.statusBar().addPermanentWidget(self.plain); self.statusBar().addPermanentWidget(self.halt); self.halt.hide(); g, room = self.places.get("window"), QApplication.primaryScreen().availableSize(); self.resize(*(g if g and g[0] < room.width() - 20 else (1280, 940)))  # the size it takes when it is no longer maximized
        last = name if name in have else self.places.get("last"); last = last if last in have else have[0]; seen = self.places.get("papers", {})
        if not self.open(last, n):  # another one, so that the window is there at least
            why = self.status.text()
            if not any(self.open(x) for x in sorted(have, key=lambda x: -seen.get(x, {}).get("at", 0)) if x != last): [x.stop() for x in (self.watch, self.wait, self.save)]; raise NoPaper(why)
            self.status.setText(why)
    def together(self, v, other):
        """Both sides move; the shorter page stops at its end and does not hold the longer one back."""
        if self.facing and not self.moving: self.moving = True; other.verticalScrollBar().setValue(v); self.moving = False
    def paragraph(self, i):
        """The sentences of the text that are translated in one go with this one"""
        s = self.paper.by[i]; return [x["id"] for x in self.paper.paragraph(s)] if s["kind"] in ("body", "quote") else []
    # places
    def read_places(self):
        try: return translate.read(PLACES)
        except ValueError: disk.aside(PLACES)  # what was typed may still be found in it
        except OSError: pass
        return {}
    def note_place(self):
        if self.paper: self.places.setdefault("papers", {})[self.paper.name] = dict(page=self.n, label=self.paper.doc["pages"][self.n - 1]["label"] or self.paper.sheet(self.n, ""), top=self.right.top(), alone=not self.facing, at=round(time.time())); self.places["last"] = self.paper.name
    def write_places(self):
        self.note_place(); self.places["typed"] = self.typed_ = {k: v for k, v in self.typed_.items() if v}; self.places["typed_source"] = {}; [self.places["typed_source"].setdefault(n, {}).update({i: t}) for (n, i), t in [*(((os.path.basename(f), i), t) for f in {x["folder"] for x in (*self.mend.asked, *self.mend.held)} for i, t in self.mend.typed(f).items()), *self.below.raw.items()]]; self.places["window"] = [(r := self.normalGeometry() if self.isMaximized() else self.geometry()).width(), r.height()]
        translate.write(PLACES, self.places)
    def closeEvent(self, e):
        try: self.write_places()
        except OSError: pass  # the rest has to be closed all the same
        if self.behind.begin(): return e.ignore()
        self.near.stop(); self.near.helper.close(); self.hide(); self.finder.close(); self.pencil.close(); self.letters.close(); self.mend.close(not self.behind.off); super().closeEvent(e)
    def showEvent(self, e): self.behind.end(); super().showEvent(e)
    # the paper
    def open(self, name, n=None, keep=False):
        """keep: one can come back from there. -> False if it cannot be opened: the paper that is open stays"""
        try: paper = pages.Paper(name); pdf = pymupdf.open(paper.pdf)
        except (OSError, ValueError, KeyError, RuntimeError) as e: self.status.setText(("元のファイルが見つかりません" if paper.zotero.get("library") == 0 else "PDFがこのパソコンにありません。Zoteroで一度開いてから、もう一度試してください。") if isinstance(e, pymupdf.FileNotFoundError) else "この論文を開けませんでした（{why}）".format(why=type(e).__name__)); return False
        self.note_place(); self.work.stop(); self.paper and (self.below.leave(), self.below.remember()); self.mend.seen(paper); self.now = Now(paper, pdf); self.left.painter.open(paper.pdf, len(pdf)); self.below.follow(); fast = self.is_fast(); self.fast.setChecked(fast); self.work.use(translate.LIGHT if fast else translate.FULL); self.paper.small = self.places.get("small", True); self.lines.open(paper, pdf); self.works = refer.Works(os.path.join(pages.READER, "data", "works.json")); self.shelf.look(); self.others.start(); keep or (self.back.clear(), self.ahead.clear(), self.were.clear()); self.said.clear(); self.status.clear(); p = self.places.get("papers", {}).get(name, {})
        self.places["away"] = [x for x in self.places.get("away", []) if x != name]; self.called = papers.called(name, library.label(self.paper.folder), self.paper.doc["title"]); self.choice.setText(self.called[0] + "  ▾"); self.bars.suit(self.paper); self.bars.fit(); self.count.setMinimumWidth(self.count.fontMetrics().horizontalAdvance(f" {self.paper.sheet(self.paper.count)} / {self.paper.count} ") + 12); self.choice.setToolTip(self.called[1]); self.setWindowTitle(" ".join(self.called).strip() + " - " + pages.where.NAME); self.left.by_word = self.paper.doc["language"] != "ja"; self.fill_toc(); self.set_way(not p.get("alone")); self.go(n or p.get("page", 1)); self.right.setFocus()
        if not n and p.get("top"): self.right.hold(p["top"])
        self.work.resume(); self.mend.catch_up(self.paper.folder); self.finder.look(); [d.fill() for d in (self.reading, self.choosing) if d and d.isVisible()]; self.settle(); return True
    def settle(self):
        """Python goes through everything it holds now and then, and a whole book takes it a tenth of a second: what belongs to the paper is left out of that. What is left of the paper before is cleared away first."""
        gc.unfreeze(); gc.collect(); gc.freeze()
    def fill_toc(self):
        """The parts of the paper in the words of the original. When the paper is read anew, what was closed stays closed."""
        P = self.paper; self.plain.setVisible(P.doc.get("emphasis") == "none"); same = self.toc.property("paper") == P.name; at = self.toc.verticalScrollBar().value() * same
        shut = {i.text(0) for i in self.parts() if same and i.childCount() and not i.isExpanded()}; self.toc.clear(); self.toc.setProperty("paper", P.name); above = []
        for e in P.contents():
            del above[e["level"] - 1:]; n = P.doc["pages"][e["page"] - 1]["label"]; i = QTreeWidgetItem(above[-1] if above else self.toc, [f"{n}　{e['text']}" if n else e["text"]]); i.setData(0, Qt.UserRole, (e["id"], e["page"])); above.append(i)
        L = self.parts(); self.toc.setRootIsDecorated(any(i.childCount() for i in L)); [i.setExpanded(i.text(0) not in shut) for i in L]; self.toc.verticalScrollBar().setValue(at)
        if getattr(self, "uses", None) and self.uses.isVisible(): self.uses.fill()
        self.index.fill()
    def parts(self):
        """Every line of the table of contents, from top to bottom"""
        out, L = [], [self.toc.topLevelItem(k) for k in range(self.toc.topLevelItemCount())]
        while L: i = L.pop(0); out.append(i); L[:0] = [i.child(k) for k in range(i.childCount())]
        return out
    def to_part(self, i, _=0):
        s, n = i.data(0, Qt.UserRole); self.show_sentence(s) if s in self.paper.by else self.jump(n); self.right.setFocus()
    def look(self, aside=False, p=None):
        """What has been translated and corrected appears; the line being read stays where it is. aside: the page is set, and a changed paper read, while the window goes on, and appears then. p: the paper that was read"""
        try:
            what = None if p else self.paper.changed()
            if what == "reading" and aside: self.anew.begin()
            elif what == "reading": p = self.paper.fresh()
            elif what: self.paper.pattern, self.paper.stamp = self.paper.store.pattern(), self.paper.now()
            seq, new = self.paper.store.news(self.heard)
        except (OSError, ValueError, KeyError): return  # being written at this moment
        self.heard = seq; text = self.work.tell(); text = self.letters.text() or text; n = self.work.left(); self.halt.setVisible(bool(n) or self.letters.running); self.end.setEnabled(self.paper.doc["language"] != "ja" and not self.work.goal()); self.out.setEnabled(bool(self.paper.store.drafts or self.paper.store.mine))
        if text is not None: self.status.setText(text)
        if not n and not self.work.worker.down: self.watch.setInterval(1500)
        if p: p.small = self.paper.small; self.mend.seen(p); self.below.remember(); self.now.read(p); self.below.follow(); self.lines.read_again(p); self.work.resume()
        if p: self.fill_toc(); gc.freeze()
        here = {s["id"] for s in match.sentences(self.content)}
        if p or what == "words" or here & set(new) and not aside: self.again()
        elif here & set(new): self.renew()
        elif self.on in new: self.below.show_sentence(self.on)
        if new or p or what == "words": self.near.start()
    def renew(self):
        """There are new translations on the page: only the right-hand side changes"""
        c = self.content_of(self.n)
        if self.setter.has(c): self.arrived((self.turns, c))
        else: self.setter.ahead(c, (self.turns, c))
    @pages.still
    def arrived(self, x):
        turns, c = x
        if turns != self.turns: return  # another page by now, or this one was set anew
        at = self.right.top(); self.content = c; self.show_right(); self.fit(True); self.show_lines(False); self.show_small(); self.right.hold(at); self.right.mark(self.on); self.below.show_sentence(self.on)
    def again(self):
        at, on = self.right.top(), self.on if self.on in self.paper.by else None; self.set_pages(); self.right.hold(at); self.on = on
        for v in (self.left, self.right): v.mark(on)
        self.below.show_sentence(on)
    def words_changed(self): self.paper.pattern = self.paper.store.pattern(); self.paper.stamp = self.paper.now(); self.again()
    def set_small(self, on): self.places["small"] = self.paper.small = on; self.save.start(); self.again()
    def stop(self):
        if self.letters.running: return self.letters.stop()  # the translations are waiting for it anyway
        self.work.stop(); self.work.give_up(); self.selfrun.setChecked(False); self.work.set_auto(False); self.status.setText("停止しました"); self.halt.hide()
    def is_fast(self):
        """What was chosen for this paper; otherwise English goes to the small model, everything else to the large one"""
        n = self.paper.name; return n in self.places.get("fast", []) or n not in self.places.get("full", []) and self.paper.doc["language"] == "en"
    def set_fast(self, on):
        """The small model for this paper: three times as fast, for skimming. What the large one has translated stays, and it goes over the rest when it is chosen again."""
        for k, yes in (("fast", on), ("full", not on)): self.places[k] = [x for x in self.places.get(k, []) if x != self.paper.name] + [self.paper.name] * yes
        self.save.start(); self.work.use(translate.LIGHT if on else translate.FULL); self.work.resume()
    @pages.still
    def show_small(self):
        """Which model made the translation: of the sentence that is chosen, otherwise of the page"""
        P = self.paper; one = P.by.get(self.on); state = one and P.shown(one)[0]; L = [P.light(s) for s in ([one] if state == "draft" else P.on.get(self.n, [])) if P.shown(s)[0] == "draft"]; n = sum(L)
        self.small.setText("" if state == "mine" or not L else "PLaMo翻訳：2B" if n == len(L) else "PLaMo翻訳：8B" if not n else "PLaMo翻訳：8B {m}文・2B {n}文".format(m=len(L) - n, n=n))
    def translate_page(self):
        n = self.work.ask([s["id"] for s in self.paper.on.get(self.n, []) if self.paper.lacks(s, self.work.worker.engine)])
        if not n: self.status.setText("このページは翻訳済み")
    setter = property(lambda self: self.setters[self.facing])
    def raw(self, page): return self.now.raw.get(page, lambda: ink.letters(page))
    def sheet(self, n): return self.now.sheets.get(n, lambda: self.pdf[n - 1])
    def rects_on(self, n): return [q[1:] for s in self.paper.on.get(n, []) for q in s["rects"] if q[0] == n]
    def places_on(self, n): return {s["id"]: [q[1:] for q in s["rects"] if q[0] == n] for s in self.paper.on.get(n, [])}
    def content_of(self, n): r = self.sheet(n).rect; return self.paper.facing(n, (r.width, r.height)) if self.facing else self.paper.alone(n)
    def show_right(self): pdf, areas = self.setter.set(self.content); self.right.show_page(pymupdf.open("pdf", pdf)[0], areas)
    def set_pages(self):
        n = self.n; self.turns += 1
        with self.paper.store.still():
            if self.facing: self.left.show_page(self.sheet(n), self.places_on(n), self.printed(n))
            self.content = self.content_of(n); self.show_right(); self.fit(True); self.show_lines(False); self.pencil.start(); self.show_small()
    def letters_new(self, n):
        """Look up the letters of a page that is not shown yet -> whether they were not known"""
        key = self.sheet(n), self.printed(n); new = key not in self.now.letters; self.left.letters_of(*key); return new
    def picture_new(self, page):
        """Draw a page of the original that is not shown yet, as large as the one that is"""
        k = self.left.transform().m11() * self.left.devicePixelRatioF() * self.sheet(self.n).rect.width / page.rect.width; key = page, round(k, 5), night.on; new = key not in self.left.pictures
        if new and self.left.painter.able: self.left.painter.ask(key, k)
        elif new: self.left.pictures.put(key, paint.picture(page, k))
        return new
    def printed(self, n):
        """Where the lines of page n are really printed; None if the letters stand there already"""
        if n not in self.prints: page = self.sheet(n); self.prints[n] = self.now.placed.fit(page, lambda: self.raw(page), self.rects_on(n)) if page.get_images() else None
        return self.prints[n]
    def show_lines(self, news=True):
        """What is marked in Zotero: where it stands on the left, and the sentences it belongs to on the right"""
        L = self.lines
        if self.facing: self.left.lines([(R, l["colour"], True) for l, R in getattr(L, "at", {}).get(self.n, [])])
        self.right.lines([(self.right.areas[i], l["colour"], l["whole"][i] > .8) for i, X in L.on.items() if i in self.right.areas for l in X[:1]])
        if news and self.on: self.below.show_sentence(self.on)
    def draw_line(self, colour=None):
        """A line on the marked sentence, or on every sentence of the chosen words; words chosen in the translation go into its comment"""
        v = self.last or self.right; ids, memo = [self.on] if self.on else [], ""; colour = colour or self.places.get("colour", "#ffd400")
        if not self.lines.key: return self.status.setText("Zoteroの論文のみに線を引けます")
        if v.range:
            if v is self.right: memo, ids = self.words_right(v); memo = memo.strip() if len(ids) == 1 and memo.strip() != self.paper.said(self.paper.by[ids[0]]) else ""
            else: ids = self.under(v)
        self.places["colour"] = colour; self.save.start()
        for i in ids:
            if not any(l["whole"][i] > .8 for l in self.lines.on.get(i, [])): self.lines.draw(self.paper.by[i], colour, memo)
        v.choose(None)
    def write_memo(self, line):
        t, yes = QInputDialog.getMultiLineText(self, "メモ", "", line["memo"])
        if yes and t.strip() != line["memo"]: self.lines.memo(line, t.strip())
    def go(self, n, end=False):
        n = max(1, min(self.paper.count, n)); way = (n > self.n) - (n < self.n); self.n = n; self.set_pages(); self.near.start(way); self.bars.at(n); self.count.setText(f" {self.paper.sheet(n)} / {self.paper.count} "); self.pick(None); self.work.settle.start()
        for v in (self.left, self.right): b = v.verticalScrollBar(); b.setValue(b.maximum() if end else 0); v.horizontalScrollBar().setValue(0)
        self.save.start()
    def turn(self, d):
        end = d == -1; d = 1 if d > 0 else -1
        if 1 <= self.n + d <= self.paper.count: self.go(self.n + d, end)
    def jump(self, n):
        """A leap, from which one can come back"""
        if n != self.n: self.back.append((self.paper.name, self.n, self.right.top())); self.ahead.clear(); self.go(n)
        self.undo.setEnabled(bool(self.back)); self.redo.setEnabled(bool(self.ahead))
    def travel(self, a, b):
        while a and a[-1][0] != self.paper.name and a[-1][0] not in pages.names(): a.pop()  # a paper that is gone
        if a:
            here = self.paper.name, self.n, self.right.top(); name, n, top = a.pop(); left = self.paper.name
            if name == left: self.go(n)
            elif self.open(name, n, True):
                if left in self.were: self.places["papers"][left] = self.were.pop(left)  # one only looked something up there
            else: here = None
            if here: b.append(here); self.right.hold(top)
        self.undo.setEnabled(bool(self.back)); self.redo.setEnabled(bool(self.ahead))
    def visit(self, name, L):
        """To where a paper names a book; F3 goes on to the next place. L: [(sentence, page)]"""
        if name != self.paper.name:
            old = self.places.get("papers", {}).get(name); old = old and dict(old); here = self.paper.name, self.n, self.right.top()
            if not self.open(name, L[0][1], True): return
            self.back.append(here); self.ahead.clear(); old and self.were.setdefault(name, old)
        self.find.clear(); self.hits, self.hit = [i for i, _ in L if i in self.paper.by], -1; self.seek(1); self.undo.setEnabled(bool(self.back)); self.redo.setEnabled(bool(self.ahead))
    def typed(self):
        """The printed number of a page; or its place in the PDF, for a number that is not printed anywhere"""
        t = self.box.text().strip(); P = self.paper; hit = [n for n in range(1, P.count + 1) if (P.doc["pages"][n - 1]["label"] or "").lower() == t.lower()]
        if hit: self.jump(min(hit, key=lambda n: abs(n - self.n)))
        elif t.isdecimal() and 1 <= int(t) <= P.count: self.jump(int(t))
        self.bars.at(self.n); self.right.setFocus()
    def show_sentence(self, i):
        s = self.paper.by.get(i)
        if s: self.jump(s["pages"][0]); self.pick(i); [v.bring(i) for v in (self.left, self.right) if v.isVisible()]
    def leap(self, i):
        """To a note or back. What stands on the page already is only marked."""
        if i not in self.right.areas: return self.show_sentence(i)
        self.pick(i, False); [v.bring(i) for v in (self.left, self.right) if v.isVisible()]
    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.ActivationChange and self.isActiveWindow() and hasattr(self, "shelf"): self.shelf.look()  # a book may have been added there
    def seek(self, d):
        t = " ".join(self.find.text().split()).casefold()
        if not t and not self.hits: return
        if not self.hits: self.index.ask(self.find.text())
        if t and self.hits and self.hit < 0:  # from the page in view on
            here = [k for k, i in enumerate(self.hits) if self.paper.by[i]["pages"][-1] >= self.n]; self.hit = (here[0] if here else 0) - (d > 0)
        if self.hits: self.hit = (self.hit + d) % len(self.hits); self.show_sentence(self.hits[self.hit]); self.said.setText(f" {self.hit + 1} / {len(self.hits)}")
        else: self.said.setText(" 0")
    # the two layouts
    def set_way(self, facing): self.facing = facing; self.way.setText("訳のみ" if facing else "対訳"); self.left.setVisible(facing)
    def other(self):
        at, on, old = self.right.top(), self.on, getattr(self, "flip", None)
        if old and old[0] == (self.paper.name, self.n) and old[2] == at: at = old[1]  # nothing was moved since: back to exactly where one was
        self.set_way(not self.facing); QApplication.processEvents(); self.go(self.n); self.right.hold(at); self.pick(on); self.flip = ((self.paper.name, self.n), at, self.right.top())
    def fit(self, now=False):
        S = [v for v in (self.left, self.right) if v is self.right or self.facing]
        if any(not v.page or v.viewport().width() < 40 for v in S): return self.wait.start()  # not laid out yet
        k = min(v.viewport().width() / v.page.rect.width for v in S)
        if not self.facing: k = min(k, WIDEST)
        if self.whole: k = min([k] + [v.viewport().height() / v.page.rect.height for v in S])
        for v in S: v.zoom(k * self.k[self.facing] * .995, now)
        self.near.start()
    def refit(self):
        """The room for the pages changed: the window, the table of contents, the border between the two"""
        at = self.right.top(); self.fit(); self.right.hold(at)
    def zoom(self, f): at = self.right.top(); self.k[self.facing] = max(.3, min(6, self.k[self.facing] * f)); self.fit(); self.right.hold(at)
    def other_size(self): self.whole = not self.whole; self.size.setText("幅合わせ" if self.whole else "全体"); self.k[self.facing] = 1.0; self.fit()
    def resizeEvent(self, e): super().resizeEvent(e); self.wait.start()
    # a sentence
    @pages.still
    def pick(self, i, bring=True):
        P = self.paper; s = P.by.get(i); self.on = i if s else None
        if s and not self.facing and s["pages"][0] < self.n and any(g["kind"] == "lead" and g["sentences"][0]["id"] == i for g in self.content["paragraphs"]): self.jump(s["pages"][0]); return self.pick(i)
        for v in (self.left, self.right): v.mark(self.on)
        if s and bring and self.facing: (self.right if self.sender() is self.left else self.left).bring(i)
        self.pen.setEnabled(bool(s)); self.show_small(); self.below.show_sentence(self.on)
    def edit(self, i, source=False):
        """source: the original comes first, for its letters"""
        i = i or self.on
        if i in self.paper.by: self.pick(i, False); self.below.edit(source)
    def leave(self): self.below.drop() if self.below.editing else self.pick(None)
    def show_menu(self, v, e):
        """The menu of the right button: what can be done with this sentence and this word"""
        P = self.paper; at = v.mapToScene(e.pos()); i = v.at(at); m = QMenu(self); self.ref_menu(m, v, e.pos(), P.by.get(i))
        if i and i in P.by:
            if i != self.on: self.pick(i, False)
            s = P.by[i]; state, parts = P.shown(s); o = P.store.of(i, P.pattern)
            m.addAction("翻訳を直す" + "\tEnter", lambda: self.edit(i)); [m.addAction(t, lambda k=k: self.below.report(k)) for k, (t, _) in P.reports(s).items()]; m.addAction("再翻訳" if o["draft"] else "この文を翻訳", lambda: self.work.ask([i], True))
            par = self.paragraph(i); made = [P.store.drafts[x] for x in par if x in P.store.drafts]
            if len(par) > 1 and any(not d.get("unit") for d in made): m.addAction("段落ごと再翻訳", lambda: self.work.ask(par, True))
            small = [x for x in par if P.light(P.by[x])]
            if P.light(s): m.addAction("8Bで再翻訳", lambda: self.work.ask([i], True, translate.FULL))
            if len(small) > 1 or small and small != [i]: m.addAction("段落を8Bで再翻訳", lambda: self.work.ask(small, True, translate.FULL))
            if o["mine"]: m.addAction("下訳に戻す" if state == "mine" else "私訳を使う", lambda: self.use(i, state != "mine"))
            if state in ("draft", "mine"): m.addAction("逆翻訳", lambda: self.below.back(i))
            goals = {l["note"]: g for l in s["links"] if (g := self.note_of(s, l))} if s["kind"] != "note" else {}
            for x, g in list(goals.items())[:6]: m.addAction("注{n}へ".format(n=x), lambda g=g: self.leap(g))
            if s["kind"] == "note" and s["par"] in P.home: m.addAction("本文へ", lambda: self.leap(P.home[s["par"]]))
            m.addSeparator(); lines = self.lines.on.get(i, [])
            if self.lines.key:
                if not any(l["whole"][i] > .8 for l in lines): m.addAction("線を引く" + "\tA", self.draw_line)
                c = m.addMenu("線の色"); [c.addAction(name, lambda x=x: self.lines.colour(lines[0], x) if lines else self.draw_line(x)) for x, name in zot.COLOURS.items()]
                for l in lines[:3]:
                    part = f"「{l['text'][:18]}…」" if len(lines) > 1 else ""; m.addAction("メモ" + part, lambda l=l: self.write_memo(l)); m.addAction("線を消す" + part, lambda l=l: self.lines.erase(l))
                m.addSeparator()
            words = self.originals(v, at, s, o)
            self.word_menu(m, s, words, self.named(v, at, s), v)
            m.addSeparator(); P.epub or self.mend_menu(m, v, at, s)
        elif not P.epub: m.addAction("ページ番号を直す", self.label_page)
        if v.range or i: m.addAction("コピー" + "\tCtrl+C", self.copy)
        if m.actions(): m.exec(e.globalPos())
    def mended(self, q, a):
        """The corrected paper is there: it is taken in at once, and what was marked stays marked"""
        if os.path.abspath(q["folder"]) != os.path.abspath(self.paper.folder):  # another paper was opened meanwhile
            if any(x.get("mine") for x in q["list"]):  # one's own translation belongs to the sentence as it reads now
                B = {s["id"]: s for s in translate.read(os.path.join(q["folder"], "doc.json"))["sentences"]}; S = translate.Store(q["folder"])
                for x, y in zip(q["list"], a["list"]):
                    i, m = y.get("id") or x.get("id"), x.get("mine")
                    if y.get("ok") and m and i in B: S.own(i, B[i]["text"], m["ja"]); m["use"] or S.own(i, B[i]["text"], use=False)
            return self.tell_mended(q)
        self.anew.begin(lambda: self.corrected(q, a))
    def tell_mended(self, q):
        """Unless something else has been said meanwhile"""
        if self.status.text() in ("文字認識を直しています…", ""): self.status.setText(q["told"])
    def corrected(self, q, a):
        if os.path.abspath(q["folder"]) != os.path.abspath(self.paper.folder): return self.mended(q, a)  # another one was opened while it was read
        on = i = self.on; self.look(); P = self.paper; self.tell_mended(q)
        for x, y in zip(q["list"], a["list"]):
            if not y.get("ok"): continue
            k, m = y.get("id") or x.get("id"), x.get("mine")
            if m and k in P.by and not any(z.get("id") == x["id"] and z["op"] == "letters" for z in self.mend.held): self.fixed.append((P.name, k, x["text"], P.by[k]["text"])); self.keep_mine(k, m)
            if x["op"] == "undo": self.unfix()
            if x.get("id") == on: i = k  # another sentence may be read by now: that one stays
        if i in P.by and self.n in P.by[i]["pages"] and not self.below.editing: self.pick(i, False)
        if self.choosing and any(x["op"] == "undo" for x in q["list"]): self.choosing.made.clear()
        for d in (self.reading, self.choosing):
            if d and d.isVisible(): d.fill()
        self.work.settle.start()
    def unfix(self):
        """Letters were put back: one's own translation goes back with them"""
        P = self.paper
        if self.fixed and (x := self.fixed[-1])[0] == P.name and x[1] in P.by and P.by[x[1]]["text"] == x[2]: m = P.store.of(x[1], P.pattern)["mine"]; self.fixed.pop(); m and m["source"] == x[3] and self.keep_mine(x[1], m)
    def taken_back(self, x):
        """A correction that was still waiting"""
        if x["op"] == "word" and self.choosing: self.choosing.made.clear(); self.choosing.isVisible() and self.choosing.fill()
        self.again(); self.bars.at(self.n)
    def keep_mine(self, i, m):
        """One's own translation belongs to the sentence as it reads now"""
        S, t = self.paper.store, self.paper.by[i]["text"]; S.own(i, t, m["ja"]); m["use"] or S.own(i, t, use=False); self.look(); self.below.last = None
    def set_night(self, yes):
        """Only the colours change: the place, the chosen sentence and what is being typed stay"""
        night.set(yes); self.places["night"] = yes; self.save.start()
        self.right.page = pymupdf.open("pdf", self.setters[self.facing].set(self.content)[0])[0]  # the grey of what is not translated
        for v in (self.left, self.right): v.render_page(); v.mark(v.marked); v.choose(v.range)
        self.show_lines(False); self.pencil.refresh(); self.bars.fit(); self.near.start()
        for x in (self.reading, getattr(self, "uses", None)):
            if x and x.isVisible(): x.fill()
        if self.choosing and self.choosing.isVisible() and self.choosing.word(): self.choosing.pic.setPixmap(self.choosing.printed(self.choosing.word()))
    def show_reading(self): self.reading = self.reading or mend.Reading(self); self.reading.fill(); self.reading.show(); self.reading.raise_()
    def choose_words(self, w=None): self.choosing = self.choosing or mend.Choose(self); self.choosing.start(w); self.choosing.show(); self.choosing.raise_(); self.choosing.activateWindow()
    def mend_menu(self, m, v, at, s):
        """What the reading got wrong is put right where it stands: the word and the line under the mouse are meant"""
        c = m.addMenu("文字認識を直す"); P = self.paper; ask = self.mend.ask; S = P.paragraph(s)
        def add(text, f, on=True): c.addAction(text, f).setEnabled(on)
        for d in s["doubt"] if not s["checked"] else (): c.addAction(d).setEnabled(False)
        if s["doubt"] and not s["checked"]: add("確認済み", lambda: ask("ok", s)); c.addSeparator()
        c.addAction("文字を直す", lambda: self.edit(s["id"], True))
        for w in [w for w in P.doc.get("words", []) if w["id"] == s["id"]][:8]: c.addAction("「{word}」の綴り".format(word=(w["old"] or w["new"])[:30]), lambda w=w: self.choose_words(w))
        word = v.word(at) if at and v is self.left else ""; spot = None if not at else v.fit.back(at.x(), at.y()) if v.fit else (at.x(), at.y())  # as the reading counts
        if word: add("「{word}」から新しい文".format(word=word), lambda: ask("split", s, page=self.n, **dict(zip("xy", spot))))
        add("前の文とつなぐ", lambda: ask("join", s, what="s", dir=-1)); add("次の文とつなぐ", lambda: ask("join", s, what="s", dir=1)); c.addSeparator()
        add("この文から新しい段落", lambda: ask("paragraph", s), not s["first"] and s["at_line_start"]); add("前の段落とつなぐ", lambda: ask("join", s, what="p", dir=-1)); add("次の段落とつなぐ", lambda: ask("join", s, what="p", dir=1))
        k = c.addMenu("段落の種類")
        for x, name in mend.KINDS.items(): b = k.addAction(name, lambda x=x: ask("kind", s, kind=x)); b.setCheckable(True); b.setChecked(x == s["kind"]); b.setEnabled(x != s["kind"])
        if v is self.left: add("この行を外す", lambda: ask("row", s, page=self.n, y=spot[1]))
        c.addSeparator(); add("取り消し" + "\tCtrl+Z", self.mend.undo, self.mend.undoable())
    def label_page(self):
        n = self.n; t, yes = QInputDialog.getText(self, "ページ", "PDF %d" % n, text=self.paper.doc["pages"][self.n - 1]["label"] or "")
        if yes: self.mend.ask("label", page=n, label=t.strip()); self.again(); self.bars.at(self.n)
    def use(self, i, mine): self.paper.store.own(i, self.paper.by[i]["text"], use=mine); self.look()

if __name__ == "__main__":
    args = sys.argv[1:]; file = os.path.abspath(args.pop(0)) if args and door.is_file(args[0]) else ""
    if door.knock(args[0] if args else "", file): sys.exit()  # already open: that window comes to the front
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("yoshi.reader")  # its own place in the taskbar, not that of Python
    if pages.where.INSTALLED: running = ctypes.windll.kernel32.CreateMutexW(None, False, pages.where.MUTEX)  # the installer asks for this window to be closed first; it ends with the program
    app = QApplication(sys.argv); app.setApplicationName(pages.where.NAME); app.setWindowIcon(QIcon(os.path.join(HERE, "yoshi.ico")))
    guide.once(PLACES); w = None
    while not w:
        try: w = Window(args[0] if args else None, int(args[1]) if len(args) > 1 else None) if pages.names() else None
        except NoPaper as e: QMessageBox.warning(None, pages.where.NAME, str(e))
        if w: break
        app.setQuitOnLastWindowClosed(False); one = door.First().ask(file); file = ""; app.setQuitOnLastWindowClosed(True)  # the first paper, or one whose PDF is found again
        if not one: sys.exit()
        args = [one]
    w.door = door.Door(w); file and w.door.files.open(file); w.behind.may = True; app.commitDataRequest.connect(w.behind.shut_down, Qt.DirectConnection); w.showMaximized()
    told, news = [], []
    def keep_twice():
        """The glossary and what the reader has made go to a second place and to Google Drive, if anything is new"""
        try: why = "" if backup.both() else "Google Driveに控えを置けませんでした"
        except OSError as e: why = "控えを取れませんでした（{why}）".format(why=e.strerror or type(e).__name__)
        if why and why not in told: told.append(why); news.append(why)  # once is enough: it is made up for later
    later = lambda: threading.Thread(target=keep_twice, daemon=True).start()  # a drive in the net may take its time
    show = QTimer(w, interval=1000, timeout=lambda: news and w.status.setText(news.pop(0))); show.start()  # only the window itself writes on the window
    twice = QTimer(w, interval=600000, timeout=later); twice.start(); QTimer.singleShot(3000, later); app.aboutToQuit.connect(keep_twice); sys.exit(app.exec())
