"""An EPUB as a paper of the reader: the same doc.json that extract.py makes of a PDF.

    python epub.py BOOK.epub [data-folder]      writes data-folder/doc.json and data-folder/original.pdf

What a PDF makes one guess stands in the file: paragraphs, headings, italics, notes and where they are referred to, and often where the
pages of the printed book begin. An EPUB has no pages of its own, so the left side is set here (original.pdf), one sheet for every page of the
printed book; from there on the window needs to know nothing of EPUBs. A book without such numbers is cut between two sentences, and its pages have none.
s["src"] = [number of the file in the spine, from, to]: the place in the text of the EPUB, by which a sentence keeps its ID and a mark could be found (CFI)."""
import hashlib, json, os, posixpath, re, statistics, sys, unicodedata, zipfile
from bisect import bisect_right
from collections import Counter
from html.parser import HTMLParser
from urllib.parse import unquote
from xml.etree import ElementTree
import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(HERE) not in sys.path: sys.path.insert(0, os.path.dirname(HERE))
import contents, disk, extract, given, refer
from setting import BOLD, BREAK, ITALIC, RAISED, TIE, Fonts, divide, lines

class Say(Exception): """A sentence for the reader"""

SET = 4  # how it is read and set: goes up when that changes, and a book of before is read again
FULL, SHEET = 5200, 2600  # letters: more than any printed page has; as many as go on a sheet of our own
VOID = set("br hr img meta link input col area base wbr source track param embed".split())
BLOCK = set("p h1 h2 h3 h4 h5 h6 li blockquote div section article aside header footer main nav figure figcaption table caption tr dl dt dd ol ul pre body address center hr".split())
SKIP = set("head script style svg audio video object iframe template rp rt".split())

# ---------- 1. the file ----------

class Node:
    __slots__ = ("tag", "attr", "kids", "up")
    def __init__(self, tag, attr, up): self.tag, self.attr, self.kids, self.up = tag, attr, [], up
    def get(self, k): return self.attr.get(k) or ""
    def types(self): return set((self.get("epub:type") + " " + self.get("role").replace("doc-", "")).lower().split())
    def all(self):
        for k in self.kids:
            if isinstance(k, Node): yield k; yield from k.all()
    def text(self): return "".join(k.text() if isinstance(k, Node) else k[1] for k in self.kids)
    def chain(self):
        e = self
        while e: yield e; e = e.up

class Tree(HTMLParser):
    """XHTML, or what is given out as such. A text knows how many letters stand before it in the file."""
    def __init__(self, text): super().__init__(convert_charrefs=True); self.root = self.at = Node("", {}, None); self.n = 0; self.feed(text); self.close()
    def open(self, tag, attrs): e = Node(tag.split(":")[-1], {k: v for k, v in attrs}, self.at); self.at.kids.append(e); return e
    def handle_starttag(self, tag, attrs):
        e = self.open(tag, attrs)
        if e.tag not in VOID: self.at = e
    def handle_startendtag(self, tag, attrs): self.open(tag, attrs)
    def handle_endtag(self, tag):
        tag = tag.split(":")[-1]; hit = next((e for e in self.at.chain() if e.tag == tag), None)
        if hit and hit.up: self.at = hit.up
    def handle_data(self, t): self.at.kids.append((self.n, t)); self.n += len(t)

def decode(b):
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"): return b.decode("utf-16")
    m = re.match(rb"\s*<\?xml[^>]*encoding=[\"']([\w-]+)", b)
    try: return b.decode("utf-8-sig" if not m or m[1].lower() == b"utf-8" else m[1].decode())
    except (UnicodeDecodeError, LookupError): return b.decode("utf-8", "replace")

class Book:
    """The package: which files in which order, the table of contents, the list of printed pages"""
    def __init__(self, path):
        try: self.zip = zipfile.ZipFile(path); root = self.xml("META-INF/container.xml"); opf = next(e.get("full-path") for e in root.iter() if e.tag.endswith("rootfile"))
        except (OSError, zipfile.BadZipFile, KeyError, StopIteration, ElementTree.ParseError): raise Say("このEPUBは開けませんでした。")
        try: locked = [unquote(e.get("URI") or "") for e in self.xml("META-INF/encryption.xml").iter() if e.tag.endswith("CipherReference")]
        except (KeyError, ElementTree.ParseError): locked = []
        if any(re.search(r"html?$", x) for x in locked): raise Say("このEPUBはコピー防止がかかっていて、読み取れません。")  # fonts may be locked, the text may not
        base = posixpath.dirname(opf); root = self.xml(opf); tag = lambda e: e.tag.split("}")[-1]; meta = {}; items = {}; spine = []; self.spine = 2 * (1 + next((n for n, e in enumerate(root) if tag(e) == "spine"), 2)); self.guide = {}; self.deep = {}; toc = None
        for e in root.iter():
            if tag(e) in ("title", "creator", "language", "date") and e.text: meta.setdefault(tag(e), " ".join(e.text.split()))
            elif tag(e) == "item": items[e.get("id")] = (self.join(base, e.get("href") or ""), e.get("media-type") or "", (e.get("properties") or "").split())
            elif tag(e) == "itemref": spine.append(e.get("idref"))
            elif tag(e) == "spine": toc = e.get("toc")
            elif tag(e) == "reference": self.guide.setdefault(self.join(base, e.get("href") or "").split("#")[0], (e.get("type") or "").lower())
        self.meta = meta; names = set(self.zip.namelist()); self.order = [n for n, i in enumerate(spine) if i in items and "html" in items[i][1] and items[i][0] in names]; self.files = [items[spine[n]][0] for n in self.order]; self.toc, self.pages, self.levels = [], [], []  # [(file, id, words)]; levels: how deep each line of toc lies
        if not self.files: raise Say("このEPUBは開けませんでした。")
        for href, _, how in items.values():
            if "nav" in how and href in names: self.nav(href)
        ncx = items.get(toc) or next((x for x in items.values() if "ncx" in x[1]), None)
        if ncx and ncx[0] in names: self.ncx(ncx[0])
        self.css = {}
    def xml(self, name): return ElementTree.fromstring(self.zip.read(name))
    def join(self, base, href): return posixpath.normpath(posixpath.join(base, unquote(href)))
    def goal(self, file, href):
        """-> (file, id) of a link, None if it leads out of the book"""
        if not href or re.match(r"[a-z][a-z+.-]*:", href, re.I): return None
        a, _, b = href.partition("#"); return (self.join(posixpath.dirname(file), a) if a else file), unquote(b)
    def nav(self, href):
        for n in Tree(decode(self.zip.read(href))).root.all():
            if n.tag != "nav": continue
            kind = n.types(); L = [(*g, " ".join(a.text().split())) for a in n.all() if a.tag == "a" and (g := self.goal(href, a.get("href")))]
            if "page-list" in kind or "pagelist" in kind: self.pages += L
            elif "landmarks" in kind:
                for a in n.all():
                    if a.tag == "a" and (g := self.goal(href, a.get("href"))): self.guide.setdefault(g[0], " ".join(a.types()))
            elif "toc" in kind:
                self.toc += L; self.levels += [max(1, sum(x.tag == "ol" for x in a.chain())) for a in n.all() if a.tag == "a" and self.goal(href, a.get("href"))]
                for a in n.all():
                    if a.tag == "a" and (g := self.goal(href, a.get("href"))): self.deep.setdefault(g, sum(x.tag == "ol" for x in a.chain()))
    def ncx(self, href):
        try: root = self.xml(href)
        except ElementTree.ParseError: return
        tag = lambda e: e.tag.split("}")[-1]; toc, pages = [], []
        for e in root.iter():
            if tag(e) not in ("navPoint", "pageTarget"): continue
            words = next((" ".join((t.text or "").split()) for k in e if tag(k) == "navLabel" for t in k if tag(t) == "text"), ""); src = next((k.get("src") for k in e if tag(k) == "content"), None)
            if src and (g := self.goal(href, src)): (toc if tag(e) == "navPoint" else pages).append((*g, words))
        levels = []
        def down(e, n):
            for k in e:
                if tag(k) != "navPoint": down(k, n); continue
                src = next((x.get("src") for x in k if tag(x) == "content"), None)
                if src and (g := self.goal(href, src)): self.deep.setdefault(g, n); levels.append(n)
                down(k, n + 1)
        if not self.toc: down(root, 1); self.levels = levels
        self.toc = self.toc or toc; self.pages = self.pages or pages
    def styles(self, file, root):
        rules = []
        for e in root.all():
            if e.tag == "link" and "stylesheet" in e.get("rel") and (g := self.goal(file, e.get("href"))):
                if g[0] not in self.css:
                    try: self.css[g[0]] = parse_css(decode(self.zip.read(g[0])))
                    except KeyError: self.css[g[0]] = []
                rules += self.css[g[0]]
            elif e.tag == "style": rules += parse_css(e.text())
        return Style(rules)

# ---------- 2. how it looks: only what tells something about the text ----------

WANTED = ("font-style", "font-weight", "display", "margin", "margin-left", "padding-left", "text-indent", "vertical-align", "list-style", "list-style-type")
def declared(t): return {k.strip().lower(): v.replace("!important", "").strip().lower() for k, _, v in (d.partition(":") for d in t.split(";")) if k.strip().lower() in WANTED}
def parse_css(t):
    """[(selector as [(tag, classes, id)], {property: value})]"""
    t = re.sub(r"/\*.*?\*/", "", t, flags=re.S); out = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", t):
        d = declared(body)
        if not d: continue
        for s in sel.split(","):
            parts = s.split(";")[-1].replace(">", " ").split()
            got = [re.fullmatch(r"([\w-]+|\*)?((?:\.[\w-]+)*)(?:#([\w-]+))?", p) for p in parts]
            if got and all(got): out.append(([((m[1] or "*").lower(), set(m[2].split(".")[1:]), m[3]) for m in got], d))
    return out
def em(v):
    m = re.fullmatch(r"(-?[\d.]+)(em|rem|px|pt|%)?", v or "")
    try: return float(m[1]) / {"px": 16, "pt": 12, "%": 6}.get(m[2], 1) if m else 0
    except ValueError: return 0

class Style:
    def __init__(self, rules):
        self.by = {}
        for n, (sel, d) in enumerate(rules):
            tag, cls, i = sel[-1]; self.by.setdefault("." + min(cls) if cls else tag, []).append(((sum(bool(x[2]) for x in sel), sum(len(x[1]) for x in sel), sum(x[0] != "*" for x in sel), n), sel, d))
        self.seen = {}
    def of(self, e):
        cls = e.get("class").split(); hit = [r for k in (e.tag, "*", *("." + c for c in cls)) for r in self.by.get(k, []) if self.fits(e, r[1])]; out = {}
        for _, _, d in sorted(hit, key=lambda r: r[0]): out |= self.wide(d)
        return out | self.wide(declared(e.get("style"))) if e.get("style") else out
    def wide(self, d):
        if "margin" in d: m = d["margin"].split(); d = {**{k: v for k, v in d.items() if k != "margin"}, "margin-left": m[3] if len(m) == 4 else m[1] if len(m) > 1 else m[0] if m else "0"} if "margin-left" not in d else d
        return d
    def fits(self, e, sel):
        one = lambda x, s: s[0] in ("*", x.tag) and s[1] <= set(x.get("class").split()) and s[2] in (None, x.get("id"))
        if not one(e, sel[-1]): return False
        up = e.up
        for s in reversed(sel[:-1]):
            while up and not one(up, s): up = up.up
            if not up: return False
            up = up.up
        return True

# ---------- 3. blocks: a paragraph, a heading, a row of a table ----------

class Block:
    def __init__(self, k): self.k, self.chars, self.breaks, self.ids, self.el, self.kind, self.css, self.img, self.note, self.marks, self.cell = k, [], [], [], None, None, {}, None, None, [], False
    def text(self): return "".join(c[0] for c in self.chars)

class Flow:
    """All files of the book as one row of blocks. chars: [letter, look, place in the file]"""
    def __init__(self, book):
        self.book, self.blocks, self.where, self.span, self.links, self.first = book, [], {}, {}, [], {}
        for k, f in enumerate(book.files):
            self.k, self.file = k, f; root = Tree(decode(book.zip.read(f))).root; self.style = book.styles(f, root); self.cur = Block(k); self.first[f] = len(self.blocks)
            body = next((e for e in root.all() if e.tag == "body"), root); self.walk(body, 0); self.flush(None)
            if self.cur.breaks and self.blocks and self.blocks[-1].k == k: b = self.blocks[-1]; b.breaks += [(len(b.chars), x) for _, x in self.cur.breaks]  # an empty page at the end
    def files(self):
        per = {}
        for b in self.blocks: per.setdefault(b.k, []).append(b)
        return list(per.values())
    def flush(self, el, css=None):
        b = self.cur
        while b.chars and b.chars[-1][0] == " ": b.chars.pop()
        if not b.chars and not b.img: return  # what was found before the first letter goes on to the next block
        b.el, b.css = el or b.el, css or b.css; self.blocks.append(b); self.cur = Block(self.k)
    def put(self, t, look, at):
        b = self.cur
        for i, c in enumerate(t):
            if c in "\u00ad\u200b\ufeff\u2060\u200c\u200d": continue
            if c.isspace():
                if b.chars and b.chars[-1][0] != " ": b.chars.append([" ", look | TIE * (c in "\u00a0\u202f"), at + i])
            elif unicodedata.combining(c) and b.chars and len(x := unicodedata.normalize("NFC", b.chars[-1][0] + c)) == 1: b.chars[-1][0] = x
            else: b.chars.append([c, look, at + i])
    def walk(self, e, look, el=None, css=None):
        s = self.style.of(e); types = e.types()
        if e.tag in SKIP or s.get("display") == "none" or "hidden" in e.attr: return
        block = e.tag in BLOCK or s.get("display") in ("block", "list-item"); start = len(self.blocks), len(self.cur.chars)
        if block:
            self.flush(el, css); start = len(self.blocks), 0; css = dict(s, inset=(css or {}).get("inset", 0) + (em(s.get("margin-left")) if "margin-left" in s else 2.5 if e.tag == "blockquote" else 0) + em(s.get("padding-left"))); el = e
            self.cur.el, self.cur.css = e, css
        if e.tag in ("i", "em", "cite", "dfn", "var"): look |= ITALIC
        if e.tag in ("b", "strong"): look |= BOLD
        if s.get("font-style") in ("italic", "oblique"): look |= ITALIC
        elif s.get("font-style") == "normal": look &= ~ITALIC
        if s.get("font-weight") in ("bold", "bolder", "600", "700", "800", "900"): look |= BOLD
        elif s.get("font-weight") in ("normal", "400"): look &= ~BOLD
        if e.tag == "sup" or s.get("vertical-align") in ("super", "text-top"): look |= RAISED
        for i in {e.get("id"), e.get("name") if e.tag == "a" else ""} - {""}: self.where.setdefault((self.file, i), (self.cur, len(self.cur.chars), e)); self.cur.ids.append(i)
        if types & {"pagebreak"}:
            self.cur.breaks.append((len(self.cur.chars), clean(e.get("title") or e.get("aria-label") or e.text() or re.sub(r"^\D*?(?=\d+$|[ivxlc]+$)", "", e.get("id"))))); return
        if not block and (em(s.get("margin-left")) > .2 or e.tag == "span" and not e.kids and not e.get("id") and e.get("class")) and not types: self.put(" ", look, self.cur.chars[-1][2] if self.cur.chars else 0)  # "E.1" and its title, held apart only by the design
        if e.tag == "br" and self.cur.chars:
            if self.cur.chars[-1][0] != " ": self.cur.chars.append([" ", look, self.cur.chars[-1][2]])
            self.cur.chars[-1][1] |= BREAK
        if e.tag == "img" and (g := self.book.goal(self.file, e.get("src"))) and not (self.cur.chars and not block):
            self.flush(el, css); self.cur.img = g[0]; self.flush(el, css); self.cur.el, self.cur.css = el, css or {}
        if e.tag == "li" and e.up.tag == "ol" and "none" not in s.get("list-style-type", s.get("list-style", self.style.of(e.up).get("list-style-type", self.style.of(e.up).get("list-style", "")))) and not types & {"endnote", "footnote"}:
            n = [x for x in e.up.kids if isinstance(x, Node) and x.tag == "li"].index(e) + (int(e.up.get("start")) if e.up.get("start").isdigit() else 1); at = next((k[0] for k in e.kids if not isinstance(k, Node)), None); self.number = f"{n}. ", at
        else: self.number = getattr(self, "number", None) if e.tag != "li" else None
        a = self.cur, len(self.cur.chars)
        for k in e.kids:
            if isinstance(k, Node): self.walk(k, look, el, css); self.cur.el, self.cur.css = self.cur.el or el, self.cur.css or css or {}
            else:
                if self.number and k[1].strip(): self.put(self.number[0], 0, k[0]); self.number = None
                self.put(k[1], look, k[0])
        if e.tag in ("td", "th"): self.put(" ", 0, 0); self.cur.cell = True
        if e.tag == "a" and self.cur is a[0] and (g := self.book.goal(self.file, e.get("href"))): self.links.append(dict(block=a[0], a=a[1], z=len(self.cur.chars), goal=g, types=types))
        if block: self.flush(el, css)
        if e.get("id"): self.span[self.file, e.get("id")] = start[0], max(start[0], len(self.blocks) + bool(self.cur.chars))

def clean(t): return " ".join(t.split()).strip(" .,;:[]()") or None
def bare(t): return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold()

# ---------- 4. what is what ----------

HEAD = re.compile(r"(?:sub)?(?:h[1-6]|(?:ch|chap|chapter|part|sec|section|fm|bm|sub|app|book)[-_]?(?:no|num|nr|number|title|titel|tit|head|heading|name)|title|heading|head|subtitle|a-?head|b-?head)[\w-]{0,3}", re.I)
QUOTE = re.compile(r"(?:block[-_]?)?quot|extract|^bq|^ext\d*$|epigraph|poem|verse|^bquote|zitat", re.I)
FRONT = re.compile(r"cover|title-?page|half-?_?title|copyright|dedication|\btoc\b|contents|landmarks|\blo[it]\b|frontispiece|impressum", re.I)
INDEX = re.compile(r"\s*(?:index(?:es)?|(?:\w+ )?index(?: of [\w ]+)?|(?:personen|sach|namen|stich\w*)?register)\s*", re.I)
PAGE = re.compile(r"(?:page|pag|pg|seite)[-_]?0*(\d{1,4}|[ivxlc]{1,8})$", re.I)
# What publishers call the rest. The names are their own, so one that may mean something else counts only in the right place: "ref" is left out, since it also stands on lists that are to be translated.
CAPTION = re.compile(r"(?:fig(?:ure)?|img|image|illus\w*|photo|tab(?:le)?|abb|bild|tabellen?)?[-_]?(?:caption|captn|legende?|unterschrift|überschrift)s?(?:[-_]?\w{1,8})?|(?:fig(?:ure)?|img|image|illus\w*|photo|tab(?:le)?|abb|bild)[-_]?(?:cap|leg|title|txt|text|source|credit|note)s?\w?", re.I)
BESIDE = re.compile(r"caps?\d?|cp|sources?|credits?|quellen?|fig(?:ure)?s?\d?|abb(?:ildung)?|illus\w*", re.I)  # only next to a picture, a table or another caption
FIGURE = re.compile(r"\s*(?:fig(?:ure|\.)?|tab(?:le|elle|\.)|abb(?:ildung|\.)|plate|map|illustration|photo|bild|karte|schaubild|diagramm?|chart|graph|grafik)\s*(?:\d+|[ivxlc]+\b)(?:[.\-–]\d+)*[a-z]?\s*[.:–—|](?!\d)", re.I)
NOTE = re.compile(r"(?:foot|end|chapter|ch|rear)[-_]?notes?(?:[-_]?\w{1,6})?|foot\w?\d?|fn\w?\d?|notes\d?(?:[-_]\w{1,4})?|en\d?|(?:fu(?:ß|ss)note|endnote|anmerkung)(?:en)?\w?", re.I)
AUTHOR = re.compile(r"(?:(?:ch|chap|chapter|art|article|contrib\w*)[-_]?)?(?:au|aut|authors?|autor(?:en)?|byline|affil\w*|doi|abstract\w*|keywords?|contributors?)\w?\d?(?:[-_]\w{1,3})?", re.I)  # at the beginning of a chapter
SPOKEN = re.compile(r"(?:\w+[-_])?(?:attrib\w*|autor|author|source|quelle)\w?\d?", re.I)  # whose words the quotation above is
SIGN = re.compile(r"\d{1,4}[a-z]?|[*†‡§¶#]{1,4}|[a-z]")

def roman(t):
    v = dict(i=1, v=5, x=10, l=50, c=100); L = [v[c] for c in t.lower()]; return sum(-a if a < b else a for a, b in zip(L, L[1:] + [0]))
def value(t): return int(t) if (t or "").isdecimal() else roman(t) - 10000 if re.fullmatch(r"[ivxlc]+", t or "", re.I) else None

def find_pages(F):
    """Where the pages of the printed book begin: said so in the text, in the list of pages, or by a row of names such as page_17. -> how it was told, or None"""
    if any(b.breaks for b in F.blocks): how = "EPUBのページ番号"; L = []
    elif len(F.book.pages) > 2: how = "EPUBのページ番号"; L = [(F.where.get((f, i)) or (F.blocks[F.first[f]], 0, None), clean(w)) for f, i, w in F.book.pages if (f, i) in F.where or f in F.first and F.first[f] < len(F.blocks)]
    else:
        L = [(x, m[1]) for (f, i), x in F.where.items() if (m := PAGE.match(i)) and not x[2].text().strip()]; v = [value(n) for _, n in L]; how = "EPUBのページ番号"
        if len(L) < 5 or sum(a is not None and b is not None and 0 < b - a < 9 for a, b in zip(v, v[1:])) < .9 * (len(v) - 1): L = []; how = None
    for (b, at, _), n in L: b.breaks.append((at, n))
    known = set(map(id, F.blocks))
    for b in F.blocks:
        t = b.text(); out = []
        for at, n in sorted(b.breaks, key=lambda x: x[0]):
            while 0 < at < len(t) and t[at - 1] != " " and (t[at - 1].isalnum() and t[at].isalnum() or t[at] in ".,;:!?)]”’»«"): at += 1  # a word is not divided
            while at < len(t) and t[at] == " ": at += 1
            if out and out[-1][0] == at: out[-1] = at, n  # an empty page before
            else: out.append((at, n))
        b.breaks = out
    return how if any(b.breaks for b in F.blocks) else None

def names(e, up=2):
    """What a paragraph is called, and the boxes that hold little more than it; figCaption as fig-Caption"""
    out = []
    while e and up >= 0 and e.tag not in ("body", "html", "section", "article", "main"):
        out += [re.sub(r"(?<=[a-z])(?=[A-Z])", "-", c) for c in e.get("class").split()]; e = e.up; up -= 1
        if e and len(e.text()) > 1500: break
    return out

def called(F):
    """The kinds that only the names of the paragraphs tell, where nothing plainer has told them"""
    for B in F.files():
        for n, b in enumerate(B):
            if b.kind not in ("body", "quote") or not b.text().strip(): continue
            t = b.text(); own = names(b.el, 0); L = names(b.el); types = set().union(*(x.types() for x in b.el.chain())) if b.el else set(); near = [x for x in B[max(0, n - 1):n + 2] if x is not b]; was = next((x.kind for x in reversed(B[:n]) if x.text().strip()), None)
            pictured = any(x.img and not x.chars or x.kind == "figure" for x in near)
            if len(t) < 1500 and (any(CAPTION.fullmatch(c) for c in L) or pictured and (FIGURE.match(t) or any(BESIDE.fullmatch(c) for c in own))): b.kind = "figure"
            elif types & {"footnote", "endnote", "rearnote"} or any(NOTE.fullmatch(c) for c in own): b.kind = "note"
            elif was == "quote" and len(t) < 200 and any(SPOKEN.fullmatch(c) for c in own): b.kind = "quote"
            elif was in ("heading", "front") and (len(t) < 200 or any("abstract" in c.lower() for c in own)) and any(AUTHOR.fullmatch(c) for c in own): b.kind = "front"

def kinds(F):
    book, toc = F.book, {}
    for f, i, words in book.toc: toc.setdefault(f, []).append((i, words))
    index = {id(b): n for n, b in enumerate(F.blocks)}
    size = Counter()
    for b in F.blocks: size[round(b.css.get("inset", 0), 1)] += len(b.chars)
    base = size.most_common(1)[0][0] if size else 0
    for B in F.files():
        f = book.files[B[0].k]; label = next((w for i, w in toc.get(f, []) if not i), "") or (toc.get(f, [("", "")])[0][1]); stem = re.sub(r"^[\d_\W]+|[\d_\W]+$", "", posixpath.splitext(posixpath.basename(f))[0])
        whole = " ".join({t for e in (B[0].el.chain() if B[0].el else ()) if e.tag in ("body", "section", "article", "div") for t in e.types()} | {book.guide.get(f, "")})
        short = sum(len(b.chars) for b in B) < 60000 and not re.search(r"bodymatter|chapter", whole)
        front = short and (bool(FRONT.search(whole)) or bool(FRONT.fullmatch(stem)) or stem.lower() in ("title", "half", "halftitle", "nav", "fm_title") or bool(FRONT.fullmatch(label.split(" page")[0].strip())))
        heads = set()
        for i, words in toc.get(f, []):
            at = F.where.get((f, i)); w = bare(words); n = index.get(id(at[0])) if at else None
            for b in (F.blocks[n:n + 3] if n is not None else B[:3]):
                t = bare(b.text())
                if t and (t in w or w in t and len(w) > .5 * len(t)): heads.add(id(b))
        books = bool(re.search(r"bibliography|references", whole)) or bool(extract.LITERATURE.fullmatch(label)) or bool(re.fullmatch(r"biblio(?:graphy)?|references|literatur(?:verzeichnis)?", stem, re.I)); index_ = "index" in whole.split() or bool(INDEX.fullmatch(label)) or bool(re.fullmatch(r"index", stem, re.I)); below = None
        for b in B:
            e = b.el; t = b.text(); types = set().union(*(x.types() for x in e.chain())) if e else set(); cls = e.get("class").split() if e else []; up = [x.tag for x in e.chain()] if e else []
            level = next((int(x[1]) for x in up if re.fullmatch(r"h[1-6]", x)), 0)
            head = level or len(t) < 250 and (id(b) in heads or "heading" in types or any(HEAD.fullmatch(c) for c in cls) and not re.search(r"[a-z][,;]$", t))
            if front: b.kind = "front"
            elif head and t:
                b.kind = "heading"
                if extract.LITERATURE.fullmatch(t): below = level or 9
                elif below and (level or 9) <= below: below = None
            elif index_ or "index" in types: b.kind = "figure"  # not translated, and no list of books either
            elif books or below or types & {"bibliography", "biblioentry"}: b.kind = "literature"
            elif "figcaption" in up or "caption" in up or b.cell: b.kind = "figure"
            elif "blockquote" in up or types & {"epigraph"} or any(QUOTE.search(c) for c in cls): b.kind = "quote"
            elif b.css.get("inset", 0) > base + .8 and not {"li", "dl"} & set(up) and not any(re.search(r"list|^[ou]l|num|bull|hang", c, re.I) for c in cls): b.kind = "quote"
            else: b.kind = "body"
        rows = [b for b in B if b.kind == "figure" and b.cell]
        if rows and statistics.median(len(b.chars) for b in rows) > 150:  # a table that only holds paragraphs in their places
            for b in rows: b.kind = "note" if any(NOTE.fullmatch(c) for c in names(b.el)) else "body"
    called(F)

def unlinked(F, notes):
    """The same where nothing leads from one to the other: the raised numbers of a chapter and the notes at its end, if both count on in the same way"""
    B = F.blocks; index = {id(b): n for n, b in enumerate(B)}; linked = {B[m].k for m in notes} | {B[n].k for x in notes.values() for n, _ in x["refs"]}
    for L in F.files():
        if L[0].k in linked: continue
        head = max((n for n, b in enumerate(L) if b.kind == "heading" and extract.NOTES.fullmatch(b.text().strip())), default=-1); found, want = [], 1
        for n, b in enumerate(L):
            m = re.match(r"\s*[\[(]?(\d{1,3})(?:[\])]|\s*\.|\s|$)", b.text())
            if m and (b.kind == "note" or n > head >= 0) and want <= int(m[1]) < want + 3: want = int(m[1]); found.append((n, want)); want += 1
        if not found: continue
        at, want = {}, 1
        for b in L[:head if head >= 0 else found[0][0]]:
            if b.kind in ("note", "front"): continue
            for m in re.finditer(r"\d{1,3}", b.text()):
                a, z = m.span()
                if want <= int(m[0]) < want + 3 and all(c[1] & RAISED for c in b.chars[a:z]) and not (z < len(b.chars) and b.chars[z][1] & RAISED and b.chars[z][0].isalnum()): want = int(m[0]); at[want] = index[id(b)], a, z; want += 1
        if len(at.keys() & {x for _, x in found}) < .8 * len(found): continue
        for n, label in found:  # the number in one cell of a table, the note in the next
            b, c = L[n], L[n + 1] if n + 1 < len(L) else None
            if c and c.cell and len(b.text().strip()) < 6 and c.kind != "heading" and n + 1 not in dict(found): b.chars.append((" ", 0, c.chars[0][2])); b.breaks += [(at_ + len(b.chars), x) for at_, x in c.breaks]; b.chars += c.chars; c.chars, c.breaks = [], []
        stop = next((n for n in range(found[-1][0] + 1, len(L)) if L[n].kind == "heading"), len(L))
        for (n, label), z in zip(found, [n for n, _ in found[1:]] + [stop]):
            if label not in at: continue
            m = index[id(L[n])]; k, a, e = at[label]; notes[m] = note = dict(label=label, first=m, el=L[n].el, span=(m, m + z - n), refs=[(k, a)], whole=True); B[k].marks.append((a, e, note))

def find_notes(F):
    """The numbers that lead to a note, and the notes: [dict(label, blocks, refs)]. A link back from the note looks just the same, so the one that begins a paragraph is the note's."""
    B = F.blocks; index = {id(b): n for n, b in enumerate(B)}; notes, back = {}, {}
    for l in F.links:
        if l["a"] < 6: back.setdefault(id(l["block"]), []).append(l)
    for l in F.links:
        b = l["block"]; n = index.get(id(b)); t = b.text(); said = bool(l["types"] & {"noteref"}); s = t[l["a"]:l["z"]].strip(); label = s.strip("[]() .")
        if n is None or b.kind == "front" or not SIGN.fullmatch(label) and not (said and len(label) < 8) or not said and l["a"] == 0 or l["types"] & {"backlink"} or l["goal"] not in F.where: continue
        goal = F.where[l["goal"]]; m = index.get(id(goal[0]))
        if m is None or m == n or goal[1] > 5: continue
        raised = all(c[1] & RAISED for c in b.chars[l["a"]:l["z"]] if c[0] != " "); begins = re.match(r"[\[(]?" + re.escape(label) + r"(?![\w])", B[m].text())
        returns = any(F.where.get(x["goal"], (None,))[0] is b for x in back.get(id(B[m]), []))
        if not (said or begins and (returns or raised) or raised and returns): continue
        note = notes.setdefault(m, dict(label=int(label) if label.isdecimal() else label, first=m, el=goal[2], span=F.span.get(l["goal"], (m, m + 1)), refs=[])); note["refs"].append((n, l["a"])); b.marks.append((l["a"], l["z"], note))
    unlinked(F, notes)
    if not notes: return []
    begin = {}
    for m in notes: begin[B[m].k] = min(m, begin.get(B[m].k, m))
    plain = {tuple(b.el.get("class").split()) for n, b in enumerate(B) if b.el and n < begin.get(b.k, len(B))}
    for m, note in sorted(notes.items()):
        z = m + 1; box = note["el"].tag in ("li", "aside", "div", "section", "dd", "tr")
        while z < len(B) and z not in notes and B[z].k == B[m].k and B[z].kind != "heading":
            if not (z < note["span"][1] if note.get("whole") or box and note["span"][1] > m + 1 else B[z].el and B[z].el.up is B[m].el.up and B[z].el.get("class") and tuple(B[z].el.get("class").split()) not in plain): break
            z += 1
        note["blocks"] = list(range(m, z))
        for n in note["blocks"]: B[n].kind, B[n].note = "note", note
        b = B[m]; t = b.text(); lead = re.match(r"\s*[\[(]?" + re.escape(str(note["label"])) + r"[\])]?\s*[.:]?\s*", t); note["lead"] = lead.end() if lead else 0
    for k, a in begin.items():  # notes of the printed end of the chapter or book have pages of their own; without them they were taken from the foot of the page
        own = [n for m, x in notes.items() if B[m].k == k for n in x["blocks"]]; run = B[a:max(own) + 1]; end = any(b.breaks for b in run) or a and B[a - 1].k == k and B[a - 1].kind == "heading" and bool(B[a - 1].breaks)
        for m, x in notes.items():
            if B[m].k == k: x["end"] = bool(end)
        if not end and a and B[a - 1].k == k and extract.NOTES.fullmatch(B[a - 1].text()): B[a - 1].kind = "excluded"
    return [notes[m] for m in sorted(notes)]

# ---------- 5. sentences ----------

def cut(F):
    """b.sents = [(from, to)], places in b.chars, from which the numbers of notes are gone; b.links = [(place, note)]"""
    for b in F.blocks:
        drop, links = set(), []
        for a, z, note in b.marks:
            while a and b.chars[a - 1][0] in "[(" and z < len(b.chars) and b.chars[z][0] in "])": a -= 1; z += 1
            drop |= set(range(a, z)); links.append((a, note))
            if a and b.chars[a - 1][0] == " " and z < len(b.chars) and b.chars[z][0] in " .,;:": drop.add(a - 1)
        if b.note and F.blocks[b.note["first"]] is b: drop |= set(range(b.note["lead"]))
        if b.note:
            t = b.text(); m = re.search(r"\s*[↩↵⏎^]\ufe0e?\s*$", t); drop |= set(range(m.start(), len(t))) if m else set()
        new, n = {}, 0
        for i in range(len(b.chars) + 1): new[i] = n; n += i not in drop
        b.chars = [c for i, c in enumerate(b.chars) if i not in drop]; b.breaks = [(new[at], x) for at, x in b.breaks]; b.links = [(new[a], x) for a, x in links]
        t = b.text(); note = b.kind == "note"; got = [] if b.kind in ("heading", "literature", "figure") else extract.cuts(t, note); at = [0] + sorted({s for _, s, _ in got if s is not None}); b.sents = []
        for a, z in zip(at, at[1:] + [len(t)]):
            while z > a and t[z - 1] == " ": z -= 1
            while a < z and t[a] == " ": a += 1
            if z == a: continue
            b.sents.append((a, z))

def emphasis(b, a, z):
    if b.kind == "heading" or b.kind == "front": return []
    out, k = [], a
    while k < z:
        if b.chars[k][1] & ITALIC and b.chars[k][0] != " ":
            e = k
            while e < z and (b.chars[e][1] & ITALIC or b.chars[e][0] == " "): e += 1
            while b.chars[e - 1][0] == " ": e -= 1
            if any(c[0].isalpha() for c in b.chars[k:e]): out.append([k - a, e - a, "italic"])
            k = e
        k += 1
    letters = sum(c[0].isalpha() for c in b.chars); return [] if letters and sum(c[0].isalpha() and bool(c[1] & ITALIC) for c in b.chars) > .85 * letters and len(b.sents) > 1 else out  # set so throughout: nothing in it is stressed

# ---------- 6. sheets ----------

def sheets(F, notes, numbered):
    """[dict(label, items=[(block, from, to)], notes=[note])]"""
    out, last = [], None
    def new(label): out.append(dict(label=label, items=[], notes=[], size=0))
    def add(n, a, z):
        if out[-1]["items"] and out[-1]["items"][-1][0] == n and out[-1]["items"][-1][2] == a: a = out[-1]["items"].pop()[1]
        out[-1]["items"].append((n, a, z))
    B = F.blocks; heavy = {}
    for x in notes: x["size"] = sum(len(B[n].chars) for n in x["blocks"])
    ahead = {}  # file: the first number that stands in it
    for b in B:
        for _, x in b.breaks: ahead.setdefault(b.k, x)
    k = None
    for n, b in enumerate(B):
        if b.kind == "excluded" or b.note and not b.note["end"]: continue
        if b.k != k:
            k = b.k
            if not b.breaks or b.breaks[0][0] > 0:
                v = value(ahead.get(k)); new(last if last is not None and v is not None and v == (value(last) or -9) + 1 else None)
        cuts_ = [at for at, _ in b.breaks]; label = dict(b.breaks); points = sorted({0, *(at for at in cuts_ if at <= len(b.chars)), *(a for a, _ in b.sents)}); limit = FULL if numbered else SHEET
        if b.img and not b.chars:
            if 0 in label: new(label[0]); last = label[0]
            if out[-1]["size"] > .6 * limit: new(out[-1]["label"])
            add(n, 0, 0); out[-1]["size"] += 900; continue
        for a, z in zip(points, points[1:] + [len(b.chars)]):
            if a in label: new(label[a]); last = label[a]
            if z == a: continue
            weight = z - a + sum(x["size"] for at, x in b.links if a < at <= z and not x["end"] and x["refs"][0][0] == n)
            if out[-1]["size"] + weight > limit and out[-1]["size"] > limit * .3 and any(a == s for s, _ in b.sents):
                L = out[-1]["items"]; move = []
                while a == 0 and len(L) > 1 and B[L[-1][0]].kind == "heading": move.insert(0, L.pop())
                new(out[-1]["label"]); out[-1]["items"] += move
            add(n, a, z); out[-1]["size"] += weight
    out = [p for p in out if p["items"]]; at = {}; chapters(F, out)
    for p in out:
        for n, a, z in p["items"]:
            for place, x in B[n].links:
                if (a < place <= z or a == place == 0) and not x["end"] and "page" not in x: x["page"] = p; p["notes"].append(x)
    for x in notes:
        if not x["end"] and "page" not in x: p = next((p for p in out if any(n > x["first"] for n, _, _ in p["items"])), out[-1]); x["page"] = p; p["notes"].append(x)
    return out

def brief(t, n): return t if not t or len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(" ,.;:–—-") + "…"
def chapters(F, pages):
    """p["chapter"]: the chapter in which the page begins; as the table of contents has it, else the headings.
    p["even"]: a page that lies on the left. p["head"]: what stands above it, as in books: on the left the chapter, on the right the last section that has begun; nothing where a chapter opens."""
    B = F.blocks; index = {id(b): n for n, b in enumerate(B)}; begin, part, seen = {}, {}, set(); deep = F.book.deep; top = min(deep.values(), default=0); at = 0
    for f, i, words in F.book.toc:
        n = index.get(id(F.where[f, i][0])) if (f, i) in F.where else F.first.get(f) if not i else None; d = deep.get((f, i), top)
        if n is not None and words:
            if f not in seen or d == top: begin.setdefault(n, words); at = d  # what begins further down in a file is only a part of its chapter
            elif d == at + 1: part.setdefault(n, words)
        seen.add(f)
    L = sorted(begin); heads = [n for n, b in enumerate(B) if b.kind == "heading" and b.text()]
    if not begin: begin = {n: B[n].text() for n in heads}; L = sorted(begin)
    else:  # a chapter of which the contents name no sections: the largest of the headings below it
        told = {bisect_right(L, n) for n in part}; rank = lambda n: next((int(x.tag[1]) for x in B[n].el.chain() if re.fullmatch(r"h[1-6]", x.tag)), 9); by = {}
        for n in heads:
            if (k := bisect_right(L, n)) and k not in told and n not in begin and bare(B[n].text()) not in bare(begin[L[k - 1]]) and any(b.kind != "heading" for b in B[L[k - 1]:n]): by.setdefault(k, []).append(n)
        for S in by.values(): r = min(map(rank, S)); part |= {n: B[n].text() for n in S if rank(n) == r}
    P = sorted(part)
    for num, p in enumerate(pages, 1):
        a, z = p["items"][0][0], p["items"][-1][0]; k = bisect_right(L, a); p["chapter"] = begin[L[k - 1]] if k else begin[L[0]] if L and L[0] <= z else None
        v = value(p["label"]); p["even"] = (num if v is None else v) % 2 == 0; j = bisect_right(P, z); opens = any(n in begin and x == 0 for n, x, _ in p["items"])
        p["head"] = None if opens or not k or all(B[n].kind == "front" or B[n].img for n, _, _ in p["items"]) else part[P[j - 1]] if j and P[j - 1] > L[k - 1] and not p["even"] else p["chapter"]

def parts(F, sents):
    """The table of contents beside the pages, made as contents.py wants it: what the book itself names, with its levels; the headings it does not name go below the part in which they stand"""
    B = F.blocks; index = {id(b): n for n, b in enumerate(B)}; of = {}; out, used, here = [], set(), []
    for s in sents:  # block -> its first sentence
        if s["kind"] != "note": of.setdefault(s["_block"], s)
    rank = lambda n: next((int(x.tag[1]) for x in B[n].el.chain() if re.fullmatch(r"h[1-6]", x.tag)), 9) if B[n].el else 9
    like = lambda n: (rank(n), B[n].el.tag, B[n].el.get("class")) if B[n].el else None
    heads = [n for n, b in enumerate(B) if b.kind == "heading" and n in of]
    for (f, i, words), level in zip(F.book.toc, F.book.levels):
        n = index.get(id(F.where[f, i][0])) if (f, i) in F.where else F.first.get(f); words = contents.tidy(words)
        if n is None or not words or contents.COVER.fullmatch(words) or contents.HEAD.fullmatch(words): continue
        m = next((m for m in range(n, len(B)) if m in of), None)
        if m is None: continue
        here.append(m); out.append((m, len(out), dict(text=words, level=level, page=of[m]["pages"][0], id=of[m]["id"]))); m = next((k for k in heads if m <= k < m + 3), m)
        while m in of and B[m].kind == "heading" and (contents.bare(B[m].text()) in contents.bare(words) or contents.kind(B[m].text())[0] in ("part", "chapter") and contents.kind(B[m].text())[1] == B[m].text().strip()): used.add(m); m += 1  # its title, which may stand on several lines
        if (k := next((k for k in range(here[-1], m) if k in used and k in of), None)) is not None: out[-1][2].update(page=of[k]["pages"][0], id=of[k]["id"])  # not to the author's name above it
        if m in of and B[m].kind == "heading" and m - 1 in used and not contents.kind(B[m].text())[0] and sum(like(k) == like(m) for k in heads if B[k].k == B[m].k) == 1: used.add(m)  # who wrote it
    base = min((e["level"] for *_, e in out), default=1); order = sorted((m, k) for m, k, _ in out); ranks = {}
    for *_, e in out: e["level"] += 1 - base
    def host(n): j = bisect_right(order, (n, len(out))); return order[j - 1][1] if j else None
    own = [(n, host(n)) for n in heads if n not in used and n not in here]; own = [(n, h) for n, h in own if (h is None and not out) or h is not None and not contents.BACK.match(out[h][2]["text"])]
    for n, h in own: ranks.setdefault(h, set()).add(rank(n))
    more, was = [], None
    for n, h in own:
        t = contents.tidy(B[n].text()); level = (out[h][2]["level"] if h is not None else 0) + 1 + sorted(ranks[h]).index(rank(n)); s = of[n]
        if h is None and was and was[0] == n - 1 and contents.kind(was[1]["text"])[1] == was[1]["text"] and not contents.kind(t)[0]: was[1]["text"] = was[1]["text"].rstrip(".:") + ": " + t; continue  # CHAPTER I, and its title below
        was = n, dict(text=t, level=level, page=s["pages"][0], id=s["id"]); more.append((n, len(out) + n, was[1]))
    return [e for *_, e in sorted(out + more, key=lambda x: x[:2])]

# ---------- 7. the left side ----------

WIDTH, SIDE, TOP, FOOT, LEAST = 440, 56, 60, 40, 640
NEAR, MEASURE = 18, WIDTH - 2 * SIDE  # above a heading there is more room than below it, for it belongs to what follows
LOOK = dict(body=(10.5, 14.6), heading=(11.5, 15.5), quote=(9.7, 13.4), note=(8.6, 11.6), front=(9.7, 13.6), literature=(9.4, 12.8), figure=(9, 12.2))  # letters, lines

def draw(F, pages, path, lang="en"):
    """Writes the PDF. -> {(block, place in it): (page, x0, y0, x1, y1)} for every letter"""
    B, fonts, pdf, spots, pics, set_ = F.blocks, Fonts(), pymupdf.open(), {}, {}, {}; tongue, texts = {}, {}
    for n, b in enumerate(B):  # a quotation in the other language is divided as that language is
        t = b.text(); tongue[n] = (extract.detect_language(t) if b.kind in ("quote", "note", "body") and len(t) > 150 else None) or lang
        if b.kind in ("body", "quote", "note"): texts.setdefault(tongue[n], []).append(t)
    parts = divide(texts)
    def block(jobs, y, n, a, z, number=None):
        b = B[n]; size, step = LOOK[b.kind]; inset = 20 if b.kind == "quote" else 0; x0, width = SIDE + inset, MEASURE - 2 * inset
        marks = {}
        for at, x in b.links:
            if a < at <= z or at == a == 0: marks.setdefault(at, []).append(str(x["label"]))
        look = BOLD if b.kind == "heading" else 0; chars = [[c, 0, None] for c in str(number) + "." * (lang == "en" and str(number)[-1].isalnum()) + " "] if number is not None else []; own = sum(fonts.of(c[0], 0)[1] for c in chars) * size
        if chars: chars[-1][1] = TIE
        def signs(i): chars.extend([c, RAISED, None] for c in ",".join(marks.pop(i, ())))
        if a == 0: signs(0)
        for i in range(a, z): chars.append([b.chars[i][0], b.chars[i][1] | look, i]); signs(i + 1)
        while chars and chars[-1][0] == " ": chars.pop()
        hang = 14 if b.kind == "literature" else 0; first = size if a == 0 and b.kind == "body" and b.indent else 0
        if b.note:
            if lang == "de": hang = b.note["own"] = own or b.note.get("own", 0); first = 0 if number is not None else hang
            else: first = size if a == 0 else 0
        if a and hang: first = hang
        key = n, a, z
        if key not in set_: set_[key] = lines(chars, fonts, size, width, first, hang, parts.get(tongue[n]), tongue[n], b.kind not in ("heading", "literature", "figure", "front"), z < len(b.chars))
        for row, more in set_[key]:
            y += step; run, ends = None, None
            for c, look_, i, x, w in row:
                x += x0; f, _, g = fonts.of(c, look_); up = bool(look_ & RAISED)
                if run and run[0] == f and run[1] == up: run[4] += [x - ends, g] if abs(x - ends) > .005 else [g]
                else:
                    if run: jobs.append(run)
                    run = [f, up, x, y - (size * .36 if up else 0), [g], size * (.68 if up else 1)]
                if i is not None: spots[n, i] = x, y - .8 * size, x + w, y + .25 * size
                ends = x + fonts.of(c, look_)[1] * run[5]
            if run: jobs.append(run)
        return y
    for num, p in enumerate(pages, 1):
        jobs, y, pictures, before, mine = [], TOP - 12, [], None, []
        for n, a, z in p["items"]:
            b = B[n]
            if b.img and not b.chars:
                if b.img not in pics:
                    try: pix = pymupdf.Pixmap(F.book.zip.read(b.img)); pics[b.img] = (pix.width, pix.height, F.book.zip.read(b.img))
                    except Exception: pics[b.img] = None  # no picture that can be drawn
                if q := pics[b.img]: k = min(.75, (WIDTH - 2 * SIDE) / q[0], 480 / q[1]); w, h = q[0] * k, q[1] * k; pictures.append((pymupdf.Rect((WIDTH - w) / 2, y + 12, (WIDTH + w) / 2, y + 12 + h), q[2])); y += h + 18
                before = b.kind; continue
            y += 0 if before is None else NEAR if b.kind == "heading" and before != "heading" else 6 if b.kind != before or b.kind == "heading" else 3 if b.kind in ("note", "literature", "quote") and a == 0 else 0
            y = block(jobs, y, n, a, z, b.note["label"] if b.note and b.note["first"] == n and a == 0 else None); mine += [(n, i) for i in range(a, z)]; before = b.kind
        if p["notes"]:
            probe = 0
            for x in p["notes"]:
                for n in x["blocks"]: probe = block([], probe, n, 0, len(B[n].chars), x["label"] if n == x["first"] else None) + 3
            y = max(y + 20, LEAST - FOOT - probe); rule = y; y += 2
            for x in p["notes"]:
                for n in x["blocks"]: y = block(jobs, y, n, 0, len(B[n].chars), x["label"] if n == x["first"] else None) + 3; mine += [(n, i) for i in range(len(B[n].chars))]
        high = max(LEAST, y + FOOT); page = pdf.new_page(width=WIDTH, height=high)
        small = lambda t, look: ([g for c in t for f, _, g in [fonts.of(c, look)] if f == look], sum(w for c in t for f, w, _ in [fonts.of(c, look)] if f == look) * 8.5)
        if p["label"]: G, w = small(p["label"], 0); jobs.append([0, False, SIDE if p["even"] else WIDTH - SIDE - w, TOP - 22, G, 8.5])  # at the outer edge
        if p["head"]: G, w = small(brief(p["head"], 68), ITALIC); jobs.append([1, False, (WIDTH - w) / 2, TOP - 22, G, 8.5])
        into = fonts.into(page); kind, at = pdf.xref_get_key(page.xref, "Resources"); pdf.xref_set_key(*((int(at.split()[0]), "Font") if kind == "xref" else (page.xref, "Resources/Font")), into); code = pdf.get_new_xref(); pdf.update_object(code, "<<>>")
        pdf.update_stream(code, ("BT " + "".join(f"/F{f} {size:.2f} Tf 1 0 0 1 {x:.2f} {high - at:.2f} Tm [<" + "".join(f"{g:04x}" if isinstance(g, int) else f"> {-1000 * g / size:.1f} <" for g in G) + ">] TJ " for f, _, x, at, G, size in jobs)
                                 + "ET" + (f" .5 w {SIDE} {high - rule:.2f} m {SIDE + 48} {high - rule:.2f} l S" if p["notes"] else "")).encode(), new=True); page.set_contents(code)
        for r, data in pictures: page.insert_image(r, stream=data)
        for k in mine:
            if k in spots: spots[k] = (num, *spots[k])
    if len(pdf): pdf.subset_fonts(); fonts.spell(pdf)
    pdf.set_metadata(dict(title=F.book.meta.get("title", ""))); pdf.save(path + ".tmp", garbage=3, deflate=True); pdf.close(); disk.replace(path + ".tmp", path); return spots

# ---------- 8. all together ----------

def keep_ids(sents, old, same):
    """Same place in the EPUB, or in another file of the book the same words -> same ID. Returns the next number and what is left without a successor."""
    nxt = (old or {}).get("next_id", 1); before = (old or {}).get("sentences", []); free = {s["id"]: s for s in before}; by = {}
    for s in before:
        if same and "src" in s: by.setdefault(s["src"][0], []).append(s)
    pairs = []
    for k, s in enumerate(sents):
        f, a, b = s["src"]
        for o in by.get(f, ()):
            both = min(b, o["src"][2]) - max(a, o["src"][1])
            if both > .5 * max(b - a, o["src"][2] - o["src"][1]): pairs.append((-both, k, o["id"]))
    given = {}
    for _, k, i in sorted(pairs):
        if k not in given and i in free: given[k] = i; del free[i]
    words = {}
    for s in before:
        if s["id"] in free: words.setdefault(s["text"], []).append(s["id"])
    for k, s in enumerate(sents):
        if k not in given and words.get(s["text"]): given[k] = words[s["text"]].pop(0); del free[given[k]]
        if k in given: s["id"] = given[k]
        else: s["id"] = f"s{nxt:05d}"; nxt += 1
        s["from"] = []
    return nxt, list(free.values())

def read(path, folder): build(path, folder); refer.kept(folder)  # the references of a large book take a while: not while the window is waiting

def build(path, folder, shown=False):
    """shown: the paper is open in the window, and Windows lets nobody write over its PDF: the new one gets another name"""
    sha = hashlib.sha256(open(path, "rb").read()).hexdigest(); file = os.path.join(folder, "doc.json")
    try: old = json.load(open(file, encoding="utf-8"))
    except (OSError, ValueError): old = None
    F = Flow(Book(path)); how = find_pages(F); kinds(F); notes = find_notes(F); cut(F); B = F.blocks
    if sum(len(b.chars) for b in B) < 200: raise Say("このEPUBには文字の情報がほとんどないので、まだ対訳にできません。")
    meta, text = F.book.meta, " ".join(b.text()[a:z] for b in B if b.kind == "body" for a, z in b.sents); lang = extract.detect_language(text)
    after = [em(b.css.get("text-indent")) > 0 for a, b in zip(B, B[1:]) if a.kind == b.kind == "body"]; told = sum(after) > .5 * len(after); was = None  # whether the book itself says so; one that holds its paragraphs apart by gaps does not
    for b in B: more = em(b.css.get("text-indent")) > 0; b.indent = (more or not told or "text-indent" not in b.css) if was == "body" else more and was not in (None, "heading", "front"); was = b.kind
    os.makedirs(folder, exist_ok=True); pages = sheets(F, notes, bool(how)); pdf = os.path.join(folder, "original-2.pdf" if shown and os.path.basename((old or {}).get("pdf") or "") == "original.pdf" else "original.pdf"); spots = draw(F, pages, pdf, lang)
    sents, pars = [], {}
    def add(n):
        b = B[n]; par = pars.setdefault(("note", b.note["first"]) if b.note else n, len(pars))
        for a, z in b.sents:
            R = {}
            for i in range(a, z):
                if b.chars[i][0] == " " or (n, i) not in spots: continue
                p, x0, y0, x1, y1 = spots[n, i]; r = R.setdefault((p, round(y0, 1)), [p, x0, y0, x1, y1]); r[1], r[3] = min(r[1], x0), max(r[3], x1)
            if not R: continue
            rects = [[r[0], *(round(v, 1) for v in r[1:])] for r in R.values()]; P = sorted({r[0] for r in rects}); first = not any(s["par"] == par for s in sents[-1:]) if b.note else a == b.sents[0][0]
            s = dict(kind=b.kind, note=b.note["label"] if b.note else None, first=first, text="".join(c[0] for c in b.chars[a:z]), doubt=[], hyphens=[], pages=P, anchor=dict(page=P[0], x=rects[0][1], y=rects[0][4]), at_line_start=first, rects=rects, par=par, em=emphasis(b, a, z),
                     _block=n, src=[b.k, b.chars[a][2], b.chars[z - 1][2] + 1], labels=[pages[p - 1]["label"] for p in P], checked=False, links=[dict(at=min(at, z) - a, note=x["label"], page=None, part=x["part"], _to=x) for at, x in b.links if a < at <= z + 1 or at == a == 0])
            if b.note: s["part"] = b.note["part"]; b.note.setdefault("at", P[0])
            if b.note and b.note["end"]: s["endnote"] = True
            sents.append(s)
    for x in notes: x["part"] = B[x["refs"][0][0]].k
    done = set()
    for p in pages:
        for n in [n for n, _, _ in p["items"]] + [n for x in p["notes"] for n in x["blocks"]]:
            if n not in done: done.add(n); add(n)
    for s in sents:
        for l in s["links"]: l["page"] = l.pop("_to").get("at")
    nxt, lost = keep_ids(sents, old, bool(old) and old.get("sha256") == sha)
    tells = parts(F, sents)
    for k, s in enumerate(sents): s["order"] = k; del s["_block"]
    res = dict(version=1, pdf=os.path.abspath(pdf), epub=os.path.abspath(path), set=SET, sha256=sha, title=meta.get("title") or next((s["text"] for s in sents if s["kind"] == "heading"), os.path.basename(path)), language=lang, language_by="auto", authors=None, body_size=LOOK["body"][0], next_id=nxt,
               pages=[dict(page=n, label=p["label"], how=how if p["label"] else "不明", chapter=p["chapter"], head=p["head"], even=p["even"]) for n, p in enumerate(pages, 1)], contents=tells, sentences=sents, emphasis="read", excluded=[dict(page=0, x=0, y=0, text=b.text(), why="注の見出し") for b in B if b.kind == "excluded"], note_problems=[],
               orphans=(old or {}).get("orphans", []) + [{k: v for k, v in s.items() if k in ("id", "text", "pages", "kind")} for s in lost], words=[], reading=dict(pages=0, poor=[]), righted=0, lost_edits=[])
    given.put(res, folder, given.stamp(folder)); return res

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); path = sys.argv[1]; folder = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "data", os.path.splitext(os.path.basename(path))[0])
    try: d = build(path, folder)
    except Say as e: sys.exit(str(e))
    print(d["title"], d["language"], len(d["pages"]), "pages", sum(bool(p["label"]) for p in d["pages"]), "numbered;", dict(Counter(s["kind"] for s in d["sentences"])), sum(len(s["links"]) for s in d["sentences"]), "links;", folder)
