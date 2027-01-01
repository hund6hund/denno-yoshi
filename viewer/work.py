"""Translating from the window: the queue and its automatic feeding, PLaMo's start, and the dialogs for words kept in the original."""
import collections, ctypes, glob, html, os, re, socket, struct, subprocess, time, unicodedata
from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QAbstractItemView, QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem, QLineEdit, QPushButton, QTabBar, QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem, QVBoxLayout
import keep, names, pages, refer, terms, translate, where

def answers(port):
    """Is there a program behind this port? Windows has a list of them. To knock where nobody is takes it the full fifth of a second, and that is asked again and again while something is translated."""
    f, n = ctypes.windll.iphlpapi.GetExtendedTcpTable, ctypes.c_ulong(65536)
    for _ in range(3):
        b = ctypes.create_string_buffer(n.value)
        if not f(b, ctypes.byref(n), False, socket.AF_INET, 3, 0): return any(socket.ntohs(p & 0xffff) == port and a in (0, 0x0100007f) for _, a, p, *_ in struct.iter_unpack("<6I", b.raw[4:4 + 24 * struct.unpack_from("<I", b)[0]]))  # 3: those that listen; 127.0.0.1, or every address
    with socket.socket() as s: s.settimeout(.2); return s.connect_ex(("127.0.0.1", port)) == 0
def minutes(P, ids, engine=None):
    t = sum(3 if (engine or P.store.drafts.get(i, {}).get("engine")) == translate.LIGHT else 8 for i in ids); n = -(-t // 60)
    return "" if t <= 56 else "（約{n}分）".format(n=n) if n < 90 else "（約{h}時間{n}分）".format(h=(n + 5) // 60, n=(n + 5) % 60 // 10 * 10)

def lacking(engine):
    """-> what to say where this model was not installed with the program"""
    size = "2B" if engine == translate.LIGHT else "8B"
    if where.INSTALLED and not glob.glob(os.path.join(glob.escape(pages.ROOT), "models", f"plamo*-{size}-*.gguf")): return f"{size}のモデルが入っていません"

class Work(QObject):
    said = Signal(str)
    def __init__(self, window):
        super().__init__(window); ctypes.windll.kernel32.CreateMutexW(None, False, where.OPEN); self.w, self.auto, self.started, self.was = window, window.places.get("auto", True), 0, False; self.run = set()  # run: the sentences asked for by "to the end"
        self.worker = translate.Worker(); self.worker.hold = lambda: window.letters.running or answers(18090)  # the second reader (Surya) has the memory
        self.worker.start(); self.settle = QTimer(self, singleShot=True, interval=500, timeout=self.next)
    def left(self):
        with self.worker.wake: return len(self.worker.todo) + bool(self.worker.now)
    def next(self):
        down = self.worker.down
        if self.worker.owed: self.worker.again()
        if down: self.resume()
        self.follow()
    # to the end of the paper; it is remembered, and goes on when the paper is opened again
    def goal(self): return self.w.places.get("through", {}).get(self.w.paper.name)
    def rest(self, n):
        """What is still to be translated from this page on: a paragraph stays together, the notes come after the text of their page"""
        P = self.w.paper; first = {}
        for s in P.doc["sentences"]: first.setdefault((s.get("par"), s["kind"]), s["pages"][0])
        L = [s for s in P.doc["sentences"] if s["pages"][-1] >= n and s["kind"] not in ("literature", "figure") and P.lacks(s, self.worker.engine)]
        return [s["id"] for s in sorted(L, key=lambda s: (s["pages"][0], 1) if s["kind"] == "note" or s.get("par") is None else (first[s["par"], s["kind"]], 0))]
    def through(self):
        if self.w.paper.japanese: return
        if no := lacking(self.worker.engine): return self.said.emit(no)
        n = self.w.n; ids = self.rest(n); time = minutes(self.w.paper, ids, self.worker.engine)
        if not ids: return self.said.emit("最後まで翻訳済みです")
        if not time: return self.begin(n)
        self.sure = Sure(self.w, "{page}から最後まで：{n}文".format(page=self.w.paper.page(n), n=len(ids)) + time, lambda: self.begin(n)); self.sure.open()
    def begin(self, n): self.w.places.setdefault("through", {})[self.w.paper.name] = n; self.w.save.start(); self.resume()
    def resume(self):
        n = self.goal()
        if not n: return
        if self.w.paper.japanese: return self.give_up()
        with self.worker.wake: self.worker.todo = [j for j in self.worker.todo if j[5] or j[1] not in self.run]
        ids = self.rest(n); self.run = set(ids); self.ask(ids)
        if not ids: self.give_up()
        elif self.auto: self.settle.start()  # what is in view goes first
    def give_up(self):
        if self.w.places.get("through", {}).pop(self.w.paper.name, None): self.w.save.start()
    def follow(self):
        """What is in view, then the page after it, their notes, and the two pages after that"""
        w, P = self.w, self.w.paper
        if not self.auto or w.isMinimized() or w.behind.on or P.japanese: return
        if no := lacking(self.worker.engine): return self.said.emit(no)
        seen = w.right.top(); L = [s for n in (w.n, w.n + 1) for s in P.on.get(n, []) if n == w.n or s["pages"][0] == n]; L = [s for s in L if P.lacks(s, self.worker.engine)]
        text, notes = [s["id"] for s in L if s["kind"] != "note"], [s["id"] for s in L if s["kind"] == "note"]
        if not w.facing:  # notes printed at the end of the book stand beside the text here
            notes += [x["id"] for s in L if s["pages"][0] == w.n for l in s["links"] for x in P.notes.get(P.goal(l), []) if x["id"] not in notes and P.lacks(x, self.worker.engine)]
        order = {s["id"]: k for k, s in enumerate(P.doc["sentences"])}; top = order.get(seen[0], 0) if seen else 0; text = [i for i in text if order[i] >= top] + [i for i in text if order[i] < top]
        for n in range(w.n + 2, w.n + (4 if w.facing else 11)):  # 通読 goes on without a stop
            M = [s for s in P.on.get(n, []) if s["pages"][0] == n and s["id"] not in notes and P.lacks(s, self.worker.engine)]; notes += [s["id"] for s in sorted(M, key=lambda s: s["kind"] == "note")]
            if not w.facing: had = set(notes); notes += [x["id"] for s in M for l in s["links"] for x in P.notes.get(P.goal(l), []) if x["id"] not in had and P.lacks(x, self.worker.engine)]
        self.worker.add(P.store, P.doc, text + notes, auto=True); self.was = self.was or self.left() > 0; w.watch.start(400)
    def use(self, engine):
        """8B or 2B for this paper"""
        self.worker.use(engine)
        if self.auto: self.settle.start()
    def ask(self, ids, force=False, engine=None, anew=False):
        P = self.w.paper; ids = [i for i in ids if i in P.by and P.foreign(P.by[i])]
        if not ids: return 0
        if no := lacking(engine or self.worker.engine): self.said.emit(no); return 0
        n = self.worker.add(self.w.paper.store, self.w.paper.doc, ids, force, engine=engine, anew=anew); self.was = self.was or n > 0; self.w.watch.start(400); return n
    def again(self, ids):
        """Once more, by the model that is chosen; but what the large one has translated is not left to the small one"""
        return self.ask(ids, True, translate.FULL if self.worker.engine == translate.FULL else None)
    def mended(self, before):
        """The letters were put right: what reads otherwise now is translated once more, all of it together, and so is what was not there before where the page is translated. before: the sentences as they read. One's own translations stay."""
        P = self.w.paper; S, D = P.store, P.store.drafts; there = {n for s in P.doc["sentences"] if s["id"] in D for n in s["pages"]}; own = lambda i: (m := S.mine.get(i)) and m["use"]
        self.again([s["id"] for s in P.doc["sentences"] if s["kind"] not in ("literature", "figure") and P.foreign(s) and not own(s["id"]) and (D[s["id"]]["source"] != s["text"] if s["id"] in D else s["text"] not in before and there & set(s["pages"]))])
    def set_auto(self, on):
        self.auto = on; self.w.places["auto"] = on; self.w.save.start()
        if on: self.follow()
    def stop(self): self.worker.stop(); self.was = False
    def tell(self):
        """-> what the status line says now"""
        n = self.left(); goal = self.goal()
        if goal and not n and not self.worker.down: self.give_up()
        if self.worker.down and not self.worker.hold():
            there = answers(18080)
            if not there and time.time() - self.started > 180: self.started = time.time(); subprocess.Popen(["cmd", "/c", "start", "/min", "", os.path.join(pages.ROOT, "start-plamo.cmd"), "reader"], creationflags=subprocess.CREATE_NO_WINDOW)
            if there or time.time() - self.started < 180:
                if (self.auto or goal or self.worker.owed) and not self.settle.isActive(): self.settle.start(4000)
                return "PLaMo起動中…"
        if self.worker.error and not (goal and n): return self.worker.error
        if n: return "文字認識待ち… 残り{n}文".format(n=n) if self.worker.hold() else "翻訳中… 残り{n}文".format(n=n) + (minutes(self.w.paper, range(n), self.worker.engine) if goal else "")
        if self.was: self.was = False; return "翻訳完了"
        return None

def row(*things):
    h = QHBoxLayout()
    for t in things: h.addWidget(t)
    h.addStretch(1); return h
def button(text, f, on=True): b = QPushButton(text); b.setAutoDefault(False); b.setEnabled(on); b.clicked.connect(lambda _=0: f()); return b

class Sure(QDialog):
    """To the end of the paper: how much that is, before it begins"""
    def __init__(self, window, text, f):
        super().__init__(window); self.setWindowTitle("最後まで翻訳"); box = QVBoxLayout(self); self.label = QLabel(text); self.go = button("始める", self.accept); self.go.setDefault(True); self.accepted.connect(f)
        box.addWidget(self.label); box.addWidget(QLabel("PLaMo翻訳：2B" if window.work.worker.engine == translate.LIGHT else "PLaMo翻訳：8B")); box.addLayout(row(self.go, button("キャンセル", self.reject)))

class KeepWord(QDialog):
    """Which word, in which forms, in this paper or in all; in German with those of its family that the reader ticks"""
    GROUPS = dict(derived="派生語", before="前に付く複合語", after="後ろに付く複合語")
    def __init__(self, window, words, first=""):
        super().__init__(window); self.w = window; self.setWindowTitle("術語に指定"); self.setMinimumWidth(460); self.box = QVBoxLayout(self)
        self.choice = QComboBox(); self.choice.setEditable(True); self.choice.addItems(words); self.choice.setAccessibleName("語"); self.choice.setEditText(first); self.forms = QLabel(); self.forms.setWordWrap(True); self.forms.hide()
        self.scope = scope(); self.scope.setCurrentIndex(1); self.scope.currentIndexChanged.connect(lambda _: self.ready()); self.yes, self.no = button("指定", lambda: self.add(self.scope.currentIndex() == 0)), button("キャンセル", self.reject); self.more = QLabel(); self.more.setWordWrap(True); self.more.linkActivated.connect(self.choice.setEditText)
        self.tree = QTreeWidget(); self.tree.setHeaderHidden(True); self.tree.setAccessibleName("関連語"); self.tree.setMinimumHeight(300); self.tree.itemChanged.connect(lambda *_: self.ready()); self.tree.hide(); self.kin = button("関連語", self.unfold); line = row(self.yes, self.kin, self.scope, self.no)
        self.box.addWidget(self.choice); self.box.addWidget(self.forms); self.box.addWidget(self.tree); self.box.addLayout(line); self.box.addWidget(self.more); self.choice.editTextChanged.connect(self.typed); self.typed()
    def typed(self, *_):
        """Nothing of the paper is looked at to put a word in, neither at opening nor at typing"""
        self.fill({}); self.more.hide(); self.kin.setEnabled(bool(self.text())); self.ready()
    def text(self): t = terms.clean(self.choice.currentText()); return t if len(t) <= 60 and re.search(r"[^\W\d]", t) else ""
    def unfold(self):
        """Its family is looked for only when it is asked for"""
        P = self.w.paper; S, lang = P.doc["sentences"], P.store.lang; self.kin.setEnabled(False)
        if not hasattr(P, "index"): P.index = keep.Index()
        try: f = keep.look(self.text(), S, lang, P.index)
        except ValueError: return
        if lang == "de": return self.fill(keep.family(f["word"], S, P.index, {w for L in P.store.words() for w in L}))
        self.more.setText("　".join(f'<a href="{a}">{a}</a>' for a, _ in f["compounds"])); self.more.setVisible(bool(f["compounds"]))
    def fill(self, family):
        self.tree.blockSignals(True); self.tree.clear()
        for g, L in family.items():
            if not L: continue
            top = QTreeWidgetItem(self.tree, [self.GROUPS[g]]); top.setFlags(top.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
            for words, _, ids in L: i = QTreeWidgetItem(top, ["、".join(words)]); i.setData(0, Qt.UserRole, (words, ids)); i.setFlags((i.flags() | Qt.ItemIsUserCheckable)); i.setCheckState(0, Qt.Unchecked)
            top.setExpanded(True)
        self.tree.setVisible(self.tree.topLevelItemCount() > 0); self.tree.blockSignals(False); QTimer.singleShot(0, self.adjustSize)
    def ticked(self):
        """-> the words that are ticked, the sentences they are in"""
        words, ids = [], set()
        for t in map(self.tree.topLevelItem, range(self.tree.topLevelItemCount())):
            for i in map(t.child, range(t.childCount())):
                if i.checkState(0) == Qt.Checked: w, s = i.data(0, Qt.UserRole); words += w; ids |= set(s)
        return words, ids
    def ready(self):
        w, words = self.text(), self.ticked()[0]
        self.yes.setEnabled(bool(w and (words or w not in self.w.paper.store.words()[self.scope.currentIndex() == 0])))
    def add(self, everywhere):
        P = self.w.paper; words, ids = self.ticked(); old = P.store.words()
        try: word, at = keep.listed(self.text(), P.doc["sentences"], P.store.lang)
        except ValueError: return
        if not words or word not in [*old[0], *old[1]]: words = [word, *words]; ids |= set(at)  # what is a term already stays where it is when others join it
        P.store.keep(words, everywhere); P.pattern = P.store.pattern(); ids = due(P, ids); self.w.words_changed()
        for x in (self.choice, self.yes, self.scope, self.no, self.more, self.tree, self.kin): x.hide()
        self.forms.setText("、".join(f"<b>{w}</b>" for w in words)); self.forms.show(); self.adjustSize(); self.box.addLayout(row(button("{n}文を再翻訳".format(n=len(ids)) + minutes(P, ids), lambda: (self.w.work.ask(ids, True), self.accept())), button("今後の訳のみ", self.accept)) if ids else row(button("閉じる", self.accept)))

class Term(QDialog):
    """How a word is to be translated from now on"""
    def __init__(self, window, s, words, first="", ja=""):
        super().__init__(window); self.w = window; self.setWindowTitle("用語集に追加"); self.setMinimumWidth(460); self.box = QVBoxLayout(self); D = window.paper.doc; self.lang = translate.language(s["text"], D["language"])
        self.choice = QComboBox(); self.choice.setEditable(True); self.choice.addItems(words); self.choice.setAccessibleName("原語"); self.choice.setEditText(first); self.line = QLineEdit(ja); self.line.setPlaceholderText("訳語"); self.line.setAccessibleName("訳語"); self.forms = QLabel(); self.forms.setWordWrap(True)
        self.keepb, self.off, self.no = button("保存", self.put), button("削除", self.drop), button("キャンセル", self.reject)
        for x in (self.choice, self.line, self.forms): self.box.addWidget(x)
        self.box.addLayout(row(self.keepb, self.off, self.no)); self.choice.editTextChanged.connect(self.look); self.line.textChanged.connect(self.ready); self.line.returnPressed.connect(self.put); self.look(); (self.line if first else self.choice).setFocus()
    def look(self, *_):
        """Only the glossary is looked at while the reader types, never the paper"""
        self.word = terms.clean(self.choice.currentText()); self.old = terms.entry(self.word, self.lang); self.word = self.old[2] if self.old else self.word
        self.forms.setText(f"<b>{html.escape(self.word)}</b>　" + "いまの訳語：{ja}".format(ja=html.escape(self.old[3])) if self.old else ""); self.off.setEnabled(bool(self.old)); self.ready()
    def ready(self, *_): ja = terms.clean(self.line.text()); self.keepb.setEnabled(bool(self.word and ja and not (self.old and self.old[3] == ja)))
    def put(self):
        if not self.keepb.isEnabled(): return
        if not self.old:  # a new word goes in as it stands in dictionaries, if the paper has it so
            try: self.word = keep.listed(self.word, self.w.paper.doc["sentences"], self.lang)[0]
            except ValueError: pass
        self.after(terms.put(self.word, self.line.text(), self.lang))
    def drop(self): terms.drop(self.word, self.lang); self.w.words_changed(); self.accept()
    def after(self, src):
        P = self.w.paper; ids = terms.settle(P, src, self.lang); self.w.words_changed()
        for x in (self.choice, self.line, self.keepb, self.off, self.no): x.hide()
        self.forms.setText(f"<b>{html.escape(src)}</b> → {html.escape(terms.clean(self.line.text()))}"); self.box.addLayout(row(button("{n}文を再翻訳".format(n=len(ids)) + minutes(P, ids), lambda: (self.w.work.ask(ids, True, anew=True), self.accept())), button("今後の訳のみ", self.accept)) if ids else row(button("閉じる", self.accept)))

class NewWord(QDialog):
    """A word to be put into the glossary, with its translation"""
    def __init__(self, parent):
        super().__init__(parent); self.setWindowTitle("用語集に追加"); self.setMinimumWidth(360); self.src, self.ja = QLineEdit(), QLineEdit(); box = QVBoxLayout(self); form = QFormLayout(); form.addRow("原語", self.src); form.addRow("訳語", self.ja)
        yes = button("追加", self.accept, False); yes.setDefault(True); [x.textChanged.connect(lambda _: yes.setEnabled(bool(terms.clean(self.src.text()) and terms.clean(self.ja.text())))) for x in (self.src, self.ja)]; box.addLayout(form); box.addLayout(row(yes, button("キャンセル", self.reject)))

class Glossary(QDialog):
    """Every word of the glossaries that counts for this paper, whichever list it stands in: it can be looked up, given another translation, or taken out. What is to be translated again waits until the reader says so."""
    def __init__(self, window):
        super().__init__(window); self.w = window; self.lang = window.paper.doc["language"]; self.setWindowTitle("用語集（{name}）".format(name=dict(de="ドイツ語", en="英語").get(self.lang, self.lang))); self.setMinimumSize(520, 560); box = QVBoxLayout(self); self.due, self.by = {}, (0, False)  # due: {word: the drafts that say something else since it was changed}; by: the column it is put in order by, and whether from the end
        self.line = QLineEdit(); self.line.setPlaceholderText("検索"); self.line.setAccessibleName("検索"); self.line.textChanged.connect(lambda _: self.fill())
        self.table = QTableWidget(0, 3); self.table.setAccessibleName("用語集"); self.table.setHorizontalHeaderLabels(["原語", "訳語", "文"]); self.table.verticalHeader().hide(); h = self.table.horizontalHeader(); h.setSectionResizeMode(QHeaderView.Stretch); h.setSectionResizeMode(2, QHeaderView.Fixed); self.table.setColumnWidth(2, 64); h.setSectionsClickable(True); h.sectionClicked.connect(self.sort); self.table.setSelectionBehavior(QAbstractItemView.SelectRows); self.table.itemChanged.connect(self.changed); self.table.itemSelectionChanged.connect(lambda: self.off.setEnabled(bool(self.chosen())))
        self.off = button("削除", self.drop, False); self.again = button("", lambda: (window.work.ask(self.ids(), True, anew=True), self.accept())); key = QShortcut(QKeySequence("Delete"), self.table); key.setContext(Qt.WidgetShortcut); key.activated.connect(self.drop)
        for x in (self.line, self.table): box.addWidget(x)
        box.addLayout(row(button("追加", self.add), self.off, self.again, button("閉じる", self.accept))); self.count(); self.was = {a: b for a, b, _ in self.G}; self.fill()
    def count(self):
        """At opening and after a change, never while the reader types"""
        self.G = terms.counting(self.lang); self.at = {a: f for a, _, f in self.G}; self.felt = terms.felt(self.w.paper, self.G, self.lang)
    def fill(self, on=None):
        """on: the word to stand on. Beside each: how many sentences of this paper were translated with it"""
        t = keep.fold(self.line.text().strip()).lower(); G, felt = self.G, self.felt; bare = lambda t: "".join(c for c in unicodedata.normalize("NFD", t.casefold()) if not unicodedata.combining(c))
        L = sorted(((a, b, len(felt.get(a, set()) | set(self.due.get(a, ())))) for a, b, _ in G if t in keep.fold(a).lower() or t in keep.fold(b).lower()), key=lambda x: (bare(x[0]), x[0])); c, back = self.by; L.sort(key=lambda x: x[2] if c == 2 else bare(x[c]), reverse=back)
        self.table.blockSignals(True); self.table.clearSelection(); self.table.setRowCount(len(L))
        for k, x in enumerate(L):
            for c, t in enumerate(x): i = QTableWidgetItem(str(t)); i.setFlags(i.flags() if c == 1 else i.flags() & ~Qt.ItemIsEditable); self.table.setItem(k, c, i)
        self.table.blockSignals(False); k = next((k for k, x in enumerate(L) if x[0] == on), None)
        if k is not None: self.table.setCurrentCell(k, 1); self.table.scrollToItem(self.table.item(k, 0), QAbstractItemView.PositionAtCenter)
        self.off.setEnabled(bool(self.chosen())); ids = self.ids(); self.again.setVisible(bool(ids)); self.again.setText("{n}文を再翻訳".format(n=len(ids)) + minutes(self.w.paper, ids))
    def sort(self, c):
        """A click on a heading: in order by it, a second one the other way round. The numbers begin with the largest: a word that is felt too much is found there."""
        self.by = c, not self.by[1] if self.by[0] == c else c == 2; h = self.table.horizontalHeader(); h.setSortIndicatorShown(True); h.setSortIndicator(c, Qt.DescendingOrder if self.by[1] else Qt.AscendingOrder); self.fill(); self.table.scrollToTop()
    def ids(self): P = self.w.paper; return sorted({i for L in self.due.values() for i in L if i in P.by}, key=P.at.get)
    def said(self): return {a: b for a, b, _ in self.G}
    def chosen(self): return [self.table.item(x.row(), 0).text() for x in self.table.selectionModel().selectedRows()]
    def changed(self, i):
        src, ja = self.table.item(i.row(), 0).text(), terms.clean(i.text())
        if ja and ja != self.said().get(src): self.put(src, ja)
        QTimer.singleShot(0, lambda: self.fill(src))  # not while the cell is still being written
    def put(self, src, ja): terms.change(src, ja, self.at[src]); ids = terms.settle(self.w.paper, src, self.lang); self.due.pop(src, None) if self.was.get(src) == ja else self.due.update({src: ids}); self.count(); self.w.words_changed()  # as it was at first: nothing to do
    def drop(self):
        for src in (L := self.chosen()): terms.change(src, None, self.at[src]); self.due[src] = terms.gone(self.w.paper, src, self.lang)
        if L: self.count(); self.w.words_changed(); self.fill()
    def add(self):
        d = NewWord(self)
        if d.exec(): self.enter(terms.clean(d.src.text()), terms.clean(d.ja.text()))
    def enter(self, src, ja):
        """A word that is there already gets this translation"""
        G = self.said(); old = src if src in G else next((a for a in G if a.lower() == src.lower()), None)
        if not old:
            try: src = keep.listed(src, self.w.paper.doc["sentences"], self.lang)[0]  # as it stands in dictionaries, if the paper has it so
            except ValueError: pass
            old = src if src in G else None
        if not old: terms.append(src, ja, self.lang); old = src; self.count()
        self.put(old, ja); self.line.blockSignals(True); self.line.clear(); self.line.blockSignals(False); self.fill(old)

class Original(QDialog):
    """Which book in Zotero is the original of this translation, for all papers"""
    def __init__(self, window, r):
        super().__init__(window); self.w, self.r = window, r; self.setWindowTitle("原著"); self.setMinimumSize(560, 360); box = QVBoxLayout(self); t = QLabel(html.escape(r.found.book())); t.setWordWrap(True); self.line = QLineEdit(); self.line.setPlaceholderText("検索"); self.line.setAccessibleName("検索"); self.list = QListWidget(); self.list.setAccessibleName("原著")
        self.yes, self.off = button("指定", self.put, False), button("削除", self.drop); self.off.setEnabled(bool(window.original(r))); self.yes.setDefault(True)
        for x in (t, self.line, self.list): box.addWidget(x)
        box.addLayout(row(self.yes, self.off, button("キャンセル", self.reject))); self.line.textChanged.connect(self.fill); self.list.currentRowChanged.connect(lambda k: self.yes.setEnabled(k >= 0)); self.list.itemDoubleClicked.connect(lambda _: self.put()); self.fill(); self.list.setFocus()
    def fill(self, *_):
        now, own = self.w.original(self.r), self.w.key_of(self.r); self.list.clear()
        for i in refer.originals(self.r, self.w.shelf.items, self.line.text(), translate.language(self.r.found.book(), self.w.paper.doc["language"]) == "de"):
            if i["key"] == own: continue
            x = QListWidgetItem(refer.called(i)); x.setData(Qt.UserRole, i["key"]); self.list.addItem(x)
            if i["key"] == now: self.list.setCurrentItem(x)
        self.yes.setEnabled(self.list.currentRow() >= 0)
    def put(self):
        if x := self.list.currentItem(): self.w.bind("original", self.r, x.data(Qt.UserRole)); self.accept()
    def drop(self): self.w.bind("original", self.r, None); self.accept()

def due(P, among=None):
    """Drafts in which a kept word is still translated"""
    out = []
    for i in P.store.drafts:
        if i not in P.by or among is not None and i not in among: continue
        m = P.store.mine.get(i)
        if P.store.drafts[i]["source"] == P.by[i]["text"] and not (m and m["use"]) and P.store.missing(i, P.pattern): out.append(i)
    return out

class KeptWords(QDialog):
    def __init__(self, window):
        super().__init__(window); self.w = window; self.setWindowTitle("術語に指定"); self.setMinimumSize(420, 320); box = QVBoxLayout(self); self.list = QListWidget(); self.list.setAccessibleName("術語"); box.addWidget(self.list)
        self.off = button("削除", self.remove); self.again = button("", lambda: (window.work.ask(self.ids, True), self.accept())); small = QCheckBox("ルビ表示"); small.setChecked(window.places.get("small", True)); small.toggled.connect(window.set_small)
        box.addLayout(row(button("追加", self.add), self.off, self.again, button("閉じる", self.accept))); box.addWidget(small); self.fill()
    def fill(self):
        P = self.w.paper; self.list.clear(); here, everywhere = P.store.words(); self.ids = due(P)
        for a, n in zip(here + everywhere, keep.spread(here + everywhere, P.doc["sentences"], P.store.lang)):
            i = QListWidgetItem(f"{a}　" + "{n}文".format(n=n) + ("・すべての論文" if a in everywhere else "")); i.setData(Qt.UserRole, a); self.list.addItem(i)
        self.off.setEnabled(self.list.count() > 0); self.again.setVisible(bool(self.ids)); self.again.setText("{n}文を再翻訳".format(n=len(self.ids)) + minutes(P, self.ids))
    def add(self): KeepWord(self.w, []).exec(); self.fill()
    def remove(self):
        i = self.list.currentItem() or self.list.item(0)
        if i: self.w.paper.store.keep(i.data(Qt.UserRole), on=False); self.w.words_changed(); self.fill()

def scope():
    c = QComboBox(); c.addItems(["すべての論文", "この論文のみ"]); c.setAccessibleName("範囲"); return c

class Person(QDialog):
    """A name to be put in, with its katakana"""
    def __init__(self, parent):
        super().__init__(parent); self.setWindowTitle("人名の追加"); self.name, self.kana, self.scope = QLineEdit(), QLineEdit(), scope(); box = QVBoxLayout(self); form = QFormLayout(); form.addRow("原語", self.name); form.addRow("カナ", self.kana); form.addRow("範囲", self.scope)
        yes = button("追加", self.accept, False); yes.setDefault(True); self.name.textChanged.connect(lambda t: yes.setEnabled(bool(t.strip()))); box.addLayout(form); box.addLayout(row(yes, button("キャンセル", self.reject)))

class Names(QDialog):
    """The persons of the paper and their katakana; those who may be missing, and the spellings for all papers, have a tab of their own.
    A new spelling shows at once in every draft; an empty one says: no person, in this paper."""
    LIST, NEW, ALL = range(3)
    def __init__(self, window, first=None):
        super().__init__(window); self.w = window; self.setWindowTitle("人名"); self.setMinimumSize(460, 480); box = QVBoxLayout(self); P = window.paper; self.count, self.asked = collections.Counter(), {}
        self.tabs = QTabBar(); self.tabs.setExpanding(False); self.tabs.setDrawBase(False); [self.tabs.addTab(t) for t in ("一覧", "候補", "すべての論文")]
        self.table = QTableWidget(0, 3); self.table.setAccessibleName("人名"); self.table.setHorizontalHeaderLabels(["原語", "カナ", "文"]); self.table.verticalHeader().hide(); h = self.table.horizontalHeader(); h.setSectionResizeMode(QHeaderView.Stretch); h.setSectionResizeMode(2, QHeaderView.Fixed); self.table.setColumnWidth(2, 64)
        self.by = None; h.setSectionsClickable(True); h.sectionClicked.connect(self.sort)  # by: the column it is put in order by, and whether from the end; None: what is open first, then the most frequent
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows); self.table.setSelectionMode(QAbstractItemView.SingleSelection); self.other = QLabel(); self.other.setWordWrap(True); self.other.linkActivated.connect(self.take)
        self.yes, self.no, self.more, self.gone, self.scope = button("採用", lambda: self.judge(True)), button("不採用", lambda: self.judge(False)), button("追加", self.add), button("削除", self.remove), scope(); self.scope.activated.connect(self.move_)
        top = QVBoxLayout(); top.setSpacing(0); top.addWidget(self.tabs); top.addWidget(self.table); box.addLayout(top); box.addWidget(self.other); box.addLayout(row(self.yes, self.no, self.more, self.gone, self.scope, button("閉じる", self.accept))); self.tally([*P.store.people, *P.store.candidates(), *P.store.common]); self.fill(first)
        self.tabs.currentChanged.connect(lambda _: self.fill()); self.table.itemChanged.connect(self.changed); self.table.currentCellChanged.connect(lambda *a: self.show_other())
        if first: self.table.editItem(self.table.item(self.table.currentRow(), 1)) if self.table.currentRow() >= 0 else None
    def tally(self, people):
        full = self.w.paper.store.full
        for s in self.w.paper.doc["sentences"]: self.count.update({w for w, _ in names.find(s["text"], people, full)})
    def sort(self, c):
        """A click on a heading: in order by it, a second one the other way round. The numbers begin with the largest."""
        self.by = c, not self.by[1] if self.by and self.by[0] == c else c == 2; h = self.table.horizontalHeader(); h.setSortIndicatorShown(True); h.setSortIndicator(c, Qt.DescendingOrder if self.by[1] else Qt.AscendingOrder); self.fill(); self.table.scrollToTop(); self.table.setFocus()
    def in_order(self, L, kana):
        if not self.by: return L
        c, back = self.by; bare = lambda t: "".join(x for x in unicodedata.normalize("NFD", t.casefold()) if not unicodedata.combining(x)); L = sorted(L, key=lambda w: (bare(w), w))
        if c == 0: return L[::-1] if back else L
        if c == 2: return sorted(L, key=lambda w: self.count[w], reverse=back)
        return sorted((w for w in L if kana(w)), key=lambda w: (bare(kana(w)), kana(w)), reverse=back) + [w for w in L if not kana(w)]  # those without any stay at the end
    def fill(self, on=None, row=0):
        """on: the name to stand on, in whichever tab it is; or else the row"""
        S = self.w.paper.store; spell, self.found = S.persons(); self.new = S.candidates(); L = sorted({*S.people, *spell}, key=lambda w: (w not in S.unsure, not spell.get(w), -self.count[w], w)); tab = self.tabs.currentIndex()
        for x in (self.table, self.tabs): x.blockSignals(True)
        if tab != self.ALL or on not in S.common:
            if on in L or on in self.new: self.tabs.setCurrentIndex(self.LIST if on in L else self.NEW)
        self.tabs.setTabText(self.NEW, "候補（{n}）".format(n=len(self.new)) if self.new else "候補"); tab = self.tabs.currentIndex()
        if tab == self.NEW: L, spell = self.new, S.common
        elif tab == self.ALL: L, spell = sorted(S.common), S.common
        kana = lambda w: "／".join(S.unsure[w]) if tab == self.LIST and w in S.unsure else spell.get(w, ""); L = self.in_order(L, kana); self.table.setRowCount(len(L))
        for k, w in enumerate(L):
            for c, t in enumerate((w, kana(w), str(self.count[w]))): i = QTableWidgetItem(t); i.setFlags(i.flags() if c == 1 else i.flags() & ~Qt.ItemIsEditable); self.table.setItem(k, c, i)
        if L: self.table.setCurrentCell(L.index(on) if on in L else min(row, len(L) - 1), int(not self.by or self.by[0] != 0))  # in order by the names, to type goes to the name
        for x in (self.table, self.tabs): x.blockSignals(False)
        for b, there in ((self.yes, tab == self.NEW), (self.no, tab == self.NEW), (self.more, tab == self.LIST), (self.gone, tab != self.NEW), (self.scope, tab != self.ALL)): b.setVisible(there)
        self.show_other()
    def later(self, *a): QTimer.singleShot(0, lambda: self.fill(*a))
    def name(self): i = self.table.item(self.table.currentRow(), 0); return i.text() if i else None
    def everywhere(self, w):
        """Is what is written for this name now for all papers? So it is unless the reader has said otherwise, now or before."""
        return self.asked.get(w, not self.w.paper.store.own_names().get(w))
    def show_other(self):
        w, S, tab = self.name(), self.w.paper.store, self.tabs.currentIndex(); [b.setEnabled(bool(w)) for b in (self.yes, self.no, self.scope)]; self.gone.setEnabled(bool(w) and (tab == self.ALL or S.added(w))); self.scope.setCurrentIndex(int(bool(w) and not self.everywhere(w)))
        link = lambda t: f'<a href="{t}">{t}</a>'
        if w and tab == self.NEW:
            s = next((t for t in S.texts if names.find(t, [w], S.full)), ""); at = max(0, s.find(w) - 70); esc = pages.esc
            return self.other.setText(("…" if at else "") + esc(s[at:at + 220]).replace(esc(w), f"<b>{esc(w)}</b>") + ("…" if at + 220 < len(s) else ""))
        if w and tab == self.LIST and w in S.unsure: return self.other.setText("　".join(map(link, S.unsure[w])))
        c = self.found.get(w, {}) if tab == self.LIST else {}; self.other.setText("下訳での表記：" + "　".join(f"{link(t)} {n}" for t, n in sorted(c.items(), key=lambda x: -x[1])) if c else "")
    def changed(self, i):
        w, t = self.table.item(i.row(), 0).text(), i.text().strip(); tab = self.tabs.currentIndex()
        if "／" in t or not t and tab != self.LIST: self.later(None, i.row())
        elif tab == self.ALL: self.w.paper.store.call_all(w, t); self.w.words_changed(); self.later(w)
        elif tab == self.NEW: self.judge(True, t, i.row())  # to write how it is spelt is to take it
        else: self.put(w, t)
    def take(self, kana):
        w = self.name()
        if w in self.w.paper.store.unsure: self.asked[w] = False  # two persons: which of them is meant is said for each paper
        self.put(w, kana)
    def put(self, name, kana): self.w.paper.store.call(name, kana, self.everywhere(name)); self.asked.pop(name, None); self.w.words_changed(); self.later(name)
    def move_(self, k):
        """What the reader has written goes over to all papers, or stays with this one"""
        w, S = self.name(), self.w.paper.store; own = S.own_names().get(w); self.asked[w] = not k
        if self.tabs.currentIndex() == self.LIST and w not in S.unsure and (own if k == 0 else not own and S.common.get(w)): self.put(w, own or S.common[w])
    def judge(self, yes, kana=None, at=None):
        at = self.table.currentRow() if at is None else at; w = self.table.item(at, 0).text(); S = self.w.paper.store; S.judge(w, yes, S.sentences)
        if yes and not kana and not self.everywhere(w): kana = S.common.get(w)
        if kana: S.call(w, kana, self.everywhere(w))
        self.asked.pop(w, None)
        if yes: self.w.words_changed()
        self.later(None, at)
    def remove(self):
        at, w, S = self.table.currentRow(), self.name(), self.w.paper.store
        if self.tabs.currentIndex() == self.ALL: S.call_all(w, None)
        else: S.forget(w, S.sentences)
        self.w.words_changed(); self.later(None, at)
    def add(self):
        d = Person(self)
        if d.exec(): self.enter(d.name.text().strip(), d.kana.text().strip(), d.scope.currentIndex() == 0)
    def enter(self, name, kana, everywhere=True):
        S = self.w.paper.store; name = " ".join(name.split())
        if name not in self.count: self.tally([name])
        if name not in S.people: S.judge(name, True, S.sentences)
        if kana: S.call(name, kana, everywhere)
        self.w.words_changed(); self.fill(name)
