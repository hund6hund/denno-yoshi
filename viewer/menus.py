"""What stands above the pages: the menu bar with everything the window can do, and the tool bar with what is used all the time.
Both show the same actions. An entry is grey while it can do nothing; that is looked up when its menu opens, and undone when it closes, for its key must work in between."""
import html, os
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QFontDatabase, QIcon, QIconEngine, QKeySequence, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QLabel, QLineEdit, QMenu, QSizePolicy, QTextBrowser, QToolBar, QToolButton, QVBoxLayout, QWidget
import aloud, guide, missing, night, pages, papers, upright, work, zot


EDGE = 16  # room at the left and the right end of what stands above and below the pages: at the edge of the screen it is hard to see
def edge(): x = QLabel(); x.setContentsMargins(EDGE, 0, 0, 0); x.setFixedSize(EDGE, 1); return x  # a label, for the menu bar asks for its size hint

class Sign(QIconEngine):
    """A sign out of the font Windows has for them. Drawn anew each time, so it is grey when it can do nothing, and light at night."""
    def __init__(self, sign, font, part, ring): super().__init__(); self.sign, self.font, self.part, self.ring = sign, font, part, ring  # part: how much of the height it takes; ring: a circle around it
    def clone(self): return Sign(self.sign, self.font, self.part, self.ring)
    def paint(self, q, r, mode, state):
        f = QFont(self.font); f.setPixelSize(max(1, round(r.height() * self.part))); q.save(); q.setFont(f); q.setPen(QApplication.palette().color(QPalette.Disabled if mode == QIcon.Disabled else QPalette.Active, QPalette.ButtonText)); q.drawText(r, Qt.AlignCenter, self.sign)
        if self.ring: d = r.height() * .76; c = QRectF(0, 0, d, d); c.moveCenter(QRectF(r).center()); q.setRenderHint(QPainter.Antialiasing); q.drawEllipse(c)
        q.restore()
    def pixmap(self, size, mode, state): p = QPixmap(size); p.fill(Qt.transparent); q = QPainter(p); self.paint(q, p.rect(), mode, state); q.end(); return p
def sign(a, x, part, ring=False):
    """The tool bar shows a sign for this action; its name is in the tip. Without the font the name stays."""
    font = next((f for f in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if QFontDatabase.hasFamily(f)), None)
    if font: a.setIcon(QIcon(Sign(x, font, part, ring))); a.setIconVisibleInMenu(False)

class Sheet(QDialog):
    """A small table to look something up in"""
    def __init__(self, window, title, rows, size):
        super().__init__(window); self.setWindowTitle(title); self.resize(*size); box = QVBoxLayout(self); self.text = QTextBrowser(); box.addWidget(self.text)
        self.text.setHtml("<table width='100%' cellpadding='5'>" + "".join(f"<tr><td width='34%'><b>{html.escape(a)}</b></td><td>{html.escape(b)}</td></tr>" if b else f"<tr><td colspan='2'><br><b>{html.escape(a)}</b></td></tr>" for a, b in rows) + "</table>")

class Bars:
    def __init__(self, w):
        self.w = w; self.able, self.menus, self.down = {}, [], False; act = self.act
        self.corner = edge(); w.menuBar().setCornerWidget(self.corner, Qt.TopLeftCorner)  # held here, or it is gone at once
        # the paper
        files = w.menuBar().addMenu("ファイル"); self.menus.append(files); self.papers = papers.Papers(w); choose = act("論文を開く", ["Ctrl+O"], self.papers.open); file = act("ファイルから開く", ["Ctrl+Shift+O"], lambda: w.door.files.choose())
        w.out = act("Wordで書き出す", [], w.write_word); w.out_epub = act("EPUBで書き出す", [], w.write_epub); shut = act("閉じる", [], w.close, show="Alt+F4"); self.put(files, choose, file, None, w.out, w.out_epub, None, shut); self.citers = QMenu("この論文を引いている論文", w); files.insertMenu(w.out, self.citers); files.aboutToShow.connect(self.cite)
        # the text
        undo = act("取り消し", ["Ctrl+Z"], w.take_back, w.can_take_back)
        copy = act("コピー", ["Ctrl+C"], w.copy, lambda: bool(w.on or (w.last or w.right).some)); w.pen = act("翻訳を直す", ["E", "F2"], lambda: w.edit(w.on), show="Enter")
        said = lambda k: lambda: w.below.report(k); could = lambda k: lambda: bool(w.on) and k in w.paper.reports(w.paper.by[w.on])
        views = [act(t, [], said(k) if k < 2 else lambda: w.below.whose(), could(k)) for k, t in enumerate(("〜という。", "〜とされる。", "〜によれば、…"))]
        line = act("線を引く", ["A"], w.draw_line, lambda: bool(w.lines.key and (w.on or (w.last or w.right).some))); seek = act("検索", ["Ctrl+F"], lambda: (w.find.setFocus(), w.find.selectAll()))
        w.marker = act("マーカー", [], lambda: None); w.marker.setCheckable(True); self.dyes = QMenu("マーカーの色", w); one = QActionGroup(self.dyes)
        for x, name in zot.COLOURS.items(): a = self.dyes.addAction(self.swatch(x), name, lambda x=x: self.dip(x)); a.setCheckable(True); a.setData(x); one.addAction(a)
        told = QMenu("間接話法", w); self.put(told, *views); self.able[told.menuAction()] = lambda: any(self.able[a]() for a in views)
        self.menu("編集", undo, copy, None, w.pen, told.menuAction(), None, line, w.marker, self.dyes.menuAction(), None, seek)
        # how it is shown
        w.way = act("通読", ["V"], w.other); toc = act("目次", ["F9"], lambda: w.dock.setVisible(not w.dock.isVisible())); w.size = act("全体", ["Ctrl+0"], w.other_size)
        larger, smaller = act("拡大", ["Ctrl++", "Ctrl+=", "Ctrl+;"], lambda: w.zoom(1.15)), act("縮小", ["Ctrl+-"], lambda: w.zoom(1 / 1.15)); w.night = act("ナイトモード", ["N"], lambda: w.set_night(w.night.isChecked())); w.night.setCheckable(True); w.night.setChecked(night.on); w.down = act("縦書き", [], lambda: w.set_down(w.down.isChecked()), lambda: not w.facing); w.down.setCheckable(True); w.down.setChecked(w.downwards)
        many = QMenu("字数", w); one = QActionGroup(many); L = [(n, many.addAction(f"{n}字", lambda n=n: w.set_letters(n))) for n in upright.CHOICE]; [(a.setCheckable(True), one.addAction(a)) for _, a in L]; many.aboutToShow.connect(lambda: [a.setChecked(n == w.upright.wanted) for n, a in L]); self.able[many.menuAction()] = lambda: w.right is w.upright
        [x.setVisible(bool(upright.ts)) for x in (w.down, many.menuAction())]
        self.menu("表示", w.way, w.down, many.menuAction(), None, toc, None, w.size, larger, smaller, None, w.night); w.pencil.menu(w.menuBar())
        # translating
        w.selfrun = act("自動翻訳", [], lambda: w.work.set_auto(w.selfrun.isChecked())); w.selfrun.setCheckable(True); w.selfrun.setChecked(w.work.auto); w.end = act("最後まで翻訳", [], lambda: w.work.through()); page = self.page = act("このページを翻訳", ["T"], w.translate_page)
        self.again = act("再翻訳", [], lambda: w.work.again([w.on]), foreign := lambda: bool(w.on) and w.paper.foreign(w.paper.by[w.on])); self.par = act("段落ごと再翻訳", [], lambda: w.work.again(w.paragraph(w.on)), lambda: foreign() and len(w.paragraph(w.on)) > 1); large = act("8Bで再翻訳", [], lambda: w.work.ask([w.on], True, work.translate.FULL), lambda: foreign() and w.paper.light(w.paper.by[w.on]))
        back = act("逆翻訳", [], lambda: w.below.back(w.on), lambda: bool(w.on) and w.paper.shown(w.paper.by[w.on])[0] in ("draft", "mine")); w.fast = act("高速（2B）", [], lambda: w.set_fast(w.fast.isChecked())); w.fast.setCheckable(True); quiet = lambda: not w.mend.busy() and not w.letters.running  # they write the paper too
        self.tongue = QMenu("原文の言語", w); one = QActionGroup(self.tongue)
        for x, name in (("de", "ドイツ語"), ("en", "英語"), ("ja", "日本語")): a = self.tongue.addAction(name, lambda x=x: x == w.paper.doc["language"] or w.say(language=x)); a.setCheckable(True); a.setData(x); one.addAction(a)
        self.tongue.aboutToShow.connect(lambda: [a.setChecked(a.data() == w.paper.doc["language"]) for a in self.tongue.actions()]); self.able[self.tongue.menuAction()] = lambda: quiet() and not w.paper.doc.get("upright")
        self.halt = act("停止", [], w.stop, lambda: bool(w.work.left()) or w.letters.running); self.menu("翻訳", w.selfrun, page, w.end, None, self.again, self.par, large, back, None, w.fast, self.tongue.menuAction(), None, self.halt)
        # the words
        uses = act("用例検索", [], lambda: w.show_uses((self.chosen() or [""])[0])); term = act("用語集に追加", [], lambda: w.add_term(w.paper.by[w.on], self.chosen(), w.last), lambda: foreign() and w.paper.by[w.on]["kind"] != "literature")
        w.words = act("術語に指定", [], lambda: work.KeptWords(w).exec(), lambda: not w.paper.japanese); people = act("人名", [], lambda: work.Names(w).exec()); w.glossary = act("用語集", [], lambda: work.Glossary(w).exec(), lambda: not w.paper.japanese); self.menu("用語", uses, None, w.glossary, term, w.words, people)
        # the reading of the scan
        self.reread = act("文字認識をやり直す", [], w.letters.start, self.can_reread)
        lines = act("文字認識の補完", [], self.lines, lambda: w.letters.scanned() and not w.paper.japanese and not w.mend.busy())
        m = self.menu("文字認識", act("文字認識", [], w.show_reading), lines, self.reread, None); m.actions()[0].setText("文字認識の確認"); self.scan = m.menuAction(); self.mending = []; m.aboutToShow.connect(lambda: self.mend(m))
        w.speak = act("読み上げる", ["R"], w.aloud.toggle); self.spoken = self.menu("読み上げ", w.speak, hold := act("一時停止", ["Space"], w.aloud.pause), back := act("読み上げ位置へ", [], w.aloud.find), None, act("設定", [], w.aloud.write)); self.back, self.hold = back, hold; [x.setEnabled(False) for x in (back, hold)]; hold.setAutoRepeat(False); self.paces(); w.aloud.changed.connect(self.speaking); self.trial = act("読み上げ（試験的）", [], lambda: (w.aloud.switch(self.trial.isChecked()), self.offer())); self.trial.setCheckable(True); self.offer()
        self.menu("ヘルプ", act("印の意味", [], self.marks), act("キーの一覧", [], self.keys), *([act("Zoteroと連携", [], self.zotero)] if os.path.exists(guide.XPI) else []), *([None, self.trial] if aloud.Aloud.there() else []), None, act("余師について", [], self.about))
        # what has only a key
        self.only = [("ページへ移る", ["Ctrl+G"], lambda: w.chapter.showPopup() if self.where[1].isVisible() else (w.box.setFocus(), w.box.selectAll())), ("次の検索結果", ["F3"], lambda: w.seek(1)), ("前の検索結果", ["Shift+F3"], lambda: w.seek(-1)), ("最初のページ", ["Home"], lambda: w.jump(1)), ("最後のページ", ["End"], lambda: w.jump(w.paper.count)), ("次の文", ["Ctrl+Down"], lambda: w.walk(1)), ("前の文", ["Ctrl+Up"], lambda: w.walk(-1)), ("選択をやめる", ["Esc"], w.leave)]
        self.only = [act(*x) for x in self.only]
        # the tool bar
        bar = self.bar = QToolBar(movable=False); w.addToolBar(bar); bar.setContextMenuPolicy(Qt.PreventContextMenu)
        w.choice = QToolButton(); w.choice.setAccessibleName("論文を開く"); w.choice.pressed.connect(self.papers.pressed); w.choice.clicked.connect(self.papers.toggle)
        w.undo = act("戻る", ["Alt+Left"], lambda: w.travel(w.back, w.ahead)); w.redo = act("進む", ["Alt+Right"], lambda: w.travel(w.ahead, w.back)); before = act("前ページ", ["PgUp", "Ctrl+PgUp"], lambda: w.step(1 if self.down else -1), tip="←"); after = act("次ページ", ["PgDown", "Ctrl+PgDown"], lambda: w.step(-1 if self.down else 1), tip="→")
        self.off = QAction("取り消し", w); self.off.setToolTip("取り消し（Ctrl+Z）"); self.off.triggered.connect(lambda _=0: w.take_back())  # not the one of the menu, whose key must work in between
        for a, x, *how in ((w.undo, "\ue72b", .4, True), (w.redo, "\ue72a", .4, True), (before, "\ue72b", .54), (after, "\ue72a", .54), (self.off, "\ue7a7", .62)): sign(a, x, *how)
        self.soon = QTimer(w, singleShot=True, interval=0, timeout=lambda: self.off.setEnabled(bool(w.paper and w.can_take_back()))); [x.connect(lambda *_: self.soon.start()) for x in (w.lines.changed, w.lines.said, w.mend.said, w.mend.done)]
        w.box = QLineEdit(); w.box.setFixedWidth(64); w.box.setAlignment(Qt.AlignCenter); w.box.setAccessibleName("ページ"); w.box.returnPressed.connect(w.typed); w.chapter = QComboBox(); w.chapter.setFixedWidth(220); w.chapter.setAccessibleName("章"); w.chapter.activated.connect(lambda k: (w.jump(w.chapter.itemData(k)), w.right.setFocus())); w.count = QLabel(); w.count.setContentsMargins(6, 0, 4, 0)
        w.find = QLineEdit(); w.find.setPlaceholderText("検索"); w.find.setAccessibleName("検索"); w.find.setMinimumWidth(100); w.find.setMaximumWidth(200); w.find.returnPressed.connect(lambda: w.index.enter()); w.find.textEdited.connect(lambda _: (w.hits.clear(), w.index.typed())); w.said = QLabel(); w.said.setContentsMargins(0, 0, 6, 0)
        marker = self.marker = QToolButton(); marker.setDefaultAction(w.marker); marker.setMenu(self.dyes); marker.setPopupMode(QToolButton.MenuButtonPopup); marker.setToolButtonStyle(Qt.ToolButtonIconOnly); self.dye()
        space = QWidget(); space.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        for x in (edge(), w.undo, w.redo, None, w.choice, None, toc, None, w.box, w.chapter, w.count, before, after, None, marker, self.off, None, w.selfrun, w.fast, None, w.way, space, w.said, w.find, edge()): bar.addSeparator() if x is None else bar.addWidget(x) if isinstance(x, QWidget) else bar.addAction(x)
        self.turns = [w.undo, w.redo, before, after]; self.where = [next(a for a in bar.actions() if bar.widgetForAction(a) is x) for x in (w.box, w.chapter)]
        f = bar.font(); f.setPointSizeF(f.pointSizeF() + 1); [x.setFont(f) for x in (*bar.findChildren(QToolButton), w.box, w.chapter, w.count, w.find, w.said)]; w.box.setFixedWidth(72); [x.setMinimumHeight(28) for x in (w.box, w.chapter, w.find)]
        [a.changed.connect(self.fit) for a in bar.actions() if a.text()]; self.fit()
    def direct(self, down):
        """Where the text runs downwards the next page is at the left: the arrows of the tool bar change places, their keys go with them"""
        if down == self.down: return
        self.down = down; a, b = self.turns[2:]; A, B = [(x.text(), x.toolTip(), x.shortcuts()) for x in (a, b)]; [x.setShortcuts([]) for x in (a, b)]
        for x, (t, _, k), sign_ in ((a, B, "←"), (b, A, "→")): x.setText(t); x.setToolTip(f"{t}（{sign_}）"); x.setShortcuts(k)
    def swatch(self, colour):
        p = QPixmap(14, 14); p.fill(QColor(colour)); q = QPainter(p); q.setPen(QColor(90, 90, 90)); q.drawRect(0, 0, 13, 13); q.end(); return QIcon(p)
    def dye(self):
        """The colour last chosen is the one of the marker"""
        c = self.w.places.get("colour", "#ffd400"); self.w.marker.setIcon(self.swatch(c)); self.w.marker.setIconVisibleInMenu(False); self.w.marker.setToolTip(f"マーカー（{zot.COLOURS.get(c, c)}）"); [a.setChecked(a.data() == c) for a in self.dyes.actions()]
    def dip(self, c): self.w.places["colour"] = c; self.w.save.start(); self.dye(); self.w.marker.isEnabled() and self.w.marker.setChecked(True)
    def suit(self, P):
        """An EPUB is not a scan: nothing of it was recognised. Where it has no page numbers there is none to type: a chapter is chosen instead."""
        self.soon.start(); self.scan.setVisible(not P.epub); self.scan.setEnabled(P.mendable); [a.setEnabled(not P.japanese) for a in (self.page, self.w.selfrun, self.w.fast)]; c, none = self.w.chapter, P.epub and not any(p["label"] for p in P.doc["pages"]); names = [p.get("chapter") for p in P.doc["pages"]]; c.clear()
        for n, t in enumerate(names, 1):
            if none and t and (n == 1 or names[n - 2] != t): c.addItem(t, n)
        self.where[0].setVisible(not c.count()); self.where[1].setVisible(bool(c.count())); c.view().setMinimumWidth(min(700, max([c.view().fontMetrics().horizontalAdvance(c.itemText(k)) for k in range(c.count())], default=0) + 40))
    def at(self, n):
        w, c = self.w, self.w.chapter; w.box.setText(w.paper.label(n) if w.paper.numbered(n) else ""); k = sum(c.itemData(k) <= n for k in range(c.count())) - 1; c.setCurrentIndex(k); c.setToolTip(c.itemText(k))
    def fit(self):
        """Room around the words of the tool bar, more than Windows gives. What stands there does not move when a page is turned or the view changed."""
        for b in self.bar.findChildren(QToolButton, options=Qt.FindDirectChildrenOnly):
            if not b.icon().isNull(): b.setMinimumSize(52 if b is self.marker else 34, 34)  # that one has an arrow for its colours
            elif t := b.text(): t = ["通読", "対訳"] if b.defaultAction() is self.w.way else [t]; b.setMinimumSize(max(map(b.fontMetrics().horizontalAdvance, t)) + 24, 34)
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
    def offer(self):
        """The reading aloud is nowhere to be seen, and its key does nothing, until it is switched on"""
        on = self.w.aloud.may(); self.trial.setChecked(on); self.w.speak.setEnabled(on); self.spoken.menuAction().setVisible(on); self.menus = [m for m in self.menus if m is not self.spoken]
        if on: self.menus.insert(-1 if self.menus[-1].title() == "ヘルプ" else len(self.menus), self.spoken)
    def paces(self):
        """How fast it is read"""
        m = QMenu("速さ", self.w); self.spoken.insertMenu(self.spoken.actions()[-1], m); one = QActionGroup(m); L = [(x, m.addAction(f"{x:g}倍" if x != 1 else "標準", lambda x=x: self.w.aloud.pace(x))) for x in aloud.SPEEDS]; [(a.setCheckable(True), one.addAction(a)) for _, a in L]; self.pace = m
        self.polite = QAction("ですます調", self.w, checkable=True); self.polite.setChecked(bool(self.w.places.get("aloud_polite"))); self.polite.triggered.connect(self.w.aloud.style); self.spoken.insertAction(self.spoken.actions()[-1], self.polite)
        m.aboutToShow.connect(lambda: [a.setChecked(abs(x - self.w.aloud.speed()) < .001) for x, a in L])
    def speaking(self): self.w.speak.setText("読み上げを止める" if self.w.aloud.running else "読み上げる"); self.back.setEnabled(self.w.aloud.running); self.hold.setEnabled(self.w.aloud.running); self.hold.setText("一時停止" if self.w.aloud.held is None else "再開")
    def cite(self): L = self.w.citing.self(); self.citers.clear(); self.w.citers(self.citers, L); self.citers.setEnabled(bool(L))
    def chosen(self):
        """The words of the original that are marked with the mouse, on a page or below them"""
        w = self.w; v = w.last or w.right; s = w.paper.by.get(w.on)
        if not s: return []
        return w.originals(v, None, s, w.paper.store.of(w.on, w.paper.pattern)) if v.some else w.below.chosen()
    def can_reread(self):
        w = self.w; n = 0 if w.letters.running or w.paper.doc.get("upright") else w.letters.left(); self.reread.setText("文字認識をやり直す（{n}ページ、約{m}分）".format(n=n, m=-(-n * 40 // 60)) if n else "文字認識をやり直す"); return n > 0
    def mend(self, m):
        """The corrections of the sentence that is chosen, as the right button gives them"""
        for a in self.mending: m.removeAction(a); a.menu().deleteLater()
        w = self.w; s = w.paper.by.get(w.on)
        if s: self.mending = w.mend_menu(m, w.right, None, s)
        else: self.mending = [m.addMenu(t).menuAction() for t in ("文字認識を直す", *["段落の種類"] * (not w.paper.doc.get("upright")), "削除")]; [a.setEnabled(False) for a in self.mending]
    # to look things up
    def marks(self):
        self.sheet = Sheet(self.w, "印の意味", [("私訳", "自分で直した訳"), ("？", "文字認識に自信がない"), ("訳？", "訳に確かめる点がある"), ("人称？", "代名詞が誰を指すか確かめる"), ("Konj. I", "接続法I式：誰かの説を伝える文"), ("Konj. I？", "接続法I式が訳に出ていない？"), ("Konj. II", "接続法II式：仮定や控えめな言い方"), ("〔88/89〕", "ページをまたぐ文"), ("傍点", "原文の強調")], (460, 360)); self.sheet.show()
    def list_keys(self):
        rows = [("移動", "")] + [self.key(a, x) for a, x in zip(self.turns, ("", "", "←", "→"))] + [("一画面ずつ進む", "Space"), ("一画面ずつ戻る", "Shift+Space"), ("横に動かす", "Shift+←、Shift+→")] + [self.key(a) for a in self.only[:1] + self.only[3:7]]
        for m in self.menus:
            L = [self.key(a) for a in m.actions() if a.shortcut().toString() or "\t" in a.text()]; L += [self.key(a) for a in self.only[1:3] + self.only[7:]] + [("右クリックのメニュー", "メニューキー、Shift+F10")] if m is self.menus[1] else []
            rows += [(m.title(), "")] * bool(L) + L
        return rows
    def key(self, a, more=""): t, _, shown = a.text().partition("\t"); return t, "、".join(dict.fromkeys(filter(None, [shown, more] + [k.toString() for k in a.shortcuts()]))).replace("+Left", "+←").replace("+Right", "+→").replace("+Up", "+↑").replace("+Down", "+↓")
    def keys(self): self.sheet = Sheet(self.w, "キーの一覧", self.list_keys(), (440, 640)); self.sheet.show()
    def lines(self):
        """What the PDF lacks; how to put in Tesseract, if that is not there"""
        w = self.w; language = w.paper.doc["language"]; lack = missing.lacks(language)
        if lack: self.sheet = guide.Tesseract(w, lack, language); self.sheet.show()
        else: w.mend.ask("lines", page=w.n)
    def zotero(self): self.sheet = guide.Guide(self.w); self.sheet.show()
    def about(self):
        self.sheet = Sheet(self.w, "余師について", [(pages.where.NAME + " " + pages.where.VERSION, "対訳を通した脱中心化"), ("作者", "ふんと"), ("連絡先", "hund6hund@gmail.com"), ("著作権", "Copyright (C) 2026-2027 ふんと"), ("翻訳", "PLaMo 8B／2B"), ("文字認識", "Surya"), ("組版", "Typst、jtypeset"), ("書体", "源暎こぶり明朝"), ("画面", "Qt（PySide6）、PyMuPDF")], (400, 310)); self.sheet.show()
