"""What the reader has made, kept a second time outside this folder, by date: the glossary and, of every paper, mine, edits, names, persons, keep, given (its language) and zotero (which PDF it is); kana, the spellings of names for all papers; works, which book is the original of which.
The same folders go to Google Drive too. Nothing of these is ever deleted in either place. To go back, copy the files from there to where they were.
The program with its whole history goes there as one file, a git bundle: the newest and the one before it. How to set all up again: 入れ直す手順.md"""
import glob, json, os, re, shutil, string, subprocess, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import where
ROOT = where.HOME; PLACE = os.path.join(os.path.expanduser("~"), "Documents", "余師の控え" + ("（インストール版）" if where.APART else ""))

def files(root=ROOT):
    got = [os.path.join(root, "glossary.txt"), *glob.glob(os.path.join(root, "glossary", "**", "*.txt"), recursive=True), os.path.join(root, "reader", "data", "keep.json"), os.path.join(root, "reader", "data", "kana.json"), os.path.join(root, "reader", "data", "works.json")]
    got += [f for n in ("mine", "edits", "names", "persons", "keep", "given", "zotero") for f in glob.glob(os.path.join(root, "reader", "data", "*", n + ".json"))]
    return {os.path.relpath(f, root): f for f in got if os.path.isfile(f)}
def content(path):
    for k in range(20):
        try:
            with open(path, "rb") as f: return f.read()
        except PermissionError:  # being replaced at this moment
            if k == 19: raise
            time.sleep(.05)
def which(root):
    """For papers opened before Zotero handed them over: which PDF it is, as library.py would write it down"""
    out = {}
    for d in glob.glob(os.path.join(root, "reader", "data", "*", "doc.json")):
        f = os.path.join(os.path.dirname(d), "zotero.json"); name = os.path.basename(os.path.dirname(d))
        if os.path.exists(f): continue
        try: m = re.search(r"/storage/([A-Z0-9]{8})/", json.loads(content(d)).get("pdf", "").replace("\\", "/"))
        except (OSError, ValueError): continue
        if m: out[os.path.relpath(f, root)] = json.dumps(dict(key=m[1], library=1, label=name)).encode()
    return out
def last(place=PLACE):
    L = sorted(d for d in glob.glob(os.path.join(glob.escape(place), "????-??-??_??????")) if os.path.isdir(d)); return L[-1] if L else None
def run(root=ROOT, place=PLACE):
    """-> the new folder, or None if nothing has changed since the last one"""
    now = {n: content(f) for n, f in files(root).items()} | which(root); old = last(place)
    if not now: return None
    if old:
        had = {os.path.relpath(f, old): f for f in glob.glob(os.path.join(glob.escape(old), "**", "*"), recursive=True) if os.path.isfile(f)}
        if had.keys() == now.keys() and all(content(had[n]) == b for n, b in now.items()): return None
    new = os.path.join(place, time.strftime("%Y-%m-%d_%H%M%S")); part = new + ".part"
    if os.path.exists(new): return None
    for n, b in now.items():
        f = os.path.join(part, n); os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "wb") as h: h.write(b)
    os.rename(part, new); return new  # a half-made one never has the name of a whole one
def drive():
    """The folder in Google Drive, or None while it is not there. Where 余師 was installed nothing goes there unless its reader has made that folder"""
    L = [(d, os.path.join(d, os.path.basename(PLACE))) for c in string.ascii_uppercase for d in (f"{c}:\\マイドライブ", f"{c}:\\My Drive")]
    return next((to for d, to in L if os.path.isdir(to if where.APART else d)), None)
def mirror(there, place=PLACE):
    """Copy what is not there yet, also from days when Google Drive was closed. -> the names"""
    done = []
    for d in sorted(glob.glob(os.path.join(glob.escape(place), "????-??-??_??????"))):
        n = os.path.basename(d); new = os.path.join(there, n)
        if not os.path.isdir(d) or os.path.exists(new): continue
        shutil.copytree(d, new + ".part", dirs_exist_ok=True); os.rename(new + ".part", new); done.append(n)
    return done
CODE, BEFORE = "余師のコード.bundle", "余師のコード（ひとつ前）.bundle"
def git(root, *args):
    p = subprocess.run(["git", "-C", root, *args], capture_output=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return p.returncode == 0, p.stdout.strip()
def put(data, place, name):
    """The file is whole or not there at all; the one it replaces is kept as the one before"""
    os.makedirs(place, exist_ok=True); f, part = os.path.join(place, name), os.path.join(place, name + ".part")
    with open(part, "wb") as h: h.write(data)
    if content(part) != data: raise OSError(5, "控えが正しく書けませんでした")
    if os.path.exists(f): os.replace(f, os.path.join(place, BEFORE))
    os.replace(part, f)
def heads(bundle):
    """The commits a bundle ends with, read from its first lines"""
    got = set()
    with open(bundle, "rb") as f:
        for line in f:
            if not line.strip(): return got
            if line[:1] not in b"#@-": got.add(line.split()[0].decode())
    return got
def code(root=ROOT, place=PLACE):
    """All commits in one file -> True if a new one was made. Only what git itself finds sound takes the place of the last one."""
    if not os.path.isdir(os.path.join(root, ".git")): return False
    ok, refs = git(root, "for-each-ref", "--format=%(objectname)"); f = os.path.join(place, CODE); had = heads(f) if os.path.exists(f) else set()
    if not ok: raise OSError(5, "Gitが動きませんでした")
    if not refs or set(refs.split()) | {git(root, "rev-parse", "HEAD")[1]} == had: return False
    os.makedirs(place, exist_ok=True); new = os.path.join(place, "new.bundle.part")
    if not (git(root, "bundle", "create", new, "--all")[0] and git(root, "bundle", "verify", new)[0]): raise OSError(5, "コードの控えを作れませんでした")
    if had and not all(git(root, "merge-base", "--is-ancestor", h, "HEAD")[0] for h in had):  # the history was rewritten: the last one holds something the new one does not
        shutil.copy2(f, os.path.join(place, time.strftime("余師のコード_%Y-%m-%d_%H%M%S.bundle")))
    put(content(new), place, CODE); os.remove(new); return True
def mirror_code(there, place=PLACE):
    for f in glob.glob(os.path.join(glob.escape(place), "余師のコード_*.bundle")):
        if not os.path.exists(os.path.join(there, os.path.basename(f))): shutil.copy2(f, there)
    f, g = os.path.join(place, CODE), os.path.join(there, CODE)
    if os.path.exists(f) and not (os.path.exists(g) and os.path.getsize(f) == os.path.getsize(g) and heads(f) == heads(g)): put(content(f), there, CODE)
TURN = threading.Lock()
def both():
    """-> True, or False if Google Drive should have been there and could not be reached; an error of the first copy is raised"""
    with TURN:
        run(); code()
        try:
            there = drive()
            if there: mirror(there); mirror_code(there)
            return bool(there) or where.APART  # there it is the reader's choice
        except OSError: return False
if __name__ == "__main__": print("Google Drive:", both(), last())
