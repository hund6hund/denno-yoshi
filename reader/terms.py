"""The reader's own glossary (../glossary): one word looked up, put in, taken out while reading. The files are the same that Zotero's translation uses, and they stay readable by hand."""
import os, re
import disk, keep, translate, plamo_server

HEAD = "# --- 余師で加えた語 ---"
def clean(t): return " ".join(re.sub(r"[\r\n\t]+", " ", t.replace("=>", " ")).lstrip("# ").split())

def pattern(src, lang):
    """The places plamo_server.select would find for this word"""
    words = src.split(); exact = any(len(w) <= 4 and w[:1].isupper() for w in words) and len(words) < 3 and src != "alter Ego"
    return re.compile(r"(?<!\w)" + r"\s+".join(plamo_server.word_pattern(w, lang) for w in words) + r"(?!\w)", 0 if exact else re.I)
def places(text, src, lang, pat=None):
    return [m.span() for m in (pat or pattern(src, lang)).finditer(plamo_server.fold(text)) if not (lang == "de" and " " not in src and src[0].isupper() and not m[0][0].isupper())]

def files(lang, authors):
    """The lists that count for this paper, the one that goes first at the front"""
    return [os.path.join(plamo_server.GLOSSARY, *f) + f".{lang}.txt" for f in [("authors", a) for a in [*(authors or []), "common"]]] + [os.path.join(plamo_server.GLOSSARY, lang + ".txt")]
def lines(path):
    try:
        with open(path, encoding="utf-8", newline="") as f: return f.read().splitlines(keepends=True)
    except FileNotFoundError: return []
def entry(word, lang, authors):
    """-> (file, number of the line, original, translation) that decides about this word, or None"""
    word = clean(word); near = None
    for path in files(lang, authors) if word else ():
        for k, l in enumerate(lines(path)):
            l = l.lstrip("\ufeff")
            if "=>" not in l or l.lstrip().startswith("#"): continue
            src, dst = (p.strip() for p in l.split("=>", 1))
            if src.lower() == word.lower(): return path, k, src, dst
            if near is None and src and [(0, len(word))] == places(word, src, lang): near = path, k, src, dst
    return near
def save(path, L):
    with open(path + ".tmp", "w", encoding="utf-8", newline="") as f: f.write("".join(L))
    disk.replace(path + ".tmp", path)
def put(word, ja, lang, authors):
    """A word that is listed gets the new translation where it stands; a new one goes to the end of the general list. -> the word as it is listed"""
    word, ja = clean(word), clean(ja)
    if not word or not ja: raise ValueError("word")
    e = entry(word, lang, authors)
    if e: path, k, src, _ = e; L = lines(path); end = re.search(r"\r?\n?$", L[k])[0]; mark = "\ufeff" * L[k].startswith("\ufeff"); L[k] = f"{mark}{src} => {ja}{end}"; save(path, L); return src
    path = files(lang, authors)[-1]; L = lines(path); nl = "\r\n" if any(l.endswith("\r\n") for l in L) else "\n"
    if L and not L[-1].endswith("\n"): L[-1] += nl
    if not any(l.strip() == HEAD for l in L): L.append(HEAD + nl)
    save(path, L + [f"{word} => {ja}{nl}"]); return word
def drop(word, lang, authors):
    """The line stays in the file, but no longer counts"""
    e = entry(word, lang, authors)
    if e: path, k, _, _ = e; L = lines(path); mark = "\ufeff" * L[k].startswith("\ufeff"); L[k] = mark + "# " + L[k].lstrip("\ufeff"); save(path, L)
    return bool(e)

def settle(P, src, lang):
    """After the glossary was changed: drafts that say it so already are told so. -> the drafts that say something else"""
    out, new, D, pat, kept, ja = [], [], P.doc, pattern(src, lang), P.pattern, None
    for s in D["sentences"]:
        d = P.store.drafts.get(s["id"])
        if not d or d["source"] != s["text"] or not places(s["text"], src, lang, pat): continue
        if translate.language(s["text"], D["language"]) != lang: continue
        now = plamo_server.select(s["text"], lang=lang, authors=D["authors"] or []); mine = {f: t for f, t in now.items() if places(f, src, lang, pat) and not keep.find(f, kept)}
        if not mine: continue
        if all(t in d["ja"] for t in mine.values()):
            terms = {**{f: t for f, t in d["terms"].items() if f not in mine}, **mine}; asked = {f: t for f, t in terms.items() if not keep.find(f, kept)}
            if terms != d["terms"]: new.append((s["id"], {**d, "terms": terms, "warn": [w for w in d["warn"] if not w.startswith("用語集と異なる")] + [w for w in translate.warnings(s["text"], d["ja"], asked) if w.startswith("用語集と異なる")]}, d.get("engine", translate.FULL)))
        elif P.state(s) == "draft": out.append(s["id"])
    P.store.put_all(new)
    return out
