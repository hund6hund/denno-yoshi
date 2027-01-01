"""python release/build.py   - puts together what is handed to others: build/app, and from it the two forms, always both:
build/denno-yoshi-VERSION-setup.exe (and the same as .zip), and build/denno-yoshi-VERSION-smart-app-control.zip for Windows with Smart App Control, without an .exe of our own.
Nothing of the reader's own goes in: no papers, translations, places or permissions, and of the glossary only what release/glossary holds.
Needs viewer/.venv and ner/.venv as in 入れ直す手順.md, build/python (the embeddable Python 3.11.9 from python.org, unpacked) Inno Setup 6.7.3 in build/inno, and for the second form build/pymupdf-1.28.2 (pip install --no-deps --target build/pymupdf-1.28.2 pymupdf==1.28.2)."""
import ast, glob, os, re, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); MAIN = os.path.dirname(subprocess.run(["git", "-C", ROOT, "rev-parse", "--path-format=absolute", "--git-common-dir"], capture_output=True, encoding="utf-8").stdout.strip()) or ROOT; BUILD = os.path.join(MAIN, "build"); APP = os.path.join(BUILD, "app"); VERSION = "1.0"
src, kept, to = (lambda *p: os.path.join(ROOT, *p)), (lambda *p: os.path.join(MAIN, *p)), (lambda *p: os.path.join(APP, *p))  # kept: what git does not hold
def copy(a, b): os.makedirs(os.path.dirname(b), exist_ok=True); shutil.copy2(a, b)
def python(folder, paths):
    """The Python of its own, where the program looks for one. It sees only the folders named here, whatever else is on the computer"""
    s = to(folder, ".venv", "Scripts"); shutil.copytree(os.path.join(BUILD, "python"), s)
    with open(os.path.join(s, "python311._pth"), "w", encoding="utf-8") as f: f.write("\n".join(["python311.zip", ".", *paths, "import site"]) + "\n")
def runtime(folder):
    """Microsoft's part that not every computer has"""
    for n in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"): shutil.copy2(kept("viewer", ".venv", "Lib", "site-packages", "PySide6", n), folder)
def words(path=None):
    """Only words a dictionary has too: the list was counted in the maker's own library, and rare names in it are nobody's business"""
    known = subprocess.run([kept("ner", ".venv", "Scripts", "python.exe"), "-X", "utf8", "-c", "import spacy\nfor m in ('de_core_news_lg','en_core_web_lg'): print('\\n'.join({s.lower() for s in spacy.load(m).vocab.strings if s.isprintable()}))"], capture_output=True, encoding="utf-8", check=True).stdout
    known = set(known.split("\n")); ends = ("", "e", "en", "em", "er", "es", "n", "s", "ism", "ismus", "keit", "lich")
    there = lambda w: w in known or any(e and len(w) - len(e) > 4 and w.endswith(e) and any(w[:-len(e)] + x in known for x in ends) for e in ends)  # an inflected form of such a word too: regelhaften
    L = [l for l in open(src("words.tsv"), encoding="utf-8") if there(l.split("\t")[0])]
    with open(path or to("words.tsv"), "w", encoding="utf-8", newline="\n") as f: f.writelines(L)
    return len(L)
SKIP = re.compile(r"^(pip|setuptools|websocket|_distutils)|^__pycache__$|^(onnxruntime|networkx|tabulate|_?yaml|pyyaml|google|protobuf|flatbuffers|psutil|packaging|pymupdf4llm|pymupdf_layout)(-|$)")  # from onnxruntime on: came along with PyMuPDF 2 for its guesses at the layout of a page, which are not used; as is pymupdf/layout
QT = re.compile(r"^(qml|metatypes|typesystems|include|glue|doc|scripts|examples|support)$|\.(exe|pyi|lib)$|^Qt6?(Designer|Quick|Qml|Labs)|^opengl32sw\.dll$")
def main():
    if os.path.isdir(APP): shutil.rmtree(APP)
    os.makedirs(APP); open(to("installed"), "w").close()
    for f in ("where.py", "repair.py", "plamo_server.py", "models.ini", "start-plamo.cmd"): copy(src(f), to(f))
    copy(src("viewer", "start-viewer.cmd"), to("viewer", "start-viewer.cmd")); copy(src("viewer", "yoshi.ico"), to("viewer", "yoshi.ico"))
    for f in glob.glob(src("viewer", "*.py")) + glob.glob(src("viewer", "*.typ")): os.path.basename(f) != "make-icon.py" and copy(f, to("viewer", os.path.basename(f)))
    shutil.copytree(src("viewer", "fonts"), to("viewer", "fonts"))
    for f in glob.glob(src("reader", "*.py")): re.match(r"test_|own_glossary|check\.py", os.path.basename(f)) or copy(f, to("reader", os.path.basename(f)))
    for f in glob.glob(src("ner", "*.py")) + [src("ner", "requirements.txt")]: copy(f, to("ner", os.path.basename(f)))
    shutil.copytree(src("reader", "zotero"), to("reader", "zotero"), ignore=shutil.ignore_patterns("*.xpi", "__pycache__")); shutil.copytree(os.path.join(HERE, "glossary"), to("glossary"))
    python("viewer", [r"..\Lib\site-packages", r"..\..", r"..\..\..", r"..\..\..\reader"]); python("ner", [r"..\Lib\site-packages", r"..\..", r"..\..\..", r"..\..\..\reader"]); runtime(to("ner", ".venv", "Scripts"))
    lib = kept("viewer", ".venv", "Lib", "site-packages")
    for n in os.listdir(lib):
        if SKIP.match(n): continue
        a, b = os.path.join(lib, n), to("viewer", ".venv", "Lib", "site-packages", n)
        if os.path.isdir(a): shutil.copytree(a, b, ignore=lambda d, L: [x for x in L if x in ("__pycache__", "tests", "mupdf-devel") or os.path.basename(d) == "PySide6" and QT.search(x) or os.path.basename(d) == "pymupdf" and x == "layout"])
        else: copy(a, b)
    pip = kept("ner", ".venv", "Lib", "site-packages")  # fetches the parts for the names, if they are wanted
    for n in os.listdir(pip):
        if n.startswith("pip"): shutil.copytree(os.path.join(pip, n), to("ner", ".venv", "Lib", "site-packages", n), ignore=shutil.ignore_patterns("__pycache__"))
    for f in ["llama-server.exe", *(os.path.basename(x) for x in glob.glob(kept("llama.cpp", "*.dll"))), *(os.path.basename(x) for x in glob.glob(kept("llama.cpp", "LICENSE*")))]: copy(kept("llama.cpp", f), to("llama.cpp", f))
    runtime(to("llama.cpp")); p = os.path.join("preview", "marginalia", "0.3.1"); shutil.copytree(os.path.join(os.environ["LOCALAPPDATA"], "typst", "packages", p), to("packages", p))
    for f in ("README.md", "LICENSE"): copy(src(f), to(f))
    for f in ("fetch.py", "have.py"): copy(os.path.join(HERE, f), to(f))
    copy(os.path.join(HERE, "使っている部品.md"), to("使っている部品.md")); shutil.copytree(os.path.join(HERE, "licenses"), to("licenses")); print("words:", words())
    csc = os.path.join(os.environ["WINDIR"], "Microsoft.NET", "Framework64", "v4.0.30319", "csc.exe")
    subprocess.run([csc, "/nologo", "/target:winexe", "/codepage:65001", "/out:" + to("電脳余師.exe"), "/win32icon:" + src("viewer", "yoshi.ico"), "/r:System.Windows.Forms.dll", os.path.join(HERE, "yoshi.cs")], check=True)
    whole(APP); mine(); print("MB:", sum(os.path.getsize(os.path.join(d, f)) for d, _, F in os.walk(APP) for f in F) >> 20)
def whole(folder):
    """Stops if a part of the program wants another one that did not go along"""
    F = {os.path.basename(f)[:-3] for p in ("*.py", "*/*.py") for f in glob.glob(os.path.join(folder, p))}; ours = {os.path.basename(f)[:-3] for p in ("*.py", "viewer/*.py", "reader/*.py", "ner/*.py") for f in glob.glob(src(p))}; bad = set()
    for f in [f for p in ("*.py", "*/*.py") for f in glob.glob(os.path.join(folder, p))]:
        for n in ast.walk(ast.parse(open(f, encoding="utf-8").read())):
            L = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) else []
            bad |= {(os.path.relpath(f, folder), m) for m in L if m in ours - F}
    N = [os.path.basename(f) for p in ("*.py", "viewer/*.py", "reader/*.py") for f in glob.glob(os.path.join(folder, p))]; twice = sorted({n for n in N if N.count(n) > 1})  # in the window they are all on one path, and the first of two would stand for both
    if twice: sys.exit("two files of one name: " + ", ".join(twice))
    if bad: sys.exit("missing: " + ", ".join(f"{m} (for {f})" for f, m in sorted(bad)))
def mine():
    """Stops if anything of the maker's own went along"""
    bad = [f for d, _, F in os.walk(APP) for f in F if f in ("voisona.ini", "places.json", "zotero-pass.json", "keep.json", "mine.json", "doc.json", "cache.pkl") or f.endswith((".pdf", ".gguf", ".epub"))]
    who = os.path.basename(os.path.expanduser("~")).encode()
    for d, _, F in os.walk(APP):
        if "site-packages" not in d: bad += [os.path.join(d, f) for f in F if who in open(os.path.join(d, f), "rb").read()]
    if bad: sys.exit("not to be handed out: " + ", ".join(bad))
def setup(*more): subprocess.run([os.path.join(BUILD, "inno", "ISCC.exe"), "/Q", "/DBuild=" + BUILD, *more, os.path.join(HERE, "yoshi.iss")], check=True)
def packed():
    """The installer in a zip, as it is handed out"""
    sys.path.insert(0, ROOT); import where, zipfile
    n = f"denno-yoshi-{where.VERSION}-setup"
    with zipfile.ZipFile(os.path.join(BUILD, n + ".zip"), "w", zipfile.ZIP_DEFLATED) as z: z.write(os.path.join(BUILD, n + ".exe"), f"{n}/{n}.exe")
OTHER = os.path.join(BUILD, "pymupdf-1.28.2")  # Smart App Control does not let _mupdf.pyd of 2.1 load; 1.28.2 passes, and reads the same
def alone():
    """The program without 電脳余師.exe, which Smart App Control stops too, and without the parts that came along with PyMuPDF 2 and are not used. インストール.exe is python.org's pythonw.exe, still signed; it hands over to setup.py (start/sitecustomize.py)"""
    sys.path.insert(0, ROOT); import where, zipfile
    n = f"denno-yoshi-{where.VERSION}"; s = to("viewer", ".venv", "Scripts"); lib = os.path.join("viewer", ".venv", "Lib", "site-packages"); keep = re.compile(r"(PySide6|shiboken6|pyside6_|typst|jtypeset|numpy)")
    if not os.path.exists(os.path.join(OTHER, "pymupdf", "_mupdf.pyd")): sys.exit("build/pymupdf-1.28.2 is missing")
    with zipfile.ZipFile(os.path.join(BUILD, n + "-smart-app-control.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(s, "pythonw.exe"), f"{n}/インストール.exe"); z.write(os.path.join(HERE, "start", "sitecustomize.py"), f"{n}/start/sitecustomize.py"); z.write(os.path.join(HERE, "setup.py"), f"{n}/app/setup.py")
        for f in ("python311.dll", "vcruntime140.dll", "vcruntime140_1.dll"): z.write(os.path.join(s, f), f"{n}/{f}")
        z.writestr(f"{n}/python311._pth", "\n".join([r"app\viewer\.venv\Scripts\python311.zip", r"app\viewer\.venv\Scripts", "start", "import site"]) + "\n")
        def put(root, under=""):
            for d, _, F in os.walk(root):
                for f in F:
                    r = os.path.relpath(os.path.join(d, f), root)
                    if re.search(r"__pycache__|mupdf-devel", d) or r == "電脳余師.exe" or r.startswith(lib + os.sep) and not keep.match(r[len(lib) + 1:]): continue
                    z.write(os.path.join(d, f), os.path.join(n, "app", under, r))
        put(APP); put(OTHER, lib)
if __name__ == "__main__":
    if "--setup" not in sys.argv: main()
    if "--app" not in sys.argv: setup(); packed(); alone()
