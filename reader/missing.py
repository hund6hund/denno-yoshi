"""Whole lines of a scan that the text in the PDF lacks. Tesseract, if it is on this computer, reads the pages where print stands and no text;
only lines that are missing are taken from it, everything else stays as the PDF has it. They are kept as a correction in edits.json."""
import concurrent.futures, difflib, html, os, re, shutil, statistics, subprocess, unicodedata, winreg
from collections import Counter
import pymupdf
DPI, SIDE = 300, 3  # so many pages at once
CODES = {"de": "deu", "en": "eng", "fr": "fra", "it": "ita", "es": "spa", "la": "lat", "nl": "nld"}

def program():
    """Where Tesseract is, or None"""
    places = [os.path.join(os.environ.get(k) or "?", *more, "Tesseract-OCR") for k, *more in (("ProgramFiles",), ("LOCALAPPDATA", "Programs"), ("LOCALAPPDATA",), ("ProgramFiles(x86)",))]
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):  # where its installer has put it, if not there
        try:
            with winreg.OpenKey(root, r"SOFTWARE\Tesseract-OCR") as k: places.append(winreg.QueryValueEx(k, "InstallDir")[0])
        except OSError: pass
    places = [os.path.join(p, "tesseract.exe") for p in places]
    return shutil.which("tesseract") or next((p for p in places if os.path.exists(p)), None)

def lacks(language):
    """What has to be put in first: "program", "language" (its data), or "" """
    exe = program(); code = CODES.get(language)
    if not exe: return "program"
    data = os.environ.get("TESSDATA_PREFIX") or os.path.join(os.path.dirname(exe), "tessdata")
    return "language" if code and os.path.isdir(data) and not os.path.exists(os.path.join(data, code + ".traineddata")) else ""

def run(*a, **k): return subprocess.run(a, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), env={**os.environ, "OMP_THREAD_LIMIT": "1"}, timeout=120, **k)
def tongues(exe, language):
    """The language of the paper first, German and English beside it for the books in the notes"""
    have = run(exe, "--list-langs").stdout.decode("utf-8", "replace").split()
    return "+".join(c for c in dict.fromkeys([CODES.get(language, "eng"), "deu", "eng"]) if c in have) or "eng"

# ---------- 1. where print stands and no text ----------
def step(rows):
    """The usual distance between two lines"""
    d = Counter(round(b["y"] - a["y"]) for a, b in zip(rows, rows[1:]) if len(a["text"]) > 30 and len(b["text"]) > 30 and 5 < b["y"] - a["y"] < 40)
    return d.most_common(1)[0][0] if d else 12
def bare(page, rows, usual):
    """Is there a strip as high as a line, without text, that is as dark as print?"""
    pix = page.get_pixmap(dpi=72, colorspace=pymupdf.csGRAY); w, h, data = pix.width, pix.height, pix.samples; long = [r for r in rows if len(r["text"]) > 30]
    x0, x1 = (min(r["x0"] for r in long), max(r["x1"] for r in long)) if long else (w * .12, w * .88); x0, x1 = max(0, int(x0)), min(w, int(x1))
    if x1 - x0 < 40: return False
    paper = statistics.median(data[y * pix.stride + x] for y in range(0, h, 7) for x in range(x0, x1, 7)); dark = [sum(v < paper - 60 for v in data[y * pix.stride + x0:y * pix.stride + x1]) / (x1 - x0) for y in range(h)]
    inked = lambda a, b: sum(dark[a:b]) / max(1, b - a); there = [inked(max(0, int(r["y"] - 8)), min(h, int(r["y"] + 1))) for r in long]; usual_ink = statistics.median(there) if there else .12
    ends = sorted([(r["y"] - usual * .7, r["y"] + usual * .25) for r in rows]); at = h * .03
    for a, b in [*ends, (h * .97, h)]:
        if a - at > usual * .6:
            top, foot = int(at), int(a)
            if any(.3 * usual_ink < inked(y, y + int(usual * .7)) < 3 * usual_ink for y in range(top, max(top + 1, foot - int(usual * .7) + 1), 2)): return True
        at = max(at, b)
    return False

# ---------- 2. reading a page ----------
def lines(hocr, k):
    """[{y, slope, size, words: [(text, x0, x1, sure)]}], in points; y: the foot of the letters at the left end"""
    out = []; box = lambda t: [int(v) for v in re.search(r"bbox (-?\d+) (-?\d+) (-?\d+) (-?\d+)", t).groups()]
    for part in re.split(r"(?=<span class='ocr_(?:line|header|caption|textfloat)')", hocr)[1:]:
        head = part[:part.index(">")]; x0, _, _, y1 = box(head); m = re.search(r"baseline (-?[\d.]+) (-?[\d.]+)", head); s = re.search(r"x_size ([\d.]+)", head)
        words = [(html.unescape(re.sub(r"<[^>]+>", "", t)).strip(), *(v * k for v in (box(a)[0], box(a)[2])), int(re.search(r"x_wconf (\d+)", a)[1])) for a, t in re.findall(r"<span class='ocrx_word'([^>]*)>(.*?)</span>", part, re.S)]
        words = [w for w in words if w[0]]
        if words: out.append(dict(x0=x0 * k, y=(y1 + float(m[2] if m else 0)) * k, slope=float(m[1]) if m else 0, size=float(s[1]) * k if s else 10, words=words))
    return out
def read(exe, png, tongue):
    r = run(exe, "stdin", "stdout", "-l", tongue, "--dpi", str(DPI), "hocr", input=png)
    if r.returncode: raise RuntimeError("Tesseract")  # else it would be said that nothing is missing
    return lines(r.stdout.decode("utf-8", "replace"), 72 / DPI)

key = lambda t: "".join(c for c in unicodedata.normalize("NFKC", t).lower() if c.isalnum())
def print_like(l):
    """Words, not the scraps of a picture"""
    t = " ".join(w[0] for w in l["words"]); letters = sum(c.isalpha() for c in t)
    return letters > 5 and letters > .55 * len(t.replace(" ", "")) and statistics.mean(w[3] for w in l["words"]) > 65 and sum(len(key(w[0])) > 2 for w in l["words"]) >= .5 * len(l["words"])

def new_rows(read, rows):
    """The lines that are not among the rows, as such: {y, y0, y1, size, x0, words}. Where a row stands that merely reads differently, nothing is added."""
    A = [(key(w), k) for k, r in enumerate(rows) for w in r["text"].split() if key(w)]; B = [(key(w[0]), k) for k, l in enumerate(read) for w in l["words"] if key(w[0])]
    met = {}
    for m in difflib.SequenceMatcher(None, [a for a, _ in A], [b for b, _ in B], autojunk=False).get_matching_blocks():
        for i in range(m.size): met.setdefault(B[m.b + i][1], Counter())[A[m.a + i][1]] += len(A[m.a + i][0])
    size = Counter(k for w, k in B for _ in w); home = {k: c.most_common(1)[0][0] for k, c in met.items() if sum(c.values()) >= .3 * size[k]}; taken = set(home.values())
    pairs = [(read[k], rows[i]) for k, i in home.items() if size[k] > 15]
    down = statistics.median(r["y"] - l["y"] for l, r in pairs) if pairs else 0; big = statistics.median(r["size"] / l["size"] for l, r in pairs) if pairs else .8
    up, low = (statistics.median(v) for v in zip(*((r["y"] - r["y0"], r["y1"] - r["y"]) for _, r in pairs))) if pairs else (8, 2); usual = step(rows); sizes = Counter(r["size"] for r in rows for _ in r["text"])
    out = []
    for k, l in enumerate(read):
        if k in home or not print_like(l): continue
        y = l["y"] + down; a, b = l["words"][0][1], l["words"][-1][2]
        beside = lambda r: r["x0"] < b and r["x1"] > a
        if any(beside(r) and abs(r["y"] - y) < usual * (.5 if i in taken else .65) for i, r in enumerate(rows)): continue
        s = l["size"] * big; above = [r["size"] for r in rows if r["y"] < y and len(r["text"]) > 30][-3:]; near = min(above[::-1] + list(sizes), key=lambda v: abs(v - s) > .22 * s, default=s)  # as the lines above it, if that can be
        out.append(dict(y=round(y, 2), y0=round(y - up, 2), y1=round(y + low, 2), size=near if abs(near - s) <= .22 * s else round(s, 1), words=[[w, round(x0, 1), round(x1, 1)] for w, x0, x1, _ in l["words"]]))
    return out

def find(pdf, pages, language, first=None, done=()):
    """pages: {n: rows as the PDF has them}. -> {page: [new lines]}. Read are the page `first` and those where print stands without text."""
    exe = program()
    if not exe: raise RuntimeError("Tesseract")
    todo = [n for n, rows in pages.items() if n not in done and (n == first or bare(pdf[n - 1], rows, step(rows)))]
    if not todo: return {}
    tongue = tongues(exe, language); out = {}
    with concurrent.futures.ThreadPoolExecutor(SIDE) as pool:
        for a in range(0, len(todo), SIDE):
            some = todo[a:a + SIDE]; shots = [pdf[n - 1].get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY).tobytes("png") for n in some]
            for n, got in zip(some, pool.map(lambda s: read(exe, s, tongue), shots)):
                if L := new_rows(got, pages[n]): out[n] = L
    return out

# ---------- 3. as rows of the page ----------
def add(pages, edits):
    """The lines kept in edits.json stand among the rows of the PDF"""
    for e in edits:
        if e["op"] != "lines": continue
        for p, L in e["pages"].items():
            rows = pages.get(int(p))
            if rows is None: continue
            for l in L:
                chars = []
                for w, x0, x1 in l["words"]:
                    if chars: chars.append([" ", chars[-1][2], x0, False])
                    chars += [[c, x0 + (x1 - x0) * k / len(w), x0 + (x1 - x0) * (k + 1) / len(w), False] for k, c in enumerate(w)]
                r = dict(page=int(p), y=l["y"], y0=l["y0"], y1=l["y1"], chars=chars, size=l["size"], bold=False, italic=False, x0=chars[0][1], x1=chars[-1][2], text="".join(c[0] for c in chars), doubt=[])
                rows.insert(next((k for k, q in enumerate(rows) if q["y"] > r["y"]), len(rows)), r)
