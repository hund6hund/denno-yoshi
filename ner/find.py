"""Persons a German or English paper may name that the rules of ../reader/names.py do not know: candidates only, the reader decides.
    ner/.venv/Scripts/python.exe ner/find.py reader/data/PAPER      writes found.json there
Runs once for a paper, as a program of its own, and ends. Its own Python, so that spaCy stays away from the rest:
    python -m venv ner/.venv
    ner/.venv/Scripts/python.exe -m pip install -r ner/requirements.txt
German: the model reads text and notes. English: it reads the running text only (in "(Clark & Doerr, 2019; …)" it finds little),
and names that stand before a year anywhere are added if the running text has them too."""
import collections, json, os, re, sys
MODELS, MADE = dict(de="de_core_news_lg", en="en_core_web_lg"), 3  # MADE: found in another way since: once more
NO = set("Vgl Ebd Ders Dies Kap Hrsg Bd Anm Abs Aufl Nr".split())  # what begins a note
NOT = set("""January February March April May June July August September October November December Spring Summer Autumn Fall Winter
In Since Until By After Before From Between During The Of And Year Report Reports Chapter Figure Table Section Volume Part Act Treaty Conference Summit Agreement Press University""".split())
NAME = re.compile(r"(?:[OD][’']|Mc|Mac)?[A-ZÄÖÜÀ-Þ][A-Za-zÀ-ɏﬀ-ﬆ]+(?:-[A-ZÄÖÜÀ-Þ][A-Za-zÀ-ɏﬀ-ﬆ]+)?")
YEAR = r"(?<!\d)(?:1[5-9]|20)\d\d[a-z]?(?!\d)"; BRACKET = re.compile(rf"[(\[][^()\[\]]*{YEAR}[^()\[\]]*[)\]]")
CITED = re.compile(rf"(?<![\w-])({NAME.pattern})(?:(?:, {NAME.pattern})*,? (?:and|&) ({NAME.pattern}))?(?:[’']s?)?(?: et al\.?)?,? [(\[]?{YEAR}")

def surname(text, tag):
    """The last word of what was found, if it is tagged as a name and looks like one. "Schmitt4" is a name with a note number."""
    w = re.sub(r"[’']s?$", "", re.sub(r"\d+$", "", text.strip(".,;:()[]»«"))); return w if tag in ("NE", "NNP", "NNPS") and len(w) > 2 and w not in NO and not w.isupper() and NAME.fullmatch(w) else None
def running(sentences):
    """Text and headings without the brackets that hold a year; the gaps these leave are closed"""
    return [t for s in sentences if s["kind"] in ("body", "heading") if (t := re.sub(r"\s+(?=[.,;:!?)\]])", "", re.sub(r"\s+", " ", BRACKET.sub(" ", s["text"]))).strip())]
def last(e):
    """-> (last word, its tag): "Hegel's" and "Lutz-Bachmann" are cut into pieces in English"""
    k = len(e) - 1 - (len(e) > 1 and e[-1].tag_ == "POS"); w = e.text.split()[-1]; return w if surname(w, "NE") else e[k].text, e[k].tag_
OF = set("von van de du da di la le del der den zu Al al v.".split()); WORD = re.compile(rf"{NAME.pattern}|(?:[A-ZÄÖÜ][a-z]?\.-?)+")
def full(e):
    """"Benjamin Randolph" as it is printed, if it is a name of two words or more: what stands before it by mistake ("Dezisionismus Schmitts") is cut off"""
    tag = {t.idx - e[0].idx: t.tag_ for t in e}; W = [(m[0], tag.get(m.start())) for m in re.finditer(r"\S+", e.text)]; out = []
    if W: W[-1] = re.sub(r"[’']s?$", "", re.sub(r"\d+$", "", W[-1][0].strip(".,;:()[]»«"))), W[-1][1]
    for w, t in reversed(W):
        if not (w in OF or t in ("NE", "NNP", "NNPS") and WORD.fullmatch(w) and (not w.isupper() or "." in w)): break
        out.insert(0, w)
    while out and out[0] in OF: out.pop(0)
    return " ".join(out) if len(out) > 1 and out[-1] not in OF else None
def cited(sentences):
    """Names before a year: "Venuti (1995)", "Clark & Doerr, 2019" """
    return {w for s in sentences if s["kind"] not in ("literature", "figure") for m in CITED.finditer(s["text"]) for w in m.group(1, 2) if w and w not in NOT and not w.isupper()}
def find(nlp, sentences, lang):
    """-> {surname: how often in the running text}, those who are named there first; the full names, as printed"""
    text = running(sentences); whole = " ".join(text)
    E = [e for d in nlp.pipe(text if lang == "en" else [s["text"] for s in sentences if s["kind"] not in ("literature", "figure")], batch_size=64) for e in d.ents if e.label_ in ("PER", "PERSON")]; got = collections.Counter(w for e in E if (w := surname(*last(e))))
    if lang == "en": got.update(cited(sentences))
    there = lambda w: len(re.findall(rf"(?<![\w-]){re.escape(w)}(?=(?:s|[’']s?)?(?![\w-]))", whole)); out = {w: there(w) for w in got if not (w.endswith("s") and w[:-1] in got)}  # "Schmitts"
    return dict(sorted(((w, n) for w, n in out.items() if n or lang == "de"), key=lambda x: (not x[1], -x[1] or -got[x[0]], x[0]))), sorted({f for e in E if (f := full(e))})
def main(folder):
    import spacy
    with open(os.path.join(folder, "doc.json"), encoding="utf-8") as f: doc = json.load(f)
    lang = doc["language"]; nlp = spacy.load(MODELS[lang], exclude=["parser", "lemmatizer"]); path = os.path.join(folder, "found.json"); got, whole = find(nlp, doc["sentences"], lang)
    data = dict(model=f"{MODELS[lang]} {nlp.meta['version']}", made=MADE, sha256=doc["sha256"], names=got, full=whole)
    with open(path + ".tmp", "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)
if __name__ == "__main__": main(sys.argv[1])
