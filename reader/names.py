"""Persons named in a paper, and how their names are written in katakana.
Found in the original by what stands before a surname (a first name, initials); the spelling is taken from the drafts by its sound. The reader's own spelling goes first."""
import difflib, functools, re, unicodedata
from collections import Counter

FIRST = set("""Adam Adolf Albert Albrecht Alexander Alexandre Alexis Alfred Alasdair Allen Amy Andreas Andrew Angela Anna Anne Anselm Anthony Anton Antonio Arnold Arthur Aristide August Axel Barbara Benjamin Bernard Bernd Bernhard Bertrand Bruno Carl Carlo Carole Catherine Chantal Charles Christian Christoph Christine Claude Claus Conrad Cornelius Daniel David Dieter Dietrich Donald Donna Edmund Eduard Edward Elisabeth Elizabeth Emil Emile Emmanuel Erich Eric Ernest Ernesto Ernst Erving Eugen Felix Ferdinand François Francis Frank Franz Fred Friedrich Frederick Fritz Gabriel Georg George Georges Gerd Gerhard Giorgio Giovanni Gilles Gottfried Gottlob Günter Günther Gustav Hannah Hanna Hans Harald Harold Hartwig Hartmut Hasso Heinrich Heinz Helmut Helmuth Henri Henry Herbert Hermann Hilary Horst Hugo Immanuel Ingeborg Iris Jacques James Jan Jean Jeremy Joachim Johann Johannes John Jon Joseph Josef Joshua Juan Judith Julia Jürgen Karl Karl-Otto Kenneth Klaus Konrad Kurt Leo Leon Leonard Leszek Lorenz Louis Lucien Ludwig Lutz Magnus Manfred Marcel Margaret Maria Mark Markus Martha Martin Mary Matthias Maurice Max Melvin Michael Michel Mortimer Nadia Nancy Niccolò Nicolas Niklas Nikolaus Norbert Oskar Oswald Otto Paul Peter Philip Philippe Pierre Quentin Rainer Raymond Reinhart Reinhard Renate Richard Robert Roberto Roland Rolf Roman Ronald Rudolf Samuel Seyla Sigmund Siegfried Simone Sofia Søren Stefan Stephan Stephen Susan Talcott Theodor Thomas Tilo Tom Ulrich Umberto Uwe Victor Viktor Volker Walter Werner Wilfrid Wilhelm Will William Wolfgang""".split())
# so well known that they stand without a first name
KNOWN = set("""Adorno Althusser Arendt Aristoteles Aristotle Augustinus Bacon Barthes Benjamin Bergson Bloch Bourdieu Cicero Dahrendorf Darwin Deleuze Derrida Descartes Dewey Dilthey Durkheim Einstein Engels Feuerbach Fichte Foucault Frege Freud Gadamer Galilei Gehlen Goethe Habermas Hegel Heidegger Herder Hobbes Hölderlin Honneth Horkheimer Humboldt Hume Husserl Jaspers Kant Kierkegaard Lacan Leibniz Lenin Lévi-Strauss Locke Luhmann Lukács Luther Lyotard Machiavelli Marcuse Marx Mead Merleau-Ponty Montesquieu Newton Nietzsche Parsons Peirce Platon Plato Popper Quine Rawls Ricoeur Rorty Rousseau Russell Sartre Saussure Schelling Schiller Schleiermacher Schopenhauer Schütz Simmel Sokrates Socrates Spinoza Tocqueville Weber Wittgenstein""".split())
UP = r"[A-ZÄÖÜÉ][a-zäöüßéèêáàíóúçñâôîëïø]+"; PART = r"(?:(?:von|van|de|v\.|du|zu|da|di|la|le)(?: der| den)? )?"
SUR = rf"(?:[OD][’'])?{UP}(?:-{UP})?"
LEAD = re.compile(rf"(?<![\w.-])(?:({UP}(?:-{UP})?) (?:[A-ZÄÖÜ]\. ?|{UP} (?={UP}))?|((?:[A-ZÄÖÜ][a-z]?\.[ -]?-?){{1,3}}) ?){PART}({SUR})(?![\w-])")
NOUN = re.compile(r"(?:ung|heit|keit|schaft|ismus|system|lehre|tion|these|thek|geschichte|theorie|begriff|recht|staat|stiftung|philosophie|politik|kritik|zeit|buch|tum)(?:e?n|s)?$", re.I)
NOT = set("Der Die Das Den Dem Des Ein Eine In Im Am An Auf Aus Bei Zur Zum Und Oder Als Wie Vgl Siehe Hg Hrsg Bd Aufl Verlag Universität University Press Theorie Kritik Main Berlin Frankfurt München Tübingen Paris London Hamburg Köln Stuttgart New York Cambridge Oxford Chicago Teil Band Kapitel Abschnitt The Of On And For From This That Political Critical Theory Social Philosophy Universal Humboldt Stiftung Foundation School Institut Institute College Jahrhundert Jahrhunderts Heidelberg Leipzig Wien Neuwied Darmstadt Göttingen Freiburg".split())

def people(sentences):
    """-> [surname], the most frequent first"""
    text = [s["text"] for s in sentences if s["kind"] != "figure"]; whole = "\n".join(text); words = Counter(re.findall(r"(?<![\w-])[^\W\d_]+", whole)); got, full = Counter(), Counter()
    for w in KNOWN:
        if words[w] + words[w + "s"]: got[w] += 1
    for t in text:
        for m in LEAD.finditer(t):
            if m[1] and m[1] not in FIRST or m[3] in NOT or m[3] in FIRST and not m[1]: continue
            got[m[3]] += 1; full[m[3]] += bool(m[1])
    led = Counter(re.findall(r"\b(?:der|die|das|dem|den|ein|eine|einer|einem|einen|the|a|an) ([^\W\d_]+(?:-[^\W\d_]+)*)", whole)); before = Counter(re.findall(r"\b([^\W\d_]+(?:-[^\W\d_]+)*) (?=[A-ZÄÖÜ])", whole))
    def fine(w):
        if w in KNOWN: return True
        if words[w.lower()] or len(w) < 3 or NOUN.search(w) or not full[w] and got[w] < 2: return False
        if w in FIRST and (not full[w] or before[w] > .3 * words[w]): return False
        article = led[w]
        return article <= max(1, words[w] * .25)
    out = [w for w in got if fine(w)]; out = [w for w in out if not (w.endswith("s") and w[:-1] in got)]
    return sorted(out, key=lambda w: (-words[w] - words[w + "s"], w))

KANA = {}
for row, c in (("カキクケコガギグゲゴ", "k"), ("サシスセソザジズゼゾツヅチヂ", "s"), ("タテトダデド", "t"), ("ナニヌネノン", "n"), ("ハヒヘホ", "h"), ("バビブベボパピプペポフヴワヲ", "p"), ("マミムメモ", "m"), ("ラリルレロ", "r"), ("ヤユヨ", "j")):
    KANA |= dict.fromkeys(row, c)
def _once(s): return re.sub(r"(.)\1+", r"\1", s)
@functools.lru_cache(20000)
def _kana(t):
    t = re.sub("ウ(?=[ィェォァ])", "ワ", t.replace("ー", "").replace("ッ", "")); t = re.sub("[ァィゥェォャュョアイウエオ]", "", t)
    return _once("".join(KANA.get(c, "") for c in t))
@functools.lru_cache(5000)
def _latin(w):
    w = "".join(c for c in unicodedata.normalize("NFD", w.lower().replace("ß", "ss")) if not unicodedata.combining(c)); out = set()
    for soft in (False, True):  # Habermas, Weber: an r that closes a syllable is not written; Marx, Kern: it is
        for ch in ("k", "h", "s"):
            x = re.sub(r"r(?![aeiouy])", "", w) if soft else w
            x = re.sub("tsch|sch|sh|tz|ts", "s", x); x = re.sub("ch", ch, x)
            x = re.sub("ph", "p", x); x = re.sub("th", "t", x); x = x.replace("x", "ks").replace("qu", "k").replace("ck", "k"); x = re.sub(r"c(?=[ei])", "s", x); x = re.sub("(?<=[aeou])h", "", x) if ch != "h" else re.sub(r"(?<=[aeou])h(?=[bcdfgklmnpqrstvwz]|$)(?<!ch)", "", x)
            out.add(_once("".join(dict(b="p", p="p", v="p", w="p", f="p", d="t", t="t", g="k", k="k", c="k", q="k", s="s", z="s", l="r", r="r", m="m", n="n", h="h", j="j").get(c, "") for c in x)))
    return tuple(out)

@functools.lru_cache(50000)
def alike(name, kana):
    """0–1: may this katakana be this name?"""
    k = _kana(kana).replace("j", "")
    if not k: return 0
    best = 0
    for l in _latin(name):
        l = l.replace("j", "")
        if not l: continue
        r = difflib.SequenceMatcher(None, l, k, autojunk=False).ratio()
        if l[0] != k[0]: r -= .25
        if min(len(l), len(k)) <= 2 and l != k: r -= .25
        best = max(best, r)
    return best

ROMA = {}
for vowel, row in dict(a="アカサタナハマヤラワガザダバパァャヷ", i="イキシチニヒミリヰギジヂビピィ", u="ウクスツヌフムユルグズヅブプヴゥュ", e="エケセテネヘメレヱゲゼデベペェ", o="オコソトノホモヨロヲゴゾドボポォョ").items(): ROMA |= dict.fromkeys(row, vowel)
def _sound(kana):
    out = ""
    for c in kana.replace("ー", "").replace("ッ", ""):
        if c in "ァィゥェォャュョ" and out: out = out[:-1] + ROMA[c]
        else: out += ("n" if c == "ン" else KANA.get(c, "") + ROMA.get(c, ""))
    return out
@functools.lru_cache(50000)
def close(name, kana):
    """Strict enough to put one spelling for another: the consonants agree, and the vowels are not far off."""
    if _kana(kana)[:1] != "j" and not (name[0] == "J" and kana.startswith("イェ")) and (name[0] in "AEIOUÄÖÜÉ") != (kana[0] in "アイウエオ") and name[0] != "W" and not name.startswith("Eu"): return False
    if alike(name, kana) < .8 or kana in ("フォン", "ヴァン", "アム", "マイン", "フランス", "ドイツ"): return False
    w = "".join(c for c in unicodedata.normalize("NFD", name.lower()) if not unicodedata.combining(c)); k = _sound(kana)
    if min(abs(len(_kana(kana).replace("j", "")) - len(l.replace("j", ""))) for l in _latin(name)) > 1: return False
    loose = lambda s: s.replace("w", "p").replace("v", "p").replace("b", "p").replace("f", "p").replace("l", "r").replace("c", "k").replace("g", "k").replace("d", "t").replace("z", "s")
    return difflib.SequenceMatcher(None, loose(w), loose(k), autojunk=False).ratio() >= .5

TOKEN = re.compile(r"[ァ-ヴー]{2,}"); RUN = re.compile(r"[ァ-ヴー]+(?:[・＝=][ァ-ヴー]+)+")
def last(kana): return re.split("[・＝= 　]", kana)[-1]
def pair(found, ja, spell={}):
    """{name: its katakana in this translation}. A name with its first name goes first: "ジェシカ・ベンジャミン" for Jessica Benjamin is not there for Benjamin.
    Then every piece of katakana goes to the name it sounds most like."""
    out, whole = {}, {}
    for w in sorted((w for w in found if " " in w), key=len, reverse=True):
        W = w.split(); hits = [r for r in dict.fromkeys(RUN.findall(ja)) if r == spell.get(w) or close(W[-1], last(r)) and alike(W[0], re.split("[・＝=]", r)[0]) >= .5]
        if hits: whole[w] = hits
        else: found = [x for x in found if x not in W]  # which of the two is it?
        for r in hits: ja = ja.replace(r, "　")
    found = [w for w in found if " " not in w]
    for t in dict.fromkeys(TOKEN.findall(ja)):
        w = max(found, key=lambda w: alike(w, t), default=None)
        if w and close(w, t): out.setdefault(w, []).append(t)
    return {w: [t for t in v if alike(w, t) > max(alike(w, x) for x in v) - .05] for w, v in out.items()} | whole

@functools.lru_cache(200)
def pattern(names): return re.compile(r"(?<![\w-])(" + "|".join(map(re.escape, sorted(names, key=len, reverse=True))) + r")(s|sche[nrsm]?|’|')?(?![\w])") if names else None
RUN_ = re.compile(r"\w+")
@functools.lru_cache(200)
def _heads(names):
    """The words a name can begin with, in every form; None if one begins with something else"""
    out = set()
    for n in names:
        m = RUN_.match(n)
        if not m: return None
        out |= {m[0] + e for e in ("", "s", "sche", "schen", "scher", "sches", "schem")} if m[0] == n else {m[0]}
    return out
def _hits(text, names):
    """Every place of a name. Most sentences have none, and to see that by its words takes a small part of the time the pattern needs"""
    if not names: return []
    H, p, out, at = _heads(names), pattern(names), [], 0
    if H is None: return [*p.finditer(text)]
    if H.isdisjoint(RUN_.findall(text)): return out
    for x in RUN_.finditer(text):
        if x[0] in H and x.start() >= at and (m := p.match(text, x.start())): out.append(m); at = m.end()
    return out
@functools.lru_cache(50)
def _ways(full):
    """-> {name: the full names in which more follows on it}, {name: those which end with it}"""
    inner, ends = {}, {}
    for f in full:
        W = f.split()
        for w in W[:-1]: inner.setdefault(w, []).append(f)
        ends.setdefault(W[-1], []).append(f)
    return inner, ends
LED = re.compile(rf"(?:(?<![\w-])({UP})|[A-ZÄÖÜ]\.) {PART}$"); ON = re.compile(rf"\s+(?:(?:von|van|de|du|da|di|la|le|del|der|den) )*[A-ZÄÖÜÀ-Þ]")
def given(m, text, full):
    """Is it the first name of somebody here, as in "Benjamin Randolph", or may it be? Whether what follows is a name is said by spaCy (full: the
    names it took for those of one person); where it says nothing, a word that is also a first name stays open if a capital follows."""
    w = m[1]; inner, ends = _ways(full)
    if " " in w or m[2] or not ON.match(text, m.end()): return False
    over = lambda f: any(x.start() <= m.start() and m.end() <= x.end() for x in re.finditer(rf"(?<![\w-]){re.escape(f)}(?!\w)", text))
    if any(over(f) for f in inner.get(w, ())): return True
    if w not in FIRST or any(over(f) for f in ends.get(w, ())): return False
    b = LED.search(text[max(0, m.start() - 40):m.start()]); return not (b and (not b[1] or b[1] in FIRST))
def find(text, names, full=()):
    """-> [(name, the form in the text)], without those who only have it as their first name"""
    return [(m[1], m[0].rstrip("’'")) for m in _hits(text, tuple(names)) if not given(m, text, full)]
def settled(text, names, full=()):
    """The same, but only names of which every place in this text is sure: the katakana of one cannot be told from that of the other"""
    L = [(m[1], m[0].rstrip("’'"), given(m, text, full)) for m in _hits(text, tuple(names))]; open_ = {w for w, _, g in L if g}; return [(w, f) for w, f, _ in L if w not in open_]
def hide(text, names, full=()):
    """The text with blanks for those places"""
    p = pattern(tuple(names)); return p.sub(lambda m: " " * len(m[0]) if given(m, text, full) else m[0], text) if p else text

def tail(w, forms, kana):
    """Has the s of the genitive gone into the katakana? "Jellineks" as イェリネクス"""
    return kana[-1] in "スズ" and w[-1] not in "sxzß" and not re.search("[cs]e$|sch$", w) and forms == {w + "s"}
def table(names, drafts, order, full=(), known=None):
    """-> {name: Counter of spellings, the first in the paper first}. known: a dictionary of the caller, in which what a draft gave is kept as long as it and the names stay the same"""
    out, known, now = {}, {} if known is None else known, (tuple(names), full)
    if known.get(None) != now: known.clear(); known[None] = now
    for i in order:
        d = drafts.get(i)
        if not d: continue
        k = known.get(i)
        if not k or k[0] != d["source"] or k[1] != d["ja"]:
            forms = {}; [forms.setdefault(w, set()).add(f) for w, f in settled(d["source"], names, full)]; got = list(forms)
            k = known[i] = d["source"], d["ja"], [(w, t, len(re.findall(rf"(?<![ァ-ヴー]){t}(?![ァ-ヴー])", d["ja"]))) for w, v in pair(tuple(got), d["ja"]).items() for t in v if not tail(w, forms[w], t)]
        for w, t, n in k[2]: out.setdefault(w, Counter())[t] += n
    return out

def other(ja, found, spell):
    """-> [(a spelling in the translation, the one settled for that name)] where they differ"""
    L = [(t, spell.get(w) or t) for w, v in pair(tuple(found), ja, spell).items() if spell.get(w) or " " in w for t in v]; return L if any(a != b for a, b in L) else []  # a full name that stays is among them, so that nothing in it is changed
def same(ja, change):
    new = dict(change); return re.sub(r"(?<![ァ-ヴー])(?:" + "|".join(map(re.escape, sorted(new, key=len, reverse=True))) + r")(?![ァ-ヴー])", lambda m: new[m[0]], ja) if new else ja

BARE = re.compile(r"\([^()]*\d[^()]*\)|\[[^\[\]]*\d[^\[\]]*\]")  # (Beck, 2016) stays as printed
@functools.lru_cache(20000)
def tokens(ja): return frozenset(TOKEN.findall(ja))
class Missing:
    """Persons named in the original but not in the translation: "Schmitt" may have been put for Habermas, and it reads as well.
    Where the spelling of a name is known, it is looked for; otherwise a katakana that is never there without this name may be it."""
    def __init__(self, people, spell, rows, full=(), known=None):  # rows: () -> [(original, translation)] of the paper; asked for only if a name has no spelling yet. known: a dictionary of the caller, in which the persons of every sentence are kept as long as the names stay the same
        self.people, self.spell, self.rows, self.seen, self.full = [w for w in people if spell.get(w) != ""], spell, rows, None, full; self.known = {} if known is None else known
    def alone(self):
        if self.seen is None:
            self.seen = {}; now = tuple(self.people), self.full
            if self.known.get(None) != now: self.known.clear(); self.known[None] = now
            for text, ja in self.rows():
                here = self.known.get(text)
                if here is None: here = self.known[text] = frozenset(w for w, _ in find(text, self.people, self.full))
                for k in tokens(ja): self.seen[k] = self.seen[k] & here if k in self.seen else here
        return self.seen
    def named(self, w, ja):
        k = self.spell.get(w)
        if k and k in ja: return True
        if " " in w: w, k = w.split()[-1], k and last(k)
        if k and k in ja or re.search(rf"(?<![^\W\d_]){re.escape(w)}", ja) or any(close(w, t) for t in tokens(ja)): return True
        if k: return any(t[0] == k[0] and difflib.SequenceMatcher(None, t, k, autojunk=False).ratio() > .7 for t in tokens(ja))
        A = self.alone(); return any(w in A.get(t, {w}) for t in tokens(ja)) or not any(w in h for h in A.values())  # nothing in the paper can be it: no person, or never written in katakana
    def look(self, text, ja): return [w for w in dict.fromkeys(w for w, _ in find(BARE.sub(" ", text), self.people, self.full)) if not self.named(w, ja)]
