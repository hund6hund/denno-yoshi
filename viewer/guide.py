"""How the button gets into Zotero. Shown once by itself, where the program was installed, Zotero is there and the button is not; afterwards from the menu."""
import glob, html, json, os, subprocess, winreg
from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
import pages, translate

NAME = "余師で開く.xpi"; XPI = os.path.join(pages.ROOT, NAME); DOCS = os.path.join(QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation), "電脳余師"); PLUGIN = "taiyaku-reader@plamo-translate.local"  # as in reader/zotero/manifest.json
PROFILES = os.path.join(os.environ.get("APPDATA", ""), "Zotero", "Zotero", "Profiles")
STEPS = ("Zoteroの「ツール → プラグイン」を開きます。", "右上の歯車から「Install Plugin From File…」を選びます。")

def place():
    """The copy that the installer has put where files are looked for; the program's own, if that is gone"""
    f = os.path.join(DOCS, NAME); return (f, "「ドキュメント」の「電脳余師」") if os.path.exists(f) else (XPI, os.path.dirname(XPI))
def zotero():
    if glob.glob(os.path.join(glob.escape(PROFILES), "*")): return True
    try: winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"zotero\shell\open\command")); return True
    except OSError: return False
def plugged():
    """Is the button there already? Zotero's own list is only read"""
    for f in glob.glob(os.path.join(glob.escape(PROFILES), "*", "extensions.json")):
        try:
            with open(f, encoding="utf-8") as h:
                if any(a.get("id") == PLUGIN for a in json.load(h).get("addons", [])): return True
        except (OSError, ValueError, AttributeError): pass
    return False

class Guide(QDialog):
    def __init__(self, window=None):
        super().__init__(window); self.setWindowTitle("Zoteroと連携"); box = QVBoxLayout(self); box.setSpacing(12); box.setContentsMargins(20, 18, 20, 16)
        head = QLabel("プラグインを入れると、Zoteroの文献を右クリックして「余師で開く」で開けます。"); head.setWordWrap(True); box.addWidget(head)
        steps = QLabel("<ol style='margin-left:-18px'>" + "".join(f"<li style='margin-bottom:6px'>{s}</li>" for s in (*STEPS, f"{html.escape(place()[1])}にある「{NAME}」を選びます。")) + "</ol>"); steps.setTextFormat(Qt.RichText); steps.setWordWrap(True); box.addWidget(steps)
        self.look = QPushButton("プラグインのフォルダを開く"); self.look.clicked.connect(lambda: self.show_file(place()[0])); shut = QPushButton("閉じる"); shut.clicked.connect(self.accept); self.look.setDefault(True)
        row = QHBoxLayout(); row.addWidget(self.look); row.addStretch(1); row.addWidget(shut); box.addLayout(row); self.setMinimumWidth(480)
    def show_file(self, path): subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')

def once(places):
    """places: the file the window keeps its settings in"""
    if not os.path.exists(XPI): return False
    try: had = translate.read(places)
    except ValueError: return False  # the window sees to that
    if had.get("guided") or not zotero() or plugged(): return False
    translate.write(places, {**had, "guided": True}); Guide().exec(); return True
