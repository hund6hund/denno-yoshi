"""Where a note names books and pages. These stretches stay as printed; only the remark around them is translated.
Found from the end: a page, a year of print or an "aaO." first, then leftwards to the name or the title it belongs to."""
import functools, re

YEAR = r"(?:1[5-9]|20)\d\d[a-z]?(?:[-–/]\d{2,4})?"
NUM = r"[\dı][\dı]*[a-z]?(?:\s?[-–]\s?\d+[a-z]?)?(?:\s?ff?\b\.?)?"
UNIT = r"S,(?= ?\d)|(?:S|SS|p|pp|Sp|col|fol|Bd|Bde|Vol|vol|Anm|Fn|FN|Fußn|N|NN|n|nn|Nr|No|no|Kap|chap|ch|c|q|a|Z|Rn|Rz|Tz|Art|art|lib)\.|(?:FN|Fn|Fußnote)(?= \d)|§§?"
SAME = r"(?:a\. ?a\. ?[O0]\b\.?|aaO\b\.?|[Ee]bd\b\.?|[Ee]benda\b\.?|[Ii]bid\b\.?|op\. ?cit\.|loc\. ?cit\.|passim\b)"
PAGE = rf"(?:(?:{UNIT})\s?(?:{NUM}|[IVXL]+\b|[ivxl]{2,}\b)(?:\s?(?:,|u\.|und|and|&)\s?{NUM}(?![\w.]*\s?[A-ZÄÖÜ]))*)"
STRONG = re.compile(rf"(?<![\w.])(?:{SAME}|{PAGE})")
TAIL = re.compile(rf"(?<=[,”“»«\"]) ?(?:{NUM}|[ivxl]+(?:[-–][ivxl]+)?)(?=\s*(?:\.(?!\s?(?:Bde?|Aufl|Band|Jahrg|Jg|Kap|Teil|Abt|Buch|Ausg))|[;)]|$|, \d))")  # "Mad for Foucault, 199."
WEAK = re.compile(rf"(?<![\w.–-]){YEAR}(?![\w%])")
MORE = re.compile(rf"\s*[,.]?\s*(?:(?:hier|dort|bes\.|insbes\.|besonders|esp\.|und|u\.|bzw\.|and|=|zuerst)[:]?\s*)?(?:{SAME}|{PAGE}|{YEAR}(?![\w%])|{NUM}(?=\s*(?:[,.;)]|$))|[\[(][^()\[\]]{{0,40}}\d[^()\[\]]{{0,60}}[\])])")
QUOTE = re.compile(r"»[^»«]{2,250}«|„[^„“”]{2,250}[“”\"]|“[^“”]{2,250}”|\"[^\"]{2,250}\"")
UP = "[A-ZÄÖÜÉ]"
ONE = rf"(?:(?:{UP}[\w-]+ )?(?:{UP}[a-z]{{0,2}}\.[ -]?)+\s?|(?:{UP}[\w'’-]+ ){{0,2}})(?:(?:von|van|de|v\.|d[’'])[ ]?(?:der )?)?{UP}[\w'’-]+"
NAME = re.compile(rf"(?<![\w-])(?:(?:[Dd]ers|[Dd]ies|[Ii]dem)\.?|{ONE}(?:\s?(?:/|,|und|and|&|u\.)\s?{ONE}){{0,3}}(?:,? u\. ?a\.|,? et al\.)?)(?:\s?\((?:Hg|Hrsg|Hgg|ed|eds)\.\))?(?=\s?[,:]\s|\s{YEAR})")
STOP = re.compile(r";|(?<![\w])(?:[Vv]gl|[Cc]f|[Ss]iehe|[Ss]ee|e\. ?g|z\. ?B|[Ss]\. (?=[a-zA-ZÄÖÜ][a-zäöü])|[Dd]azu|[Bb]ei|[Ee]twa|also|[Zz]it(?:iert)? nach|[Ss]o)\b\.?(?: (?:auch|also|dazu|hierzu|etwa|besonders|for example|jetzt|ferner|bereits|schon|nur|oben|unten|above|below|e\.g\.,?))*:?,?")
CLAUSE = re.compile(r",\s(?:da|daß|dass|weil|die|der|das|den|dem|wo|wie|that|which|who|as|but|so|obwohl|wenn|während|indem|ob|und|and|aber|sondern|wobei|where|when)\s")
VERB = re.compile(r"(?<![\w-])(?:ist|sind|war|waren|sei|seien|wäre|hat|haben|hatte|habe|hätte|wird|werden|wurde|wurden|würde|kann|können|könnte|muß|muss|müssen|soll|sollte|will|läßt|lässt|gibt|geht|steht|stellt|zeigt|bleibt|scheint|macht|findet|finden|spricht|"
                  r"meint|heißt|schreibt|sagt|nennt|bemerkt|betont|ich|wir|er|sie|es|sich|is|are|was|were|has|have|had|can|could|must|should|would|does|do|I(?= [a-z])|we|he|she|it|argues|writes|notes|says|claims|calls|defends|offers|makes|sees|regards|in (?:seine|ihre)[mnr]|in his|in her)(?![\w-])")
SMALL = r"(?:und|am|an|aus|deren|seine|ihre|der|die|das|des|dem|den|zur|zum|im|in|von|vom|für|über|of|the|and|its|a|an|to|for|on|de|la|le|et|du|as|with|als|auf|bis|gegen|ohne)"
TITLE = re.compile(rf"(?<![\w-]){UP}[\w'’-]*(?:[ :.]\s?(?:{SMALL}|{UP}[\w'’-]*|\d+))*,?\s*$")
LINK = r"in|In|hier|bes|hrsg|hg|Hg|dt|zuerst|jetzt|auch|sowie|u|v|vgl|Vgl|siehe|Siehe|see|See|also|dazu|ferner|erw|erweiterte|unveränderte|Aufl|Bd|ed|eds"
GAP = re.compile(rf"[\s,.:;=–—()\[\]/-]*(?:(?:{UP}[\w'’]*|\d+|{SMALL}|{LINK})\b[\s,.:;=–—()\[\]/-]*){{0,8}}")  # nothing said between two references
LEFT = re.compile(rf"(?:(?:(?<=[;:,.(] )(?:Der|Die|Das|The|An?) [a-zäöüß]+ |(?<![\w-]){UP}[\w'’-]* (?:des|der|of the|of) ))+$")  # "The Poverty of" + "Historicism, a.a.O."
BARE = re.compile(rf"(?<![\w-]){ONE}(?: and {ONE})?, (?:“[^“”]{{2,250}}”|{UP}[\w'’-]*(?:[ :,]\s?(?:(?:of|the|and|its|a|an|to|for|on|in|as|with)(?= )|{UP}[\w'’-]*))+)(?=[.,;)]|$| and {UP})")  # English notes often name a book without a page

def _blank(t):
    """The text with its quotations covered: what a title says is no remark."""
    return QUOTE.sub(lambda m: m[0][0] + "_" * (len(m[0]) - 2) + m[0][-1], t)

def _start(t, bare, low, end, weak):
    """Where the reference that ends in the number at `end` begins, or None"""
    stops = [m.end() for m in STOP.finditer(bare, low, end)]; low = max([low] + stops)
    deep = bare.rfind("(", low, end)
    if deep >= 0 and ")" not in bare[deep:end]: low = deep + 1
    def fine(a):
        mid = bare[a:end]
        return len(mid) < 320 and (not VERB.search(mid) or len(mid) < 140 and mid.rstrip(" ,").endswith("?")) and not CLAUSE.search(mid)
    def title(m):  # a title in quotation marks, not a quotation followed by its source
        if len(m[0]) > 100 and VERB.search(m[0]): return False
        n = NAME.match(t, m.end() + re.match(r"[ ,.]*", t[m.end():]).end())
        return not (n and n.end() < end and t[n.end()] in ",:") and bool(t[m.end() - 2] == "," or re.match(r",?\s*(?:\(|\[|in\b|In\b|,|$)|, ", t[m.end():end]))
    first = [m.start() for m in NAME.finditer(bare, low) if m.end() <= end] + [m.start() for m in QUOTE.finditer(t, low, end) if title(m)]
    for a in sorted(first):
        if re.match(r"[\w-]+: ?[A-ZÄÖÜ»„]", bare[a:end]) and re.search(r"(?<![\w])(?:die|der|das|den|dem|in|zur|the) $", bare[low:a]): continue  # "durch die Literatur: August Kneer: ..."
        if fine(a): m = LEFT.search(bare, low, a); return m.start() if m else a
    if not weak:
        m = TITLE.search(bare, low, end)
        if m and fine(m.start()) and " " in m[0].strip(): return m.start()
        return end
    return None

@functools.lru_cache(20000)
def find(t):
    """-> [(from, to)]"""
    bare, out, low = _blank(t), [], 0
    hits = sorted([(m.start(), m.end(), False) for m in STRONG.finditer(bare)] + [(m.start() + len(m[0]) - len(m[0].lstrip()), m.end(), False) for m in TAIL.finditer(bare)] + [(m.start(), m.end(), True) for m in WEAK.finditer(bare)])
    if len(re.findall(r"\b(?:the|of|see|and|is|as|in|also)\b", bare, re.I)) > 1 and not re.search(r"\b(?:der|die|und|das)\b", bare): hits = sorted(hits + [(m.start(), m.end(), None) for m in BARE.finditer(t)], key=lambda h: h[0])
    for a, b, weak in hits:
        if a < low: continue
        while (m := MORE.match(bare, b)) and m.end() > b: b = m.end()
        if weak is None: out.append((a, b)); low = b; continue
        weak = weak and not STRONG.search(bare, a, b)
        s = _start(t, bare, low, a, weak)
        if weak and s is not None:  # a year of print, not a year in the story
            mid = bare[s:a]
            if not (re.search(r"[,:]\s", mid) or re.match(r"\s*(?:[;)]|\.?$)", bare[b:])): s = None
        if s is None:
            continue
        while s < b and t[s] in " ,": s += 1
        out.append((s, b)); low = b
    whole = []
    for a, b in out:
        if whole and GAP.fullmatch(t, whole[-1][1], a): whole[-1] = (whole[-1][0], b)
        else: whole.append((a, b))
    fixed = []
    for a, b in whole:  # brackets and quotation marks stay together
        for x, y in ("()", "[]", "»«", "“”"):
            if t[a:b].count(x) > t[a:b].count(y) and t[b:b + 1] == y: b += 1
            if t[a:b].count(y) > t[a:b].count(x) and t[a - 1:a] == x: a -= 1
        fixed.append((a, b))
    out = []
    for a, b in fixed:
        m = re.match(r"(?:(?:See|Cf|For|In|On|Vgl|Siehe|So|Auch|Dazu|Bei|Nach|Thema)\b\.? (?:also |auch |dazu |etwa )?)+(?=[»„“\"A-ZÄÖÜ])", t[a:b])
        a += m.end() if m else 0
        if b - a > 3 and not re.fullmatch(r"[A-Z]\. ?[a-z]", t[a:b]): out.append((a, b))
    return out

LEAD = set("vgl siehe s dazu auch etwa so ferner hierzu und u sowie bes besonders insbesondere schon bereits jetzt oben unten dort hier z b cf see also for example e g in bei zit nach and or on this point ebenfalls weiter noch a zum folg folgenden im the compare zb hg hrsg v".split())
def remark(t, refs):
    """The text without the references `refs`, in their order"""
    out, at = "", 0
    for r in refs: k = t.index(r, at); out += t[at:k] + " "; at = k + len(r)
    return out + t[at:]
PLAIN = set("die der den das dem des dieser diesem diese diesen meine mein meinen meiner seine seiner eine einer einem einen eigene zu zum zur von auf als mit zwischen für gegen über nicht nur ist sind of this these that my his their a an between is are was not only related helpful critical".split())
def alone(t):
    """Nothing but references, and words that point to them"""
    spans = find(t)
    return bool(spans) and sum(w.lower() not in LEAD for w in re.findall(r"[^\W\d_]+", remark(t, [t[a:b] for a, b in spans]))) < 2
def said(t):
    """The words of the remark, without those that only point to a reference; None: no reference here.
    What is left of a title that was only half recognised is no remark: at least two small words, one of them plain German or English."""
    spans = find(t)
    if not spans: return None
    words = [w for w in re.findall(r"[^\W\d_]{2,}", _blank(remark(t, [t[a:b] for a, b in spans]))) if w.lower() not in LEAD]
    first = re.match(r"\W*(Zu|Zur|Zum|Für|Gegen|Über|Anders|Ähnlich|Ausführlich\w*|Kritisch|Die|Der|Das|But|For|On|Against)\b", t)
    small = [w for w in words if w[0].islower() and w not in ("ff", "vom", "bis")]
    return words if VERB.search(_blank(remark(t, [t[a:b] for a, b in spans]))) or len(small) + bool(first) > 1 and (first or PLAIN & set(small)) else []
