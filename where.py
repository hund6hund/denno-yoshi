"""Where things lie. ROOT: the program. HOME: what the reader makes (papers, own translations, glossary, places, Zotero's permission).
In the folder 余師 was made in both are one, as they always were. Where it was installed there is a file named "installed", and HOME is a folder of its own, so that a new version, or taking the program away, never touches it."""
import os, shutil
NAME, VERSION = "電脳余師", "1.2"; TITLE = NAME + " " + VERSION; MUTEX = "yoshi.reader" + ("." + os.environ["YOSHI_PORT"] if os.environ.get("YOSHI_PORT") else ""); OPEN = MUTEX + ".open"  # MUTEX: as AppMutex in release/yoshi.iss; a trial has one of its own  # the whole name; in Zotero and in the names of folders it is 余師
ROOT = os.path.dirname(os.path.abspath(__file__)); INSTALLED = os.path.exists(os.path.join(ROOT, "installed"))
HOME = os.environ.get("YOSHI_HOME") or (os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Yoshi") if INSTALLED else ROOT)
APART = os.path.normcase(os.path.abspath(HOME)) != os.path.normcase(ROOT)
PLACES, PASS = (os.path.join(HOME, *(() if APART else ("viewer",)), n) for n in ("places.json", "zotero-pass.json"))
PORT = int(os.environ.get("YOSHI_PORT") or 18083)  # another one only for a trial beside the window that is in use

def glossary():
    """The folder with the glossary; the first time it is filled with the one that comes with the program. What is there is never written over."""
    to = os.path.join(HOME, "glossary"); old = os.path.join(ROOT, "glossary")
    if APART and not os.path.isdir(to) and os.path.isdir(old):
        part = f"{to}.{os.getpid()}.part"; shutil.copytree(old, part, dirs_exist_ok=True)
        try: os.rename(part, to)
        except OSError:
            if not os.path.isdir(to): raise
            shutil.rmtree(part, ignore_errors=True)  # another program of ours, started at the same moment, was first
    return to
if APART: os.makedirs(os.path.join(HOME, "reader", "data"), exist_ok=True)
