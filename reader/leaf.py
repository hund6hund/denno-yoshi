"""On which sheet of a PDF a printed page stands. Certain or None: what is printed on the pages comes first, then the words that are quoted from the page, then the labels of the PDF."""
import collections, os, re, threading
import pymupdf
FULL = 3  # so many pages must agree

def squeeze(t): return re.sub(r"[\W\d_]+", "", t.replace("\u00ad", "").replace("ß", "ss")).lower()

class Book:
    """The pages of one PDF, read once"""
    def __init__(self, pdf):
        self.votes, self.texts = {}, []
        with pymupdf.open(pdf) as b:
            self.labels = [p.get_label() for p in b] if b.get_page_labels() else []
            for n, p in enumerate(b, 1):
                t = p.get_text(); self.texts.append(squeeze(t)); L = [x.strip() for x in t.splitlines() if x.strip()]
                for x in dict.fromkeys(L[:3] + L[-3:]):  # the number alone, or beside the running title
                    if (m := re.fullmatch(r"[-–—\s]*(\d{1,4})[-–—\s]*", x) or re.fullmatch(r"(\d{1,4})\s+\D{3,70}", x) or re.fullmatch(r"\D{3,70}?\s+(\d{1,4})", x)): self.votes.setdefault(n - int(m[1]), set()).add(n)
    def sheet(self, page, quotes=()):
        """page: as it is printed. quotes: [(page, words quoted from it)], from anywhere in this book"""
        N = len(self.texts); page = str(page).strip().lower()
        if not page.isdigit():
            hit = [n for n, x in enumerate(self.labels, 1) if x.lower() == page]; return hit[0] if len(hit) == 1 else None
        page = int(page); votes = {k: set(v) for k, v in self.votes.items()}
        for at, words in quotes:
            w = squeeze(words); w = w[len(w) // 2 - 17:len(w) // 2 + 17] if len(w) > 34 else w
            hit = [n for n, t in enumerate(self.texts, 1) if w in t] if len(w) > 15 else []
            if len(hit) == 1: votes.setdefault(hit[0] - at, set()).add(hit[0])
        near = {k: len(v) for k, v in votes.items() if len(v) >= FULL}; best = sorted(near, key=lambda k: -near[k])
        if len(best) > 1 and near[best[0]] < 3 * near[best[1]]:  # a plate or a missing sheet: another count further on. The pages around decide.
            here = {k: sum(abs(n - k - page) <= 12 for n in votes[k]) for k in best}; best = sorted(best, key=lambda k: -here[k]); best = best if here[best[0]] >= FULL and here[best[0]] > 3 * here[best[1]] else []
            if not best: return None
        by = [n for n, x in enumerate(self.labels, 1) if x == str(page)]; plain = all(x == str(n) for n, x in enumerate(self.labels, 1))  # 1, 2, 3 …: nobody has counted
        if best: n = page + best[0]; return n if 1 <= n <= N else None
        return by[0] if len(by) == 1 and not plain else None

BOOKS, LOCK = collections.OrderedDict(), threading.Lock()
def book(pdf):
    with LOCK:
        key = pdf, os.path.getmtime(pdf)
        if key not in BOOKS:
            BOOKS[key] = Book(pdf)
            while len(BOOKS) > 6: BOOKS.popitem(last=False)
        return BOOKS[key]
