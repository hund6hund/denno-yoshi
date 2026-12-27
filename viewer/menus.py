"""What stands above the pages: the menu bar with everything the window can do, and the tool bar with what is used all the time.
Both show the same actions. An entry is grey while it can do nothing; that is looked up when its menu opens, and undone when it closes, for its key must work in between."""
import html, os
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QComboBox, QDialog, QLabel, QLineEdit, QMenu, QSizePolicy, QTextBrowser, QToolBar, QToolButton, QVBoxLayout, QWidget
import guide, night, pages, papers, work


EDGE = 16  # room at the left and the right end of what stands above and below the pages: at the edge of the screen it is hard to see
def edge(): x = QLabel(); x.setContentsMargins(EDGE, 0, 0, 0); x.setFixedSize(EDGE, 1); return x  # a label, for the menu bar asks for its size hint

class Sheet(QDialog):
    """A small table to look something up in"""
    def __init__(self, window, title, rows, size):
        super().__init__(window); self.setWindowTitle(title); self.resize(*size); box = QVBoxLayout(self); self.text = QTextBrowser(); box.addWidget(self.text)
        self.text.setHtml("<table width='100%' cellpadding='5'>" + "".join(f"<tr><td width='34%'><b>{html.escape(a)}</b></td><td>{html.escape(b)}</td></tr>" if b else f"<tr><td colspan='2'><br><b>{html.escape(a)}</b></td></tr>" for a, b in rows) + "</table>")

class Bars:
    def __init__(self, w):
        self.w = w; self.able, self.menus = {}, []; act = self.act
        self.corner = edge(); w.menuBar().setCornerWidget(self.corner, Qt.TopLeftCorner)  # held here, or it is gone at once
        # the paper
        files = w.menuBar().addMenu("ファイル"); self.menus.append(files); self.papers = papers.Papers(w); choose = act("論文を開く", ["Ctrl+O"], self.papers.open)
        w.out = act("書き出す", [], w.write_word); shut = act("閉じる", [], w.close, show="Alt+F4"); self.put(files, choose, w.out, None, shut); self.citers = QMenu("この論文を引いている論文", w); files.insertMenu(w.out, self.citers); files.aboutToShow.connect(self.cite)
        # the text
        undo = act("取り消し", ["Ctrl+Z"], w.mend.undo, w.mend.undoable)
        copy = act("コピー", ["Ctrl+C"], w.copy, lambda: bool(w.on or (w.last or w.right).range)); w.pen = act("翻訳を直す", ["E", "F2"], lambda: w.edit(w.on), show="Enter")
        said = lambda k: lambda: w.below.report(k); could = lambda k: lambda: bool(w.on) and k in w.paper.reports(w.paper.by[w.on])
        views = [act(t, [], said(k) if k < 2 else lambda: w.below.whose(), could(k)) for k, t in enumerate(("〜という。", "〜とされる。", "〜によれば、…"))]
        line = act("線を引く", ["A"], w.draw_line, lambda: bool(w.lines.key and (w.on or (w.last or w.right).range))); seek = act("検索", ["Ctrl+F"], lambda: (w.find.setFocus(), w.find.selectAll()))
        self.menu("編集", undo, copy, None, w.pen, *views, None, line, None, seek)
        # how it is shown
        w.way = act("訳のみ", ["V"], w.other); toc = act("目次", ["F9"], lambda: w.dock.setVisible(not w.dock.isVisible())); w.size = act("全体", ["Ctrl+0"], w.other_size)
        larger, smaller = act("拡大", ["Ctrl++", "Ctrl+=", "Ctrl+;"], lambda: w.zoom(1.15)), act("縮小", ["Ctrl+-"], lambda: w.zoom(1 / 1.15)); w.night = act("ナイトモード", ["N"], lambda: w.set_night(w.night.isChecked())); w.night.setCheckable(True); w.night.setChecked(night.on); self.menu("表示", w.way, toc, None, w.size, larger, smaller, None, w.night); w.pencil.menu(w.menuBar())
        # translating
        w.selfrun = act("自動翻訳", [], lambda: w.work.set_auto(w.selfrun.isChecked())); w.selfrun.setCheckable(True); w.selfrun.setChecked(w.work.auto); w.end = act("最後まで翻訳", [], lambda: w.work.through()); page = act("このページを翻訳", ["T"], w.translate_page)
        self.again = act("再翻訳", [], lambda: w.work.ask([w.on], True), lambda: bool(w.on)); self.par = act("段落ごと再翻訳", [], lambda: w.work.ask(w.paragraph(w.on), True), lambda: bool(w.on) and len(w.paragraph(w.on)) > 1)
        back = act("逆翻訳", [], lambda: w.below.back(w.on), lambda: bool(w.on) and w.paper.shown(w.paper.by[w.on])[0] in ("draft", "mine")); w.fast = act("高速（2B）", [], lambda: w.set_fast(w.fast.isChecked())); w.fast.setCheckable(True)
        self.halt = act("停止", [], w.stop, lambda: bool(w.work.left()) or w.letters.running); self.menu("翻訳", w.selfrun, page, w.end, None, self.again, self.par, back, None, w.fast, None, self.halt)
        # the words
        uses = act("用例検索", [], lambda: w.show_uses((self.chosen() or [""])[0])); term = act("用語集に追加", [], lambda: w.add_term(w.paper.by[w.on], self.chosen(), w.last), lambda: bool(w.on) and w.paper.by[w.on]["kind"] != "literature")
        w.words = act("術語指定", [], lambda: work.KeptWords(w).exec()); people = act("人名", [], lambda: work.Names(w).exec()); self.menu("用語", uses, None, term, w.words, people)
        # the reading of the scan
        self.reread = act("文字認識をやり直す", [], w.letters.start, self.can_reread); spell = act("綴りを選ぶ", [], w.choose_words, lambda: any(x["state"] == "open" for x in w.paper.doc.get("words", [])))
        m = self.menu("文字認識", act("文字認識", [], w.show_reading), spell, self.reread, None); m.actions()[0].setText("文字認識の確認"); self.scan = m.menuAction(); self.mending = None; m.aboutToShow.connect(lambda: self.mend(m))
        self.menu("ヘルプ", act("印の意味", [], self.marks), act("キーの一覧", [], self.keys), *([act("Zoteroと連携", [], self.zotero)] if os.path.exists(guide.XPI) else []), None, act("余師について", [], self.about))
        # what has only a key
        self.only = [("ページへ移る", ["Ctrl+G"], lambda: w.chapter.showPopup() if self.where[1].isVisible() else (w.box.setFocus(), w.box.selectAll())), ("次の検索結果", ["F3"], lambda: w.seek(1)), ("前の検索結果", ["Shift+F3"], lambda: w.seek(-1)), ("最初のページ", ["Home"], lambda: w.jump(1)), ("最後のページ", ["End"], lambda: w.jump(w.paper.count)), ("選択をやめる", ["Esc"], w.leave)]
        self.only = [act(*x) for x in self.only]
        # the tool bar
        bar = self.bar = QToolBar(movable=False); w.addToolBar(bar); bar.setContextMenuPolicy(Qt.PreventContextMenu)
        w.choice = QToolButton(); w.choice.setAccessibleName("論文を開く"); w.choice.pressed.connect(self.papers.pressed); w.choice.clicked.connect(self.papers.toggle); bar.addWidget(edge()); bar.addWidget(w.choice); bar.addSeparator()
        w.undo = act("戻る", ["Alt+Left"], lambda: w.travel(w.back, w.ahead)); w.redo = act("進む", ["Alt+Right"], lambda: w.travel(w.ahead, w.back)); before = act("前ページ", ["PgUp", "Ctrl+PgUp"], lambda: w.go(w.n - 1), tip="←"); after = act("次ページ", ["PgDown", "Ctrl+PgDown"], lambda: w.go(w.n + 1), tip="→")
        w.box = QLineEdit(); w.box.setFixedWidth(64); w.box.setAlignment(Qt.AlignCenter); w.box.setAccessibleName("ページ"); w.box.returnPressed.connect(w.typed); w.chapter = QComboBox(); w.chapter.setFixedWidth(220); w.chapter.setAccessibleName("章"); w.chapter.activated.connect(lambda k: (w.jump(w.chapter.itemData(k)), w.right.setFocus())); w.count = QLabel(); w.count.setContentsMargins(6, 0, 4, 0)
        w.find = QLineEdit(); w.find.setPlaceholderText("検索"); w.find.setAccessibleName("検索"); w.find.setMinimumWidth(100); w.find.setMaximumWidth(200); w.find.returnPressed.connect(lambda: w.index.enter()); w.find.textEdited.connect(lambda _: (w.hits.clear(), w.index.typed())); w.said = QLabel(); w.said.setContentsMargins(0, 0, 6, 0)
        space = QWidget(); space.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        for x in (toc, None, w.undo, w.redo, None, w.box, w.chapter, w.count, before, after, None, w.way, None, w.selfrun, w.fast, space, w.said, w.find, edge()): bar.addSeparator() if x is None else bar.addWidget(x) if isinstance(x, QWidget) else bar.addAction(x)
        self.turns = [w.undo, w.redo, before, after]; self.where = [next(a for a in bar.actions() if bar.widgetForAction(a) is x) for x in (w.box, w.chapter)]
        f = bar.font(); f.setPointSizeF(f.pointSizeF() + 1); [x.setFont(f) for x in (*bar.findChildren(QToolButton), w.box, w.chapter, w.count, w.find, w.said)]; w.box.setFixedWidth(72); [x.setMinimumHeight(28) for x in (w.box, w.chapter, w.find)]
        [a.changed.connect(self.fit) for a in bar.actions() if a.text()]; self.fit()
    def suit(self, P):
        """An EPUB is not a scan: nothing of it was recognised. Where it has no page numbers there is none to type: a chapter is chosen instead."""
        self.scan.setVisible(not P.epub); c, none = self.w.chapter, P.epub and not any(p["label"] for p in P.doc["pages"]); names = [p.get("chapter") for p in P.doc["pages"]]; c.clear()
        for n, t in enumerate(names, 1):
            if none and t and (n == 1 or names[n - 2] != t): c.addItem(t, n)
        self.where[0].setVisible(not c.count()); self.where[1].setVisible(bool(c.count())); c.view().setMinimumWidth(min(700, max([c.view().fontMetrics().horizontalAdvance(c.itemText(k)) for k in range(c.count())], default=0) + 40))
    def at(self, n):
        w, c = self.w, self.w.chapter; w.box.setText(w.paper.label(n) if w.paper.numbered(n) else ""); k = sum(c.itemData(k) <= n for k in range(c.count())) - 1; c.setCurrentIndex(k); c.setToolTip(c.itemText(k))
    def fit(self):
        """Room around the words of the tool bar, more than Windows gives. What stands there does not move when a page is turned or the view changed."""
        for b in self.bar.findChildren(QToolButton, options=Qt.FindDirectChildrenOnly):
            if t := b.text(): t = ["訳のみ", "対訳"] if b.defaultAction() is self.w.way else [t]; b.setMinimumSize(max(map(b.fontMetrics().horizontalAdvance, t)) + 24, 34)
    def act(self, text, keys, f, on=None, show="", tip=""):
        """on: whether it can do something now. show: the key to name, where it is no shortcut of the window or not the first one"""
        w = self.w; a = QAction(text + (f"\t{show}" if show else ""), w); a.setToolTip(text + (f"（{tip or keys[0]}）" if keys else "")); a.setShortcuts([QKeySequence(k) for k in keys]); a.triggered.connect(lambda _=0: f()); w.addAction(a)
        if on: self.able[a] = on
        return a
    def put(self, m, *actions):
        for a in actions: m.addSeparator() if a is None else m.addAction(a)
        mine = [a for a in actions if a in self.able]; m.aboutToShow.connect(lambda: self.look(mine)); m.aboutToHide.connect(lambda: [a.setEnabled(True) for a in mine])
    def menu(self, name, *actions): m = self.w.menuBar().addMenu(name); self.menus.append(m); self.put(m, *actions); return m
    def look(self, mine):
        w = self.w; draft = w.on and w.paper.store.of(w.on, w.paper.pattern)["draft"]; self.again.setText("再翻訳" if draft or not w.on else "この文を翻訳")
        for a in mine: a.setEnabled(bool(self.able[a]()))
    def cite(self): L = self.w.citing.self(); self.citers.clear(); self.w.citers(self.citers, L); self.citers.setEnabled(bool(L))
    def chosen(self):
        """The words of the original that are marked with the mouse, on a page or below them"""
        w = self.w; v = w.last or w.right; s = w.paper.by.get(w.on)
        if not s: return []
        return w.originals(v, None, s, w.paper.store.of(w.on, w.paper.pattern)) if v.range else w.below.chosen()
    def can_reread(self):
        w = self.w; n = 0 if w.letters.running else w.letters.left(); self.reread.setText("文字認識をやり直す（{n}ページ、約{m}分）".format(n=n, m=-(-n * 40 // 60)) if n else "文字認識をやり直す"); return n > 0
    def mend(self, m):
        """The corrections of the sentence that is chosen, as the right button gives them"""
        if self.mending: m.removeAction(self.mending); self.mending.menu().deleteLater()
        w = self.w; s = w.paper.by.get(w.on)
        if s: w.mend_menu(m, w.right, None, s); self.mending = m.actions()[-1]
        else: self.mending = m.addMenu("文字認識を直す").menuAction(); self.mending.setEnabled(False)
    # to look things up
    def marks(self):
        self.sheet = Sheet(self.w, "印の意味", [("私訳", "自分で直した訳"), ("？", "文字認識に自信がない"), ("訳？", "訳に確かめる点がある"), ("人称？", "代名詞が誰を指すか確かめる"), ("説", "誰かの説を伝える文（間接話法）"), ("説？", "間接話法が訳に出ていない？"), ("〔88/89〕", "ページをまたぐ文"), ("傍点", "原文の強調")], (460, 360)); self.sheet.show()
    def list_keys(self):
        rows = [("ページの移動", "")] + [self.key(a, x) for a, x in zip(self.turns, ("", "", "←", "→"))] + [("一画面ずつ進む", "Space"), ("一画面ずつ戻る", "Shift+Space"), ("横に動かす", "Shift+←、Shift+→")] + [self.key(a) for a in self.only[:1] + self.only[3:5]]
        for m in self.menus:
            L = [self.key(a) for a in m.actions() if a.shortcut().toString() or "\t" in a.text()]; L += [self.key(a) for a in self.only[1:3] + self.only[5:]] if m is self.menus[1] else []
            rows += [(m.title(), "")] * bool(L) + L
        return rows
    def key(self, a, more=""): t, _, shown = a.text().partition("\t"); return t, "、".join(dict.fromkeys(filter(None, [shown, more] + [k.toString() for k in a.shortcuts()])))
    def keys(self): self.sheet = Sheet(self.w, "キーの一覧", self.list_keys(), (440, 640)); self.sheet.show()
    def zotero(self): self.sheet = guide.Guide(self.w); self.sheet.show()
    def about(self):
        self.sheet = Sheet(self.w, "余師について", [(pages.where.NAME + " " + pages.where.VERSION, "対訳を通した脱中心化"), ("翻訳", "PLaMo 8B／2B"), ("文字認識", "Surya"), ("組版", "Typst"), ("画面", "Qt（PySide6）、PyMuPDF")], (400, 240)); self.sheet.show()
