"""Corrections to the reading, for the window: a program of its own, so that the window never waits and the PDF is not open twice in one.
One JSON line in, one out."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.dirname(HERE)]
import contents, epub, refer, review, translate

class Stale(Exception): pass
class Nothing(Exception): pass
PAPERS = {}

def stamp(folder): return tuple(os.path.getmtime(f) if os.path.exists(f) else 0 for f in (os.path.join(folder, n) for n in ("doc.json", "edits.json")))
def paper(folder):
    """The paper as it was read last; read again if something else has corrected it meanwhile"""
    p, at = PAPERS.get(folder, (None, None))
    if not p or at != stamp(folder): PAPERS.clear(); p = review.Paper(folder); PAPERS[folder] = p, stamp(folder)
    return p

def stream(s): return s["kind"] if s["kind"] in ("note", "figure") else "main"
def pair(S, s, what, d):
    """The two sentences on either side of the seam"""
    L = [x for x in S if stream(x) == stream(s)]; k = L.index(s)
    if what == "p": near = [i for i, x in enumerate(L) if x["par"] == s["par"]]; k = near[0] if d < 0 else near[-1]
    a, b = (k - 1, k) if d < 0 else (k, k + 1)
    return (L[a], L[b]) if a >= 0 and b < len(L) else (None, None)

def letter(s, page, x, y):
    """How many letters into the sentence the word at this place begins"""
    C = review.solid(s); rows = {(r[0], r[2], r[4]) for r in s["rects"]}; row = next(((p, a, b) for p, a, b in rows if p == page and a - 1 <= y <= b + 1), None)
    L = [k for k, c in enumerate(C) if row and c[4] == page and row[1] - 1 <= c[5] <= row[2] + 1]
    if not L: raise ValueError("at")
    k = min(L, key=lambda k: abs((C[k][1] + C[k][2]) / 2 - x)); full = s["_chars"]; at = next(i for i, c in enumerate(full) if c is C[k])
    while at and full[at - 1][0] != " ": at -= 1
    return sum(c[0] not in review.BLANK for c in full[:at])

def book(folder):
    """-> an EPUB, whose PDF was made by epub.py, or None"""
    d = translate.read(os.path.join(folder, "doc.json")); return d.get("epub")

class Book:
    """An EPUB read again: only settled() asks for it"""
    def __init__(self, path, folder): self.folder, self.doc = folder, epub.build(path, folder, True)

def do(q):
    if q["op"] == "build" and (path := book(q["folder"])): S, lost = settled(q, Book(path, q["folder"])); PAPERS.clear(); return dict(ok=True, id=None, lost=lost)
    old = PAPERS.get(q["folder"], (None,))[0]; p = paper(q["folder"])
    if q["op"] == "word":  # kept at once; the paper is read again ("build") when the reader pauses, since choices come in rows
        change(p, q); PAPERS[q["folder"]] = p, stamp(q["folder"]); return dict(ok=True)
    if q["op"] == "build":
        if p is old: p.rebuild()  # a paper opened just now has been read with everything
        S, lost = settled(q, p); return dict(ok=True, id=None, lost=lost)
    if q["op"] == "several": return several(q, p)
    place = change(p, q); p.rebuild(); S, lost = settled(q, p)
    return dict(ok=True, id=now(S, place), lost=lost)

def several(q, p):
    """Corrections that do not touch one another, {"list": [...]}: the paper is read again once for all; each is answered for itself."""
    out = []
    for x in q["list"]:
        try: out.append(dict(ok=True, place=change(p, x)))
        except Stale: out.append(dict(why="stale"))
        except Nothing: out.append(dict(why="nothing"))
        except (ValueError, KeyError, IndexError, StopIteration) as e: out.append(dict(why=repr(e)[:200]))
    if not any(x.get("ok") for x in out): PAPERS[q["folder"]] = p, stamp(q["folder"]); return dict(why=out[0]["why"], list=out)
    p.rebuild(); S, lost = settled(q, p)
    for x in out:
        if x.get("ok"): x["id"] = now(S, x.pop("place"))
    return dict(ok=True, lost=lost, list=out)

def change(p, q):
    """One correction, kept in edits.json. -> where the sentence begins that it was made to"""
    S, op, s = p.doc["sentences"], q["op"], None
    if op == "lines":
        if not p.missing(q["page"]): raise Nothing
        return None
    if op == "undo": e = dict(op="undo")
    elif op == "word": e = dict(op=op, word=q["word"])
    elif op == "label": e = dict(op="label", page=q["page"], label=q["label"])
    else:
        s = next((s for s in S if s["id"] == q["id"]), None)
        if not s or s["text"] != q["text"]: raise Stale
        ref = lambda s, a=0: dict(id=s["id"], a=a, text=s["text"] if not a else "")
        if op == "join":
            a, b = pair(S, s, q["what"], q["dir"])
            if not b: raise ValueError("nothing there")
            e = dict(op="sjoin" if q["what"] == "s" else "pjoin", both=q["what"] == "s" and b["first"], at=ref(b)); s = a if q["what"] == "s" else s
        elif op == "split":
            k = letter(s, q["page"], q["x"], q["y"])
            if not 0 < k < len(review.solid(s)): raise ValueError("at")
            n, i = 0, 0
            for i, c in enumerate(s["text"]):  # where the new sentence begins in the text that is shown
                if c not in review.BLANK:
                    if n == k: break
                    n += 1
            e = dict(op="ssplit", at=dict(id=s["id"], a=k, text=s["text"][i:]))
        elif op == "paragraph": e = dict(op="psplit", at=ref(s))
        elif op == "ok": e = dict(op="ok", at=ref(s))
        elif op == "kind": e = dict(op="kind", kind=q["kind"], text=s["text"], segs=[dict(id=x["id"], a=0, n=len(review.solid(x))) for x in S if x["par"] == s["par"]])
        elif op == "row":
            rows = {(r[2], r[4]) for r in s["rects"] if r[0] == q["page"]}; hit = [l for l in p.lines([s["id"]]) if l["page"] == q["page"] and any(a - 1 <= q["y"] <= b + 1 and a - 1 <= l["y"] <= b + 1 for a, b in rows)]
            if not hit: raise ValueError("line")
            l = min(hit, key=lambda l: abs(l["y"] - q["y"])); e = dict(op="row", ids=[s["id"]], page=l["page"], x=l["x"], y=l["y"])
        elif op == "delete": e = dict(op=op, id=s["id"])
        elif op == "letters": e = dict(op=op, id=s["id"], text=q["new"])
        else: raise ValueError(op)
    p.change(e); return s and s["anchor"]

def now(S, place): return next((x["id"] for x in S if place and x["anchor"] == place), None)
def settled(q, p):
    """The paper was read again: what belongs to it follows"""
    PAPERS[q["folder"]] = p, stamp(q["folder"]); S = p.doc["sentences"]
    store = translate.Store(p.folder, os.path.join(os.path.dirname(p.folder), "keep.json"), p.doc["language"]); lost = store.attach(S)  # a translation follows its sentence
    try: contents.kept(p.folder, p.doc)
    except Exception: pass
    try: refer.kept(p.folder)  # the books in the notes, which take a moment in a large book: found here, the window need not stand still for them
    except Exception: pass  # it looks for them itself then
    return S, len(lost)

if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8"); out = open(os.dup(1), "w", encoding="utf-8"); sys.stdout = sys.stderr  # nothing else may get between the answers
    for line in sys.stdin:
        q = json.loads(line)
        try: a = do(q)
        except Stale: a = dict(why="stale")
        except Nothing: a = dict(why="nothing")
        except (Exception, SystemExit) as e: a = dict(why=repr(e)[:200])
        out.write(json.dumps(dict(a, n=q.get("n")), ensure_ascii=False) + "\n"); out.flush()
