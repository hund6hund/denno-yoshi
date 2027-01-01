"""The translation as an EPUB, for an e-book reader: what 通読 shows, with the page numbers of the original in the text and the notes behind each part, there and back.
The parts are named in the words of the original, as in the table of contents."""
import datetime, io, re
import pymupdf
import epub_write, flow, pages, papers

KIND = dict(quote="quote", front="small", figure="small", literature="small", note="small")
GAP = re.compile(r"(?<=[ぁ-んァ-ヶー一-龥々、。，．」』）]) +(?=[ぁ-んァ-ヶー一-龥々、。，．「『（])")  # where two lines of Japanese met
WIDE = 26  # letters of the original over a word; longer ones follow it in brackets

def runs(x, lang):
    """One sentence as flow.py gives it, without the marks ？ and 訳？: they are for mending, which is done in the window"""
    out = []
    for p in x["parts"]:
        if isinstance(p, str): out.append(("foreign", p, lang) if x["state"] in ("raw", "ref") else p); continue
        t, over, how = p[0], p[1] if len(p) > 1 else "", p[2] if len(p) > 2 else ""
        if how in ("gloss", "gloss-em"): out += [("ruby", over, t)] if len(t) <= WIDE else [over, "（", ("foreign", t, lang), "）"]  # the original over its translation
        elif how == "ref": out.append(("foreign", t, lang))
        elif how == "em": out.append(("em", t))
        elif how in ("italic", "spaced"): out.append(("italic", t))
        else: out.append(("ruby", t, over) if over else ("foreign", t, lang))  # kept in the original, its translation over it
    if x["state"] in ("raw", "ref"): out.append(" ")
    return [r for r in out if r != "" and r[1:2] != ("",)]

def beside(R, names):
    """The numbers of the notes go beside the last letters of the sentence, before its full stop, each over letters of its own; where there are none to carry them they stand in the line."""
    last = R[-1] if R else None; full = ""
    if isinstance(last, str) and (m := re.search("[。、]+$", last)): full = m[0]; R[-1] = last = last[:m.start()]; R[-1:] = [last] if last else []; last = R[-1] if R else None
    word = last if isinstance(last, str) else last[1] if last and last[0] == "foreign" else ""; each = 1 if isinstance(last, str) and len(names) == 1 else 2 if isinstance(last, str) else 4; need = each * len(names)
    if len(word) < need or not isinstance(last, str) and " " in word[-need:] or re.search(r"\d\d$", word[:1 - need or None]): return R + ([full] if full else []) + [("note", n) for n in names]
    head, tail = word[:-need], word[-need:]; R[-1:] = [head if isinstance(last, str) else ("foreign", head, last[2])] if head else []
    return R + [("note", n, tail[k * each:(k + 1) * each], full if k == len(names) - 1 else "") for k, n in enumerate(names)]

def cover(P, high=1600):
    """The first page as a picture, but not the sheet JSTOR lays before it. None when the file is not there"""
    try: pdf = pymupdf.open(P.pdf)
    except (OSError, RuntimeError, ValueError): return None
    page = next((p for p in pdf if "JSTOR is a not-for-profit" not in " ".join(p.get_text().split())), pdf[0])
    return page.get_pixmap(matrix=pymupdf.Matrix(*[high / page.rect.height] * 2), alpha=False).tobytes("jpeg", jpg_quality=82)

def native(P):
    """A book that is Japanese itself: its own words, every page number where the page begins, every note where it is called -> chapters"""
    S = P.doc["sentences"]; heads = {e["id"]: e for e in P.contents() if e["id"]}; C = [dict(title="", level=1, paragraphs=[], notes=[])]; printed = {p["label"] for p in P.doc["pages"]} - {None, ""}; notes, of, seen = {}, {}, set()
    for s in S:
        if s["kind"] != "note": continue
        if s["first"] or s["par"] not in notes: of[("ref", s["ref"]) if "ref" in s else (s["note"], s.get("part"), s["pages"][0])] = s["par"]
        notes.setdefault(s["par"], []).append(s)
    goal = lambda l: of.get(("ref", l["ref"]) if "ref" in l else (l["note"], l.get("part"), l["page"])); called = {goal(l) for s in S if s["kind"] != "note" for l in s["links"]}
    told = {v for s in S if s["kind"] != "note" for _, v in s.get("turns") or ()}  # a page that begins in the text is not said again where its notes begin
    def text(s, names=()):
        """names: [(at, name)]"""
        t = s["text"]; note = s["kind"] == "note"; at = list(names); turns = s.get("turns")
        if turns is None: v = P.label(s["pages"][0]); turns = [[0, v]] if v in printed and v not in seen and not note else []; None if note else seen.add(v)
        if note: turns = [t for t in turns if t[1] not in told]
        cuts = sorted([(a, 1, ("page", v)) for a, v in turns] + [(a, 0, ("note", n)) for a, n in at], key=lambda x: x[:2]); R, a = [], 0
        for k, _, r in cuts: R += [t[a:k], r]; a = max(a, k)
        return [r for r in (GAP.sub("", r) if isinstance(r, str) else r for r in R + [t[a:]]) if r != ""]
    for s in S:
        end = s["kind"] == "note"
        if end and s["par"] in called: continue
        if s["id"] in heads:
            if C[-1]["title"]: C.append(dict(paragraphs=[], notes=[]))
            C[-1].update(title=" ".join(s["text"].split()), level=heads[s["id"]]["level"])
        names = []
        for l in s["links"] if not end else ():
            if (n := goal(l)) in notes: name = f"{len(C)}-{len(C[-1]['notes']) + 1}"; names.append((l["at"], name)); C[-1]["notes"].append(dict(n=name, label=str(l["note"]), paragraphs=[dict(kind="body", runs=[r for y in notes.pop(n) for r in text(y)])]))
        R = text(s, names); L = C[-1]["paragraphs"]
        if end and s["first"] and s["note"]: R = [f"（{s['note']}）", *R]
        halved = not P.doc.get("upright") and L and L[-1]["kind"] in ("body", "quote", "go on") and s["kind"] in ("body", "quote") and L[-1]["open"]  # extract.py knows paragraphs of other languages better: one that stops within a sentence goes on
        if L and (L[-1]["par"] == s["par"] or halved) and s["id"] not in heads: L[-1]["runs"] += R; L[-1]["par"] = s["par"]
        else: L.append(dict(par=s["par"], kind="title" if s["id"] in heads else KIND.get(s["kind"], s["kind"] if s["kind"] == "heading" else "body" if s["first"] else "go on"), runs=R))
        L[-1]["open"] = s["text"].rstrip()[-1:] not in "。！？」』）)"
    return [dict(c, paragraphs=[{k: v for k, v in p.items() if k not in ("par", "open")} for p in c["paragraphs"]]) for c in C]

def book(P, author="", title=""):
    if P.doc["language"] == "ja": return bound(P, native(P), author, title)
    F = flow.Plan(P); lang = P.doc["language"]; heads = {e["id"]: e for e in F.heads if e["id"]}; C = [dict(title="", level=1, paragraphs=[], notes=[])]; made = dict(mine=0, draft=0, raw=0)
    printed = {p["label"] for p in P.doc["pages"]} - {None, ""}  # not 不明, nor the counted paragraphs of an EPUB
    def tally(i):
        state = P.shown(P.by[i])[0]
        if state in made: made[state] += 1
    for k in range(len(F.starts)):
        for g in F.content(k)["paragraphs"]:
            if g["kind"] == "picture": continue
            head = next((heads[x["id"]] for x in g["sentences"] if x["id"] in heads), None)
            if head:
                if C[-1]["title"]: C.append(dict(paragraphs=[], notes=[]))
                C[-1].update(title=" ".join(head["text"].split()), level=head["level"])
            R = []
            if g["n"] is not None: R += [("small", str(g["n"])), " "]
            for x in g["sentences"]:
                if x["id"]: tally(x["id"])
                if x["id"] and x["turn"] in printed: R.append(("page", x["turn"]))
                own, names = runs(x, lang), []
                for m in x["notes"]:
                    name = f"{len(C)}-{len(C[-1]['notes']) + 1}"; names.append(name); S = m["sentences"]; [tally(y["id"]) for y in S]
                    C[-1]["notes"].append(dict(n=name, label=str(m["n"]), paragraphs=[dict(kind="body", runs=[r for y in S for r in runs(y, lang)] + ([f"〔{m['label']}〕"] if m["label"] else []))]))
                R += beside(own, names) if names else own
                if x["numbers"]: R.append(("small", ",".join(map(str, x["numbers"]))))
            kind = "title" if head else KIND.get(g["kind"], g["kind"] if g["kind"] == "heading" else "body" if g["first"] else "go on"); C[-1]["paragraphs"].append(dict(kind=kind, runs=R))
    day = datetime.date.today().isoformat(); told = "、".join(f"{t}{made[k]}文" for k, t in (("mine", "私訳"), ("draft", "PLaMo翻訳"), ("raw", "未訳")) if made[k]); C.append(dict(title="訳について", paragraphs=[dict(kind="small", runs=[f"{told}（{day}）"])]))
    return bound(P, C, author, title)

def bound(P, C, author, title):
    C = [c for c in C if c["paragraphs"]]; title = title or " ".join((P.doc["title"] or P.name).split())
    for c in C: c["title"] = c["title"] or title
    return dict(title=title, author=author or papers.called(P.name, P.name, P.doc["title"])[0], language="ja", id=f"urn:yoshi:{P.name}:ja", cover=cover(P), chapters=C)

def save(P, path, upright=True, **more):
    B = book(P, **more); b = io.BytesIO(); labels = epub_write.write(b, B, upright, across=True)  # made whole before the file is touched
    with open(path, "wb") as f: f.write(b.getvalue())
    return B, labels
