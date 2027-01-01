"""Papers handed over from Zotero (zotero/bootstrap.js). Zotero sends where the PDF is and what it is; nothing is written back.
data/<paper>/zotero.json: {key, library, label, first, last}; first and last only if part of a book was taken."""
import base64, contextlib, glob, hashlib, json, os, re, sys, threading
import pymupdf
import disk, epub, review

WHOLE = 80  # up to WHOLE pages a PDF is read as it is; for a longer one the reader is asked which part, or all of it
BUSY = threading.Lock()

class Say(Exception): """A sentence for the reader, shown in Zotero."""
class Bare(Say): """A scan without letters"""

def _read(path):
    try: return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError): return {}

def known(data, key, library):
    """-> {folder: (first, last) or None} of what was opened before from this PDF"""
    out = {}
    for folder in glob.glob(os.path.join(data, "*", "")):
        folder = os.path.dirname(folder); f = os.path.join(folder, "doc.json"); z = _read(os.path.join(folder, "zotero.json"))
        if z: hit = z["key"] == key and z["library"] == library
        else: hit = f"/storage/{key}/" in _read(f).get("pdf", "").replace("\\", "/")  # opened before there was a zotero.json
        if hit: out[folder] = (z["first"], z["last"]) if z.get("first") else None
    return out

def _own(path):
    """-> (sha256, a key as Zotero has them) of a file, made of what stands in it"""
    with open(path, "rb") as f: h = hashlib.file_digest(f, "sha256")
    return h.hexdigest(), base64.b32encode(h.digest())[:8].decode()

def handed(data, path):
    """A PDF or EPUB handed over without Zotero -> {"paper"} if it has been read, else what take wants to know of it. Library 0: it has no lines, which are kept in Zotero."""
    path = os.path.abspath(path)
    if not path.lower().endswith((".pdf", ".epub")): raise Say("PDFかEPUBを開いてください。")
    try: sha, key = _own(path)
    except OSError: raise Say("ファイルを読めませんでした。")
    q = dict(path=path, key=key, library=0, title=os.path.splitext(os.path.basename(path))[0]); store = re.search(r"[\\/]storage[\\/]([A-Z0-9]{8})[\\/][^\\/]+$", path)
    for folder in map(os.path.dirname, glob.glob(os.path.join(data, "*", ""))):
        z = _read(os.path.join(folder, "zotero.json"))
        try:
            with open(os.path.join(folder, "doc.json"), encoding="utf-8") as f: same = sha in f.read(4000)  # it stands at the beginning; the whole of a book takes a while
        except (OSError, ValueError): same = False
        if same and ready(folder): return dict(paper=os.path.basename(folder))
        if z and (same and not z.get("first") or store and z["key"] == store[1]): q.update(key=z["key"], library=z["library"], title=z.get("label") or q["title"])  # known from Zotero
    return q

def adopt(data, q):
    """Read first from the file alone, now it comes from Zotero: it stays the same paper, with all that was made of it, and gets its lines"""
    if not q.get("library") or known(data, q["key"], int(q["library"])): return
    try: old = known(data, _own(q["path"])[1], 0)
    except OSError: return
    for folder in old:
        f = os.path.join(folder, "zotero.json")
        disk.write(f, json.dumps({**_read(f), "key": q["key"], "library": int(q["library"]), "label": _label(q)}, ensure_ascii=False, indent=1))

def ready(folder):
    """Can it be opened as it is? Not so where only the second copy (backup.py) was put back, or where Zotero keeps the PDF under another name now"""
    return os.path.exists(_read(os.path.join(folder, "doc.json")).get("pdf") or "")
def cut(book, folder, a, b):
    pdf = os.path.join(folder, os.path.basename(folder) + ".pdf"); part = pymupdf.open(); part.insert_pdf(book, from_page=a - 1, to_page=b - 1); part.save(pdf); part.close(); return pdf

def _label(q): t = " ".join(str(x) for x in (q.get("creator"), q.get("year"), q.get("title")) if x); return t[:70] + "…" * (len(t) > 70)
@contextlib.contextmanager
def _new(data, q, **part):
    """A folder for a paper that was not here, PDF or EPUB, with what is kept of q. If it cannot be read nothing half-made stays behind; all of it was written just now."""
    folder = os.path.join(data, _name(data, q)); os.makedirs(folder)
    try:
        with open(os.path.join(folder, "zotero.json"), "w", encoding="utf-8") as f: json.dump(dict(key=q["key"], library=int(q.get("library") or 0), label=_label(q), **part), f, ensure_ascii=False, indent=1)
        yield folder
    except (Exception, SystemExit):
        for n in os.listdir(folder): os.remove(os.path.join(folder, n))
        os.rmdir(folder); raise

def label(folder): return _read(os.path.join(folder, "zotero.json")).get("label") or os.path.basename(folder)

def _name(data, q):
    base = "-".join(x for x in (re.sub(r"[^\w]+", "-", str(q.get("creator") or "").lower()).strip("-_"), str(q.get("year") or "")) if x)
    base = base or re.sub(r"[^\w]+", "-", str(q.get("title") or "").lower()).strip("-_")[:30].strip("-") or "paper"
    names = [base] + [base + c for c in "bcdefghijklmnopqrstuvwxyz"] + [f"{base}-{q['key'].lower()}"]
    return next(n for n in names if not os.path.exists(os.path.join(data, n)))

def _part(text, total):
    m = re.fullmatch(r"\s*(\d+)\s*(?:[-–—~〜ー－]\s*(\d+))?\s*", str(text).translate(str.maketrans("０１２３４５６７８９", "0123456789")))
    if not m: raise Say("ページは「230-270」のように書いてください。")
    a = int(m[1]); b = int(m[2] or a)
    if not 1 <= a <= b <= total: raise Say(f"このPDFは1から{total}枚目までです。")
    return a, b

def take(data, q, current=None):
    try: return _take(data, q, current)
    except SystemExit as e: raise Bare(str(e))  # extract.py found no letters to read

def _take(data, q, current):
    """-> {"ask": …} when a part has to be chosen, {"paper": …} if it is the open one (current: its folder), or a review.Paper ready to be opened"""
    pdf, key, library = q["path"], q["key"], int(q.get("library") or 0)
    book = pdf.lower().endswith(".epub")
    if not re.fullmatch(r"[A-Z0-9]{8}", key) or not os.path.isabs(pdf) or not pdf.lower().endswith((".pdf", ".epub")): raise ValueError("zotero")
    if not os.path.exists(pdf): raise Say(("EPUB" if book else "PDF") + "がこのパソコンにありません。Zoteroで一度開いてから、もう一度試してください。")
    with BUSY:
        old = known(data, key, library)
        if book:
            try:  # read as a whole, however long it is
                with contextlib.nullcontext(next(iter(old))) if old else _new(data, q) as folder: epub.read(pdf, folder)
                return dict(paper=os.path.basename(folder))
            except epub.Say as e: raise Say(str(e))
        same = lambda f: bool(current) and os.path.abspath(f) == os.path.abspath(current)
        for folder, part in old.items():
            if part is None and same(folder): return dict(paper=os.path.basename(folder))
            if part is None: return review.Paper(pdf, folder)
        try: book = pymupdf.open(pdf)
        except Exception: raise Say("このPDFは開けませんでした。")
        with book:
            if book.needs_pass: raise Say("このPDFにはパスワードがかかっています。")
            total, part = len(book), None
            if total > WHOLE:
                if not q.get("pages"): return dict(ask=dict(total=total, most=total, last="-".join(map(str, max(old.items(), key=lambda x: os.path.getmtime(os.path.join(x[0], "doc.json" if ready(x[0]) else "zotero.json")))[1])) if old else f"1-{total}"))
                part = _part(q["pages"], total)
                for folder, p in old.items():
                    if p == part and same(folder): return dict(paper=os.path.basename(folder))
                    if p == part: return review.Paper(folder) if ready(folder) else review.Paper(cut(book, folder, *part), folder)
            a, b = part or (1, total)
            if sum(len("".join(book[n].get_text().split())) for n in range(a - 1, b)) < 40 * (b - a + 1): raise Bare("このPDFには文字の情報がほとんどないので、まだ対訳にできません。")
            with _new(data, q, **(dict(first=a, last=b) if part else {})) as folder: return review.Paper(cut(book, folder, a, b) if part else pdf, folder)

def main(data):
    """What Zotero sent in, what came of it out: one JSON object each"""
    q = json.loads(sys.stdin.buffer.read()); out = os.fdopen(os.dup(1), "wb"); os.dup2(os.open(os.devnull, os.O_WRONLY), 1)  # MuPDF says things there
    try: p = take(data, q); a = p if isinstance(p, dict) else dict(paper=os.path.basename(p.folder))
    except Say as e: a = dict(say=str(e), **dict(bare=True) if isinstance(e, Bare) else {})
    except Exception as e: a = dict(bad=repr(e))
    out.write(json.dumps(a, ensure_ascii=False).encode()); out.close()

if __name__ == "__main__": main(sys.argv[1])
