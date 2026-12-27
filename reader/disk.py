"""What must not get lost on the disk."""
import os, shutil, threading, time

def patient(f):
    """Windows refuses a file for the moment in which another program has it open."""
    for k in range(60):
        try: return f()
        except PermissionError:
            if k == 59: raise
            time.sleep(.05)
def replace(part, path): patient(lambda: os.replace(part, path))

def write(path, text, newline=None):
    """The file is the old one or the new one, never half of it"""
    with open(path + ".tmp", "w", encoding="utf-8", newline=newline) as f: f.write(text)
    replace(path + ".tmp", path)

def keep(path, data):
    """data: bytes. What can be made again at any time, by several programs at once: if it cannot be written now, it is not"""
    part = f"{path}.{os.getpid()}-{threading.get_ident()}"
    try:
        with open(part, "wb") as f: f.write(data)
        os.replace(part, path)
    except OSError:
        try: os.remove(part)
        except OSError: pass

def aside(path):
    """A damaged file is not written over: a copy stays beside the new one, under a name with the time"""
    a, b = os.path.splitext(path); shutil.copy2(path, f"{a}.damaged-{time.strftime('%Y%m%d-%H%M%S')}{b}")
