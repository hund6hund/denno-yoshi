"""python fetch.py FOLDER 2b|8b|surya ... [--from ADDRESS]   - the models, from those who make them. Run by the installer.
A line that breaks off costs nothing: what has come stays as .part and the rest is asked for, also by a later run. Only a file with the right SHA-256 gets its name.
Says "so far / in all" in MB, and leaves it in FOLDER/said for the installer. Ends with 0, with 1 if it could not be done, with 3 if a file named stop lies in FOLDER."""
import hashlib, http.client, os, sys, time, urllib.request
PFN, DATALAB = "https://huggingface.co/pfnet/plamo-3-translate-{0}-GGUF/resolve/main/plamo-3-translate-{0}-Q4_K_M.gguf", "https://huggingface.co/datalab-to/surya-ocr-2.5-gguf/resolve/main/"
MODELS = {
    "2b": [(PFN.format("2b"), "", 1807203040, "1ffd9073afcc70e35ccc942428aa2b73d7aa2b9ea779bf504b775369e0276c13")],
    "8b": [(PFN.format("8b"), "", 5280445728, "94e5d3f91b421f7c8900ddaac27b11a19f7441426c954bbb25a2fd60a1640187"), (PFN.format("0.8b"), "", 573126848, "70891ec70dc7ab4205745a38307867c2881b99239f20327927633abfe4bc9ec6")],
    "surya": [(DATALAB + "surya-2.5-Q8_0.gguf", "surya", 628680096, "5ab34c76845f66d2882ec5c89735894b700e0a7decd08898ab962b2afb9aca57"), (DATALAB + "surya-2.5-mmproj.gguf", "surya", 207345920, "f245dbf784cf73683a273a37fefae0d0d7983b083a5d2fecf9309476f861f659")]}
TRIES, WAIT = 12, 5  # so often in a row without a single new byte, with a little longer between them each time

class Stop(Exception): pass

def sha(path, stop):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(1 << 22): stop(); h.update(b)
    return h.hexdigest()

def fetch(url, path, size, want, stop, said):
    if os.path.exists(path):
        if os.path.getsize(path) == size and sha(path, stop) == want: return True
        os.remove(path)
    os.makedirs(os.path.dirname(path), exist_ok=True); part = path + ".part"; idle = spoilt = 0
    while True:
        have = os.path.getsize(part) if os.path.exists(part) else 0
        if have >= size:
            if have == size and sha(part, stop) == want: os.replace(part, path); return True
            os.remove(part); spoilt += 1; have = 0; print("spoilt, once more from the beginning", flush=True)
            if spoilt == 3: return False
        before = have
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"Range": f"bytes={have}-", "User-Agent": "installer"}), timeout=60) as r:
                if r.status != 206: have = 0  # a server that knows no ranges begins again
                with open(part, "ab" if have else "wb") as f:
                    while have < size and (b := r.read(min(1 << 20, size - have))): stop(); f.write(b); have += len(b); said(have)
        except (OSError, http.client.HTTPException) as e: print("broke off:", ascii(e)[:200], flush=True)
        if have > before: idle = 0
        else: idle += 1
        if idle == TRIES: return False
        for _ in range(WAIT * min(idle, 6)): stop(); time.sleep(1)

def main(folder, names, base=None):
    L = [m for n in names for m in MODELS[n]]; total = sum(m[2] for m in L); done, last = 0, [0.0]; flag = os.path.join(folder, "stop")
    if os.path.exists(flag): os.remove(flag)
    def stop():
        if os.path.exists(flag): raise Stop
    def said(have, now=False):
        if now or time.time() - last[0] > .5:
            last[0] = time.time(); t = f"{(done + have) >> 20} / {total >> 20}"; print(t, flush=True)
            try:
                with open(os.path.join(folder, "said"), "w") as f: f.write(t)
            except OSError: pass  # the installer is reading it at this moment
    try:
        for url, sub, size, want in L:
            name = url.rsplit("/", 1)[1]; said(0, True)
            if not fetch(base + "/" + name if base else url, os.path.join(folder, sub, name), size, want, stop, said): return 1
            done += size; said(0, True)
    except Stop: os.remove(flag); return 3
    except OSError as e: print("not written:", ascii(e)[:200], flush=True); return 1  # no room, no permission
    return 0

if __name__ == "__main__":
    A = sys.argv[1:]; base = A.pop(A.index("--from") + 1) if "--from" in A else None
    sys.exit(main(A[0], [a for a in A[1:] if a != "--from"], base))
