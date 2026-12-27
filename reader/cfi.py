"""Where Zotero has a line in an EPUB, there and back: epubcfi(/6/26!/4/16,/1:0,/1:347) is the 13th file of the book, in it the 2nd element, in that the 8th;
there from the letter 0 to 347 of the first text. Zotero counts for itself (epub.js): 2, 4, 6 … are the elements of a parent and 1, 3, 5 … its texts, each row by itself.
Both ways go through one list of the texts of a file, so what is written is found again. Places in the file are those of s["src"] in epub.py."""
import re
from bisect import bisect_right
import epub

class No(Exception): """This place cannot be written down for certain"""

def bare(t): return re.sub(r"[\s\u00ad\u200b\ufeff]+", "", t)
def size(t):
    """How long JavaScript finds it: a letter outside of the first 65536 is two; the end of a line is always one"""
    return len(t) - t.count("\r\n") + sum(ord(c) > 0xffff for c in t)
def units(t, n):
    """How many letters of t are n of JavaScript"""
    k = 0
    while n > 0 and k < len(t): n -= 0 if t.startswith("\r\n", k) else 1 + (ord(t[k]) > 0xffff); k += 1
    return k

class File:
    """The texts of one file of the book: [(steps to it, where it begins, the letters, how many letters Zotero has before it)]"""
    def __init__(self, source):
        root = epub.Tree(epub.decode(source)).root; self.text, self.rows, self.n = root.text(), [], 0
        self.sure = not any(e.tag == "script" and "mathjax" in e.get("type") for e in root.all())  # Zotero sets formulas anew there, so its texts are others
        self.walk(next(e for e in root.kids if isinstance(e, epub.Node)), ()); self.at = [r[1] for r in self.rows]; self.by = {r[0]: r for r in self.rows}
    def walk(self, e, way):
        el = tx = 0
        for x in e.kids:
            if not isinstance(x, epub.Node): self.rows.append(((*way, 2 * tx + 1), x[0], x[1], self.n)); self.n += size(x[1]); tx += 1; continue
            if x.tag in ("style", "title") or x.tag == "link" and re.search(r"\bstylesheet\b", x.get("rel"), re.I): continue  # Zotero takes these out
            el += 1
            if not (x.tag == "object" and x.get("type").startswith("image/")): self.walk(x, (*way, 2 * el))
    def row(self, i):
        """The text in which the letter i stands"""
        k = bisect_right(self.at, i) - 1
        if k < 0 or i >= self.at[k] + len(self.rows[k][2]): raise No()
        return self.rows[k]

def steps(t):
    """"/4/16/1:347" -> ((4, 16, 1), 347 or None); what stands in brackets only confirms the step"""
    m = re.fullmatch(r"((?:/\d+)*)(?::(\d+))?(?:[~@].*)?", re.sub(r"\[(?:\^.|[^\]^])*\]", "", t))
    if not m: raise ValueError(t)
    return tuple(int(x) for x in m[1].split("/")[1:]), None if m[2] is None else int(m[2])

class Places:
    def __init__(self, path): self.book, self.seen = epub.Book(path), {}
    def file(self, k):
        if k not in self.seen: self.seen[k] = File(self.book.zip.read(self.book.files[k]))
        return self.seen[k]
    def find(self, cfi, words=""):
        """-> (number of the file, from, to), or None. words: what is marked there; where something else stands it is looked for in the same file"""
        try:
            m = re.fullmatch(r"epubcfi\((.*?)!(.*)\)", cfi.strip()); k = self.book.order.index(steps(m[1])[0][-1] // 2 - 1); f = self.file(k); text = f.text
            start, *ends = re.split(r",(?![^\[]*\])", m[2]); start = steps(start)[0]
        except (ValueError, TypeError, IndexError, KeyError, StopIteration): return None
        try: a, z = (r[1] + units(r[2], n or 0) for r, n in ((f.by[start + way], n) for way, n in map(steps, ends)))
        except (ValueError, KeyError): a = z = 0
        if a < z and (not words or bare(text[a:z]) == bare(words)): return k, a, z
        if len(bare(words)) < 12: return None
        L = [i for i, c in enumerate(text) if bare(c)]; t = "".join(text[i] for i in L); w = bare(words); i = t.find(w)  # the file is not the one that was marked any more
        return (k, L[i], L[i + len(w) - 1] + 1) if i >= 0 and t.find(w, i + 1) < 0 else None
    def write(self, k, a, z):
        """The letters a to z of a file -> (as Zotero writes the place, how many letters it has before it, the words)"""
        f = self.file(k)
        if not f.sure or not 0 <= a < z <= len(f.text): raise No()
        A, Z = f.row(a), f.row(z - 1); n = 0
        while n < len(A[0]) - 1 and n < len(Z[0]) and A[0][n] == Z[0][n]: n += 1
        way = lambda w: "/" + "/".join(map(str, w)); end = lambda r, i: f"{way(r[0][n:])}:{size(r[2][:i - r[1]])}"
        return f"epubcfi(/{self.book.spine}/{2 * (self.book.order[k] + 1)}!{way(A[0][:n])},{end(A, a)},{end(Z, z)})", A[3] + size(A[2][:a - A[1]]), " ".join(f.text[a:z].split())
