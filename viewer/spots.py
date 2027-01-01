"""Where a line of Zotero stands: the only thing in which a PDF and an EPUB differ. Both kinds answer to
    find(d)         an annotation of Zotero -> ({sentence: how much of it is marked}, {page: places}), None if it is not in this paper or not certain
    write(s)        a sentence -> what Zotero needs to know of its place; No if that cannot be said
    part(n, R, t)   words chosen on page n of the original, their places and letters -> the same
    read_again(p)   the paper was read anew
Colours, comments, leave and sending are the same for both and stand in zot.py."""
import difflib, json
import pymupdf
import pages  # knows where the reader is
import cfi

class No(Exception): """It cannot be done; the text is for the reader"""

def turned(p):
    """The matrix from the space of the PDF to the page as it is drawn: the cut and the turn of the page counted in"""
    top, c = p.mediabox.y1, p.cropbox; x0, y0, x1, y1 = c.x0, top - c.y1, c.x1, top - c.y0
    return pymupdf.Matrix(*{0: (1, 0, 0, -1, -x0, y1), 90: (0, 1, 1, 0, -y0, -x0), 180: (-1, 0, 0, 1, x1, -y0), 270: (0, -1, -1, 0, y1, x1)}[p.rotation % 360])

class OnPage:
    """A PDF: Zotero has rectangles on a page. For a part of a book the pages are counted from the first one taken (shift)."""
    def __init__(self, paper, pdf, shift, printed): self.paper, self.pdf, self.shift, self.printed, self.turned = paper, pdf, shift, printed, {}
    def read_again(self, paper): self.paper = paper
    def turn(self, n):
        """PDF places of page n as Zotero counts them -> places as they are drawn here, and back"""
        if n not in self.turned: m = turned(self.pdf[n - 1]); self.turned[n] = m, ~m
        return self.turned[n]
    def find(self, d):
        P, whole, spots = self.paper, {}, {}
        try: pos = json.loads(d["annotationPosition"]); n = pos["pageIndex"] + 1 - self.shift
        except (KeyError, ValueError, TypeError): return None
        for k, R in ((n, pos.get("rects") or []), (n + 1, pos.get("nextPageRects") or [])):
            if not 1 <= k <= P.count or not R: continue
            m = self.turn(k)[0]; R = [tuple((pymupdf.Rect(r) * m).normalize()) for r in R]; f = self.printed(k); R = f.drawn(R) if f else R; spots[k] = R; width = sum(r[2] - r[0] for r in R) or 1
            for s in P.on.get(k, []):
                S = [f.rect(r[1:]) if f else r[1:] for r in s["rects"] if r[0] == k]; both = sum(max(0, min(a[2], b[2]) - max(a[0], b[0])) for a in R for b in S if min(a[3], b[3]) - max(a[1], b[1]) > .5 * min(a[3] - a[1], b[3] - b[1]))
                share = both / (sum(b[2] - b[0] for b in S) or 1)
                if share > .5 or both > .3 * width: whole[s["id"]] = max(share, whole.get(s["id"], 0))
        return whole, spots
    def write(self, s):
        """The whole sentence, over the turn of the page if need be"""
        at = {}
        for n, *r in s["rects"]: f = self.printed(n); at.setdefault(n, []).append([round(v, 2) for v in (pymupdf.Rect(f.rect(r) if f else r) * self.turn(n)[1]).normalize()])
        pages = sorted(at); first = pages[0]
        if len(pages) > 2 or pages[-1] - first > 1: raise No("3ページにまたがる文には引けません")
        index = first - 1 + self.shift; pos = {"pageIndex": index, "rects": at[first], **({"nextPageRects": at[pages[1]]} if len(pages) > 1 else {})}
        return dict(annotationText=s["text"], annotationSortIndex=f"{index:05d}|{0:06d}|{max(0, int(s['rects'][0][2])):05d}", annotationPosition=json.dumps(pos, separators=(",", ":")))

    def part(self, n, R, words):
        index = n - 1 + self.shift; pos = {"pageIndex": index, "rects": [[round(v, 2) for v in (pymupdf.Rect(r) * self.turn(n)[1]).normalize()] for r in R]}
        return dict(annotationText=words, annotationSortIndex=f"{index:05d}|{0:06d}|{max(0, int(R[0][1])):05d}", annotationPosition=json.dumps(pos, separators=(",", ":")))

class InText:
    """An EPUB: Zotero has a place in its text, here the letters of the page that was set from it"""
    def __init__(self, paper, pdf): self.pdf, self.places, self.letters = pdf, cfi.Places(paper.doc["epub"]), {}; self.read_again(paper)
    def read_again(self, paper):
        self.by = {}  # {file: its sentences}
        for s in paper.doc["sentences"]: self.by.setdefault(s["src"][0], []).append(s)
    def page(self, n):
        if n not in self.letters: self.letters[n] = [(c["c"], c["bbox"]) for b in self.pdf[n - 1].get_text("rawdict")["blocks"] for l in b.get("lines", []) for s in l["spans"] for c in s["chars"] if not c["c"].isspace()]
        return self.letters[n]
    def letters_in(self, s, text):
        """[(which letter of the file, page, line, its place)] of a sentence, as far as they are found on the page"""
        f, t = s["src"][1:]; raw = [(i, c) for i, c in enumerate(text[f:t], f) if not c.isspace()]; own = []
        for n in s["pages"]:
            R = [r[1:] for r in s["rects"] if r[0] == n]
            for c, b in self.page(n):
                x, y = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2; r = next((r for r in R if r[0] - .5 <= x <= r[2] + .5 and r[1] - 1 <= y <= r[3] + 1), None)
                if r: own.append((n, r, b, c))
        M = difflib.SequenceMatcher(None, "".join(c for _, c in raw), "".join(o[3] for o in own), autojunk=False).get_matching_blocks(); return [(raw[m.a + j][0], *own[m.b + j][:3]) for m in M for j in range(m.size)]
    def rects(self, s, text, a, z):
        """[(page, places)] of the letters a to z of the file, as far as they are in this sentence"""
        out = {}
        for i, n, r, b in self.letters_in(s, text):
            if a <= i < z: q = out.setdefault(n, {}).setdefault((r[1], r[3]), [b[0], r[1], b[2], r[3]]); q[0], q[2] = min(q[0], b[0]), max(q[2], b[2])
        return {n: [tuple(q) for q in Q.values()] for n, Q in out.items()}
    def find(self, d):
        """-> ({sentence: how much of it is marked}, {page: places}), or None if it cannot be found for certain"""
        try: at = self.places.find(json.loads(d["annotationPosition"])["value"], d.get("annotationText") or "")
        except (KeyError, ValueError, TypeError): at = None
        if not at: return None
        k, a, z = at; text = self.places.file(k).text; full = lambda a, z: sum(not c.isspace() for c in text[a:z]); whole, spots = {}, {}
        for s in self.by.get(k, []):
            _, x, y = s["src"]
            if not (both := full(max(a, x), min(z, y)) if min(z, y) > max(a, x) else 0): continue
            share = both / (full(x, y) or 1)
            if share > .5 or both > .3 * full(a, z): whole[s["id"]] = share
            for n, R in ({n: [tuple(r[1:]) for r in s["rects"] if r[0] == n] for n in s["pages"]} if share > .99 else self.rects(s, text, a, z)).items(): spots.setdefault(n, []).extend(R)
        for n, R in spots.items():  # sentences that follow each other on a line are under one line
            one = []
            for r in sorted(R, key=lambda r: (round(r[1]), r[0])):
                if one and abs(one[-1][1] - r[1]) < 1 and 0 <= r[0] - one[-1][2] < 8: one[-1] = (*one[-1][:2], r[2], one[-1][3])
                else: one.append(r)
            spots[n] = one
        return whole, spots
    def write(self, s):
        k, a, z = s["src"]
        try: where, n, words = self.places.write(k, a, z)
        except (cfi.No, IndexError, KeyError): words = ""
        if difflib.SequenceMatcher(None, cfi.bare(s["text"]), cfi.bare(words), autojunk=False).ratio() < .7: raise No("この文には引けません")  # the EPUB is not the one that was read any more
        return self.said(k, where, n, words)
    def part(self, n, R, words):
        inside = lambda b: any(r[0] <= (b[0] + b[2]) / 2 <= r[2] and r[1] <= (b[1] + b[3]) / 2 <= r[3] for r in R); hit = {}
        for k, S in self.by.items():
            for s in S:
                if n in s["pages"]: hit.setdefault(k, []).extend(i for i, m, _, b in self.letters_in(s, self.places.file(k).text) if m == n and inside(b))
        hit = {k: L for k, L in hit.items() if L}
        if len(hit) != 1: raise No("ここには引けません")
        k, L = hit.popitem()
        try: where, at, text = self.places.write(k, min(L), max(L) + 1)
        except (cfi.No, IndexError, KeyError): text = ""
        if difflib.SequenceMatcher(None, cfi.bare(words), cfi.bare(text), autojunk=False).ratio() < .7: raise No("ここには引けません")
        return self.said(k, where, at, text)
    def said(self, k, where, n, words): return dict(annotationText=words, annotationSortIndex=f"{self.places.book.order[k]:05d}|{n:08d}", annotationPosition=json.dumps(dict(type="FragmentSelector", conformsTo="http://www.idpf.org/epub/linking/cfi/epub-cfi.html", value=where), separators=(",", ":")))
