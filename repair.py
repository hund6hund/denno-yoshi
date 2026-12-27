"""Rejoins words that a PDF line break or OCR split ("Bedingun gen", "Universi- tät").
Uses word counts built from the user's own Zotero full-text cache by build_words.py; everything stays local."""
import os, re
HERE = os.path.dirname(os.path.abspath(__file__))
L = "A-Za-zÀ-ÖØ-öø-ÿ"
TOKEN = re.compile(rf"[{L}]+")
KEEP_HYPHEN = {"und","oder","bzw","sowie","wie","als","noch","and","or","to","nor","versus","bis","statt"}

def load_words(path=os.path.join(HERE, "words.tsv")):
    words = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            w, n = line.rstrip("\n").split("\t"); words[w] = int(n)
    return words

def repair(text, words):
    n = lambda w: words.get(w.lower(), 0)
    joins = []
    def hyphen(m):
        a, b = m[1], m[2]
        if b.lower() in KEEP_HYPHEN: return m[0]
        if m.string[m.start() - 1:m.start()] == "-": return a + "-" + b  # "face-to- face"
        # keep real hyphens: "wissenschaftlich- fallibilistisch"
        if n(a + b) == 0 and n(a) >= 5 and n(b) >= 5: return a + "-" + b
        joins.append((m[0], a + b)); return a + b
    text = re.sub(rf"([{L}]+)(?:-\s+|\u00ad\s*|¬\s*)([a-zß-öø-ÿ]+)", hyphen, text)
    out, pos, toks = [], 0, list(TOKEN.finditer(text))
    i = 0
    while i < len(toks):
        best = None
        for k in (3, 2):  # "a b c" first, then "a b"
            part = toks[i:i + k]
            if len(part) < k: continue
            if any(not re.fullmatch(r"[ \t\r\n]+", text[x.end():y.start()]) for x, y in zip(part, part[1:])): continue
            if any(not p[0][0].islower() for p in part[1:]): continue
            whole = "".join(p[0] for p in part); c = n(whole)
            rare = min(n(p[0]) for p in part)
            if len(whole) >= 5 and c >= 3 and c >= 3 * (rare + 0.2) and (k == 2 or max(n(part[0][0]+part[1][0]), n(part[1][0]+part[2][0])) * 5 <= c):
                best = (part, whole); break
        if best:
            part, whole = best
            joins.append((text[part[0].start():part[-1].end()], whole))
            out += [text[pos:part[0].start()], whole]; pos = part[-1].end(); i += len(part)
        else: i += 1
    out.append(text[pos:])
    return "".join(out), joins
