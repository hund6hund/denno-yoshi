"""Which paper: a list under the button at the top left, the one read last first. Sorting them is Zotero's business; nothing is ever deleted here."""
import glob, json, os, re, time
from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt
from PySide6.QtGui import QFont, QPalette
from PySide6.QtWidgets import QFrame, QLineEdit, QListWidget, QListWidgetItem, QMenu, QStyle, QStyledItemDelegate, QVBoxLayout
import library, night, pages
SEEN = 12  # so many at a glance, the others by scrolling

def called(name, label, title):
    """-> (author and year, title). A paper from before it came through Zotero has only the name of its folder."""
    if label != name and (m := re.match(r"(.{1,60}?\b\d{4}[a-z]?)\s+(.+)", label)): return m[1], m[2]
    m = re.fullmatch(r"(.+?)-(\d{4}[a-z]?)", name); return (" ".join(w.capitalize() for w in m[1].split("-")) + " " + m[2] if m else label), title or ""

def about(name, places):
    """What the list says of a paper. Reading a whole book for it takes a while, so it is kept in places until something changes."""
    d = os.path.join(pages.READER, "data", name); seen = places.get("papers", {}).get(name, {}); made = sorted(glob.glob(os.path.join(d, "drafts*.json"))) + [os.path.join(d, "mine.json")]
    stamp = [round(os.path.getmtime(f), 2) if os.path.exists(f) else 0 for f in [os.path.join(d, "doc.json"), os.path.join(d, "zotero.json"), *made]]; kept = places.setdefault("list", {}); x = kept.get(name)
    if not x or x["stamp"] != stamp:
        doc = json.load(open(os.path.join(d, "doc.json"), encoding="utf-8")); who, title = called(name, library.label(d), doc["title"]); text = {s["id"] for s in doc["sentences"] if s["kind"] in ("body", "quote")}; done = set()
        for f in made:
            if os.path.exists(f): done |= json.load(open(f, encoding="utf-8")).keys() & text
        k = seen.get("page"); label = doc["pages"][k - 1]["label"] if k and k <= len(doc["pages"]) else ""
        part = 100 * len(done) / max(1, len(text)); x = kept[name] = dict(stamp=stamp, who=who, title=title, done=max(1, int(part)) if done else 0, label=label or "", ja=doc["language"] == "ja")
    return dict(x, name=name, page=seen.get("label", x["label"]) if seen.get("at") else "", at=seen.get("at", 0))

class Row(QStyledItemDelegate):
    def sizeHint(self, o, i): return QSize(640, 30)
    def paint(self, p, o, i):
        x = i.data(Qt.UserRole); r = o.rect.adjusted(2, 1, -2, -1); p.save(); o.state |= QStyle.State_Active; o.widget.style().drawPrimitive(QStyle.PE_PanelItemViewItem, o, p, o.widget)
        bold = QFont(o.font); bold.setBold(True); m = o.fontMetrics; at = r.left() + 10; right = r.right() - 10
        def put(text, x0, w, font=o.font, colour=None, align=Qt.AlignLeft): p.setFont(font); p.setPen(colour or o.palette.color(QPalette.Text)); p.drawText(QRect(x0, r.top(), w, r.height()), align | Qt.AlignVCenter, p.fontMetrics().elidedText(text, Qt.ElideRight, w))
        put(x["who"], at, 122, bold); put(x["title"], at + 132, right - 170 - at - 132, colour=None)
        put("{n}ページ".format(n=x["page"]) if x["page"] else "", right - 158, 86, colour=night.colour("#666", "#a09d97"), align=Qt.AlignRight); put("" if x["ja"] else "訳 {n}%".format(n=x["done"]) if x["done"] else "未訳", right - 62, 62, colour=night.colour("#666", "#a09d97"), align=Qt.AlignRight); p.restore()

class Papers(QFrame):
    def __init__(self, window):
        super().__init__(window, Qt.Popup); self.w = window; self.shut, self.same = 0, False; self.setFrameShape(QFrame.StyledPanel)
        box = QVBoxLayout(self); box.setContentsMargins(8, 8, 8, 8); self.line = QLineEdit(); self.line.setPlaceholderText("検索"); self.line.setAccessibleName("検索"); self.list = QListWidget(); self.list.setFrameShape(QFrame.NoFrame); self.list.setItemDelegate(Row(self.list)); self.list.setMouseTracking(True); self.list.setFocusPolicy(Qt.NoFocus); self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.list.setAccessibleName("論文を開く")
        box.addWidget(self.line); box.addWidget(self.list); self.line.installEventFilter(self); self.line.textChanged.connect(lambda _: self.fill()); self.list.itemClicked.connect(self.take); self.list.setContextMenuPolicy(Qt.CustomContextMenu); self.list.customContextMenuRequested.connect(self.menu); self.all = []
    def look(self):
        away = self.w.places.get("away", []); self.all = []; names = pages.names(); kept = self.w.places.get("list", {}); [kept.pop(n) for n in [*kept] if n not in names]
        for n in names:
            if n in away: continue
            try: self.all.append(about(n, self.w.places))
            except (OSError, ValueError, KeyError): pass  # being written at this moment
        self.all.sort(key=lambda x: (-x["at"], x["who"]))
    def fill(self):
        words = self.line.text().casefold().split(); L = [x for x in self.all if all(t in f"{x['who']} {x['title']}".casefold() for t in words)]; self.list.clear()
        for x in L: i = QListWidgetItem(); i.setData(Qt.UserRole, x); i.setData(Qt.AccessibleTextRole, f"{x['who']} {x['title']}"); i.setToolTip(x["title"]); self.list.addItem(i)
        self.list.setCurrentRow(0 if words or len(L) < 2 or L[0]["name"] != self.w.paper.name else 1)  # Enter goes back to the paper before this one
    def hideEvent(self, e): self.shut = time.monotonic(); super().hideEvent(e)
    def pressed(self): self.same = time.monotonic() - self.shut < .1  # the press that closed the list reaches the button too: it must not open it again
    def toggle(self): self.same or self.open(); self.same = False
    def open(self):
        if self.isVisible(): return self.hide()
        self.w.note_place(); self.look(); self.line.blockSignals(True); self.line.clear(); self.line.blockSignals(False); self.fill(); b = self.w.choice; self.list.setFixedHeight(30 * max(1, min(SEEN, len(self.all))) + 4); self.setFixedWidth(min(700, self.w.width() - 8)); self.adjustSize(); self.move(b.mapToGlobal(QPoint(0, b.height() + 2))); self.show(); self.line.setFocus()
    def take(self, i):
        if i: n = i.data(Qt.UserRole)["name"]; self.hide(); self.w.open(n) if n != self.w.paper.name else self.w.unveil()
    def eventFilter(self, o, e):
        if e.type() == QEvent.KeyPress:
            k = e.key(); n = self.list.count()
            if k in (Qt.Key_Down, Qt.Key_Up, Qt.Key_PageDown, Qt.Key_PageUp) and n: d = {Qt.Key_Down: 1, Qt.Key_Up: -1, Qt.Key_PageDown: SEEN - 1, Qt.Key_PageUp: 1 - SEEN}[k]; self.list.setCurrentRow(max(0, min(n - 1, self.list.currentRow() + d))); return True
            if k == Qt.Key_O and e.modifiers() == Qt.ControlModifier: self.hide(); return True  # the key that opened it
            if k in (Qt.Key_Return, Qt.Key_Enter): self.take(self.list.currentItem()); return True
        return super().eventFilter(o, e)
    def menu(self, at):
        i = self.list.itemAt(at)
        if not i: return
        x = i.data(Qt.UserRole); m = QMenu(self); a = m.addAction("一覧から外す", lambda: self.leave_out(x["name"])); a.setEnabled(x["name"] != self.w.paper.name); m.exec(self.list.viewport().mapToGlobal(at))
    def leave_out(self, name):
        """Only from the list: opened again from Zotero, it is back with everything"""
        self.w.places["away"] = [*{*self.w.places.get("away", []), name}]; self.w.save.start(); self.look(); self.fill()
