"""The reader's own glossary (../glossary): one word looked up, put in, taken out while reading. The files are the same that Zotero's translation uses, and they stay readable by hand."""
import os, re
import disk, keep, translate, plamo_server

HEAD = "# --- 余師で加えた語 ---"
def clean(t): return " ".join(re.sub(r"[\r\n\t]+", " ", t.replace("=>", " ")).lstrip("# ").split())

def pattern(src, lang):
    """The places plamo_server.select would find for this word"""
    return re.compile(*plamo_server.term_pattern(src, lang))
def places(text, src, lang, pat=None):
    return [m.span() for m in (pat or pattern(src, lang)).finditer(plamo_server.fold(text)) if not (lang == "de" and " " not in src and src[0].isupper() and not m[0][0].isupper())]

def files(lang):
    """The lists that count, the one that goes first at the front. Those of single philosophers, which lie beside them, are not used here."""
    return [os.path.join(plamo_server.GLOSSARY, "authors", f"common.{lang}.txt"), os.path.join(plamo_server.GLOSSARY, lang + ".txt")]
def lines(path):
    try:
        with open(path, encoding="utf-8", newline="") as f: return f.read().splitlines(keepends=True)
    except FileNotFoundError: return []
def entry(word, lang):
    """-> (file, number of the line, original, translation) that decides about this word, or None"""
    word = clean(word); near = None
    for path in files(lang) if word else ():
        for k, l in enumerate(lines(path)):
            l = l.lstrip("\ufeff")
            if "=>" not in l or l.lstrip().startswith("#"): continue
            src, dst = (p.strip() for p in l.split("=>", 1))
            if src.lower() == word.lower(): return path, k, src, dst
            if near is None and src and [(0, len(word))] == places(word, src, lang): near = path, k, src, dst
    return near
def save(path, L): disk.write(path, "".join(L), "")
def put(word, ja, lang):
    """A word that is listed gets the new translation where it stands; a new one goes to the end of the general list. -> the word as it is listed"""
    word, ja = clean(word), clean(ja)
    if not word or not ja: raise ValueError("word")
    e = entry(word, lang)
    if e: path, k, src, _ = e; L = lines(path); end = re.search(r"\r?\n?$", L[k])[0]; mark = "\ufeff" * L[k].startswith("\ufeff"); L[k] = f"{mark}{src} => {ja}{end}"; save(path, L); return src
    append(word, ja, lang); return word
def append(word, ja, lang):
    """A new word at the end of the general list"""
    path = files(lang)[-1]; L = lines(path); nl = "\r\n" if any(l.endswith("\r\n") for l in L) else "\n"
    if L and not L[-1].endswith("\n"): L[-1] += nl
    if not any(l.strip() == HEAD for l in L): L.append(HEAD + nl)
    save(path, L + [f"{word} => {ja}{nl}"])
def drop(word, lang):
    """The line stays in the file, but no longer counts"""
    e = entry(word, lang)
    if e: path, k, _, _ = e; L = lines(path); mark = "\ufeff" * L[k].startswith("\ufeff"); L[k] = mark + "# " + L[k].lstrip("\ufeff"); save(path, L)
    return bool(e)

def pairs(path):
    """-> [(original, translation)] of one list, as it stands in the file; of a word that is there twice the first one counts"""
    out = {}
    for l in lines(path):
        l = l.lstrip("\ufeff")
        if "=>" in l and not l.lstrip().startswith("#"): src, dst = (p.strip() for p in l.split("=>", 1)); src and dst and out.setdefault(src, dst)
    return [*out.items()]
def counting(lang):
    """-> [(original, translation, file)]: every word that counts, once, from the list that goes first"""
    out = {}
    for f in files(lang):
        for src, dst in pairs(f): out.setdefault(src.lower(), (src, dst, f))
    return [*out.values()]
def felt(P, words, lang):
    """-> {original: the sentences whose draft was made with it}. words: [(original, translation, ...)]"""
    at, by, out = {}, {}, {}
    for s in P.doc["sentences"]:
        d = P.store.drafts.get(s["id"])
        if d and d["source"] == s["text"]:
            for f, t in d["terms"].items(): at.setdefault((f, t), []).append(s["id"])
    for f, t in at: by.setdefault(t, []).append(f)
    for src, ja, *_ in words:
        if ja in by: pat = pattern(src, lang); out[src] = {i for f in by[ja] if (0, len(f)) in places(f, src, lang, pat) for i in at[f, ja]}
    return out
def change(src, ja, path):
    """A word of this list, and of no other: another translation, or None, then the line stays in the file but no longer counts"""
    L = lines(path); ja = ja if ja is None else clean(ja)
    if ja == "": raise ValueError("word")
    for k, l in enumerate(L):
        mark, l = "\ufeff" * l.startswith("\ufeff"), l.lstrip("\ufeff")
        if "=>" in l and not l.lstrip().startswith("#") and l.split("=>", 1)[0].strip() == src: L[k] = mark + (f"# {l}" if ja is None else f"{src} => {ja}" + re.search(r"\r?\n?$", l)[0])
    save(path, L)

def gone(P, src, lang):
    """After a word was taken out: drafts that did not say it so anyway are no longer told so. -> the drafts that still say it"""
    out, new, pat, kept = [], [], pattern(src, lang), P.pattern
    for s in P.doc["sentences"]:
        d = P.store.drafts.get(s["id"])
        if not d or d["source"] != s["text"] or not (F := {f: t for f, t in d["terms"].items() if places(f, src, lang, pat) and not keep.find(f, kept)}): continue
        now = plamo_server.select(s["text"], lang=translate.language(s["text"], P.doc["language"]), authors=[]); F = {f: t for f, t in F.items() if now.get(f) != t}
        if not F: continue
        if any(t in d["ja"] or f in now for f, t in F.items()): out += [s["id"]] * (P.state(s) == "draft"); continue
        terms = {f: t for f, t in d["terms"].items() if f not in F}; asked = {f: t for f, t in terms.items() if not keep.find(f, kept)}
        new.append((s["id"], {**d, "terms": terms, "warn": [w for w in d["warn"] if not w.startswith("用語集と異なる")] + [w for w in translate.warnings(s["text"], d["ja"], asked) if w.startswith("用語集と異なる")]}, d.get("engine", translate.FULL)))
    P.store.put_all(new)
    return out

def settle(P, src, lang):
    """After the glossary was changed: drafts that say it so already are told so. -> the drafts that say something else"""
    out, new, D, pat, kept, ja = [], [], P.doc, pattern(src, lang), P.pattern, None
    for s in D["sentences"]:
        d = P.store.drafts.get(s["id"])
        if not d or d["source"] != s["text"] or not places(s["text"], src, lang, pat): continue
        if translate.language(s["text"], D["language"]) != lang: continue
        now = plamo_server.select(s["text"], lang=lang, authors=[]); mine = {f: t for f, t in now.items() if places(f, src, lang, pat) and not keep.find(f, kept)}
        if not mine: continue
        if all(t in d["ja"] for t in mine.values()):
            terms = {**{f: t for f, t in d["terms"].items() if f not in mine}, **mine}; asked = {f: t for f, t in terms.items() if not keep.find(f, kept)}
            if terms != d["terms"]: new.append((s["id"], {**d, "terms": terms, "warn": [w for w in d["warn"] if not w.startswith("用語集と異なる")] + [w for w in translate.warnings(s["text"], d["ja"], asked) if w.startswith("用語集と異なる")]}, d.get("engine", translate.FULL)))
        elif P.state(s) == "draft": out.append(s["id"])
    P.store.put_all(new)
    return out
