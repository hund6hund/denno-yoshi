"""Corrections to what extract.py read, for fix.py. They go to edits.json next to doc.json; the PDF is never changed."""
import json, os, pickle
import pymupdf
import disk, extract, missing
from reread import BLANK, letters

HERE = os.path.dirname(os.path.abspath(__file__))

def solid(s, a=0, n=10**9):
    """The letters of a sentence from the a-th on, as its text shows them."""
    return [c for c in s["_chars"] if c[0] not in BLANK][a:a + n]

class Paper:
    def __init__(self, arg, folder=None):
        if arg.lower().endswith(".pdf"):
            self.pdf, self.folder = arg, folder or os.path.join(HERE, "data", os.path.splitext(os.path.basename(arg))[0])
        else:
            self.folder = arg
            d = json.load(open(os.path.join(arg, "doc.json"), encoding="utf-8")); self.pdf = d["pdf"]
            if d.get("epub"): raise ValueError("epub")  # its PDF was made by epub.py and must not be read as one
        self.file = os.path.join(self.folder, "edits.json")
        self.rebuild()

    def edits(self): return json.load(open(self.file, encoding="utf-8")) if os.path.exists(self.file) else []

    def save(self, edits):
        disk.write(self.file, json.dumps(edits, ensure_ascii=False, indent=1))
    def rebuild(self): self.doc = extract.build(self.pdf, self.folder)

    def change(self, q):
        """One correction, kept at once; the paper is read again by rebuild(). Every place is given as: sentence, and how many letters into it."""
        with disk.alone(self.file): self.change_(q)
    def change_(self, q):
        edits, op, S = self.edits(), q["op"], {s["id"]: s for s in self.doc["sentences"]}
        def upright(i, op, **more):
            """A place in upright Japanese: there are no letters with places of their own, but every sentence knows where it begins and how it was read at first"""
            s = S[i]; return dict(op=op, **s["anchor"], text=next((e["text"] for e in edits if e["op"] == "letters" and all(e.get(k) == v for k, v in s["anchor"].items())), s["text"]), **more)
        def at(r):
            c = solid(S[r["id"]], int(r["a"]), 1)
            if int(r["a"]) < 0 or not c: raise ValueError("at")
            return dict(extract.anchor(c[0]), text=str(r.get("text", ""))[:9999 if op == "ok" else 200])
        if op == "undo":  # the last click, which may have made two corrections or replaced older ones
            if not edits: raise ValueError("undo")
            k = len(edits) - 1
            while k and edits[k].get("both"): k -= 1
            left = edits[:k]
            for e in reversed(edits[k:]):
                for i, old in e.get("was", []): left.insert(i, old)
            return self.save(left)
        if op in ("sjoin", "pjoin", "ssplit", "psplit", "ok"): new = [dict(op=o, **at(q["at"])) for o in ([op] if not q.get("both") else ["pjoin", op])]
        elif self.doc.get("upright") and op in ("letters", "delete", "kind"):
            if op == "kind" and q["kind"] != "excluded": raise ValueError("kind")
            t = " ".join(q["text"].split()) if op == "letters" else ""
            if op == "letters" and (not t or len(t) > 20000): raise ValueError("letters")
            new = [upright(q["id"], op, new=t)] if op == "letters" else [upright(i, "delete") for i in ([q["id"]] if op == "delete" else [r["id"] for r in q["segs"]])]
        elif op == "kind":
            if q["kind"] not in extract.KINDS: raise ValueError("kind")
            rows = {}
            for r in q["segs"]:
                for c in solid(S[r["id"]], int(r["a"]), int(r["n"])): rows[c[4], c[5]] = min(c[1], rows.get((c[4], c[5]), 1e9))
            if not rows: raise ValueError("segs")
            new = [dict(op=op, **at(dict(q["segs"][0], text=q.get("text", ""))), kind=q["kind"], rows=[dict(page=p, x=round(x, 1), y=round(y, 1)) for (p, y), x in rows.items()])]
        elif op == "row":
            r = next(r for r in self.lines(q["ids"]) if (r["page"], r["x"], r["y"]) == (q["page"], q["x"], q["y"]))
            new = [dict(op="kind", page=r["page"], x=r["x"], y=r["y"], text=r["text"], kind="excluded", rows=[dict(page=r["page"], x=r["x"], y=r["y"])])]
        elif op == "label": new = [dict(op=op, page=int(q["page"]), label=str(q["label"]).strip() or None)]
        elif op == "word":
            w = q["word"]; place = ("page", "x", "y", "old")
            if not any(all(k[p] == w[p] for p in place) for k in self.doc["words"]) or not isinstance(w["text"], str) or len(w["text"]) > 200: raise ValueError("word")
            new = [dict(op=op, **{p: w[p] for p in place}, text=" ".join(w["text"].split()))]
        elif op == "letters":
            t = " ".join(q["text"].split())
            if not t or len(t) > 20000: raise ValueError("letters")
            new = letters(S[q["id"]], t)
            if not new: raise ValueError("letters")
        elif op == "delete": new = [dict(op=op, **extract.anchor(solid(S[q["id"]], 0, 1)[0]), text=S[q["id"]]["text"])]
        elif op == "lines": new = [dict(op=op, pages=q["pages"])]
        else: raise ValueError(op)
        for e in new[1:]: e["both"] = True
        key = lambda e: (e["op"][:1] if e["op"] in ("sjoin", "ssplit", "pjoin", "psplit") else e["op"], e.get("page"), e.get("x"), e.get("y"), e.get("old"))
        keys = {key(e) for e in new}; was = [(i, e) for i, e in enumerate(edits) if key(e) in keys]
        if op == "lines": was, keys = [], set()  # those of other pages stay
        if was: new[0]["was"] = was
        self.save([e for e in edits if key(e) not in keys] + new)

    def missing(self, first):
        """The lines the PDF lacks, on this page and where print stands without text. -> how many were found"""
        rows, _, imaged = pickle.loads(extract.known_parts(self.folder, self.doc["sha256"])["rows"]); missing.add(rows, self.edits())
        if not imaged: return 0
        with pymupdf.open(self.pdf) as doc: found = missing.find(doc, rows, self.doc["language"], first)
        if found: self.change(dict(op="lines", pages=found))
        return sum(map(len, found.values()))

    def lines(self, ids):
        """The printed lines these sentences stand on, each as a whole: what "row" would leave out."""
        S = self.doc["sentences"]
        want = {(c[4], c[5]) for s in S if s["id"] in ids for c in s["_chars"]}; out, cut = {}, {}; on = {p for p, _ in want}
        S = [s for s in S if on & set(s["pages"])]
        for s in S:
            for k, c in enumerate(solid(s)):  # which letters of which sentence go with the line
                if (c[4], c[5]) in want: g = cut.setdefault((c[4], c[5]), {}).setdefault(s["id"], dict(id=s["id"], a=k, n=0)); g["n"] = k + 1 - g["a"]
        for s in S:
            for c in s["_chars"]:
                if (c[4], c[5]) in want: out.setdefault((c[4], c[5]), []).append(c)
            for k in want & {(c[4], c[5]) for c in s["_chars"][-1:]}: out[k].append((" ",) + s["_chars"][-1][1:])  # before the next sentence
        text = lambda cs: "".join(c[0] for c in cs).strip()
        return [dict(page=p, x=round(min(c[1] for c in cs), 1), y=round(y, 1), text=text(cs), cut=list(cut[p, y].values())) for (p, y), cs in sorted(out.items())]
