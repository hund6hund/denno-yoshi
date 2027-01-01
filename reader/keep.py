"""Words that stay in the original language. In the sentence sent to the model each one stands between marks, <x1>Geltung</x1>;
the marks come back around its translation, so the original can be put there exactly, and taken out again without translating anew."""
import functools, re
from collections import Counter
import cite

SUFFIX = "(?:e|en|em|er|es|n|s|ns|se|sen|ern)?"
MARK = re.compile(r"<x(\d+)>(.*?)</x\1>", re.S)
STRAY = re.compile(r"</?x\d*>")
fold = lambda s: s.translate(str.maketrans("äöüÄÖÜ", "aouAOU"))  # same length, so positions carry over: Gründe is a form of Grund

def _word(word, lang):
    w = fold(word)
    if not w[-1].isalpha() or w.isupper(): p = re.escape(w)
    elif lang == "en": p = re.escape(w[:-1]) + "(?:y|ies)" if w.endswith("y") else re.escape(w) + ("" if w.endswith("s") else "(?:s|es)?")
    else:
        stem = re.sub(r"(?:en|em|er|es|e)$", "", w)
        p = re.escape(stem if len(stem) >= 4 else w) + SUFFIX
    p = re.sub("ß|ss", "(?:ß|ss)", p)
    return f"(?i:{p})" if lang == "en" else p  # German: Leben is not leben

def pattern(words, lang):
    """Whole words in any inflection; a compound such as Geltungsanspruch is another word."""
    each = [r"\s+".join(_word(x, lang) for x in w.split()) for w in sorted(words, key=len, reverse=True)]
    return re.compile(r"(?<![\w-])(?:" + "|".join(each) + r")(?![\w-])") if each else None

def find(text, pat): return [(m.start(), m.end()) for m in pat.finditer(fold(text))] if pat else []

def spread(words, sentences, lang):
    """-> for each word in how many sentences it is. Only those with the letters it begins with are looked at closely"""
    texts = [fold(s["text"]) for s in sentences]; low = [t.lower() for t in texts]; out = []
    for w in words:
        p, first = pattern([w], lang), fold(w).lower().split()[0]; sure = re.split("ß|ss", first)[0]; head = (sure if sure != first else first[:-1] or first)[:3]; out.append(sum(head in l and bool(p.search(t)) for t, l in zip(texts, low)))
    return out

def places(text, pat, refs=()):
    return sorted([*refs, *((a, b) for a, b in find(text, pat) if not any(a < d and c < b for c, d in refs))])

def mark(text, pat, refs=()):
    """-> the text with marks, {number: original word}. refs: (from, to) of books and pages, which stay as well"""
    out, slots, at = [], {}, 0
    for a, b in places(text, pat, refs):
        n = str(len(slots) + 1); slots[n] = text[a:b]; out += [text[at:a], f"<x{n}>{text[a:b]}</x{n}>"]; at = b
    return "".join(out) + text[at:], slots

def read(answer, slots):
    """-> plain Japanese, Japanese with sound marks only, the numbers whose place is unknown"""
    got = Counter(n for n, _ in MARK.findall(answer)); good = {n for n in slots if got[n] == 1}
    clean = lambda s: STRAY.sub("", s)
    out, at = [], 0
    for m in MARK.finditer(answer):
        inner = clean(m[2]); out += [clean(answer[at:m.start()]), f"<x{m[1]}>{inner}</x{m[1]}>" if m[1] in good else inner]; at = m.end()
    marked = "".join(out) + clean(answer[at:])
    return MARK.sub(r"\2", marked), marked, [n for n in slots if n not in good]

def parts(draft, pat):
    """What to show: text, and [original, translation] where a kept word stands. Also the kept words this draft was not asked for, and those it lost."""
    slots, lost, refs = draft.get("slots", {}), draft.get("lost", []), draft.get("refs", [])
    kept = {n for n, w in slots.items() if n not in refs and find(w, pat)}
    out, at, s = [], 0, draft.get("marked", draft["ja"])
    stray = {m[1] for m in MARK.finditer(s) if m[1] in kept and len(m[2]) > max(12, len(slots[m[1]]))} if slots else set()  # PLaMo marked half a sentence instead of the word: the Japanese stays as it is, the place of the word is not known
    kept -= stray; lost = [*lost, *sorted(stray - {*lost})]
    for m in MARK.finditer(s) if slots else ():
        out += [s[at:m.start()], [slots[m[1]], "", "ref"] if m[1] in refs else [slots[m[1]], m[2]] if m[1] in kept else m[2]]; at = m.end()
    out.append(s[at:]); merged = []
    for p in out:
        if isinstance(p, str) and merged and isinstance(merged[-1], str): merged[-1] += p
        elif p: merged.append(p)
    source = cite.remark(draft["source"], [slots[n] for n in refs])
    here = Counter(source[a:b] for a, b in find(source, pat)); here.subtract(Counter(slots[n] for n in kept | stray))
    return merged, sorted(w for w, n in here.items() if n > 0), [slots[n] for n in lost if n in kept | stray]

TOKEN = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")
class Index:
    """Every word of a paper: how often, and in which sentences. It is read through once, and again only if a text has changed."""
    def __init__(self): self.texts = None
    def of(self, sentences):
        texts = [s["text"] for s in sentences]
        if texts != self.texts:
            self.count, self.where = Counter(), {}
            for k, t in enumerate(texts):
                L = TOKEN.findall(t); self.count.update(L)
                for w in set(L): self.where.setdefault(w, []).append(k)
            self.texts, self.low = texts, {w: fold(w).lower() for w in self.count}
        return self

def look(word, sentences, lang, index=None):
    """Before a word is kept: its base form in this paper, the forms and the sentences concerned, and compounds that would stay translated."""
    word = " ".join(re.sub(r"^\W+|\W+$", "", word).split())
    if not word or len(word) > 60 or not re.search(r"[^\W\d]", word): raise ValueError("word")
    index = (index or Index()).of(sentences); tokens = index.count
    if " " not in word:
        if lang == "en" and word.lower() in tokens: word = word.lower()
        head = lambda t: fold(t).replace("ß", "ss").lower()[:3]; mine = head(word)  # a form begins like its word: only those few are looked at closely
        bases = [t for t in tokens if len(t) < len(word) and len(t) > 3 and head(t) == mine and pattern([t], lang).fullmatch(fold(word))]
        if bases: word = max(bases, key=len)  # Handelns is Handeln, not Handel
    pat = pattern([word], lang); forms, ids = Counter(), []; head = fold(word).lower()[:3]
    for s in sentences if not TOKEN.fullmatch(word) or len(word) < 4 else [sentences[k] for k in sorted({k for t in tokens if index.low[t][:3] == head and pat.fullmatch(fold(t)) for k in index.where[t]})]:
        hits = find(s["text"], pat); forms.update(s["text"][a:b] for a, b in hits)
        if hits: ids.append(s["id"])
    stem = fold(re.sub(r"(?:en|em|er|es|e)$", "", word) if len(word) > 6 else word).lower()
    more = [] if " " in word or len(stem) < 4 else [(t, n) for t, n in tokens.most_common() if stem in index.low[t] and not pat.fullmatch(fold(t)) and t[0].isupper() == word[0].isupper()]
    return dict(word=word, forms=forms.most_common(), ids=ids, compounds=more[:10])

def listed(word, sentences, lang):
    """-> the word as it is listed (Handelns: Handeln), the sentences it is in. Only those with a word that begins like it are looked at, so nothing is counted for the whole paper."""
    head = re.search(r"[^\W\d_]+", word)
    if head: p = re.compile(r"(?<![^\W\d_])" + "".join({"a": "[aä]", "o": "[oö]", "u": "[uü]"}.get(c, re.escape(c)) for c in fold(head[0]).lower()[:3]), re.I); sentences = [s for s in sentences if p.search(s["text"])]
    f = look(word, sentences, lang); return f["word"], f["ids"]

# German: what belongs to a word. The end of the word is taken off (Repräsentation, Repräsentant, repräsentativ: repräsent), and what has the rest in it is of its family.
ENDS = "ation|ition|ion|anz|enz|ant|ativ|iv|ierung|ieren|iren|ier|ir|ung|igung|igkeit|lichkeit|keit|heit|schaft|nis|lich|isch|ig|bar|sam|haft|los|ismus|ist|tum|at|ität|al|ell|ler|er|erin|in|tät"
INFLECTED = "(?:e?n?s?|e[mr]|ern|es|sen?|innen|e?t|e?te[mnrs]?|e?tes?t|e?nd|e?nde[mnrs]?|e?ne[mnrs]?|nder|elnd)"
_END = re.compile(rf"(?:{fold(ENDS)})$"); _TAIL = re.compile(rf"(?:{fold(ENDS)}){{0,3}}{INFLECTED}")
OTHER = re.compile("(?:be|ab|ver|er|ent|zer)")  # Behandlung, Verhandlung: other words than Handlung
_one = functools.lru_cache(4000)(lambda w: re.compile(_word(w, "de")))
GROUPS = "derived", "before", "after"

def stem(word):
    w = fold(word).lower(); m = _END.search(w)
    if len(w) > 5 and not (m and m.start() >= 4): w = re.sub(r"(?:en|em|er|es|e|n|s)$", "", w)
    while (m := _END.search(w)) and m.start() >= 4: w = w[:m.start()]
    return w

def family(word, sentences, index=None, known=(), most=15):
    """-> {group: [(the words to keep, how often, the sentences)]}, the most frequent first and no more than most: derived from it (repräsentativ), compounds it begins (Repräsentationslehre) or
    in which something stands before it (Volksrepräsentation). A verb is one with its participles. Which of them belongs to the term is for the reader to say: the letters alone do not know."""
    index = (index or Index()).of(sentences); st = stem(word); out = {g: [] for g in GROUPS}
    if " " in word or len(st) < 4: return out
    p = re.compile(re.escape(st[:-2]) + "e?" + st[-1] if re.search("e[lr]$", st) else re.escape(st[:-1]) + "e?" + st[-1] if re.search("[^aeiou][lr]$", st) else re.escape(st)); own = _one(word); rows, row = {}, {}
    for t in sorted(index.count, key=len):
        low = index.low[t]; m = p.search(low)
        if not m or t.isupper() or own.fullmatch(f := fold(t)) or low == "wahrend": continue
        led, tail = low[:m.start()], _TAIL.fullmatch(low, m.end())
        if led and (OTHER.fullmatch(led) or len(st) < 5 and (not tail or t[0].islower())): continue
        g = "derived" if tail and led in ("", "ge") else "after" if led else "before"
        base = next((b for b in rows if b[0] == t[0] and _one(b).fullmatch(f)), None)
        row[t] = base or t; rows.setdefault(base or t, [g, []])[1].append(t)
    kept = [_one(k) for k in known if " " not in k]; verbs, joined = {}, {}
    for b, (g, L) in rows.items():
        if any(k.fullmatch(fold(b)) for k in kept): continue
        v = re.sub(r"(?:e?nd|e?n|e?t|e?te|e)$", "", b) if g == "derived" and b[0].islower() else None
        first = next((row[c] for e in ("s", "es", "ses") if b.endswith(e) and row.get(c := b[:-len(e)], b) != b), None)  # Vertreters: the pattern of Vertreter does not have it
        k = joined[b] = joined.get(first) or (v or b, bool(v)); x = verbs.setdefault(k, [g, [], []]); x[1].append(b + "n" if v and b[-1] == "e" and b + "n" in index.count else b); x[2] += L
    for g, words, L in verbs.values():
        words.sort(key=lambda w: (not (w[0].islower() and w.endswith("n")), len(w) if w[0].isupper() else -index.count[w])); out[g].append((words, sum(index.count[t] for t in L), sorted({k for t in L for k in index.where[t]})))
    return {g: [(w, n, [sentences[k]["id"] for k in ks]) for w, n, ks in [x for i, x in enumerate(sorted(L, key=lambda x: (-x[1], x[0]))[:most]) if i < 8 or x[1] > 1]] for g, L in out.items()}
