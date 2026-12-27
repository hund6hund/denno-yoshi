"""What must not get lost on the disk."""
import os, shutil, time

def patient(f):
    """Windows refuses a file for the moment in which another program has it open."""
    for k in range(60):
        try: return f()
        except PermissionError:
            if k == 59: raise
            time.sleep(.05)
def replace(part, path): patient(lambda: os.replace(part, path))

def aside(path):
    """A damaged file is not written over: a copy stays beside the new one, under a name with the time"""
    a, b = os.path.splitext(path); shutil.copy2(path, f"{a}.damaged-{time.strftime('%Y%m%d-%H%M%S')}{b}")
