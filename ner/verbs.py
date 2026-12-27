"""What only a parser can tell of a German sentence: which verb a particle at its end belongs to (liegt … nahe), and which "zu" answers "um", "ohne" or "statt".
    ner/.venv/Scripts/python.exe ner/verbs.py reader/data/PAPER [SENTENCE]      writes verbs.json there, from this sentence on and then the rest
Sentences that were looked at before and read as they did are left alone. It writes as it goes, so what is read now is there first."""
import ctypes, json, os, sys, zlib
MODEL, MADE = "de_core_news_lg", 1  # MADE: found in another way since: once more
OPEN = ("um", "ohne", "statt", "anstatt")
code = lambda t: zlib.crc32(t.encode("utf-8"))

def inside(w, lemma):
    """Where "zu" stands in "anzupassen" """
    L = [k for k in range(2, len(w) - 2) if w[k:k + 2] == "zu"]; return next((k for k in L if (w[:k] + w[k + 2:]).lower() == lemma.lower()), L[0] if L else None)
def there(verb, known): return verb in known or verb.replace("ß", "ss") in known
def look(d, known):
    """-> [[which, from, to, from, to]]. known: words there are; the parser also puts together verbs that do not exist ("herkennen")"""
    out = []; at = lambda t: (t.idx, t.idx + len(t))
    for t in d:
        if t.dep_ == "svp" and abs(t.i - t.head.i) > 1 and t.head.pos_ in ("VERB", "AUX") and there(t.lower_ + t.head.lemma_.lower(), known): out.append(["verb", *sorted((at(t), at(t.head)))])
        elif t.lower_ in OPEN and t.tag_ == "KOUI":
            z = next((c for c in t.head.children if c.tag_ == "PTKZU" and c.i > t.i), None)
            if z: out.append(["zu", at(t), at(z)])
            elif t.head.tag_ == "VVIZU" and t.head.i > t.i and (k := inside(t.head.text, t.head.lemma_)): out.append(["zu", at(t), (t.head.idx + k, t.head.idx + k + 2)])
    return [[w, *a, *b] for w, a, b in out]
def main(folder, first=None):
    if os.name == "nt": ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)  # everything else goes first
    path = os.path.join(folder, "verbs.json"); had = {}
    with open(os.path.join(folder, "doc.json"), encoding="utf-8") as f: S = [s for s in json.load(f)["sentences"] if s["kind"] in ("body", "quote", "note")]
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f: had = json.load(f)
        except ValueError: pass
    if had.get("made") != MADE: had = {}
    seen, marks = {s["id"]: c for s in S if had.get("seen", {}).get(s["id"]) == (c := code(s["text"]))}, had.get("marks", {}); marks = {i: m for i, m in marks.items() if i in seen}
    k = next((k for k, s in enumerate(S) if s["id"] == first), 0); left = [s for s in S[k:] + S[:k] if s["id"] not in seen]
    def write():
        with open(path + ".tmp", "w", encoding="utf-8") as f: json.dump(dict(model=MODEL, made=MADE, seen=seen, marks=marks), f)
        os.replace(path + ".tmp", path)
    if not left: return write()
    import spacy
    nlp = spacy.load(MODEL, exclude=["ner"]); known = type("Known", (), {"__contains__": lambda self, w: nlp.vocab.has_vector(w)})(); size = 60
    while left:
        now, left = left[:size], left[size:]; size = 400
        for s, d in zip(now, nlp.pipe([s["text"] for s in now], batch_size=32)):
            seen[s["id"]] = code(s["text"])
            if m := look(d, known): marks[s["id"]] = m
        write()
if __name__ == "__main__": main(*sys.argv[1:3])
