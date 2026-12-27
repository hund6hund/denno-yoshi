"""python release/build.py   - puts together what is handed to others: build/app, and from it build/電脳余師-1.0-setup.exe
Nothing of the reader's own goes in: no papers, translations, places or permissions, and of the glossary only what release/glossary holds.
Needs viewer/.venv and ner/.venv as in 入れ直す手順.md, build/python (the embeddable Python 3.11.9 from python.org, unpacked) and Inno Setup 6.7.3 in build/inno."""
import glob, os, re, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); BUILD = os.path.join(ROOT, "build"); APP = os.path.join(BUILD, "app"); VERSION = "1.0"
src, to = (lambda *p: os.path.join(ROOT, *p)), (lambda *p: os.path.join(APP, *p))
def copy(a, b): os.makedirs(os.path.dirname(b), exist_ok=True); shutil.copy2(a, b)
def python(folder, paths):
    """The Python of its own, where the program looks for one. It sees only the folders named here, whatever else is on the computer"""
    s = to(folder, ".venv", "Scripts"); shutil.copytree(os.path.join(BUILD, "python"), s)
    with open(os.path.join(s, "python311._pth"), "w", encoding="utf-8") as f: f.write("\n".join(["python311.zip", ".", *paths, "import site"]) + "\n")
def runtime(folder):
    """Microsoft's part that not every computer has"""
    for n in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"): shutil.copy2(src("viewer", ".venv", "Lib", "site-packages", "PySide6", n), folder)
def words():
    """Only words a dictionary has too: the list was counted in the maker's own library, and rare names in it are nobody's business"""
    known = subprocess.run([src("ner", ".venv", "Scripts", "python.exe"), "-X", "utf8", "-c", "import spacy\nfor m in ('de_core_news_lg','en_core_web_lg'): print('\\n'.join({s.lower() for s in spacy.load(m).vocab.strings if s.isprintable()}))"], capture_output=True, encoding="utf-8", check=True).stdout
    known = set(known.split("\n")); L = [l for l in open(src("words.tsv"), encoding="utf-8") if l.split("\t")[0] in known]
    with open(to("words.tsv"), "w", encoding="utf-8", newline="\n") as f: f.writelines(L)
    return len(L)
SKIP = re.compile(r"^(pip|setuptools|websocket|_distutils)|^__pycache__$")
QT = re.compile(r"^(qml|metatypes|typesystems|include|glue|doc|scripts|examples|support)$|\.(exe|pyi|lib)$|^Qt6?(Designer|Quick|Qml|Labs)")
def main():
    if os.path.isdir(APP): shutil.rmtree(APP)
    os.makedirs(APP); open(to("installed"), "w").close()
    for f in ("where.py", "repair.py", "plamo_server.py", "models.ini", "start-plamo.cmd"): copy(src(f), to(f))
    copy(src("viewer", "start-viewer.cmd"), to("viewer", "start-viewer.cmd")); copy(src("viewer", "yoshi.ico"), to("viewer", "yoshi.ico"))
    for f in glob.glob(src("viewer", "*.py")) + glob.glob(src("viewer", "*.typ")): os.path.basename(f) != "make-icon.py" and copy(f, to("viewer", os.path.basename(f)))
    for f in glob.glob(src("reader", "*.py")): re.match(r"test_|own_glossary|check\.py|review\.py", os.path.basename(f)) or copy(f, to("reader", os.path.basename(f)))
    for f in glob.glob(src("ner", "*.py")) + [src("ner", "requirements.txt")]: copy(f, to("ner", os.path.basename(f)))
    shutil.copytree(src("reader", "zotero"), to("reader", "zotero"), ignore=shutil.ignore_patterns("*.xpi", "__pycache__")); shutil.copytree(os.path.join(HERE, "glossary"), to("glossary"))
    python("viewer", [r"..\Lib\site-packages", r"..\..", r"..\..\..", r"..\..\..\reader"]); python("ner", [r"..\Lib\site-packages", r"..\..", r"..\..\..", r"..\..\..\reader"]); runtime(to("ner", ".venv", "Scripts"))
    lib = src("viewer", ".venv", "Lib", "site-packages")
    for n in os.listdir(lib):
        if SKIP.match(n): continue
        a, b = os.path.join(lib, n), to("viewer", ".venv", "Lib", "site-packages", n)
        if os.path.isdir(a): shutil.copytree(a, b, ignore=lambda d, L: [x for x in L if x == "__pycache__" or os.path.basename(d) == "PySide6" and QT.search(x)])
        else: copy(a, b)
    pip = src("ner", ".venv", "Lib", "site-packages")  # fetches the parts for the names, if they are wanted
    for n in os.listdir(pip):
        if n.startswith("pip"): shutil.copytree(os.path.join(pip, n), to("ner", ".venv", "Lib", "site-packages", n), ignore=shutil.ignore_patterns("__pycache__"))
    for f in ["llama-server.exe", *(os.path.basename(x) for x in glob.glob(src("llama.cpp", "*.dll"))), *(os.path.basename(x) for x in glob.glob(src("llama.cpp", "LICENSE*")))]: copy(src("llama.cpp", f), to("llama.cpp", f))
    runtime(to("llama.cpp")); p = os.path.join("preview", "marginalia", "0.3.1"); shutil.copytree(os.path.join(os.environ["LOCALAPPDATA"], "typst", "packages", p), to("packages", p))
    for f in ("README.md", "LICENSE"): copy(src(f), to(f))
    copy(os.path.join(HERE, "使っている部品.md"), to("使っている部品.md")); shutil.copytree(os.path.join(HERE, "licenses"), to("licenses")); print("words:", words())
    csc = os.path.join(os.environ["WINDIR"], "Microsoft.NET", "Framework64", "v4.0.30319", "csc.exe")
    subprocess.run([csc, "/nologo", "/target:winexe", "/codepage:65001", "/out:" + to("電脳余師.exe"), "/win32icon:" + src("viewer", "yoshi.ico"), "/r:System.Windows.Forms.dll", os.path.join(HERE, "yoshi.cs")], check=True)
    mine(); print("MB:", sum(os.path.getsize(os.path.join(d, f)) for d, _, F in os.walk(APP) for f in F) >> 20)
def mine():
    """Stops if anything of the maker's own went along"""
    bad = [f for d, _, F in os.walk(APP) for f in F if f in ("places.json", "zotero-pass.json", "keep.json", "mine.json", "doc.json", "cache.pkl") or f.endswith((".pdf", ".gguf", ".epub"))]
    who = os.path.basename(os.path.expanduser("~")).encode()
    for d, _, F in os.walk(APP):
        if "site-packages" not in d: bad += [os.path.join(d, f) for f in F if who in open(os.path.join(d, f), "rb").read()]
    if bad: sys.exit("not to be handed out: " + ", ".join(bad))
def setup(*more): subprocess.run([os.path.join(BUILD, "inno", "ISCC.exe"), "/Q", *more, os.path.join(HERE, "yoshi.iss")], check=True)
if __name__ == "__main__":
    if "--setup" not in sys.argv: main()
    if "--app" not in sys.argv: setup()
