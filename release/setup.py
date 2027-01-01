"""Installs 電脳余師 from the unpacked zip, and takes it away again (--remove): what yoshi.iss does, without an .exe of our own, for Windows with Smart App Control.
Both write the same entry in the list of programs, so either can follow the other. YOSHI_TRY=FOLDER: everything goes there instead, to try it beside the one that is in use."""
import ctypes, json, os, re, shutil, subprocess, sys, threading, winreg
from ctypes import wintypes
from PySide6.QtCore import QObject, QStandardPaths, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QCheckBox, QDialog, QGroupBox, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QRadioButton, QVBoxLayout
HERE = os.path.dirname(os.path.abspath(__file__)); NAME, XPI = "電脳余師", "余師で開く.xpi"; TRY = os.environ.get("YOSHI_TRY"); QUIET = 0x08000000
KEY = "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + ("yoshi-trial-zip" if TRY else "{6B0E2B0C-5B0B-4E0C-9E51-59A5C1A8F1E7}_is1")
VERSION = re.search(r'NAME, VERSION = "[^"]*", "([^"]+)"', open(os.path.join(HERE, "where.py"), encoding="utf-8").read())[1]
folder = lambda what, mine: os.path.join(TRY, mine) if TRY else os.path.normpath(QStandardPaths.writableLocation(what))
MENU, DESK, DOCS = (lambda: folder(QStandardPaths.ApplicationsLocation, "menu")), (lambda: folder(QStandardPaths.DesktopLocation, "desk")), (lambda: os.path.join(folder(QStandardPaths.DocumentsLocation, "docs"), NAME))
LOCAL = os.path.join(TRY, "local") if TRY else os.environ["LOCALAPPDATA"]; DATA = os.path.join(LOCAL, "Yoshi")
PLAMO, SURYA = "https://plamo.preferredai.jp/info/plamo-community-license-ja", "https://github.com/datalab-to/surya/blob/master/MODEL_LICENSE"
MODELS = {"2b": ["plamo-3-translate-2b-Q4_K_M.gguf"], "8b": ["plamo-3-translate-8b-Q4_K_M.gguf", "plamo-3-translate-0.8b-Q4_K_M.gguf"], "surya": ["surya/surya-2.5-Q8_0.gguf", "surya/surya-2.5-mmproj.gguf"]}
NEED = {"2b": 1807203040, "8b": 5853572576, "surya": 836026016, "names": 1300000000, "app": 600000000}

def home():
    """Where it is installed already, or where it belongs"""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k: d = winreg.QueryValueEx(k, "InstallLocation")[0]
        if os.path.exists(os.path.join(d, "installed")): return os.path.normpath(d)
    except OSError: pass
    return os.path.join(LOCAL, "Programs", "Yoshi")
def there(to, what): return os.path.isdir(os.path.join(to, "ner", ".venv", "Lib", "site-packages", "spacy")) if what == "names" else all(os.path.exists(os.path.join(to, "models", f)) for f in MODELS[what])

def is_open():
    """Is the window open? It has a name as long as it runs"""
    if TRY: return False
    k = ctypes.windll.kernel32; k.OpenMutexW.restype = ctypes.c_void_p; h = k.OpenMutexW(0x100000, False, "yoshi.reader")
    if h: k.CloseHandle(ctypes.c_void_p(h))
    return bool(h)
def quiet(to):
    """PLaMo goes on when the window is closed, and would keep its files"""
    cmd = "$a = $env:YOSHI_AT + '\\'; Get-CimInstance Win32_Process | Where-Object { ($_.ExecutablePath -and $_.ExecutablePath.StartsWith($a, 5) -and $_.Name -match '^(python|llama-server)\\.exe$') -or ($_.Name -eq 'cmd.exe' -and $_.CommandLine -and $_.CommandLine.Contains($a + 'start-plamo.cmd')) } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; Start-Sleep -Milliseconds 700"
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], env=dict(os.environ, YOSHI_AT=to), creationflags=QUIET, stdin=subprocess.DEVNULL)

class GUID(ctypes.Structure):
    _fields_ = [("b", ctypes.c_byte * 16)]
    def __init__(self, s): super().__init__(); ctypes.oledll.ole32.CLSIDFromString(s, ctypes.byref(self))
def shortcut(path, target, args, cwd, icon):
    """Windows' own way (IShellLink): PowerShell may not do it under Smart App Control"""
    def call(p, n, *a): return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *(t for t, _ in a))(ctypes.cast(ctypes.cast(p, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))[n])(p, *(v for _, v in a))
    W, P, I = ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_int; link, store, file = P(), P(), P(); ole = ctypes.oledll.ole32
    ctypes.windll.ole32.CoInitialize(None); ole.CoCreateInstance(ctypes.byref(GUID("{00021401-0000-0000-C000-000000000046}")), None, 1, ctypes.byref(GUID("{000214F9-0000-0000-C000-000000000046}")), ctypes.byref(link))
    call(link, 20, (W, target)); call(link, 11, (W, args)); call(link, 9, (W, cwd)); call(link, 17, (W, icon), (I, 0))
    ask = lambda iid, out: call(link, 0, (P, ctypes.addressof(g := GUID(iid))), (P, ctypes.addressof(out)))
    ask("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}", store)
    class KeyOf(ctypes.Structure): _fields_ = [("g", GUID), ("n", wintypes.DWORD)]
    class Value(ctypes.Structure): _fields_ = [("vt", ctypes.c_ushort), ("r", ctypes.c_ushort * 3), ("s", W), ("x", P)]
    key, val = KeyOf(GUID("{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"), 5), Value(31, (0, 0, 0), "yoshi.reader", None)  # its place in the taskbar
    call(store, 6, (P, ctypes.addressof(key)), (P, ctypes.addressof(val))); call(store, 7)
    ask("{0000010B-0000-0000-C000-000000000046}", file); os.makedirs(os.path.dirname(path), exist_ok=True); call(file, 6, (W, path), (I, 1))
    for p in (file, store, link): ctypes.WINFUNCTYPE(ctypes.c_ulong, P)(ctypes.cast(ctypes.cast(p, ctypes.POINTER(P))[0], ctypes.POINTER(P))[2])(p)

class Stopped(Exception): pass
class Job(QObject):
    """The work itself, beside the window"""
    at = Signal(str, int, int); asks = Signal(str, bool); over = Signal(str)
    def __init__(self, to, want, desk): super().__init__(); self.to, self.want, self.desk = to, want, desk; self.stop = False; self.answer = None; self.told = threading.Event()
    def start(self): threading.Thread(target=self.run, daemon=True).start()
    def ask(self, text, again): self.told.clear(); self.asks.emit(text, again); self.told.wait(); return self.answer
    def run(self):
        try: self.work(); self.over.emit("")
        except Stopped: self.over.emit("中止しました。もう一度開くと、続きからインストールします。")
        except Exception as e: self.over.emit(f"インストールできませんでした。\n{getattr(e, 'strerror', None) or type(e).__name__}")
    def python(self, part, *args, line=None):
        p = subprocess.Popen([os.path.join(self.to, part, ".venv", "Scripts", "python.exe"), "-X", "utf8", *args], cwd=self.to, creationflags=QUIET, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
        for l in p.stdout: line and line(l.strip())
        return p.wait()
    def copy(self):
        to = self.to; old = os.path.join(to, "viewer", ".venv", "Lib", "site-packages")  # parts of an earlier version that this one does not have
        if os.path.isdir(old): shutil.rmtree(old)
        L = [os.path.join(d, f) for d, _, F in os.walk(HERE) if os.path.basename(d) != "__pycache__" for f in F]; top = sorted(os.listdir(HERE))
        for n, f in enumerate(L):
            if self.stop: raise Stopped
            g = os.path.join(to, os.path.relpath(f, HERE)); os.makedirs(os.path.dirname(g), exist_ok=True); shutil.copyfile(f, g)  # the bytes alone, not the mark of a download
            if n % 20 == 0: self.at.emit("ファイルをコピーしています…", n, len(L))
        with open(os.path.join(to, "installed"), "w", encoding="utf-8") as f: json.dump(top, f, ensure_ascii=False)
    def models(self):
        names = [m for m in MODELS if m in self.want]; more = ["--from", os.environ["YOSHI_FROM"]] if TRY and os.environ.get("YOSHI_FROM") else []
        os.makedirs(os.path.join(self.to, "models"), exist_ok=True)
        def line(t):
            if m := re.fullmatch(r"(\d+) / (\d+)", t): self.at.emit(f"モデルをダウンロードしています… {t} MB", int(m[1]), int(m[2]))
            if self.stop: open(os.path.join(self.to, "models", "stop"), "w").close()
        while True:
            self.at.emit("モデルをダウンロードしています…", 0, 0); e = self.python("viewer", "fetch.py", "models", *names, *more, line=line)
            if self.stop or e == 3: raise Stopped
            if e == 0 or not self.ask("モデルをダウンロードできませんでした。", True): break
        for f in ("said", "stop"):
            if os.path.exists(f := os.path.join(self.to, "models", f)): os.remove(f)
    def work(self):
        to = self.to; self.at.emit("準備しています…", 0, 0); quiet(to); self.copy(); self.links(); self.enter(); self.models()
        self.at.emit("Zotero用プラグインを作成しています…", 0, 0); x = os.path.join(to, XPI)
        if self.python("viewer", os.path.join("reader", "zotero", "build.py"), x) == 0: os.makedirs(DOCS(), exist_ok=True); shutil.copyfile(x, os.path.join(DOCS(), XPI))
        else: self.ask("Zotero用プラグインを作成できませんでした。電脳余師はそのままお使いいただけます。", False)
        if "names" in self.want:
            self.at.emit("人名の候補に必要な部品をインストールしています…", 0, 0); r = os.path.join("ner", "requirements.txt")
            if self.python("ner", "have.py", r) and self.python("ner", "-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location", "--only-binary", ":all:", "-r", r):
                self.ask("人名の候補に必要な部品をインストールできませんでした。電脳余師はそのままお使いいただけます。", False)
    def links(self):
        v = os.path.join(self.to, "viewer"); a = (os.path.join(v, ".venv", "Scripts", "pythonw.exe"), f'"{os.path.join(v, "app.py")}"', v, os.path.join(v, "yoshi.ico"))
        shortcut(os.path.join(MENU(), NAME + ".lnk"), *a); self.desk and shortcut(os.path.join(DESK(), NAME + ".lnk"), *a)
    def enter(self):
        """Into the list of programs in Windows; the entry of the other installer becomes this one"""
        to = self.to; run = f'"{os.path.join(to, "viewer", ".venv", "Scripts", "pythonw.exe")}" -X utf8 "{os.path.join(to, "setup.py")}" --remove'
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as k:
            for n, v in dict(DisplayName=f"{NAME} {VERSION}", DisplayVersion=VERSION, Publisher="", InstallLocation=to + "\\", DisplayIcon=os.path.join(to, "viewer", "yoshi.ico"), UninstallString=run).items(): winreg.SetValueEx(k, n, 0, winreg.REG_SZ, v)
            winreg.SetValueEx(k, "Inno Setup: App Path", 0, winreg.REG_SZ, to)
            for n in ("NoModify", "NoRepair"): winreg.SetValueEx(k, n, 0, winreg.REG_DWORD, 1)
            try: winreg.DeleteValue(k, "QuietUninstallString")
            except OSError: pass
        for f in ("unins000.exe", "unins000.dat", "unins000.msg", "電脳余師.exe"):  # of the other form
            if os.path.exists(f := os.path.join(to, f)): os.remove(f)

class Window(QDialog):
    def __init__(self, to):
        super().__init__(); self.to, self.job = to, None; self.setWindowTitle(f"{NAME} {VERSION} のインストール"); self.setMinimumWidth(480); box = QVBoxLayout(self); box.setSpacing(12); box.setContentsMargins(20, 18, 20, 16)
        had = os.path.exists(os.path.join(to, "installed")); self.page = QGroupBox("構成"); p = QVBoxLayout(self.page); self.usual, self.small = QRadioButton("推奨構成（英語・ドイツ語）"), QRadioButton("最小構成（英語のみ）"); p.addWidget(self.usual); p.addWidget(self.small); p.addSpacing(6)
        en = QCheckBox("翻訳：英語（PLaMo 2B、約1.7GB）"); en.setChecked(True); en.setEnabled(False); p.addWidget(en)
        self.on = {"8b": QCheckBox("翻訳：ドイツ語（PLaMo 8B、約5.5GB）"), "names": QCheckBox("人名の候補（約1.2GB）"), "surya": QCheckBox("文字認識（Surya、オプション、約0.8GB）")}
        for n, c in self.on.items(): p.addWidget(c); c.setChecked(there(to, n) if had else n != "surya"); c.toggled.connect(self.look)
        self.usual.clicked.connect(lambda: self.preset(True)); self.small.clicked.connect(lambda: self.preset(False)); box.addWidget(self.page)
        self.terms = QGroupBox("モデルの利用条件"); t = QVBoxLayout(self.terms); note = QLabel("学術目的や個人での利用は無料です。商用利用には別の条件があります。"); note.setWordWrap(True); t.addWidget(note); self.yes = {}
        for n, text, url in (("2b", "PLaMo（翻訳）の利用条件に同意する", PLAMO), ("surya", "Surya（文字認識）の利用条件に同意する", SURYA)):
            r = QHBoxLayout(); c = self.yes[n] = QCheckBox(text); c.toggled.connect(self.look); l = QLabel(f'<a href="{url}">利用条件</a>'); l.setOpenExternalLinks(True); r.addWidget(c); r.addStretch(1); r.addWidget(l); t.addLayout(r)
        box.addWidget(self.terms); self.desk = QCheckBox("デスクトップにショートカットを作成する"); self.desk.setChecked(not had or os.path.exists(os.path.join(DESK(), NAME + ".lnk"))); box.addWidget(self.desk)
        self.said = QLabel(); self.said.setWordWrap(True); self.bar = QProgressBar(); self.bar.setTextVisible(False); box.addWidget(self.said); box.addWidget(self.bar); self.said.hide(); self.bar.hide(); box.addStretch(1)
        row = QHBoxLayout(); row.addStretch(1); self.go, self.shut = QPushButton("インストール"), QPushButton("キャンセル"); self.go.clicked.connect(self.begin); self.shut.clicked.connect(self.close); row.addWidget(self.go); row.addWidget(self.shut); box.addLayout(row); self.look()
    def preset(self, usual): [c.setChecked(usual and n != "surya") for n, c in self.on.items()]
    def look(self, *_):
        on = {n: c.isChecked() for n, c in self.on.items()}
        for r, u in ((self.usual, True), (self.small, False)): r.setAutoExclusive(False); r.setChecked(on == {"8b": u, "names": u, "surya": False}); r.setAutoExclusive(True)
        s = self.yes["surya"]; s.setEnabled(on["surya"]); on["surya"] or s.setChecked(False)
        self.go.setEnabled(self.yes["2b"].isChecked() and (not on["surya"] or s.isChecked()))
    def begin(self):
        while is_open():
            if QMessageBox.warning(self, NAME, "電脳余師を閉じてください。", QMessageBox.Retry | QMessageBox.Cancel) != QMessageBox.Retry: return
        want = ["2b", *(n for n, c in self.on.items() if c.isChecked())]; need = sum(NEED[n] for n in want if not there(self.to, n)) + (0 if os.path.exists(os.path.join(self.to, "installed")) else NEED["app"]); d = self.to
        while not os.path.isdir(d): d = os.path.dirname(d)
        if shutil.disk_usage(d).free < need: QMessageBox.warning(self, NAME, f"ストレージの空きが足りません（約{need / 1e9:.1f}GB必要です）。"); return
        for w in (self.page, self.terms, self.desk, self.go): w.hide()
        self.said.show(); self.bar.show(); self.shut.setText("中止"); self.setWindowTitle(f"{NAME} をインストールしています。みすず飴でも食べながらまったりお待ちください。"); self.adjustSize()
        self.job = Job(self.to, want, self.desk.isChecked()); self.job.at.connect(self.show_at); self.job.asks.connect(self.asked); self.job.over.connect(self.ended); self.job.start()
    def show_at(self, text, n, all): self.said.setText(text); self.bar.setRange(0, all); self.bar.setValue(n)
    def asked(self, text, again):
        a = QMessageBox.warning(self, NAME, text, QMessageBox.Retry | QMessageBox.Cancel if again else QMessageBox.Ok); self.job.answer = a == QMessageBox.Retry; self.job.told.set()
    def ended(self, why):
        self.job = None; self.bar.hide(); self.shut.setEnabled(True); self.shut.setText("閉じる"); self.setWindowTitle(f"{NAME} {VERSION} のインストール"); self.said.setText(why or "インストールが終わりました。")
        if not why: self.go.setText("電脳余師を開く"); self.go.setEnabled(True); self.go.clicked.disconnect(); self.go.clicked.connect(self.open); self.go.show()
    def open(self): v = os.path.join(self.to, "viewer"); subprocess.Popen([os.path.join(v, ".venv", "Scripts", "pythonw.exe"), os.path.join(v, "app.py")], cwd=v); self.close()
    def closeEvent(self, e):
        if self.job: self.job.stop = True; self.shut.setEnabled(False); self.said.setText("中止しています…"); e.ignore()  # it ends at the next piece
    def reject(self): self.close()

def remove():
    """Takes away what was installed, named in the file "installed", and nothing else that may lie there"""
    ask = lambda text: QMessageBox.question(None, NAME, text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes
    if not ask("電脳余師をアンインストールしますか？"): return
    while is_open():
        if QMessageBox.warning(None, NAME, "電脳余師を閉じてください。", QMessageBox.Retry | QMessageBox.Cancel) != QMessageBox.Retry: return
    whole = os.path.isdir(DATA) and ask("論文や訳、用語集のデータも削除しますか？\n\n削除すると元に戻せません。「ドキュメント」の「余師の控え（インストール版）」は残ります。")
    with open(os.path.join(HERE, "installed"), encoding="utf-8") as f: top = [n for n in json.load(f) if n == os.path.basename(n) and n not in ("", ".", "..")]
    quiet(HERE)
    for f in (os.path.join(MENU(), NAME + ".lnk"), os.path.join(DESK(), NAME + ".lnk"), os.path.join(DOCS(), XPI)):
        if os.path.exists(f): os.remove(f)
    if os.path.isdir(DOCS()) and not os.listdir(DOCS()): os.rmdir(DOCS())
    if whole:
        try: shutil.rmtree(DATA)
        except OSError: QMessageBox.warning(None, NAME, f"削除できなかったデータがあります。\n{DATA}")
    try: winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)
    except OSError: pass
    for n in (*top, "電脳余師.exe", "models", "__pycache__", XPI):  # not viewer: this program runs from there
        p = os.path.join(HERE, n)
        if n != "viewer": shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.path.exists(p) and os.remove(p)
    QMessageBox.information(None, NAME, "アンインストールしました。")
    subprocess.Popen('cmd /d /c "ping -n 4 127.0.0.1 >nul & rmdir /s /q "%YOSHI_AT%\\viewer" & rmdir "%YOSHI_AT%""', env=dict(os.environ, YOSHI_AT=HERE), cwd=os.environ["SystemRoot"], creationflags=QUIET)

if __name__ == "__main__":
    q = QApplication(sys.argv[:1]); q.setWindowIcon(QIcon(os.path.join(HERE, "viewer", "yoshi.ico")))
    if "--remove" in sys.argv: remove()
    else:
        w = Window(home()); w.show(); q.exec()
