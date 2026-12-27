"""Lines drawn here are kept in Zotero and nowhere else: read from and written to its local API (Zotero 10 and 11).
A line goes to the trash of Zotero, never away for good; tags and comments made there stay, since only the changed field is sent."""
import json, os, queue, threading, urllib.error, urllib.parse, urllib.request
import pages  # knows where the reader is
import leaf, refer, spots
from spots import No
from PySide6.QtCore import QObject, QTimer, Signal
API = "http://127.0.0.1:23119/api/"; NAME = "余師"; PASS = pages.where.PASS
COLOURS = {"#ffd400": "黄", "#ff6666": "赤", "#5fb236": "緑", "#2ea8e5": "青", "#a28ae5": "紫", "#e56eee": "桃", "#f19837": "橙", "#aaaaaa": "灰"}  # those of Zotero

class Off(Exception): """Zotero cannot be reached"""

class Zotero:
    """The calls. Runs in the thread of Lines."""
    def __init__(self, keep=PASS):
        self.keep, self.server, self.pass_ = keep, None, None
        try: self.pass_ = json.load(open(keep, encoding="utf-8"))
        except (OSError, ValueError): pass
    def call(self, path, body=None, method=None, **headers):
        """-> (what came back, version of the library); None for: nothing new"""
        r = urllib.request.Request(API + path, None if body is None else json.dumps(body).encode(), {"Zotero-API-Version": "3", "Content-Type": "application/json", **headers}, method=method)
        try:
            with urllib.request.urlopen(r, timeout=120 if path.startswith("local/") else 15) as a:
                if a.headers.get("Zotero-API-Version", "3") != "3": raise No("この版のZoteroには対応していません")
                self.server = a.headers.get("Zotero-Server-ID") or self.server; return json.loads(a.read() or b"null"), int(a.headers.get("Last-Modified-Version") or 0)
        except urllib.error.HTTPError as e:
            if e.code == 304: return None, 0
            if e.code == 403 and b"not enabled" in e.read(): raise No("Zoteroの設定で、ほかのアプリとの通信が許可されていません")
            raise
        except (OSError, ValueError) as e: raise Off(str(e))
    def file(self, key):
        """Where the PDF lies on this computer"""
        try:
            with urllib.request.urlopen(urllib.request.Request(API + f"users/0/items/{key}/file/view/url", headers={"Zotero-API-Version": "3"}), timeout=15) as a: return urllib.request.url2pathname(urllib.parse.urlparse(a.read().decode("utf-8").strip()).path)
        except (OSError, ValueError) as e: raise Off(str(e))
    def lines(self, key, since=0):
        """All annotations of a PDF as Zotero has them, or None if nothing in the library has changed since"""
        out, start, version = [], 0, 0
        while True:
            d, v = self.call(f"users/0/items/{key}/children?itemType=annotation&limit=100&start={start}", **({"If-Modified-Since-Version": str(since)} if since else {}))
            if d is None: return None, since
            out += [i["data"] for i in d if not i["data"].get("deleted")]; start += 100; version = version or v
            if len(d) < 100: return out, version
    def write(self, path, body, method):
        """Zotero asks the person for leave the first time; "Always Allow" is remembered here."""
        for again in (False, True):
            if not self.server: self.call("users/0/items?limit=1")
            if not self.pass_:
                try: self.pass_, _ = self.call("local/authorize", {"appName": NAME}, **{"Zotero-Server-ID": self.server})
                except urllib.error.HTTPError as e: raise No("Zoteroで許可されませんでした" if e.code == 403 else "線を引くにはZotero 10以上が必要です" if e.code == 404 else "Zoteroに書き込めませんでした（{why}）".format(why=e.code))
                if self.pass_.get("remember"):
                    with open(self.keep, "w", encoding="utf-8") as f: json.dump(self.pass_, f)
            key = self.pass_["key"]
            if not self.pass_.get("remember"): self.pass_ = None
            try: return self.call(path, body, method, **{"Zotero-API-Key": key, "Zotero-Server-ID": self.server})[0]
            except urllib.error.HTTPError as e:
                why = e.read().decode("utf-8", "replace")
                if not again and e.code == 401: self.pass_ = None; continue  # the leave was taken back in Zotero
                if not again and e.code == 412 and "Server-ID" in why: self.pass_ = self.server = None; continue
                raise No("Zoteroで変更がありました。もう一度試してください" if e.code == 412 else "Zoteroに書き込めませんでした（{why}）".format(why=e.code))
    def draw(self, data):
        a = self.write("users/0/items", [data], "POST")
        if a.get("failed"): raise No("Zoteroに書き込めませんでした（{why}）".format(why=next(iter(a["failed"].values())).get("message", "")))
        return a["successful"]["0"]["key"]
    def change(self, line, **fields): self.write(f"users/0/items/{line['key']}", {"version": line["version"], **fields}, "PATCH")

class Shelf(QObject):
    """What stands in Zotero, only read: to find the book a reference means. Asked when a paper is opened and when the window comes to the front."""
    changed, found, _came = Signal(), Signal(str, int, str), Signal(object, object, object, int)  # found: PDF, sheet or 0, page
    def __init__(self, parent=None, zotero=None): super().__init__(parent); self.z, self.items, self.pdfs, self.homes, self.version, self.busy = zotero or Zotero(), [], set(), {}, 0, False; self._came.connect(self.came)
    def look(self):
        if not self.busy: self.busy = True; threading.Thread(target=self.run, args=(self.version,), daemon=True).start()
    def run(self, since):
        out, pdfs, homes, start, version = [], set(), {}, 0, 0
        try:
            while True:
                d, v = self.z.call(f"users/0/items/top?limit=100&start={start}", **({"If-Modified-Since-Version": str(since)} if since and not start else {}))
                if d is None: out = None; break
                out += [refer.item(i["data"]) for i in d if i["data"]["itemType"] not in ("attachment", "note", "annotation") and not i["data"].get("deleted")]; start += 100; version = version or v
                pdfs |= {i["data"]["key"] for i in d if i.get("links", {}).get("attachment", {}).get("attachmentType") == "application/pdf"}
                homes |= {a["href"].rsplit("/", 1)[-1]: i["data"]["key"] for i in d if (a := i.get("links", {}).get("attachment", {})).get("href")}
                if len(d) < 100: break
        except Exception: out = None  # Zotero is closed: nothing can be clicked, nothing is said
        try: self._came.emit(out, pdfs, homes, version)
        except RuntimeError: pass  # the window was closed meanwhile
    def came(self, out, pdfs, homes, version):
        self.busy = False
        if out is not None: self.items, self.pdfs, self.homes, self.version = out, pdfs, homes, version; self.changed.emit()
    def page(self, key, page, quotes):
        """Looks for a printed page in the PDF of this item; found says where it is"""
        def run():
            got = "", 0
            try: P = [i["data"]["key"] for i in self.z.call(f"users/0/items/{key}/children?itemType=attachment")[0] if i["data"].get("contentType") == "application/pdf" and not i["data"].get("deleted")]
            except Exception: P = []
            for pdf in P:  # one of them may be a scan without letters
                try: n = leaf.book(self.z.file(pdf)).sheet(page, quotes)
                except Exception: continue  # not on this computer, or no PDF that can be read
                if n: got = pdf, n; break
            try: self.found.emit(*got, page)
            except RuntimeError: pass
        threading.Thread(target=run, daemon=True).start()

class Lines(QObject):
    """The lines of the open paper. Zotero is asked every few seconds, so what is changed there appears here."""
    changed, said, _came, _done = Signal(), Signal(str), Signal(object, object, int), Signal(object, str)
    def __init__(self, parent=None, zotero=None):
        super().__init__(parent); self.z, self.jobs, self.on, self.at, self.raw, self.version, self.key = zotero or Zotero(), queue.Queue(), {}, {}, None, 0, None; self.open_, self.waiting, self.busy, self.told = 0, False, 0, ""
        self.printed = lambda n: None  # page -> ink.Fit: where the lines of a scan are really printed
        self._came.connect(self.came); self._done.connect(self.done); self.timer = QTimer(self, interval=4000, timeout=self.look); threading.Thread(target=self.run, daemon=True).start()
    def open(self, paper, pdf):
        """pdf: the open file; for a part of a book its pages are counted from the first one taken"""
        z = paper.zotero; self.open_ += 1; self.paper, self.pdf, self.on, self.at, self.raw, self.version, self.waiting = paper, pdf, {}, {}, None, 0, False
        path = paper.pdf.replace("\\", "/").split("/"); own = path[path.index("storage") + 1] if "storage" in path[:-1] else None
        self.key = (z.get("key") if z.get("library", 1) == 1 else None) or (own if not z else None); self.shift = (z.get("first") or 1) - 1
        try: self.spots = spots.InText(paper, pdf) if paper.epub else spots.OnPage(paper, pdf, self.shift, lambda n: self.printed(n))
        except Exception: self.key = None  # the EPUB is not on this computer any more
        if self.key: self.timer.start(); self.look()
        else: self.timer.stop()
    def read_again(self, paper):
        self.paper = paper
        if self.key: self.spots.read_again(paper)
        if self.raw is not None: self.place()
    def look(self):
        if self.key and not self.waiting: self.waiting = True; self.jobs.put(("look", self.open_, self.key, self.version))
    # the worker's side
    def run(self):
        while True:
            what, n, *a = self.jobs.get()
            if what == "look":
                try: raw, v = self.z.lines(*a)
                except No as e: raw, v = str(e), -1  # it is open, but does not let us in
                except Exception: raw, v = None, -1  # Zotero is closed: nothing is shown, nothing is said
                self._came.emit(n, raw, v)
            else:
                try: getattr(self.z, what)(*a[0], **a[1]); why = ""
                except Off: why = "Zoteroを開いてください"
                except No as e: why = str(e)
                except urllib.error.HTTPError as e: why = "Zoteroに書き込めませんでした（{why}）".format(why=e.code)
                except Exception as e: why = "Zoteroに書き込めませんでした（{why}）".format(why=type(e).__name__)
                self._done.emit(n, why)
    # the window's side
    def came(self, n, raw, v):
        if n != self.open_: return
        self.waiting = False
        if v >= 0: self.told = ""
        elif raw and raw != self.told: self.told = raw; self.said.emit(raw)  # once, not every few seconds
        if v >= 0 and raw is not None: self.version = v; same = raw == self.raw; self.raw = raw; same or self.place()
    def done(self, n, why): self.busy -= 1; self.said.emit(why or "Zoteroに保存しました"); self.version = 0; self.waiting = False; self.look()
    def send(self, what, *a, **k): self.busy += 1; self.said.emit("Zoteroに書いています…"); self.jobs.put((what, self.open_, a, k))
    def place(self):
        """Where the lines stand, and which sentences they mark: {id: [line, …]}, the one that covers most first"""
        self.on, self.at = {}, {}
        for d in self.raw:
            if d.get("annotationType") not in ("highlight", "underline"): continue
            if not (got := self.spots.find(d)): continue
            line = dict(key=d["key"], version=d["version"], colour=d.get("annotationColor") or "#ffd400", memo=d.get("annotationComment") or "", text=d.get("annotationText") or "", kind=d["annotationType"], whole=got[0])
            for k, R in got[1].items(): self.at.setdefault(k, []).append((line, R))
            for i in got[0]: self.on.setdefault(i, []).append(line)
        for i, L in self.on.items(): L.sort(key=lambda l: -l["whole"][i])
        self.changed.emit()
    def data(self, s, colour, memo=""):
        """An annotation on the whole sentence"""
        return dict(itemType="annotation", parentItem=self.key, annotationType="highlight", annotationComment=memo, annotationColor=colour, annotationPageLabel=s["labels"][0] or "", **self.spots.write(s))
    def draw(self, s, colour, memo=""):
        try: self.send("draw", self.data(s, colour, memo))
        except No as e: self.said.emit(str(e))
    def colour(self, line, c): self.send("change", line, annotationColor=c)
    def memo(self, line, t): self.send("change", line, annotationComment=t)
    def erase(self, line): self.send("change", line, deleted=True)
