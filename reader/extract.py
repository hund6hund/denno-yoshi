"""Stage 1 of the reader: turn a PDF ("lines placed on pages") into sentences linked to notes.

    python extract.py PAPER.pdf [data-folder]      writes data-folder/doc.json

doc.json is always rebuilt from the PDF plus edits.json (the corrections made by hand).
IDs are kept from the previous doc.json, so translations and marks stay on the same sentence.
Nothing is dropped silently: rows that belong to no sentence are listed in "excluded"."""
import bisect, difflib, functools, gc, hashlib, inspect, json, marshal, os, pickle, re, sys, threading, unicodedata
from collections import Counter
import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from repair import KEEP_HYPHEN, load_words, repair
import disk, emphasis, given, missing, reread, upright_pdf

WORDS = load_words()
def often(w): return WORDS.get(w.lower(), 0)

KINDS = ("front", "heading", "body", "quote", "note", "literature", "figure", "excluded")
RAISED = dict(zip("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789"))
OPEN, CLOSE = "»›„“‚\"‘([«‹", "«‹”“’\"')]»›"
# never the end of a sentence
ABBR = set("vgl s bd bde hrsg hg nr kap anm ca bzw dr prof st sog z cf ed eds vol p pp jg aufl d u a b i e g fn abs art "
           "verf übers bearb geb gest aao mr mrs vs trans esp resp sc n chr no "
           "bes dtsch cod dig inst nov lib tom cap tit sth conc röm europ griech allg allgem gesch zeitschr festschr handb".split())
ABBR_END = set("ebd ff f usw etc ibid ibd al o jh jhd".split())  # can also end one
MONTH = r"(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)"
STARTERS = set("Der Die Das Ein Eine Es Er Sie Wir Man In Im Auf Mit Für Von Zu Dies Diese Dieser Aber Doch Wenn "
               "Ähnlich Vgl Siehe Dazu Hier Dort Nur Auch Als Da Daß So Hierzu Anders "
               "The A An This These It He She We In On For But If".split())
# never a noun: with a capital, and after a comma, such a word begins a sentence
FUNCTION = STARTERS | set("Daraus Daher Damit Dabei Dagegen Darin Darauf Deshalb Denn Dann Was Wie Warum Worin Wer Wo Ob Bei Nach Durch Um An Aus Unter Über "
                          "Ohne Seine Ihre Sein Ihr Ich Jedenfalls Natürlich Allerdings Offenbar Überhaupt Vielmehr Zwar Schon Sogar Selbst Solche Jede Jeder Alle "
                          "Manche Und Oder Nicht Nun Sofern Soweit Weil Während Diesem Dieses Diesen Dem Den Des Einer Einem Einen Ebenso Inwiefern Obwohl "
                          "However Thus There When What Yet And At As By From To That His Her Their Our Such".split()) - {"I"}
DISTRIBUTOR = re.compile(r"This content downloaded|All use subject to|^\s*\d+\.\d+\.\d+\.\d+ on |Downloaded from|"
                         r"Content downloaded", re.I)
COVER = re.compile(r"JSTOR is a not-for-profit|Your use of the JSTOR archive")
BACK = re.compile(r"\s*(Zusammenfassung|Abstract|Summary|R[ée]sum[ée]|Stichworte|Schlagworte|Schlüsselwörter|Keywords|Key words|"
                  r"Autor(in|en|innen)?|Zur Person|About the author)\b", re.I)
# the usual names of a bibliography, with or without a number before them
_AND = r"\s*(?:,|\s(?:und|and|sowie)\s|\su\.\s|&|/)\s*"
_KIND = r"(?:(?:im\s+Text|abgekürzt|mehrfach|häufig(?:er)?)\s+)?(?:zitiert|verwendet|benutzt|benützt|angeführt|aufgeführt|angegeben|genannt|erwähnt|herangezogen|verarbeitet|konsultiert|ausgewählt)e[nr]?"
_WORKS = r"(?:(?:Primär|Sekundär|Fach)?literatur|Schriften|Werke|Quellen|Titel|Arbeiten|Bücher|Texte|Veröffentlichungen|Publikationen)"
_LIST = r"(?:verzeichnis|nachweise?|angaben|hinweise?|liste|übersicht|auswahl|empfehlungen)"
_COUNT = r"\s*(?:(?:Anhang|Appendix)(?:\s+[A-Z\d]{1,3})?\s*[:.–—-]\s*)?(?:(?:\d{1,2}(?:\.\d{1,2})*|[IVX]{1,5}|[A-H])[.)]?\s+|\d{1,2}\.)?"
_TAIL = r"(?:\s*\((?:in )?(?:Auswahl|selection|selected)\)|\s+in Auswahl|\s+zu[mr]?\s+(?:\d+\.\s*)?(?:Kapitel|Teil|Abschnitt)(?:\s+[\dIVX]+)?|\s+(?:for|to)\s+(?:chapter|part)\s+[\dIVX]+)?\s*[:.]?\s*"
_EN = r"(?:References(?:\s+(?:and\s+works\s+)?cited(?:\s+in\s+the\s+text)?)?|Reference\s+list|Bibliography|Works\s+(?:cited|consulted|referenced|referred\s+to)|Literature\s+cited)"
_ALSO = r"(?:Abbreviations|(?:(?:Primary|Secondary)\s+)?(?:Sources|Literature)|(?:Suggestions\s+for\s+)?Further\s+readings?|Consulted)"
LITERATURE = re.compile(_COUNT + r"(?:"
    rf"(?:{_KIND}\s+)?Literatur|{_KIND}(?:{_AND}(?:{_KIND}|weiterführende))?\s+{_WORKS}|(?:Primär|Sekundär|Auswahl|Forschungs)literatur|Primär-{_AND}Sekundärliteratur"
    rf"|(?:(?:Quellen|Schriften|Abkürzungs|Siglen|Materialien)-?{_AND})*Literatur-?\s?{_LIST}|(?:Quellen-?{_AND})?Literatur-?{_AND}(?:Quellen|Materialien|Abkürzungs|Siglen)-?\s?{_LIST}?"
    rf"|(?:Quellen|Texte|Siglen|Abkürzungen)-?{_AND}Literatur|(?:Quellen|Schriften)verzeichnis|Schrifttum(?:s-?\s?(?:verzeichnis|nachweise?|angaben|hinweise?|übersicht))?"
    rf"|(?:Verzeichnis|Liste)\s+(?:(?:der|von)\s+)?(?:{_KIND}\s+)?{_WORKS}(?:{_AND}(?:der\s+)?(?:{_KIND}\s+)?{_WORKS})?"
    r"|(?:(?:Ausgewählte|Kleine|Kurze|Kommentierte)\s+|(?:Auswahl|Gesamt|Kurz|Spezial)-?)?Bibliogra(?:ph|f)ie|Bibliogra(?:ph|f)ische[rs]?\s+(?:Angaben|Nachweise?|Verzeichnis|Anhang)"
    r"|List\s+of\s+(?:References|Works\s+cited|Sources|Literature)|Cited\s+(?:References|Literature|Works)|Bibliographic(?:al)?\s+references"
    rf"|(?:(?:Select|Selected|Selective|General|Additional|Chapter|Short|Brief|Annotated|Working|Cited|{_ALSO}{_AND})\s*)?{_EN}(?:{_AND}(?:{_EN}|{_ALSO}))?"
    r"|Bibliography\s+of\s+(?:works\s+cited|(?:primary|secondary)\s+(?:sources|literature))|(?:Sources|Books(?:\s+and\s+articles)?|Texts|Publications)\s+(?:cited|consulted)|Literature\s+list"
    r")" + _TAIL, re.I)
# may as well be the name of a chapter, or stand over sentences about books: only where books follow
MAYBE = re.compile(_COUNT + r"(?:"
    r"Quellen(?:angaben|nachweise?)?|Schriften|Werke|Werkausgaben|Nachweise|Referenzen|(?:Online|Internet)-?quellen|(?:Un)?gedruckte\s+Quellen|Archivalien"
    r"|(?:weitere|weiterführende|grundlegende|allgemeine|einführende|ergänzende|vertiefende|empfohlene|neuere|ältere|wichtige|sonstige)\s+(?:Literatur(?:hinweise|angaben)?|Schriften|Werke|Lektüre|Titel|Quellen)"
    r"|Bibliogra(?:ph|f)ische\s+(?:Hinweise|Notiz|Anmerkungen?)|(?:Lektüre|Lese)-?(?:hinweise|empfehlungen|liste)|Zum\s+Weiterlesen"
    r"|(?:(?:Primary|Secondary|Printed|Archival|Unpublished|Published|Online)\s+)?(?:Sources|Literature)|Primary\s+and\s+secondary\s+(?:sources|literature)|Sources\s+and\s+literature|References?\s+and\s+notes|Citations|Books\s+and\s+articles|Reference"
    r"|(?:(?:Suggested|Suggestions\s+for|Recommended|Recommendations\s+for|Further|Selected|Select|Additional|Guide\s+to)\s+){1,2}readings?(?:\s+list)?|Reading\s+list|Bibliographies"
    r"|(?:A\s+)?(?:Bibliographic(?:al)?\s+notes?|Note\s+on\s+(?:the\s+)?sources)"
    r")" + _TAIL, re.I)
NAMES = ("literatur", "literaturverzeichnis", "literaturhinweise", "literaturangaben", "quellenverzeichnis", "schriftenverzeichnis", "quellenundliteraturverzeichnis", "bibliographie", "bibliografie", "bibliography",
         "references", "workscited", "literaturecited", "referencescited",
         "zitierteliteratur", "verwendeteliteratur", "benutzteliteratur", "weiterführendeliteratur", "literaturliste", "literaturnachweise", "auswahlbibliographie", "schrifttumsverzeichnis", "primärliteratur", "sekundärliteratur",
         "selectedbibliography", "selectbibliography", "listofreferences", "referencelist", "worksconsulted", "furtherreading", "suggestedreading", "primarysources", "secondarysources")  # for misread ones: "Literaturverzeichnls"
ABSTRACT = re.compile(r"(?:Zusammenfassung|Abstract|Summary|R[ée]sum[ée])\s*[:.–—-]", re.I)  # with its text on the same line
YEAR = re.compile(r"(?<![\d-])(?:1[5-9]|20)\d\d[a-z]?(?!\d)")
_NAME = r"[A-ZÄÖÜÉ][^\W\d_]*(?:['’-][^\W\d_]+)*"
# how a line begins that names a book: "Etzioni, Amitai", "J. Habermas,", "— (1973)", "[12] Luhmann, N."
ENTRY = re.compile(rf"(?:\[?\d{{1,3}}[.\])]?\s+)?(?:[—–_-]+\s*[(:,.\d]|(?:(?:[Vv]on|[Vv]an|[Dd]e[rnlu]?|[Dd]i|[Ll][ae]|zu)\s+){{0,2}}{_NAME}(?:\s{_NAME})?,\s+(?:[A-ZÄÖÜÉ]\.|{_NAME})|(?:[A-ZÄÖÜ]\.[\s-]?){{1,3}}{_NAME}(?:[,:]|\s\()|{_NAME}(?:\s{_NAME}){{0,2}}\s\((?:1[5-9]|20)\d\d)")


# ---------- 1. rows of characters ----------

# digits and a hyphen that some fonts (Adobe's) keep in places of their own; unread they would hide every note number
PRIVATE = {0xF6DC: "1", 0xF6BA: "-", 0xF639: "0", **{0xF638 + n: str(n) for n in range(2, 10)}, **{0xF643 + n: str(n) for n in range(10)}, **{0xF730 + n: str(n) for n in range(10)}}
PRIVATE = {chr(k): v for k, v in PRIVATE.items()}

def read_rows(page, pno, dropped=None):
    """One dict per printed line. chars: [char, x0, x1, is_superscript]
    Text lying outside the page edge is read too: some scans carry it at the wrong scale."""
    segs, dropped = [], [] if dropped is None else dropped
    def drop(line, why):
        t = "".join(c["c"] for s in line["spans"] for c in s["chars"]).strip(" \0")
        if t.strip(): dropped.append(dict(page=pno, x=round(line["bbox"][0], 1), y=round(line["bbox"][3], 1), text=t, why=why))
    for block in page.get_text("rawdict", clip=pymupdf.INFINITE_RECT(), flags=pymupdf.TEXTFLAGS_RAWDICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines", []):
            spans = [s for s in line["spans"] if s["chars"]]
            if not spans: continue
            if abs(line["dir"][0]) < 0.9: drop(line, "縦や斜めの文字"); continue
            main = max(spans, key=lambda s: len("".join(c["c"] for c in s["chars"]).strip()) * 100 + s["size"])
            base = main["origin"][1]
            chars, sizes = [], Counter()
            for s in spans:
                sup = bool(s["flags"] & 1) or (s["size"] < main["size"] * 0.82 and base - s["origin"][1] > 1.2)
                for c in s["chars"]:
                    ch = " " if c["c"].isspace() or c["c"] < " " else c["c"]  # some PDFs pad with NUL
                    ch = PRIVATE.get(ch, ch)
                    if unicodedata.combining(ch) and chars:
                        chars[-1][0] = unicodedata.normalize("NFC", chars[-1][0] + ch); continue
                    chars.append([ch, c["bbox"][0], c["bbox"][2], sup])
                    if ch != " " and not sup: sizes[(round(s["size"], 1), bool(s["flags"] & 16 or s["font"].endswith("-b")), emphasis.slanted(s))] += 1
            if not sizes: drop(line, "行から離れた上付きの文字"); continue
            segs.append(dict(page=pno, y=base, y0=line["bbox"][1], y1=line["bbox"][3], chars=chars, sizes=sizes))
    segs.sort(key=lambda r: (r["y"], r["chars"][0][1]))
    for s in segs:  # some recognised texts write note numbers with raised digits ("¹²"); "²1958" is an edition, not a note
        for a, b in zip(s["chars"], s["chars"][1:] + [[" "] * 4]):
            if a[0] in RAISED and not b[0].isdecimal(): a[0], a[3] = RAISED[a[0]], True
        for a, b in reversed(list(zip(s["chars"], s["chars"][1:]))):
            if a[0] in RAISED and b[3] is True and b[0].isdecimal(): a[0], a[3] = RAISED[a[0]], True
    for s in list(segs):  # a raised number stored as a line of its own goes back to the end of its line
        t = "".join(c[0] for c in s["chars"]).strip()
        if not re.fullmatch(r"\D?\d{1,3}", t): continue
        size = max(k[0] for k in s["sizes"])
        home = next((r for r in segs if r is not s and 2 <= r["y"] - s["y"] < size and size < .8 * max(k[0] for k in r["sizes"]) and len(r["chars"]) > 20
                     and abs(s["chars"][0][1] - r["chars"][-1][2]) < 6), None)
        if not home: continue
        for c in s["chars"]: c[3] = c[0].isdecimal()
        home["chars"] += s["chars"]; segs.remove(s)
    rows = []
    def beside(a, b):
        """Two pieces of one line. Where a note number was misread, the first piece may reach a little into the second."""
        a, b = sorted((a, b), key=lambda s: s["chars"][0][1])
        over = a["chars"][-1][2] - b["chars"][0][1]
        width = lambda s: s["chars"][-1][2] - s["chars"][0][1]
        ends = b["chars"][-1][2] > a["chars"][-1][2] - 3  # "But" at the very end of the line
        return over <= 2 or over < 2.5 * max(k[0] for k in b["sizes"]) and (ends and over < .4 * width(a) or over < .4 * min(width(a), width(b)))
    def gap_for(r, s):
        """The blank of a line in which a piece fits without touching a word"""
        a, b = s["chars"][0][1], s["chars"][-1][2]
        return next((k for k, c in enumerate(r["chars"]) if c[0] == " " and c[1] - 1 <= a and b <= c[2] + 1), None)
    for s in segs:  # pieces on one baseline ("1." + heading, running title + page number) are one row
        r = rows[-1] if rows else None
        if r and abs(r["y"] - s["y"]) < 2 and beside(r, s):
            left, right = (r, s) if r["chars"][0][1] <= s["chars"][0][1] else (s, r)
            gap = right["chars"][0][1] - left["chars"][-1][2]
            r["chars"] = left["chars"] + ([[" ", left["chars"][-1][2], right["chars"][0][1], False]] if gap > 1 or gap < -2 else []) + right["chars"]
            r["sizes"] += s["sizes"]; r["y0"], r["y1"] = min(r["y0"], s["y0"]), max(r["y1"], s["y1"])
        elif r and abs(r["y"] - s["y"]) < 2 and (k := gap_for(r, s)) is not None:  # a word between two that are already there
            r["chars"][k:k + 1] = [[" ", r["chars"][k][1], s["chars"][0][1], False]] + s["chars"] + [[" ", s["chars"][-1][2], r["chars"][k][2], False]]
            r["sizes"] += s["sizes"]; r["y0"], r["y1"] = min(r["y0"], s["y0"]), max(r["y1"], s["y1"])
        else: rows.append(s)
    for r in rows:
        while r["chars"][0][0] == " ": r["chars"].pop(0)
        while r["chars"][-1][0] == " ": r["chars"].pop()
        k = next((k for k, c in enumerate(r["chars"]) if not (c[3] is True and c[0].isdecimal())), 0)
        if 0 < k < 4 and r["chars"][k][0] != " ": r["chars"].insert(k, [" ", r["chars"][k - 1][2], r["chars"][k][1], False])  # "33The literature": the number of a note, set without a blank
        n = sum(r["sizes"].values())
        by = Counter()
        for (size, _, _), k in r["sizes"].items(): by[size] += k
        r["size"] = by.most_common(1)[0][0]
        r["bold"] = sum(k for (_, b, _), k in r["sizes"].items() if b) > n / 2
        r["italic"] = sum(k for (_, _, i), k in r["sizes"].items() if i) > n * 0.8
        r["x0"], r["x1"] = r["chars"][0][1], r["chars"][-1][2]
        r["text"] = "".join(c[0] for c in r["chars"])
        r["doubt"] = []
        del r["sizes"]
    return rows


def median(v): v = sorted(v); return v[len(v) // 2]

def tidy(pages, sizes, dropped):
    """Specks of a scan that would pass for text: at the edge of the sheet, thin as a hair, or read at the far end of a line. sizes: {page: (width, height)}"""
    def out(r, chars, why):
        dropped.append(dict(page=r["page"], x=round(chars[0][1], 1), y=round(r["y"], 1), text="".join(c[0] for c in chars).strip(), why=why))
    for p, rows in pages.items():
        for r in rows:
            k = 0
            while k < len(r["chars"]):  # whole words are not raised: the line lies askew
                n = k
                while n < len(r["chars"]) and r["chars"][n][3] is True: n += 1
                if sum(c[0].isalpha() for c in r["chars"][k:n]) > 2:
                    for c in r["chars"][k:n]: c[3] = False
                k = max(n, k + 1)
            cs = r["chars"]; cut = next((k for k in range(1, len(cs)) if cs[k][1] < cs[k - 1][1] - 100), 0)  # "| Nur der menschliche Geist": the stroke stands at the right edge
            if cut and not any(c[0].isalnum() for c in cs[:cut]):
                out(r, cs[:cut], "行の端の汚れ"); r["chars"] = cs[cut:]
                while r["chars"][0][0] == " ": r["chars"].pop(0)
                r["x0"], r["x1"], r["text"] = r["chars"][0][1], r["chars"][-1][2], "".join(c[0] for c in r["chars"])
        long = [r["x0"] for r in rows if len(r["text"]) > 40]; left = median(long) if long else 0; w, h = sizes[p]
        def speck(r):
            if r["x1"] - r["x0"] < 1.5 and len(r["text"]) < 3: return True
            edge = r["x0"] < min(3, left - 8) or r["x1"] > w - 1 and r["x0"] > w - 40 or r["y0"] < 1 or r["y1"] > h - 1
            return edge and long and not re.search(r"\d{2}", r["text"]) and not any(often(t) > 2 for t in re.findall(r"[^\W\d_]{3,}", r["text"]))
        for r in [r for r in rows if speck(r)]: rows.remove(r); out(r, r["chars"], "紙面の端の汚れ")

def lean(rows):
    """By how much the left edge of the lines moves per point downwards, on a page that lies askew: the slope at which most lines share an edge."""
    rows = [r for r in rows if len(r["text"]) > 25]
    if len(rows) < 10: return 0
    def even(k):
        n = 0
        for side in "x0", "x1":
            v = Counter(round((r[side] - k * r["y"]) / 1.5) for r in rows); n += sum((v[a] + v[a + 1]) ** 2 for a in v)
        return n
    found = {k: even(k / 2000) for k in range(-60, 61)}; best = max(found, key=lambda k: (found[k], -abs(k)))
    return best / 2000 if abs(best) / 2000 * (rows[-1]["y"] - rows[0]["y"]) > 2.5 and found[best] > 1.25 * found[0] else 0

def straighten(pages):
    """x0 and x1 of a page that lies askew as if it lay straight; the letters stay in their places, r["lean"] leads back to them"""
    for rows in pages.values():
        if not rows: continue
        k = lean(rows)
        mid = rows[len(rows) // 2]["y"]
        for r in rows: r["lean"] = k * (r["y"] - mid); r["x0"] -= r["lean"]; r["x1"] -= r["lean"]

def rescale(pages, widths):
    """Some scans carry lines that begin in the right place but whose letters are set far too wide, running off
    the page. Such lines stand out by their letter width against their size; squeeze them to the usual margins."""
    long = lambda rows: [r for r in rows if len(r["text"]) > 30 and not DISTRIBUTOR.search(r["text"])]
    wide = lambda r: (r["x1"] - r["x0"]) / len(r["text"]) / r["size"]
    span = lambda rows: (median([r["x0"] for r in rows]), median([r["x1"] for r in rows]))
    fits = [r for p, rows in pages.items() for r in long(rows) if r["x1"] <= widths[p]]
    if not fits: return
    usual, (left, right) = median([wide(r) for r in fits]), span(fits)
    for p, rows in pages.items():
        off = [r for r in long(rows) if r["x1"] > widths[p] + 5]
        if not off: continue
        a, b = span(off); k = (right - left) / (b - a)
        for r in rows:
            if DISTRIBUTOR.search(r["text"]) or wide(r) < usual * 1.6: continue
            x0 = r["x0"]; r["size"] *= usual / wide(r)
            for c in r["chars"]: c[1], c[2] = left + x0 - a + (c[1] - x0) * k, left + x0 - a + (c[2] - x0) * k
            r["x0"], r["x1"] = r["chars"][0][1], r["chars"][-1][2]
            r["y0"], r["y1"] = r["y"] - r["size"] * .9, r["y"] + r["size"] * .3

def even_out(pages, imaged=False):
    """Recognised scans give every line its own size. Give each block of evenly spaced lines one size,
    measured against the main text of its page. Marks blocks of one to three lines standing alone."""
    sizes = Counter()
    for rows in pages.values():
        for r in rows: sizes[round(r["size"], 1)] += len(r["chars"])
    if not sizes: return False
    top = sizes.most_common(1)[0][0]; near = {s: n for s, n in sizes.items() if abs(s - top) < top * .08}
    if not imaged and sum(n > .05 * sum(near.values()) for n in near.values()) < 3: return False
    blocks = {}
    common = Counter(round(b["y"] - a["y"]) for rows in pages.values() for a, b in zip(rows, rows[1:]))
    text_step = max([g for g, n in common.items() if n > .15 * sum(common.values())] or [12])  # where notes fill the pages, theirs is the more frequent one
    for p, rows in pages.items():
        if not rows: continue
        gaps = [b["y"] - a["y"] for a, b in zip(rows, rows[1:])]
        pitch = median(gaps) if gaps else 12
        out = [[rows[0]]]
        for g, r in zip(gaps, rows[1:]):
            if g > pitch * 1.5: out.append([r])
            else: out[-1].append(r)
        for k, b in enumerate(out):  # notes right under the text show only by their closer lines
            g = [y["y"] - x["y"] for x, y in zip(b, b[1:])]; i = len(b) - 1
            while i > 1 and g[i - 1] < text_step * .88: i -= 1
            if len(b) - i >= 3 and i > 5 and median(g[:i - 1]) > text_step * .93 and g[i - 1] > text_step * 1.1 and any(re.match(r"\d{1,3}\)?\s+\S", r["text"]) for r in b[i:]): out[k:k + 1] = [b[:i], b[i:]]; break
        q = max((k for k, b in enumerate(out) if len(b) > 1 or len(b[0]["text"]) > 8), default=0); b = out[q]  # a few short notes right under the text: smaller letters down to the foot of the page
        for i in range(max(6, len(b) - 6), len(b)):
            z = median([r["size"] for r in b[max(0, i - 12):i]])
            if all(r["size"] < z * .92 for r in b[i:]) and all(r["size"] > z * .95 for r in b[i - 3:i]) and b[i]["y"] - b[i - 1]["y"] > text_step * 1.06 \
                    and re.match(r"(?=\S*\d)\S{1,3}\)?\s+\S", b[i]["text"]): out[q:q + 1] = [b[:i], b[i:]]; b[i]["under"] = True; break
        # larger lines on top of a block (title, author) stand by themselves even when they are set close to the text
        blocks[p] = []
        for b in out:
            mid, t = median([r["size"] for r in b]), 0
            while len(b) > 6 and t < 3 and mid * 1.13 < b[t]["size"] < mid * 1.6 and b[t]["x1"] < max(r["x1"] for r in b) - 30: t += 1
            blocks[p] += [b[:t], b[t:]] if t else [b]
    # main text = long blocks with the usual distance between lines (notes are set tighter); its size is the page's measure
    step = lambda b: median([y["y"] - x["y"] for x, y in zip(b, b[1:])])
    long = {p: [(step(b), median([r["size"] for r in b]), len(b)) for b in bs if len(b) > 3] for p, bs in blocks.items()}
    usual = median([s for v in long.values() for s, _, n in v for _ in range(n) if s > text_step * .9] or [text_step])
    def measure(v):  # the largest size, unless only a small part of the page has it
        lines = [z for s, z, n in v if s > usual * .93 for _ in range(n)]
        if not lines: return whole
        return max(lines) if sum(z > max(lines) * .955 for z in lines) >= len(lines) * .3 else median(lines)
    whole = median([z for v in long.values() for s, z, _ in v if s > usual * .93] or [top])
    for p, bs in blocks.items():
        ref = measure(long[p])
        left, right = median([r["x0"] for b in bs for r in b]), max(r["x1"] for b in bs for r in b)
        for i, b in enumerate(bs):
            k = median([r["size"] for r in b]) / ref
            if len(b) > 3 and step(b) < usual * .88: k = min(k, .9)
            inside = all(r["x0"] > left + 8 and r["x1"] < right - 8 for r in b)
            foot = i and i == len(bs) - 1 and (re.match(r"\d{1,3}\s+\S", b[0]["text"]) or k < .93)  # a single note, not a heading
            alone = not foot and len(b) <= 3 and inside and abs((b[0]["x0"] - left) - (right - b[0]["x1"])) < 60
            for r in b:
                r["alone"] = alone and not (sum(len(x["text"]) for x in b) > 100 and re.search(r"[.!?][«»”“’)\d]*$", b[-1]["text"] + "\n" + b[max(0, len(b) - 2)]["text"], re.M))
                r["size"] = whole if abs(k - 1) < .045 or (alone and k < 1.15) else round(whole * k, 1)
    return True

def layout(rows):
    """Left margin, right margin of the lines of running text on a page."""
    full = [r for r in rows if len(r["text"]) > 40] or rows
    return margin(full), median([r["x1"] for r in full])

def margin(rows):
    """Where most lines begin; on a scan the outer of two such places, since a long quotation may have more lines than the text around it."""
    xs = Counter(round(r["x0"]) for r in rows); top = xs.most_common(1)[0][0]
    if not any("lean" in r for r in rows): return top
    near = lambda a: xs[a - 1] + xs[a] + xs[a + 1]
    def runs(a):  # lines of the text follow each other there; the first lines of a list or of notes stand out one by one
        at = [abs(r["x0"] - a) < 2.5 and bool(re.match(r"[^\w\s|!.,^'\\/]?(?:\w{2}|[aA\d]\b)", r["text"])) for r in rows]  # not a pencil stroke read as a letter: "I einer"
        return sum(b and (c or d) for b, c, d in zip(at, [False] + at, at[1:] + [False])) > max(2, .5 * sum(at)) and sum(at) >= max(4, .2 * near(top))
    out = min((a for a in xs if a < top - 6 and runs(a)), default=None)
    return top if out is None else max((out, out + 1, out + 2), key=lambda a: xs[a])

def line_step(live):
    """Usual distance between lines of the main text."""
    return Counter(round(b["y"] - a["y"]) for rows in live.values() for a, b in zip(rows, rows[1:])
                   if len(a["text"]) > 40 and len(b["text"]) > 40).most_common(1)[0][0]

def small_prints(live, labels={}):
    """Printer's marks below the text ("20 Soz. Welt", "20*") and specks beside it."""
    foot = {}
    for p, rows in live.items():
        if len(rows) < 8: continue
        left, _ = layout(rows)
        for r in rows:
            if r["x1"] < left - 20 and (sum(c.isalpha() for c in r["text"]) < len(r["text"]) / 2 or len(r["text"]) < 5): r["kind"], r["why"] = "excluded", "紙面の端の汚れ"
        for i in range(1, len(rows) - 1):  # a scrap between two lines that follow each other at the usual distance
            a, r, b = rows[i - 1:i + 2]; near = [y["y"] - x["y"] for q in (rows[max(0, i - 4):i], rows[i + 1:i + 5]) for x, y in zip(q, q[1:])]
            if "kind" not in a and near and b["y"] - a["y"] < min(median(near), 2 * min(near)) * 1.4 and len(a["text"]) > 30 and len(b["text"]) > 30 and (len(r["text"]) < 3 or "__" in r["text"] or not re.search(r"[^\W\d_]{3}|\d\W*$", r["text"]) and not lead_of(r, False)):
                r["kind"], r["why"] = "excluded", "行の間の汚れ"
        m = re.fullmatch(r"(\d{1,3})\s*(?:\W{1,2}|\D{3,25})", rows[-1]["text"])
        if m and rows[-1]["x0"] < left + 10: foot[p] = int(m[1])
    for p, n in foot.items():  # one mark per printed sheet: the number grows by one every 16 pages (or 8, 32)
        if any(q != p and abs(q - p) <= 32 and abs(k - n) == round(abs(q - p) / 16) for q, k in foot.items()) \
                or p in labels and labels[p][0] in (str(16 * (n - 1) + 1), str(16 * (n - 1) + 3)):
            live[p][-1]["kind"], live[p][-1]["why"] = "excluded", "折丁の印（紙面の下）"
    for p, rows in live.items():  # the publisher's lines at the foot of the first page
        if len(rows) < 8: continue
        size, k = median([r["size"] for r in rows]), len(rows)
        while k and rows[k - 1]["size"] < size * .8 and len(rows) - k < 4: k -= 1
        if 0 < k < len(rows) and rows[k]["y"] - rows[k - 1]["y"] > (rows[k - 1]["y"] - rows[k - 2]["y"]) * 1.5 \
                and re.search(r"©|@ |\bISSN\b|\bCopyright\b|\bPublishers\b", " ".join(r["text"] for r in rows[k:])) and not lead_of(rows[k], False):
            for r in rows[k:]: r["kind"], r["why"] = "excluded", "出版社の行（紙面の下）"
    for p in live: live[p] = [r for r in live[p] if "kind" not in r]

def margin_specks(pages, dropped):
    """Shadows and pencil marks read as a letter before or after a line of the text."""
    for p, rows in pages.items():
        main = [r for r in rows if r["kind"] == "body"]
        if len(main) < 8: continue
        edges = layout(main)
        for r in main:
            left, right = (m + r.get("lean", 0) for m in edges)
            for look, out in ((r"^([^\w\s„“»«\"(\[]{1,2}|[1lIij])\s+(?=\S)", lambda m: r["x0"] < left - 5 and abs(r["chars"][m.end()][1] - left) < 3),
                              (r"\s([^\w\s.,;:!?«»„“”\"–—-]{1,2}|[1lIij])$", lambda m: r["chars"][m.start(1)][1] > right + 2),
                              (r"\s([.,:;!?–—-]|[A-Z]{1,2})$", lambda m: r["chars"][m.start(1)][1] > right + 8),
                              (r"\s([.,:;'|\\/·-])$", lambda m: r["chars"][m.start(1)][1] - r["chars"][m.start() - 1][2] > 8)):
                m = re.search(look, r["text"])
                if not m or not out(m): continue
                dropped.append(dict(page=p, x=round(r["chars"][m.start(1)][1], 1), y=round(r["y"], 1), text=m[1], why="行の端の汚れ"))
                r["chars"] = r["chars"][m.end():] if m.start() == 0 else r["chars"][:m.start()]
                r["x0"], r["x1"], r["text"] = r["chars"][0][1] - r.get("lean", 0), r["chars"][-1][2] - r.get("lean", 0), "".join(c[0] for c in r["chars"])

def figures(live):
    """Tables and drawings: several short lines in a row, many of them signs and single letters."""
    for rows in live.values():
        if len(rows) < 8: continue
        wide = [r["x1"] - r["x0"] for r in rows if len(r["text"]) > 45]
        if not wide: continue
        w = median(wide); run = []
        def odd(r):
            t = r["text"].split(); return sum(len(x.strip(".,;:!()")) < 2 for x in t) >= max(1, len(t) * .4)
        for r in rows + [None]:
            if r and r["x1"] - r["x0"] < w * .9 and not CLOSING.match(r["text"]): run.append(r); continue
            named = next((k for k in range(max(0, rows.index(run[0]) - 1), rows.index(run[0]) + 1) if CAPTION.match(rows[k]["text"])), None) if run else None
            if named is not None:  # "Schema 1: ..." and a table under it: its name may have a second line
                end = named + 1
                while end < len(rows) and end < named + 3 and rows[end]["y"] - rows[end - 1]["y"] < 14: end += 1
                table = [x for x in run if rows.index(x) >= end]
                if len(table) >= 5:
                    for x in rows[named:end]: x["caption"] = True
                    for x in table: x["figure"] = True
                    run = []; continue
            # the last line of the paragraph above and a short heading below are not part of it
            while run and not odd(run[0]) and run[0] is not rows[0] and run[0]["y"] - rows[rows.index(run[0]) - 1]["y"] < 13: run.pop(0)
            if len(run) >= 5 and sum(map(odd, run)) >= len(run) * .4:
                for x in run: x["figure"] = True
            run = []

CAPTION = re.compile(r"(?:Schema|Abb(?:ildung|\.)|Tab(?:elle|\.)|Übersicht|Diagramm|Table|Fig(?:ure|\.))\s*\d+\s*[:.]")
CLOSING = re.compile(r"(?![^\W\d_]{3})([^\s()]{1,4}?)\s?\)\s*(?=\S)")  # "2) Vgl." - the number may be misread: "*·) Vgl."

def closing_feet(live):
    """Notes numbered "2)": find the notes at the foot of each page by the distance between lines and the marks in the margin,
    then number them in order, because single numbers are often misread. Returns False if the paper does not number this way."""
    step, feet = line_step(live), {}
    for p, rows in live.items():
        gaps = [0] + [b["y"] - a["y"] for a, b in zip(rows, rows[1:])]
        for i in range(1, len(rows)):
            if gaps[i] < step * 1.25 or any(r.get("figure") for r in rows[i:]): continue
            rest = [g for g in gaps[i + 1:] if g < step * 1.25]
            named = CLOSING.match(rows[i]["text"])
            tight = len(rest) > 1 and median(rest) <= step * .9 and (named or gaps[i + 1] < step and median(gaps[i + 1:i + 4]) <= step * .93)
            marked = [r for r in rows[i + 1:] if CLOSING.match(r["text"]) and abs(r["x0"] - rows[i]["x0"]) < 4]
            if gaps[i] > step * 1.5 and len(marked) > 1 and len(rows) - i < 14 and gaps[i + 1] < step * 1.25 and not rows[i]["text"][0].isalpha() or named and (tight or len(rows) - i < 9 or not rest) or tight and len(rest) > 2 and sum(g > step * .95 for g in rest) <= len(rest) * .25:
                feet[p] = i; break
    if sum(bool(re.match(r"\d{1,3}\)\s*\S", r["text"])) for p, i in feet.items() for r in live[p][i:]) < 5: return False
    low = [r for rows in live.values() for r in rows[len(rows) // 4:]]  # in a thick book a few quotations happen to begin with "140)"
    if sum(lead_of(r, False) is not None for r in low) > 3 * sum(bool(re.match(r"\d{1,3}\)\s*\S", r["text"])) for r in low): return False
    starts = []
    for p, i in feet.items():
        rows = live[p][i:]
        inner = [r["x0"] for r in rows if not CLOSING.match(r["text"])]
        for r in rows:
            r["foot"] = True; m = CLOSING.match(r["text"])
            if m and (not inner or r["x0"] < median(inner) - 3 or m[1].isdigit() and int(m[1]) == len(starts) + 1):
                r["lead"] = m.end(); starts.append((r, int(m[1]) if m[1].isdigit() else None, m[1]))
            elif inner and r["x0"] < median(inner) - 8 and not m and re.match(r"[^\w\s„“\"»«(\[]", r["text"]):  # not even the bracket was read
                m = re.match(r"[^\w\s]{1,3}J?\s*", r["text"]); r["lead"] = m.end(); starts.append((r, None, m[0].strip()))
    in_order([dict(row=r, read=read, word=word) for r, read, word in starts])
    return True

ORDERS = {}  # what best_order found: a correction elsewhere leaves it as it is

def best_order(starts):
    """-> [(number, the number before, does a note begin here)] for every entry"""
    best = [{0: (0, None, False)}]; steps = [(1 + k, 1.2 + .2 * k if k else 0) for k in range(6)]
    for st in starts:
        now, read, skip, off = {}, st["read"], st.get("skip"), -st.get("odd", 0)
        get = now.get
        def put(n, v, last, on):
            if n not in now or v > now[n][0]: now[n] = (v, last, on)
        for last, (score, _, _) in best[-1].items():
            if skip is not None: put(last, score - skip, last, False)
            plain, hit = score + off, score + 1
            for up, less in steps:
                n = last + up; v = (hit if read == n else plain) - less; had = get(n)
                if had is None or v > had[0]: now[n] = (v, last, True)
            if read == 1 and last: put(1, score + .5, last, True)  # numbering starts again with a chapter
            if read and read > last + 6: put(read, score + (.7 if not last else -2), last, True)
        best.append(now)
    n = max(best[-1], key=lambda x: best[-1][x][0]); way = []
    for k in range(len(starts), 0, -1):
        _, last, on = best[k][n]; way.append((n, last, on)); n = last
    return way[::-1]

def in_order(starts):
    """Number the notes: they rise by one. A gap (a note that was missed) is accepted only if the numbers read later bear it out,
    so that one missed note does not shift all that follow. Entries with "skip" may turn out not to begin a note at all."""
    key = marshal.dumps([(st["read"], st.get("skip"), st.get("odd", 0)) for st in starts], 2)
    way = ORDERS.pop(key, None) or best_order(starts)
    ORDERS[key] = way
    while len(ORDERS) > 60: del ORDERS[next(iter(ORDERS))]
    for k in range(len(starts), 0, -1):
        st, (n, last, on) = starts[k - 1], way[k - 1]
        if on:
            r = st["row"]; r["closing"] = n; r["lead"] = st.get("lead", r.get("lead", 0)); r.pop("added", None)
            if st["read"] != n: r["doubt"].append(f"注番号「{st['word']}」を、並びから{n}と見た" if st["word"] else f"注番号が見えない（並びから{n}と見た）")
            if last and n == 1: r["doubt"].append("注番号が1から始まり直している")
            elif last and n != last + 1: r["doubt"].append(f"注番号が続いていない（{last}の次に{n}）")
        elif n and st.get("extra"):  # "8a": stands like a note, but the numbers before and after it leave no place
            r = st["row"]; r["added"], r["lead"] = f"{n}a", st["lead"]
            if st["word"].replace(" ", "") != r["added"]: r["doubt"].append(f"注番号「{st['word']}」を、並びから{n}aと見た")
        n = last

NOTES = re.compile(r"\s*(Notes?|Endnotes?|Anmerkungen|Endnoten|Fu(?:ß|ss)noten)\s*:?\s*", re.I)

def lead_of(r, dot):
    """The note number a line begins with: (number or None, as written, length), or None."""
    t, k = r["text"], 0
    m = re.match(r"\D{1,3}(?=\d)", t)  # "MM⁵⁴ Kommentar": specks before a raised number
    if m and not dot and r["chars"][m.end()][3] is True and not r["chars"][0][3]:
        while m.end() + k < len(t) and r["chars"][m.end() + k][3] is True and t[m.end() + k].isdecimal(): k += 1
        e = m.end() + k
        if k <= 3 and t[e:e + 1] == " ": return int(t[m.end():e]), t[m.end():e], e + 1
        k = 0
    while k < len(r["chars"]) and r["chars"][k][3] is True and t[k].isdecimal(): k += 1
    if k and not dot and k <= 3: return int(t[:k]), t[:k], k + len(t[k:]) - len(t[k:].lstrip())
    m = re.match(r"(\d(?: ?[\dIlro]){0,2})\.\s+(?=\S)" if dot else r"(\d{1,3}(?: [Ilro\d]{1,2})?)\s+(?=\S)", t)
    if not m: return None
    w = m[1].replace(" ", "") if dot else m[1]
    return (int(w) if w.isdecimal() else None), m[1], m.end()

def endnotes(live):
    """Notes collected at the end, under a heading of their own: {page: first row}."""
    order = [(p, i) for p, rows in live.items() for i in range(len(rows))]
    for k in range(len(order) - 1, -1, -1):
        p, i = order[k]
        if not NOTES.fullmatch(live[p][i]["text"]): continue
        out, dots, bare = {}, 0, 0
        for q, j in order[k + 1:]:
            r = live[q][j]
            if LITERATURE.fullmatch(r["text"]) or INDEX.fullmatch(r["text"]): break
            out.setdefault(q, []).append(r); dots += lead_of(r, True) is not None; bare += lead_of(r, False) is not None
        if max(dots, bare) < 5: continue
        live[p][i]["head"] = True
        return out, dots >= bare
    return {}, False

def note_parts(feet):
    """Endnotes of a book, numbered anew in every chapter under small headings of their own: row["part"] counts the chapters.
    The headings are taken out of the notes. Without such headings, or with one numbering all through, nothing is marked."""
    rows = [r for v in feet.values() for r in v]; usual = median([r["size"] for r in rows for _ in r["text"]])
    last, notes = 0, set()
    for before, r in zip([None] + rows, rows):  # "10. T&M, 241." after note 9 is a note, and so are the lines right below it, even if recognition gave them larger letters
        got = lead_of(r, True)
        if got and got[0]:
            if got[0] == last + 1 and last > 1: notes.add(id(r))
            last = got[0]
        elif before and id(before) in notes and before["size"] > usual * 1.06 and 0 < r["y"] - before["y"] < r["size"] * 1.6: notes.add(id(r))
    title = lambda r: r["size"] > usual * 1.06 and len(r["text"]) < 160 and id(r) not in notes
    part, first = -1, {}
    for before, r in zip([None] + rows, rows):
        if title(r):
            if before is None or not title(before): part += 1
        else:
            got = lead_of(r, True) or lead_of(r, False); first.setdefault(part, got and got[0])
    if sum(n == 1 for k, n in first.items() if k >= 0) < 2: return
    part = -1
    for before, r in zip([None] + rows, rows):
        if title(r):
            if before is None or not title(before): part += 1
            r["head"] = True; r.pop("endnote", None)
        else: r["part"] = part
    for p in list(feet):
        feet[p] = [r for r in feet[p] if "part" in r]
        if not feet[p]: del feet[p]

def plain_feet(live):
    """Notes numbered "2 Vgl.", "² Vgl." or, at the end of the paper, "2. See". They are found by their place - set off from the text,
    with closer lines - and by the column their first lines begin in; the numbers, often misread, are then put in order."""
    feet, dot = endnotes(live)
    if feet:
        for rows in feet.values():
            for r in rows: r["endnote"] = True
        note_parts(feet)
    else:
        near = line_step(live)
        step = median([g for rows in live.values() for a, b in zip(rows, rows[1:]) for g in [b["y"] - a["y"]]
                       if abs(g - near) < 1 and len(a["text"]) > 40 and len(b["text"]) > 40])
        for p, rows in live.items():
            gaps = [0] + [b["y"] - a["y"] for a, b in zip(rows, rows[1:])]
            left = layout(rows)[0] if rows else 0; found = None
            for i in range(1, len(rows)):
                named = lead_of(rows[i], False)
                small = rows[i]["size"] < median([r["size"] for r in rows[:i]]) * .92
                if small and gaps[i] > step * 1.5 and (named and len(rows) - i < 7 or len(rows) - i < 3 and re.match(r"(?:(?=\S*[\d}\])*'’])\S{1,3}|[IlijJSs]{1,2})\s+[A-ZÄÖÜ]", rows[i]["text"])): found = i; break  # one or two short notes: too few lines to measure
                if small and rows[i].get("under"): found = i; break
                under = found is None and small and gaps[i] > step * 1.1 and len(rows) - i > 2 and all(g < step * .9 for g in gaps[i + 1:]) and any(lead_of(r, False) for r in rows[i:])
                if gaps[i] < step * (1.1 if under else 1.12 if named else 1.25) or any(r.get("figure") for r in rows[i:]): continue
                rest = [g for g in gaps[i + 1:] if g < step * 1.25]
                if named and rows[i]["size"] < median([r["size"] for r in rows[:i]]) * .8:  # short notes: the space between two of them is not a line step
                    rest = [g for g, r in zip(gaps[i + 1:], rows[i + 1:]) if g < step * 1.25 and not lead_of(r, False)]
                if rest and (median(rest) > step * .93 or sum(g > step * .97 for g in rest) > max(1, len(rest) * .25)): continue
                if sum(g >= step * 1.25 for g in gaps[i + 1:]) > max(1, len(rest) * .2): continue
                if found is not None and any(lead_of(r, False) for r in rows[found:i]): break
                if named: found = i; break  # a quotation may stand right above the notes
                if (found is None or gaps[i] > gaps[found] + 2) and len(rest) > 1 and rows[i]["x0"] < left + 14: found = i
            if found is not None: feet[p] = rows[found:]
        if sum(lead_of(r, False) is not None for rows in feet.values() for r in rows) < 3: return False
    # first lines hang out or are set in; by how much, is the same all through the paper
    cols = {p: ([r["x0"] for r in rows if lead_of(r, dot)], [r["x0"] for r in rows if not lead_of(r, dot)]) for p, rows in feet.items()}
    shift = median([median(a) - median(b) for a, b in cols.values() if a and b] or [0])
    starts = []
    for p, rows in feet.items():
        a, b = cols[p]; col = median(b) + shift if len(b) > 1 else median(a) if a else rows[0]["x0"]
        for k, r in enumerate(rows):
            r["foot"] = True; got = lead_of(r, dot); at = abs(shift) < 4 or abs(r["x0"] - col) < abs(shift) / 2
            fresh = k == 0 or re.search(r"[.!?)][" + re.escape(CLOSE) + r"]*$", rows[k - 1]["text"])
            if got and at: starts.append(dict(row=r, read=got[0], word=got[1], lead=got[2], skip=.8 if got[0] else 0, odd=.3 if got[0] else .1))
            elif got and fresh: starts.append(dict(row=r, read=got[0], word=got[1], lead=got[2], skip=0, odd=.6))
            elif abs(shift) >= 4 and at and fresh:
                m = re.match(r"(?:\W{1,2}|[^\W\d]{1,2}) ?(\d{1,3})\s+(?=\S)", r["text"]) if not dot else None  # a speck before the number
                n = m or re.match(r"(?!(?:In|So|Zu|Es|Er|Im|Da|Ob|II|If|It|On|My|We|He)\b)(\S{1,3})\s+(?=\S)", r["text"])
                n = n if n and not re.search(r"[^\W\d]\.$|^[„»(\[]", n[1]) else None
                extra = bool(n and not m and re.fullmatch(r"[^\w\s—–.,;:-]{1,2}|\d{1,2} ?[a-c]", n[1]))
                starts.append(dict(row=r, extra=extra, read=int(m[1]) if m else None, word=n[1] if n else "", lead=n.end() if n else 0, skip=0, odd=.3 if n else .5))
            elif fresh and re.match(r"[„“»«\"(]?[A-ZÄÖÜ]", r["text"]) and (k == 0 or rows[k - 1]["x1"] < max(x["x1"] for x in rows) - 15):
                starts.append(dict(row=r, read=None, word="", lead=0, skip=0, odd=.6))  # the number was lost; taken only to fill a gap in the order
    for k in dict.fromkeys(st["row"].get("part") for st in starts): in_order([st for st in starts if st["row"].get("part") == k])
    for p, rows in feet.items():  # a long note may have paragraphs of its own
        b = cols[p][1]
        if shift < 4 or len(b) < 2: continue
        col, edge = median(b) + shift, max(r["x1"] for r in rows)
        for a, r in zip(rows, rows[1:]):
            if "closing" not in r and "added" not in r and abs(r["x0"] - col) < shift / 2 and a["x1"] < edge - 30 \
                    and re.search(r"[.!?)][" + re.escape(CLOSE) + r"]*$", a["text"]) and re.match(r"[„“»«\"(]?[A-ZÄÖÜ]", r["text"]): r["more"] = True
    first = next((r for rows in feet.values() for r in rows), None)
    if first and "closing" not in first:  # "* Vortrag, gehalten ..."
        m = re.match(r"[^\w\s„“”\"»«(\[]\S{0,2}\s+", first["text"])
        if m: first["lead"] = m.end(); first["doubt"].append("番号のない注と見た")
    return True

def closing_numbers(pages):
    """Note numbers in the text of such a paper: "selbst1).", 'Welt."2)'. Each page's numbers are matched in order with
    the notes at its foot; a closing bracket without an opening one also counts, since the number itself may be misread."""
    if not any("closing" in r for rows in pages.values() for r in rows): return False
    for p, rows in pages.items():
        main = [r for r in rows if r["kind"] not in ("excluded", "note", "figure", "literature")]
        for r in main:
            for c in r["chars"]: c[3] = False
        notes, found, opened = [r["closing"] for r in rows if "closing" in r and r["kind"] == "note"], [], []
        for k, r in enumerate(main):
            t = r["text"]; opened = [x for x in opened if k - x < 6]  # an older one lost its partner in recognition
            for i, ch in enumerate(t):
                if ch == "(": opened.append(k)
                if ch != ")": continue
                m = re.search(r"(?<=[^\s\d(/–-])(\d{1,3})$", t[:i])
                if m: found.append((r, i, int(m[1])))
                elif re.search(r"[^\s(][^\s(]?[*·•°]$", t[:i]): found.append((r, i, None))
                elif opened: opened.pop()
                elif re.search(r"\S$", t[:i]): found.append((r, i, None))
        # best pairing in order
        A, B = len(notes), len(found)
        best = [[(0, None)] * (B + 1) for _ in range(A + 1)]
        for a in range(A - 1, -1, -1):
            for b in range(B - 1, -1, -1):
                read = found[b][2]
                best[a][b] = max([(best[a + 1][b + 1][0] + (3 if read == notes[a] else 1), "x"), (best[a + 1][b][0], "a"), (best[a][b + 1][0], "b")], key=lambda v: v[0])
        a = b = 0; pairs = {}
        while a < A and b < B:
            way = best[a][b][1]
            if way == "x": pairs[b] = notes[a]; a += 1; b += 1
            elif way == "a": a += 1
            else: b += 1
        for b, (r, i, read) in enumerate(found):
            n = pairs.get(b, read)
            if n is None: continue
            t, k = r["text"][:i], i
            size = len(str(n))
            if read is not None: k = i - len(str(read))
            else:  # as many signs as the number has figures; quotation marks before them stay
                while k > 0 and i - k < size and not re.match(r"[\s.,;:!?]", t[k - 1]) and (not re.match(r"[a-zäöüß]", t[k - 1]) or i - k): k -= 1
                if i - k > 1 and re.match(r"[a-zäöüß]", t[k]): k += 1
            while k > 1 and t[k - 1] in "*·•°": k -= 1
            why = None if read == n else f"注番号「{t[k:]}」を、並びから{n}と見た"
            for c in r["chars"][k:i + 1]: c[3] = ("closing", n, why)
            q = re.search(r"[.!?…](<f|<<|<|f)$", t[:k])  # the quotation mark before it, misread
            if q:
                r["chars"][q.start(1)][0] = '"'
                for c in r["chars"][q.start(1) + 1:k]: c[3] = ("closing", n, f"引用符が「{q[1]}」と読み違えられているらしい")
    return True

LOOKS = str.maketrans("IliJroOQSsBZzqT", "111110005582297")
# small raised figures read as signs: "Grundlage??." (29), "sind>." (53), "impliziert7%." (70), "kann’l," (71), "selber5*4.«" (54)
GARBLED = re.compile(r"(?<=[^\W_]|[«»”“)])( ?)(?:([?!>*°•^®©%~$\d’‘][\d?!>*°•^®©%~$’‘IlOoSsTBzZqJ]{0,3}))(?=\s|$|[.,;:«»“”])")
BEFORE_NUMBER = re.compile(r"\b(?:page|chapter|part|volume|section|note|number|und|and|oder|or|von|bis|of|in|to|zu|seit|since|vom|am|um|ab|etwa|about|the|ca|Kapitel|Abschnitt|Teil|Band|Seite|Anmerkung|Fußnote|These|Punkt|Nr|Bd|S)$", re.I)

# the same behind the stop, as in English: "ideology.!7" (17), "action.2!" (21), "politics.>0" (50), "us.??" (22)
BEHIND = re.compile(r"(?<=[.,;:”’\"')\]])([\d!?>#+*°{}|\]lI’'‘-]{1,4})(?=\s|$|[—–])|(?<=[^\W\d_])([!?>#}]\d)(?=[—–])")
FIGURE = {">": "5", "‘": "4", "*": "4", "+": "4", "#": "4", "’": "7", "?": "27", "®": "68", "{": "2"}  # what such a sign mostly stands for

def behind(t, quoted=False):
    """[(start, end, what it may be)], a point for each sign that says nothing: "5.", ".0" """
    out = []
    for m in BEHIND.finditer(t):
        k = 1 if m[1] else 2; a, b = m.span(k); w = m[k]; whole = w
        if k == 1 and not re.search(r"[^\W\d_][.,;:”’\"')\]]{1,3}$", t[:a]): continue
        while len(w) > 1 and w[0] in "’'‘-" : w, a = w[1:], a + 1
        if len(w) > 3 or w.isdecimal() and (w == whole or len(w) < 2): continue
        if w == "‘" and (quoted or t[a - 1] not in ".,;:"): continue
        if w != "‘" and not re.search(r"[\d!?>#+*°{}|]", w) or w in "?!" and re.search(r"[^.,;:][”’\"')\]]+$", t[:a]): continue  # really asked: "(why?)", "“who”?"
        out.append((a, b, re.sub(r"\D", ".", w.translate(str.maketrans("!lI|]}", "111111")))))
    return out

def garbled(t):
    """[(start, end, figures read or None, certainty)]: scraps standing where a note number may stand."""
    out = []
    for m in GARBLED.finditer(t):
        w, a, b, rest = m[2], m.start(2), m.end(2), t[m.end(2):]
        noun = not re.search(r"(?:\b[a-zäöüß]\w*|[«»”“])$", t[:m.start()])  # "Erkenntnisinteresse 16," - only if the number is the right one
        if m[1] and re.fullmatch("[1I!][sS]", w) or w == "‘" and re.match(r"\s*[‘“]", rest): continue  # "what 1s important"
        if w.isdecimal():  # "findet 28, Hier": set apart, and the full stop read as a comma
            if not m[1] or len(w) > 3 or not re.match(r"[.,;][«»”“\"]*(?:\s|$)", rest) or BEFORE_NUMBER.search(t[:m.start()]): continue
        elif not w.strip("?!"):
            if m[1] and len(w) == 1 or w != "??" and not re.match(r"[.,]", rest): continue  # a real one is not followed by a stop
        elif w[0] in "’‘" and not re.match(r".[\dlI’‘®°%*]", w) and not (w == "‘" and m[1]): continue  # "Marx’", "Adorno’s"
        elif "~" in w and (m[1] or re.search(r"[^\W\d_]", w)): continue  # "c ~ nduct", "privatene~s": a letter of the word
        elif w == "%" and re.search(r"\d$", t[:m.start()]): continue
        x = re.sub(r"\D", "", (w.replace("!", "1") if len(w) > 1 else w).translate(LOOKS))  # "bedürfe !2," (12)
        out.append((a, b, int(x) if x else None, .4 if w.isdecimal() and noun else .5 if x else -1 if w in ("?", "!", "‘") else 0))
    return out

def plain_numbers(pages):
    """Note numbers in the text of a recognised scan with plain numbers. Everything that may be one is matched in order with
    the notes of the page (or with the notes at the end), so that a misread one ("«Io", ".*") is found by its place."""
    if not any("closing" in r for rows in pages.values() for r in rows): return False
    text = {p: [r for r in rows if r["kind"] not in ("excluded", "note", "figure", "literature")] for p, rows in pages.items()}
    note = {p: [r for r in rows if r["kind"] == "note" and ("closing" in r or "added" in r)] for p, rows in pages.items()}
    owner = [r.get("part") for v in note.values() for r in v]
    if any(r.get("endnote") for rows in note.values() for r in rows):
        stop = min((p for p, v in note.items() if any("part" in r for r in v)), default=None)  # a book: what follows the notes is bibliography and index
        groups = [([r for p, v in text.items() if stop is None or p < stop for r in v], [r.get("added") or r["closing"] for v in note.values() for r in v])]
    else: groups = [(text[p], [r.get("added") or r["closing"] for r in note[p]]) for p in pages]
    after = r"(?=\s|$|[.,;:!?«»”“\")\]…])"
    quotes = Counter(ch for rows in text.values() for r in rows for ch in r["text"] if ch in "»«„“”")
    single = any("‚" in r["text"] for rows in text.values() for r in rows)
    guillemets = quotes["«"] > 10 and quotes["”"] * 10 < quotes["«"]
    for main, notes in groups:
        found = []
        for r in main:
            t, taken = r["text"], set()
            def add(a, b, read, sure):
                if not taken & set(range(a, b)): taken.update(range(a, b)); found.append((r, a, b, read, sure))
            for m in re.finditer(r"(?<=[^\W\d_])”(?=[.,])", t) if guillemets else []: add(m.start(), m.end(), None, -1)  # not a quotation mark of this paper
            for m in re.finditer(r"\d{1,3}", t):
                if all(c[3] is True for c in r["chars"][m.start():m.end()]): add(m.start(), m.end(), int(m[0]), 3)
            for a, b, read in behind(t, single): add(a, b, read, .6)
            for a, b, read, sure in garbled(t):
                k = re.match(r"[?!]+(?=\d+$)", t[a:b])  # "sind?33.": a real question mark before a number that was read well
                if k and read in notes and t[a + k.end():b] == str(read): add(a + k.end(), b, read, 2)
                elif t[a:b].isdecimal() and re.match(r"[.,;]?[«»”“\"]*(?:\s|$)", t[b:]) and read in notes: add(a, b, read, 1)
                else: add(a, b, read, sure)
            for m in re.finditer(r"(?<=[.!?,;:«»”“\"')])[\d*°IliJroOQSsBZzqT]{1,3}" + after, t):  # partly misread: "I6"
                x = m[0].translate(LOOKS)
                if m[0] == "I" and t[m.start() - 1] in "“„«" : continue  # the “I”
                if not m[0].isdecimal(): add(m.start(), m.end(), int(x) if x.isdecimal() else None, 0)
            for m in re.finditer(r"(?<=[^\s\d(/–-])(?<!\d[.,:])\d{1,3}(?!\d)" + after, t): add(m.start(), m.end(), int(m[0]), 2)
            for m in re.finditer(r"(?<=[.!?,;:«»”)] )(?<!\bS\. )(?<!\bNr\. )(?<!\bBd\. )(?<!\bArt\. )(?<!\bp\. )\d{1,3}(?=\s+[A-ZÄÖÜ»“„]|\s*$)", t): add(m.start(), m.end(), int(m[0]), 1)
            for m in re.finditer(r"(?<=[.,;:!?”“\"\w])~{1,2}" + after + r"|(?<=[.,”])’~?(?=\s|$)|(?<=[a-zäöüß])‘(?=[.,])|(?<=”)”(?=\s|$)|(?<=[.,] )’(?=”(?:\s|$))", t): add(m.start(), m.end(), None, -1)
            if r["kind"] == "heading":
                for m in re.finditer(r"(?<=[^\W\d_])['’‘]$", t): add(m.start(), m.end(), None, -1)
            for m in re.finditer(r"(?<=[a-zäöüß«])\?(?=\s+[A-ZÄÖÜ])", t):
                if no_question(main, r, m.start()): add(m.start(), m.end(), None, -2)
            for m in re.finditer(r"(?<=[^\s(*])[*°•^®©]{1,2}" + after + r"|(?<=[a-zäöüß]{3})\+(?=\s)", t): add(m.start(), m.end(), None, 0)
        spot = {id(r): k for k, r in enumerate(main)}; found.sort(key=lambda f: (spot[id(f[0])], f[1]))
        def score(n, f):
            r, a, b, read, sure = f
            if sure == -2: return .2
            if sure == .6: return (3.3 if read == str(n) else 2.2 if read.strip(".") else 1.4 if str(n) in FIGURE.get(r["text"][a:b], "") else 1) if re.fullmatch(read, str(n)) else .3
            if isinstance(n, str): return 3 + sure if str(read) == n else 0 if sure in (.4, .5) else 1 if read is None and not sure else .6 if read is None else 0
            if sure == .5 and read == n and len(str(read)) < b - a: return 1.2  # "praxis>!": rather 51 than 1
            if read == n: return 3 + sure
            if sure == .4: return 0
            if sure == .5: return .9 if str(read) in str(n) else .3  # "7%" for 70; "« 7," for 69
            if 1 <= sure <= 2 and n > 9 and len(str(read)) < len(str(n)) and str(n).startswith(str(read)) and r["text"][a - 1] in "«» ": return .7  # "«3," for 35
            if read is None: return 1 if sure == 0 else .6
            if sure == 0 and str(read) in str(n): return .8  # "I" for 11
            if sure >= 2 and str(read).endswith(str(n)) and n > 9: return 1  # ',”32' read as ",932"
            return 1 if sure >= 2 and b - a == len(str(n)) else 0  # one misread figure
        A, B = len(notes), len(found)
        best = [[0] * (B + 1) for _ in range(A + 1)]
        for a in range(A - 1, -1, -1):
            for b in range(B - 1, -1, -1):
                v = score(notes[a], found[b])
                best[a][b] = max(best[a + 1][b], best[a][b + 1], best[a + 1][b + 1] + v if v else 0)
        a = b = 0; pairs = {}; again = {}; whose = {}
        while a < A and b < B:
            v = score(notes[a], found[b])
            if v and best[a][b] == best[a + 1][b + 1] + v: pairs[b] = notes[a]; whose[b] = owner[a] if len(groups) == 1 else None; a += 1; b += 1
            elif best[a][b] == best[a + 1][b]: a += 1
            else: b += 1
        now, stops = None, []
        for b, (r, i, j, read, sure) in enumerate(found):  # the text may point to the same note twice
            if b in pairs: now, chapter = pairs[b], whose[b]
            elif now and now == read and isinstance(read, int) and read > 9 and r["text"][i - 1] != " " and sure in (.5, 2): again[b] = now; whose[b] = chapter
        pairs |= again
        settled = any(k is not None for k in owner) and len(set(pairs) - set(again)) == len(notes) and all(found[b][4] == 3 for b in pairs)  # every note has its raised number: "TCA1" is none
        if settled: main[0]["settled"] = True
        for b, (r, i, j, read, sure) in enumerate(found):
            word = r["text"][i:j]
            if b in pairs:
                n = pairs[b]; why = None if word == str(n) else f"注番号「{word}」を、並びから{n}と見た"
                if sure == 1: why = f"離れた数字{n}を注番号と見た"
                if sure == -2: why = f"「.」と注番号{n}が一つの「?」と読み違えられたと見た"; stops.append((r, i))
                for c in r["chars"][i:j]: c[3] = ("mark", n, why) if whose[b] is None else ("mark", n, why, whose[b])
            elif settled: continue
            elif sure == 2 and re.match(r"[^\W\d_]|[.,;:«»!?)]", r["text"][i - 1]) or sure == 1 and read - 1 in notes:
                for c in r["chars"][i:j]: c[3] = "stray"
        for r, i in sorted(stops, key=lambda x: -x[1]):  # give the sentence its full stop back
            c = r["chars"][i]; r["chars"].insert(i, [".", c[1], c[1], False]); r["text"] = r["text"][:i] + "." + r["text"][i:]
    return True

def no_question(rows, r, i):
    """Does the sentence that ends with this question mark begin like a statement and contain no question word?"""
    k = next(k for k, x in enumerate(rows) if x is r); t = " ".join(x["text"] for x in [y for y in rows[max(0, k - 12):k] if y["kind"] == r["kind"]] + [dict(text=r["text"][:i])])
    t = re.split(r"[.!?:][«»”“\d]*\s+(?=[A-ZÄÖÜ»„])", t)[-1]
    return len(t) > 40 and bool(re.match(r"(?:Der|Die|Das|Den|Dem|Des|Ein|Eine|Einen|Es|Er|Sie|Diese[rsmn]?|Im|Mit|Auf|Für|Bei|Nach|Durch|Damit|Daher|The|This|These|It|He|She|We)\b", t)) \
        and not re.search(r"\b(?:wer|wen|wem|was|wie|wo|warum|weshalb|wieso|wann|ob|welch\w*|wo(?:r|mit|zu|bei|für|durch|von)\w*|inwie\w+|who|what|why|how|which|whether|when|where)\b", t, re.I)

def glued_numbers(pages):
    """Scans without superscripts: "kritisiert.8 Dabei". A number counts as a note number only if it is stuck to
    the text before it and is the next one among the notes at the foot of the same page."""
    for p, rows in pages.items():
        main = [r for r in rows if r["kind"] not in ("excluded", "note")]
        if any(c[3] for r in main for c in r["chars"]): continue
        at = (0, 0)
        for n in [r["note"] for r in rows if r["kind"] == "note" and r["starts"]]:
            for i in range(at[0], len(main)):
                t, a = main[i]["text"], at[1] if i == at[0] else 0
                m = re.compile(r"(?<=[^\s\d–-])" + str(n) + r"(?!\d)(?=\s|$|[.,;:«»)])").search(t, a)
                loose = None if m else re.compile(r"(?<=[.!?,;:«»)] )(?<!\bS\. )(?<!\bNr\. )(?<!\bBd\. )(?<!\bArt\. )" + str(n) + r"(?=\s+[A-ZÄÖÜ»]|\s*$)").search(t, a)
                m = m or loose
                if m:
                    for c in main[i]["chars"][m.start():m.end()]: c[3] = "loose" if loose else True
                    at = (i, m.end()); break
        for r in main:  # numbers stuck to a word or full stop that match no note stay in the text, with a warning
            for m in re.finditer(r"(?<=[^\W\d_]|[.,;:«»!?)])\d{1,3}(?=\s|$|[.,;:«»)])", r["text"]):
                if not r["chars"][m.start()][3]:
                    for c in r["chars"][m.start():m.end()]: c[3] = "stray"


# ---------- 2. what each row is ----------

@functools.lru_cache(1 << 17)
def alike(a, b, least):
    """ratio() > least; the two quick bounds are never lower than the ratio, so they only save time"""
    m = difflib.SequenceMatcher(None, a, b)
    return m.real_quick_ratio() > least and m.quick_ratio() > least and m.ratio() > least

def shape(t): return re.sub(r"\d+", "#", re.sub(r"\s+", " ", t)).strip().lower()

def roman(t):
    """"xiv" -> 14, None if it is no number"""
    if not re.fullmatch(r"(?=[ivxl])(?:x[lx]|l?x{0,3})(?:i[xv]|v?i{0,3})", t): return None
    v = [dict(i=1, v=5, x=10, l=50)[c] for c in t]
    return sum(-a if a < b else a for a, b in zip(v, v[1:] + [0]))

def capitals(t): L = [c for c in t if c.isalpha()]; return len(L) > 3 and sum(c.isupper() for c in L) > .75 * len(L)
def missed_heads(live, usual, n):
    """Running titles that were not known by their words: the number was misread ("AO", "11]"), or the title stands on one or two pages only.
    Where most pages (n of them) have one, a first line in capitals at that height, with space below, is one as well. usual: the heights of the others."""
    if len(usual) < .5 * n or len(usual) < 6: return
    y = median(usual); off = median([abs(v - y) for v in usual])
    for p, rows in live.items():
        if len(rows) < 3 or not abs(rows[0]["y"] - y) < max(8, 3 * off) or not capitals(rows[0]["text"]): continue
        step = median([b["y"] - a["y"] for a, b in zip(rows[1:], rows[2:])])
        if rows[1]["y"] - rows[0]["y"] > step * 1.25: rows[0]["kind"], rows[0]["why"] = "excluded", "ヘッダー・ページ番号"; live[p] = rows[1:]

def roman_pages(live, labels):
    """Front matter counted in small roman numbers: "xiv preface", "preface xv". They must run along with the pages, three at least."""
    found = []
    for p, rows in live.items():
        for r in rows[:1] + rows[1:][-1:]:
            for t in {w.lower() if capitals(r["text"]) else w for w in (r["text"].split()[0], r["text"].split()[-1])}:  # "PREFACE  Xi"
                if roman(t): found.append((roman(t) - p, p, r, t))
    off = Counter(k for k, p in {(k, p) for k, p, _, _ in found}).most_common(1)
    if not off or off[0][1] < 3: return {}
    out = {}
    for k, p, r, t in found:
        if k != off[0][0] or p in out: continue
        r["kind"], r["why"] = "excluded", "ヘッダー・ページ番号"; out[p] = (t, "印刷された番号"); labels.pop(p, None); live[p] = [x for x in live[p] if x is not r]
    numeral = lambda n: "l" * (n // 50) + ("xl" if n % 50 >= 40 else "x" * (n % 50 // 10)) + ["", "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix"][n % 10]
    for p in range(min(out), max(out)): out.setdefault(p, (numeral(p + off[0][0]), "前後の頁から数えた"))
    return out

def refers(rows, n):
    """Is there a note number n in these lines, raised or stuck to a word?"""
    for r in rows:
        if re.search(r"(?<=[^\s\d–-])" + str(n) + r"(?!\d)(?=\s|$|[.,;:«»)])", r["text"]): return True
        if str(n) in "".join(c[0] if c[3] else " " for c in r["chars"]).split(): return True
    return False

def books_follow(after):
    """Do these lines name books? Names in front, years within, and hardly a line of running text."""
    after = after[:16]; names = sum(bool(ENTRY.match(r["text"])) for r in after); years = sum(bool(YEAR.search(r["text"])) for r in after)
    return names > 1 and years > 1 and names + years > len(after) * .5

def names_books(t):
    """Is this, for all the misread letters and blanks in it, the name of a bibliography?"""
    if LITERATURE.fullmatch(t) or MAYBE.fullmatch(t): return True
    t = re.sub(r"^(?:[\dIVX]{1,4}[.)]?\s+)", "", t.strip())
    if len(t) > 60 or not t[:1].isupper() and len(re.findall(r"\b\w\b", t)) < 5: return False
    t = re.sub(r"[\W\d_]+", "", t).lower()
    return len(t) > 7 and any(t == n or t[0] == n[0] and abs(len(t) - len(n)) < 3 and alike(t, n, .87) for n in NAMES)

def lists_books(rows, i, body, scan=False, later=()):
    """Is this line the heading of the bibliography? It may be set like the text: then it is in capitals, or what follows is smaller,
    or books follow, be it on the next page. later: the lines of the next page"""
    r = rows[i]
    if len(r["text"]) > 90: return False
    if LITERATURE.fullmatch(r["text"]) and (r["bold"] or r["size"] > (body * 1.1 if scan else body + .3) or r["text"].isupper() or not scan and i + 1 < len(rows) and rows[i + 1]["size"] < r["size"] - 0.4): return True
    return names_books(r["text"]) and books_follow(rows[i + 1:] + list(later))

def set_apart(rows, i, body, step):
    """A heading of the size of the text, in a PDF that is no scan: all capitals or all slanted, with space above and below; it may have two or three lines."""
    look = lambda r: "" if abs(r["size"] - body) > .3 or r["bold"] or "kind" in r and r["kind"] not in ("heading", "body", "quote") else "capitals" if r["text"].isupper() and sum(c.isalpha() for c in r["text"]) > 3 else "slanted" if r["italic"] else ""
    how = look(rows[i]); a = b = i
    if not how: return ""
    near = lambda x, y: look(x) == look(y) == how and y["y"] - x["y"] < step * 1.3
    while a and near(rows[a - 1], rows[a]): a -= 1
    while b + 1 < len(rows) and near(rows[b], rows[b + 1]): b += 1
    t = " ".join(r["text"] for r in rows[a:b + 1])
    if b - a > 2 or b + 1 == len(rows) or rows[b + 1]["y"] - rows[b]["y"] < step * 1.3 or a and rows[a]["y"] - rows[a - 1]["y"] < step * 1.4: return ""
    return how if re.match(r"(?:\S{1,4}\s+)?[A-ZÄÖÜÉ„»“][^\W\d_]", t) and not re.search(r"[.,;:–-]$", t) and sum(c.isalpha() for c in t) > len(t) * .6 else ""

def heading_line(rows, i, left, right, step):
    """A heading that a scan shows as ordinary text: a short line at the margin with space above and below."""
    r = rows[i]; t = r["text"]
    after = rows[i + 1] if i + 1 < len(rows) and not rows[i + 1].get("figure") else None
    if i and after and not after.get("foot") and r["x0"] < left + 4 and r["x1"] < right - 12 and r["y"] - rows[i - 1]["y"] > step * 1.7 and after["y"] - r["y"] > step * 1.7 \
            and re.match(r"(?:\S{1,4}\s+)?[A-ZÄÖÜ„»][^\W\d_]{2}|\S\s+[^\W\d_]{3}", t) and not re.search(r"[.,;:–-]$", t) and sum(c.isalpha() for c in t) > len(t) * .6: return True  # a line with much space on both sides
    if not after or after.get("foot") or r["x0"] > left + 4 or r["x1"] > right - 40 or after["x0"] < left + 5: return False
    if re.search(r"[.,;:–-]$", t) or len(t) < 8 or sum(c.isalpha() for c in t) < len(t) * .6: return False
    above, below = r["y"] - rows[i - 1]["y"] if i else 99, after["y"] - r["y"]
    if re.match(r"(\d{1,2}|[IVX]+)\.\s+[A-ZÄÖÜ„»]", t): return above > step * 1.35 and below > step * 1.12
    return bool(i) and above > step * 1.7 and below > step * 1.12 and t[0].isupper()

def heading_block(rows, i, left, step):
    """A numbered heading that a scan shows as ordinary text, of one to three lines, with space around it: "II. Zur Dynamik komplexer Systeme".
    -> the number of its lines, 0 if it is none"""
    if not re.match(r"(?:\d{1,2}(?:\.\d{1,2})*|[IVXl]{1,5})\.?\s+[A-ZÄÖÜ„»]", rows[i]["text"]) or abs(rows[i]["x0"] - left) > 6: return 0
    b = i
    while b + 1 < len(rows) and b - i < 3 and rows[b + 1]["y"] - rows[b]["y"] < step * 1.3: b += 1
    if b - i > 2 or any(r.get("foot") or r.get("figure") for r in rows[i:b + 1]) or b + 1 < len(rows) and rows[b + 1].get("foot"): return 0
    above, last = rows[i]["y"] - rows[i - 1]["y"] if i else 99, b + 1 == len(rows)
    below = 99 if last else rows[b + 1]["y"] - rows[b]["y"]
    t = " ".join(r["text"] for r in rows[i:b + 1])
    if above < step * (2 if last else 1.45) or below < step * 1.45 or last and i == 0: return 0
    return 0 if re.search(r"[.,;:–-]$", t) or sum(c.isalpha() for c in t) < len(t) * .6 or len(t) > 200 else b - i + 1

def trusted_bold(rows, i, right, step):
    """Recognised text calls single lines bold by mistake; a bold heading is also short and stands apart."""
    r = rows[i]; above = r["y"] - rows[i - 1]["y"] if i else 99
    if re.match(r"[a-zäöü](?!\.\s)", r["text"]) or re.search(r"[,;]$", r["text"]) or r["x1"] > right - 15 or len(rows) > 5 and i > len(rows) - 3: return False
    return i > 0 and above > step * 1.25 and rows[i + 1]["y"] - r["y"] > step * .9 and rows[i - 1]["kind"] != "front" or i > 0 and rows[i - 1]["kind"] == "heading" and above < step * 1.5 or i == 0 and len(rows) > 1 and rows[1]["y"] - r["y"] > step * 1.25

def set_off(rows, i, left, step):
    """In a scan small letters alone do not make a quotation: its lines are also set in, or closer together."""
    r = rows[i]
    if r["x0"] > left + 14: return True
    a, b = i, i
    while a and abs(rows[a - 1]["size"] - r["size"]) < .2 and rows[a]["y"] - rows[a - 1]["y"] < step * 1.25: a -= 1
    while b + 1 < len(rows) and abs(rows[b + 1]["size"] - r["size"]) < .2 and rows[b + 1]["y"] - rows[b]["y"] < step * 1.25: b += 1
    return b > a and (rows[b]["y"] - rows[a]["y"]) / (b - a) < step * .94

SMALL_WORDS = set("der die das und in den von zu mit des dem ist im für auf nicht eine ein als auch es an the of and to a is that for as it this with by be on not are".split())

def name_lists(live):
    """Pages at the end of a book that hold hardly anything but names and page numbers."""
    out = []
    for p in sorted(live, reverse=True):
        words = re.findall(r"\w+", " ".join(r["text"] for r in live[p])); n = max(1, len(words))
        if n >= 60 and sum(w.isdigit() for w in words) > .35 * n and sum(w in SMALL_WORDS for w in words) < .12 * n: out.append(p)
        elif out or p < .9 * max(live): break
    return out if len(out) > 1 else []

def classify(pages, edits, imaged=False):
    """Sets row["kind"] and, for notes, row["note"] / row["starts"]. Returns printed page labels."""
    for rows in pages.values():
        cover = any(COVER.search(r["text"]) for r in rows)
        for r in rows:
            if cover: r["kind"], r["why"] = "excluded", "配布元の表紙"
            elif DISTRIBUTOR.search(r["text"]): r["kind"], r["why"] = "excluded", "配布元の文言"
    live = {p: [r for r in rows if "kind" not in r] for p, rows in pages.items()}
    # running titles: the same text (numbers aside) at the edge of several pages
    seen = Counter()
    for rows in live.values():
        for s in {re.sub(r"^# | #$", "", shape(r["text"])) for r in rows[:1] + rows[-1:]}: seen[s] += 1
    running = {s for s, n in seen.items() if n >= 3 and s != "#"}
    labels, usual = {}, {}
    for rows in live.values():
        for r in rows[:1]: usual.setdefault(re.sub(r"^# | #$", "", shape(r["text"])), []).append(r["y"])
    opens = lambda r, s: any(k.fullmatch(r["text"]) for k in (LITERATURE, INDEX, NOTES)) and s in usual and r["y"] > median(usual[s]) + 20  # "BIBLIOGRAPHY" itself, not the running title after it
    for p, rows in live.items():
        for r in rows[:1] + rows[-1:]:
            s = re.sub(r"^# | #$", "", shape(r["text"]))
            number_only = re.fullmatch(r"[\s\-–—]*(\d{1,4})[\s\-–—]*", r["text"])
            near = len(s) > 20 and any(alike(s, x, .9) for x in running) \
                or bool(re.match(r"\d+\s\D|\D+\s\d+$", r["text"])) and len(s) > 9 and any(alike(s, x, .8) for x in running)
            if opens(r, s): continue
            if not (number_only or near or s in running or any(s.startswith(x + ", ") for x in running if len(x) > 8)): continue
            r["kind"], r["why"] = "excluded", "ヘッダー・ページ番号"
            m = number_only or re.match(r"(\d{1,4})\s{1,}\D", r["text"]) or re.search(r"\D\s(\d{1,4})$", r["text"])
            span = re.search(r"\bS\.\s*(\d+)\s*[–-]\s*\d+", r["text"])
            if span: labels.setdefault(p, (span[1], "頁の範囲の表記から", dict(y=r["y"], edge=None)))
            elif m and not re.search(r"\d+/\d+$", r["text"]): labels[p] = (m[1], "印刷された番号", dict(y=r["y"], edge=-1 if r is rows[-1] else 0))
        live[p] = [r for r in rows if "kind" not in r]

    pages_read = sum(bool(rows) for rows in live.values()); front = roman_pages(live, labels)
    missed_heads(live, [rows[0]["y"] for p, rows in pages.items() if rows and rows[0].get("why") == "ヘッダー・ページ番号" and capitals(rows[0]["text"])], pages_read)
    misread_page_numbers(live, labels)
    small_prints(live, labels)
    scan = even_out(live, imaged)
    if scan: figures(live)
    bracket = bool(scan and closing_feet(live))
    closing = bracket or bool((scan or endnotes(live)[0]) and plain_feet(live))
    step = line_step(live) if scan else 0
    sizes = Counter()
    for rows in live.values():
        for r in rows: sizes[r["size"]] += len(r["chars"])
    if not sizes: return labels, 0, None
    body = sizes.most_common(1)[0][0]
    forced = rows_forced(pages, edits)
    try: gaps = 0 if scan else line_step({p: [r for r in rows if abs(r["size"] - body) < .3] for p, rows in live.items()})  # usual distance of the lines
    except IndexError: gaps = 0  # hardly any whole line
    titled, back = False, False  # back: abstract, author's address
    begun = abstract = False
    expected, literature, started, ended = 1, False, False, False  # ended: past the bibliography
    order = sorted(live); after = {p: live[q] for p, q in zip(order, order[1:])}
    for p, rows in live.items():
        # notes: the first small row that carries the next note number, down to the foot of the page
        first, listed = None, literature
        for i, r in enumerate(rows if not closing else []):
            above = rows[i - 1] if i else None
            if lists_books(rows, i, body, scan, after.get(p, ())): listed = True
            elif r["bold"] or r["size"] > body + 0.3 or BACK.match(r["text"]): listed = False
            if forced.get(id(r), "note") != "note": continue
            # the second line of a book in the bibliography ("of California", "12 (3), 4") is no note
            if listed and id(r) not in forced and not (above and r["size"] < above["size"] - 0.4) and not (re.match(r"\d{1,3}\s+\S", r["text"]) and refers(rows[:i], int(r["text"].split()[0]))): continue
            m = re.match(r"(\d{1,3})\s+\S", r["text"])
            ahead = m and scan and expected < int(m[1]) < expected + 30 and \
                any(re.match(str(int(m[1]) + k) + r"\s+\S", x["text"]) for x in rows[i + 1:] for k in (1, 2))  # numbers went unread before
            ahead = ahead or m and refers(rows[:i], int(m[1]))
            if not m and i and r["size"] < body - 0.4 and all(x["size"] < body - 0.4 for x in rows[i:]) \
                    and re.match(r"\S{1,2}\s+\S", r["text"]) and not (scan and (re.match(r"\d\.\s", r["text"]) or (w := r["text"].split()[0]).lower() in SMALL_WORDS | GLUED or w in FUNCTION)) and not re.match(r"(\d{1,3})\s+\S", rows[i + 1]["text"] if i + 1 < len(rows) else "") \
                    and (refers(rows[:i], expected) or refers(rows[:i], 1)):
                if not refers(rows[:i], expected): expected = 1  # numbering starts again with a chapter
                first = i; r["unread"] = True; break
            if (r["size"] < body - 0.4 or r["chars"][0][3]) and m and (ahead or int(m[1]) in (expected, expected + 1, expected + 2, 1)) \
                    and all(x["size"] < body - 0.4 for x in rows[i:] if id(x) not in forced):
                first = i; break
        number = lambda r: int((re.match(r"(\d{1,3})\s+\S", r["text"]) or [0, 0])[1])
        hang = median([r["x0"] for r in rows[first:] if number(r)] or [0]) if scan and first is not None else None  # where note numbers stand
        if scan and rows:
            main = [r for r in rows if not r.get("foot") and not r.get("figure")]
            left, right = layout(main or rows)
        for i, r in enumerate(rows):
            f = forced.get(id(r))
            if closing and (f == "note" or f is None and r.get("foot")):
                r["kind"], r["starts"] = "note", "closing" in r or "added" in r
                if "added" in r: r["note"] = r["added"]
                elif r["starts"]: r["note"] = expected = r["closing"]; begun = True
                else:
                    r["note"] = expected if begun else None  # the start of this note was moved elsewhere by hand
                    # the next number on the page says which note this is
                    if i and rows[i - 1]["kind"] != "note" and not (begun and next((x["closing"] for x in rows[i:] if "closing" in x), None) == expected + 1): r["doubt"].append("前ページの注の続きと見た")
                continue
            if f is None and r.get("head"):
                r["kind"] = "heading"; literature = False; continue
            if f is None and r.get("figure"):
                r["kind"] = "figure"; r["doubt"].append("表や図の中の文字と見た"); continue
            if f is None and r.get("caption"):
                r["kind"] = "quote"; continue
            if f == "note" or f is None and first is not None and i >= first:
                m = re.match(r"(\d{1,3})\s+\S", r["text"])
                n = int(m[1]) if m else None
                r["kind"] = "note"
                r["starts"] = n is not None and (n == expected or (i == first) or (f == "note") or n in (expected + 1, expected + 2)
                                                 and r["x0"] <= rows[first]["x0"] + 2 if first is not None else n is not None)
                if r.get("unread") or not r["starts"] and hang is not None and r["x0"] < hang + 4 and f is None \
                        and next((number(x) for x in rows[i + 1:] if number(x) >= expected), 0) == expected + 1:
                    r["starts"], n = True, expected  # hangs out like a number, but the number is unreadable
                    r["doubt"].append(f"注番号が読めない（並びから{n}と見た）")
                if r["starts"]:
                    if n != expected: r["doubt"].append(f"注番号が続いていない（{expected}の次に{n}）" if n != 1 else "注番号が1から始まり直している")
                    r["note"] = n; expected = n + 1
                else: r["note"] = expected - 1 if expected > 1 else None
                continue
            small, big = r["size"] < body - 0.4, r["size"] > (body * 1.1 if scan else body + 0.3)
            if literature and BACK.match(r["text"]): literature = False
            if scan and p == min(live) and small and ABSTRACT.match(r["text"]): abstract = True
            elif not small: abstract = False
            if f:
                r["kind"] = f; started |= f == "body"
                if f == "heading": literature = bool(LITERATURE.fullmatch(r["text"])); ended |= literature
            elif ended and big and INDEX.fullmatch(r["text"]): r["kind"], literature = "heading", True  # listed, not translated
            elif lists_books(rows, i, body, scan, after.get(p, ())): r["kind"], literature, ended = "heading", True, True
            elif scan and i and rows[i - 1]["kind"] == "heading" and not started and re.match(r"(Von|By|Par)\s+[A-ZÄÖÜ]", r["text"]): r["kind"] = "front"
            elif scan and i and r["x0"] > left + 25 and (rows[i - 1].get("epigraph") or rows[i - 1]["kind"] == "heading" and r["text"][0] in OPEN):
                r["kind"], r["epigraph"] = "quote", True
                if not rows[i - 1].get("epigraph"): r["doubt"].append("見出しの下の題辞と見た")
            elif scan and i and not started and rows[i - 1]["kind"] == "heading" and r["x0"] > left + .35 * (right - left) and not NAME.fullmatch(r["text"]) and not re.match(r"(?:\d+|[IVX]+)\.?\s", r["text"]) and any(x["x0"] < left + 4 for x in rows[i + 1:i + 7]):
                r["kind"], r["epigraph"] = "quote", True; r["doubt"].append("見出しの下の題辞と見た")
            elif scan and not started and not titled and p == min(live) and any(x["size"] > body * 1.1 for x in rows[i + 1:i + 4]) and NAME.fullmatch(r["text"]):
                r["kind"] = "front"; r["doubt"].append("題の上の名前を著者名と見た")
            elif scan and not literature and (r.get("block") or (n := heading_block(rows, i, left, step))):
                if not r.get("block"):
                    mark = [i]
                    for x in rows[i:i + n]: x["block"] = mark
                r["kind"] = "heading"; titled = True
            elif scan and heading_line(rows, i, left, right, step):
                r["kind"] = "heading"; literature = False; titled = True
                if not re.match(r"(\d+|[IVX]+)\.?\s", r["text"]): r["doubt"].append("前後が空いた短い行を見出しと見た")
            elif scan and re.match(r"§+\s?\d{0,2}\s?\d{1,2}[.,;]\s", r["text"]) and i + 1 < len(rows) and r["x0"] > left + 8 and r["x1"] < right - 8 and (not i or r["y"] - rows[i - 1]["y"] > step * 1.3) \
                    or scan and i and rows[i - 1].get("section") and r["y"] - rows[i - 1]["y"] < step * 1.15:
                r["kind"], r["section"] = "heading", True; literature = False; titled = True
            elif scan and not started and i and rows[i - 1]["kind"] == "heading" and not re.search(r"[:–-]$", rows[i - 1]["text"]) and rows[i - 1]["size"] > r["size"] * 1.15 \
                    and NAME.fullmatch(r["text"]):
                r["kind"] = "front"; r["doubt"].append("題の下の名前を著者名と見た")
            elif (big or r["bold"] and (not scan or trusted_bold(rows, i, right, step))) and len(r["text"]) < 160: r["kind"] = "heading"; literature = False; titled = True
            elif scan and r["alone"]:
                r["kind"] = "heading" if titled or started or i == 0 and p == min(live) and re.match(r"(?:\d{1,2}|[IVX]{1,4}|[a-z$§])\.\s+[A-ZÄÖÜ]", r["text"]) and not NAME.fullmatch(r["text"]) else "front"
                if r["kind"] == "front": r["doubt"].append("題か著者名か分からない")
                elif not started: titled = True
                back = titled and bool(BACK.fullmatch(r["text"].strip(" :")))
                if titled and not re.match(r"(\d+|[IVX]+)\.(?:\s|$)", r["text"]): r["doubt"].append("前後から離れた短い行を見出しと見た")
            elif back or abstract: r["kind"] = "front"
            elif not scan and started and gaps and (how := set_apart(rows, i, body, gaps)):
                r["kind"], r["apart"] = "heading", how; literature = False
                if how == "slanted": r["doubt"].append("斜体の離れた行を見出しと見た")
            elif literature: r["kind"] = "literature"
            elif small and ended or not started and (small or r["italic"]): r["kind"] = "front"
            elif small and scan and not set_off(rows, i, left, step): r["kind"] = "body"; started = True
            elif small:
                if not closing and expected > 1 and i and rows[i - 1]["kind"] in ("body", "note") and all(x["size"] < body - 0.4 for x in rows[i:]):
                    r["kind"], r["note"], r["starts"] = "note", expected - 1, False
                    if rows[i - 1]["kind"] == "body": r["doubt"].append("前ページの注の続きと見た")
                else: r["kind"] = "quote"; r["doubt"].append("小さい字の段落を引用と見た")
            else: r["kind"] = "body"; started = True
    lists = name_lists(live)
    for p in lists:
        first = next((r for r in live[p] if r["kind"] not in ("excluded", "heading")), None)
        for r in live[p]:
            if id(r) not in forced and r["kind"] not in ("excluded", "heading"): r["kind"], r["doubt"] = "literature", ["名前や語の索引と見た"] if r is first and p - 1 not in lists else []
    for p, rows in live.items():  # several lines in a row set in from the margin
        main = [r for r in rows if r["kind"] == "body"]
        if len(main) < 4: continue
        left, k = layout(rows if not scan else [r for r in rows if not r.get("foot")] or rows)[0], 0
        while k < len(main):
            n = k
            while n < len(main) and main[n]["x0"] > left + 7 and abs(main[n]["x0"] - main[k]["x0"]) < 3 and id(main[n]) not in forced: n += 1
            head = main[k - 1] if scan and k and n > k else None
            if head and re.match(r"[\dlIO]{1,3}[.)]\s", head["text"]) and abs(head["x0"] - left) < 5 and len(head["text"]) > 40 and not head["text"].endswith(":") \
                    and main[k]["y"] - head["y"] < step * 1.4:  # "1. ..." with its further lines set in
                for r in main[k:n]: r["hung"] = r["y"] - head["y"] < step * 1.4 * (main.index(r) - k + 1)
            elif n - k >= 3 and main[n - 1]["y"] - main[k]["y"] < 20 * (n - k):
                for r in main[k:n]: r["kind"] = "quote"
                main[k]["doubt"].append("字下げの続く行を引用と見た")
            k = max(n, k + 1)
    numbers = [int(v[0]) - p for p, v in labels.items()]
    if numbers:
        off = Counter(numbers).most_common(1)[0][0]
        fits = sorted(p for p, (n, _) in labels.items() if int(n) - p == off)
        for p, (n, how) in labels.items():
            if int(n) - p == off: continue
            k = bisect.bisect(fits, p)  # "9" between 128 and 130
            if k and k < len(fits) and fits[k] - fits[k - 1] < 8 and len(fits) > .8 * len(labels): labels[p] = (str(p + off), "前後の頁から数えた")
            else: labels[p] = (n, how + "（前後の頁と合わない）")
    known = sorted(p for p in labels if labels[p][0].isdigit())
    for a, b in zip(known, known[1:]):  # pages between two numbered ones
        if b - a > 1 and int(labels[b][0]) - int(labels[a][0]) == b - a:
            for p in range(a + 1, b): labels.setdefault(p, (str(int(labels[a][0]) + p - a), "前後の頁から数えた"))
    for p, v in front.items(): labels.setdefault(p, v)
    for e in edits:
        if e["op"] == "label": labels[e["page"]] = (e["label"], "手で直した")
    return labels, body, ")" if bracket else "n" if closing else None

NAME = re.compile(r"(?:[A-ZÄÖÜ][^\W\d_]+|[A-Z]\.|von|van|de)(?:[ -](?:[A-ZÄÖÜ][^\W\d_]+|[A-Z]\.|von|van|de)){1,3}")

def misread_page_numbers(live, labels):
    """"lJO" for 130: a scrap standing where the other pages have their number."""
    spots = {k: [r["y"] for p, rows in labels.items() for r in [labels[p][2]] if r["edge"] == k] for k in (0, -1)}
    away = Counter(int(v[0]) - p for p, v in labels.items()).most_common(1)
    if away and away[0][1] > 2:  # a running title used on one or two pages only, but with the page number that belongs here
        for p, rows in live.items():
            if p in labels or len(rows) < 2: continue
            m = re.match(r"(\d{1,4})\s+[^\W\d]", rows[0]["text"]) or re.search(r"[^\W\d]\s+(\d{1,4})$", rows[0]["text"])
            if m and int(m[1]) == p + away[0][0]:
                r = rows.pop(0); r["kind"], r["why"] = "excluded", "ヘッダー・ページ番号"; labels[p] = (m[1], "印刷された番号", dict(y=r["y"], edge=0))
    for k, ys in spots.items():
        if len(ys) < max(3, len(live) / 4): continue
        for p, rows in live.items():
            while k and p not in labels and len(rows) > 2 and len(rows[-1]["text"]) < 3 and rows[-1]["y"] > median(ys) + 8:  # a speck below the page number
                r = rows.pop(); r["kind"], r["why"] = "excluded", "紙面の端の汚れ"
            if p in labels or len(rows) < 2 or len(rows[k]["text"].replace(" ", "")) > 5 or abs(rows[k]["y"] - median(ys)) > 8: continue
            r = rows.pop(k); r["kind"], r["why"] = "excluded", "読み違えられたページ番号らしい"
            if away and away[0][1] > 2: labels[p] = (str(p + away[0][0]), "前後の頁から数えた")
    for p, v in labels.items(): labels[p] = v[:2]

def rows_forced(pages, edits):
    out = {}
    for e in edits:
        if e["op"] != "kind": continue
        hit = False
        for a in e["rows"]:
            r = min((r for r in pages.get(a["page"], [])), key=lambda r: abs(r["y"] - a["y"]) + abs(r["x0"] + r.get("lean", 0) - a["x"]) / 10, default=None)
            if r and abs(r["y"] - a["y"]) < 2:
                hit = True
                r.pop("why", None); out[id(r)] = e["kind"]
                if e["kind"] == "excluded": r["why"] = "手で削除した"
        e["lost"] = not hit
    return out


# ---------- 3. paragraphs ----------

def anchor(c): return dict(page=c[4], x=round(c[1], 1), y=round(c[5], 1))

def find_edit(edits, ops, c):
    """Latest correction of this family placed on this character."""
    hit = None
    for e in edits:
        if e["op"] in ops and e["page"] == c[4] and abs(e["y"] - c[5]) < 2 and abs(e["x"] - c[1]) < 1.5:
            e["lost"] = False; hit = e["op"]
    return hit

def find_row_edit(edits, ops, r):
    hit = None
    for e in edits:
        if e["op"] in ops and e["page"] == r["page"] and abs(e["y"] - r["y"]) < 2 and r["x0"] - 2 <= e["x"] - r.get("lean", 0) <= r["x1"] + 2:
            e["lost"] = False; hit = e["op"]
    return hit

def short_line(tail, rows):
    room = max(x["x1"] for x in rows) - tail["x1"]
    return room > 90 or room > 40 and bool(re.search(r"[.!?:)][»«”“’\d]*$", tail["text"]))

def book_lists(pages):
    """How each list at the end is set, by id of its rows: "hung" if the further lines of an entry are set in, "flush" if all lines
    of a bibliography begin at the same place, "lines" if it is an index, where every line at the edge is an entry"""
    lists, how = [], {}
    for p, rows in pages.items():
        for r in rows:
            if r["kind"] == "heading" or not lists: lists.append({})
            if r["kind"] == "literature": lists[-1].setdefault(p, []).append(r)
    for v in lists:
        rows = [r for x in v.values() for r in x]; inner = 0
        for x in v.values(): low = min(r["x0"] for r in x); inner += sum(r["x0"] > low + 4 for r in x)
        books = sum(bool(ENTRY.match(r["text"])) for r in rows) >= .15 * len(rows)
        for r in rows: how[id(r)] = "hung" if inner > .08 * len(rows) else "flush" if books else "lines"
    return how

def paragraphs(pages, edits, scan=False):
    """scan: the height of a line says little there, the distance of the lines tells where a gap is"""
    paras, margins = [], {}
    try: step = line_step({p: [r for r in rows if r["kind"] == "body"] for p, rows in pages.items()}) if scan else 0
    except IndexError: step = 0
    lists = book_lists(pages)
    for p, rows in pages.items():
        main = [r for r in rows if r["kind"] == "body"]; margins[p] = margin(main) if main else None
    # papers without indented first lines: a paragraph ends where its last line stops short
    flush = indented = 0; right = {}
    said = lambda r: "".join(c[0] for c in r["chars"] if not c[3] or c[3] == "stray").rstrip()  # without the note number
    ends = lambda t: re.search(r"[.!?:…][«»”“’)\]\d]*$", t)
    for p, rows in pages.items():
        main = [r for r in rows if r["kind"] == "body"]
        if not main: continue
        right[p] = layout(main)[1]
        for a, b in zip(main, main[1:]):
            if a["x1"] < right[p] - 12 and ends(said(a)): flush += b["x0"] < margins[p] + 4; indented += b["x0"] >= margins[p] + 4
    unindented = flush > 3 and flush > 2 * indented
    whole = None  # latest paragraph of running text
    last = {}  # latest paragraph of the main text / of the notes
    for p, rows in pages.items():
        prev = None
        for r in rows:
            kind = r["kind"]
            if kind == "excluded": continue
            stream = kind if kind in ("note", "figure") else "main"
            q = last.get(stream)
            if kind == "body" and q and q["kind"] != "body" and whole and q["rows"][0]["page"] == whole["rows"][-1]["page"] == p - 1 \
                    and r["text"][:1].islower() and not ends(said(whole["rows"][-1])): q = last[stream] = whole  # an imprint stood below the text
            if kind == "body" and q and q["kind"] != "body" and whole and whole["rows"][-1]["page"] == p - 1 and not ends(said(whole["rows"][-1])) \
                    and any(x["kind"] == "figure" and x["y"] < r["y"] for x in rows) and all(x["kind"] == "figure" or x.get("caption") for x in rows if x["kind"] != "excluded" and x["y"] < r["y"]): q = last[stream] = whole  # a table on top of the page
            tail = q["rows"][-1] if q else None
            new, doubt = True, list(r["doubt"])
            height = r["y1"] - r["y0"]
            if kind == "note": new = r["starts"] or q is None or bool(r.get("more"))
            elif kind == "figure": new = q is None or tail["page"] != p
            elif r.get("epigraph") and tail and tail.get("epigraph"): new = bool(re.search(r"[" + re.escape(CLOSE) + r"]\d*\)?$", tail["text"])) or r["x0"] > tail["x0"] + 25 and r["text"][:1].isupper()
            elif q and tail["kind"] == kind:
                same_page = tail["page"] == p
                gap = r["y"] - tail["y"] if same_page else 0
                if kind in ("body", "quote"):
                    base = margins[p] if kind == "body" and margins[p] is not None else min(x["x0"] for x in q["rows"])
                    new = r["x0"] - base > 4 or gap > max(height * 1.7, step * 1.4) or bool(step) and kind == "body" and gap > step * 1.4 and bool(ends(said(tail)))
                    if unindented and kind == "body" and same_page and tail["x1"] < right[p] - 12 and ends(said(tail)): new = True
                    if any(x["kind"] == "figure" and tail["page"] == p and tail["y"] < x["y"] < r["y"] for x in rows) and not re.search(r"[.!?:]\S{0,4}$", tail["text"]): new = False  # runs on around a table
                    if not same_page and not new and re.search(r"[.!?][«”“’)\d\s]*$", tail["text"]) and tail["x1"] < max(x["x1"] for x in q["rows"]) - 12:
                        new = True; doubt.append("ページの変わり目で、前の段落の続きか分からない")
                    if r.get("caption") and tail.get("caption") and same_page: new = False
                    if r.get("hung"): new = False
                elif kind == "front":  # an abstract runs on, an address or a list of names does not
                    new = not same_page or gap > max(height * 1.6, step * 1.2) or abs(r["size"] - tail["size"]) > 0.3 or bool(BACK.match(r["text"])) or "@" in r["text"] \
                          or short_line(tail, rows) and not r["text"][:1].islower() and not tail["text"].endswith("-")
                elif kind == "heading" and r.get("block") and r["block"] is tail.get("block"): new = False
                elif kind == "heading": new = not same_page or gap > height * 1.7 or abs(r["size"] - tail["size"]) > 0.3 or r.get("apart") != tail.get("apart") or bool(re.match(r"(?:[a-h]|[IVX]+)[.)]\s+[A-ZÄÖÜ„»“]", r["text"]))
                elif kind == "literature":
                    if lists[id(r)] != "flush" or not step:
                        low = min(x["x0"] for x in rows if x["kind"] == kind); inner = [x["x0"] - low for x in rows if x["kind"] == kind and x["x0"] > low + 4]
                        new = r["x0"] <= low + (max(3, min(7, median(inner) / 2)) if step and inner else 3)
                    else: new = gap > height * 1.7 or bool(ENTRY.match(r["text"]) and (ends(tail["text"]) or short_line(tail, rows)))
            e = find_row_edit(edits, ("pjoin", "psplit"), r)
            if e: new, doubt = e == "psplit" or q is None, []
            if new:
                if kind == "body" and q and q["kind"] == "body" and not re.search(r"[.!?:…][«»”“’)\]\d\s]*$|[.!?:…]\S{0,5}\)$|\S\d{1,3}\)\s?\.$|\S\)\.$", tail["text"]) and not e:
                    doubt.append("前の段落が文の途中で終わっている")
                q = dict(kind=kind, rows=[], doubt=[], note=r.get("note")); paras.append(q); last[stream] = q
            q["rows"].append(r); q["doubt"] += doubt
            if kind == "body": whole = q
    return paras

def row_char(r, i):
    c = r["chars"][i]
    return (c[0], c[1], c[2], c[3], r["page"], r["y"])


# ---------- 4. text, line ends, note numbers ----------

PREFIX = set("ver er be ge zer ent emp miß un ein auf aus ab an vor zu zusammen durch um über unter nach her hin wieder zurück ange aufge ausge einge abge vorge zuge".split())
APART = set("self non half well ill cross counter ex co semi pre pan sub".split())  # often written with a hyphen

OWN = Counter()  # the words of the paper being read, as they stand within its lines
def own_words(pages):
    """Counted in the letters as the PDF has them, so that no correction changes how a word elsewhere is joined. What a line end cuts off counts for nothing."""
    out, cut = Counter(), False
    for rows in pages.values():
        for r in rows:
            t = r["text"].rstrip(); W = re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", t); now = t[-1:] in ("-", "\u00ad", "¬")
            out.update(w.lower() for w in W[bool(cut):len(W) - now]); cut = now
    return out

def join_word(a, b, before):
    """How "a-" + "b" at a line end is written: (keep the hyphen?, doubtful?)"""
    n = often
    if b.lower() in KEEP_HYPHEN: return True, False
    if not b[:1].islower(): return True, False
    if OWN[(a + b).lower()] > OWN[f"{a}-{b}".lower()]: return False, False  # undivided elsewhere in this paper: "con-scientia"
    if before == "-": return not n(a + b), not n(a + b)  # "Bottom-Up-Pro-gramm"
    if a[:1].isupper() and not a.endswith("isch") or a.lower() in ("neo", "post", "anti", "inter", "supra", "trans", "pseudo", "quasi"):
        return False, bool(WORDS) and not n(a + b) and a.lower() in APART  # a hyphenated noun would go on with a capital: "Alternativ-Lösungen"
    if not n(a + b) and (a in PREFIX or b in ("lichen", "liche", "licher", "liches", "lichem", "schen", "sche", "scher", "sches", "schem", "ten", "sten", "tigen", "tige", "tim")): return False, False  # "aufgestell-ten"
    # "voluntaristisch-romantische". The word list also holds wrongly joined forms from the papers, so rare ones count for nothing.
    if n(a + b) <= 3 and re.search(r"(isch|lich|ig|iv|al|ell|ös|ic|ive|ical)$", a) and re.search(r"(e|en|er|es|em|al|ic|ive)$", b) \
            and n(b) >= 5: return True, True
    if n(a + b): return False, False
    if n(a) >= 5 and n(b) >= 5: return True, True
    # a whole word may stand before a hyphen, a piece of one cannot: "unvergäng-liches"
    two = n(a) >= 5 and len(a) > 4 and len(b) > 5 and re.search(r"(?:isch|lich|ig|iv|al|ell|ös|ic|ive|ical)$", a)
    return False, bool(WORDS) and (a.lower() in APART or bool(two))

def unspaced(cs):
    """Names set with spaces between the letters: "D e r r i d a" -> "Derrida"."""
    t, drop = "".join(c[0] for c in cs), set()
    for m in re.finditer(r"(?<![^\s(])(?:[^\W\d_]|-)(?: ?- ?(?=[^\W\d_](?:\s|$))| [^\W\d_](?![^\s:;,.)-])){2,}(?: -$)?", t):
        if sum(c.isalpha() for c in m[0]) > 2: drop |= {i for i in range(m.start(), m.end()) if t[i] == " "}
    return [c for i, c in enumerate(cs) if i not in drop]

def other_spelling(w, i):
    """The letter at i may be no slip but an older spelling or Latin: "Thatsache", "Anmerckungen", "schrifft", "personis" """
    a, c, b = w[i - 1].lower(), w[i], w[i + 1]
    return c == "h" and a == "t" or c == "c" and b == "k" or c == a and c in "fnlst" or c == "a" and b == "e" or c == "t" and b == "z" \
        or i >= len(w) - 3 and bool(re.search(r"(?:[iu]s|es|os|as|um|[ao]e|[aeiou]m|[aeiou]ns|[aeiu]t|ur|ii|io)$", w))

GLUED = set("im in zu auf an am vom von zum zur bei mit aus um der die das den dem des und of to the and for by at on is as or an a".split())
def capital_inside(w):
    """A small word with capitals in its midst, as a scan may give it: "deSire", "preCisely" -> the word in small letters, if it is a word; else "".
    Signs ("pU", "xDx"), names ("McDowell") and what ends in a capital ("aaO", "godS") are left alone; so are two words without their space ("imStande")."""
    if not re.fullmatch(r"[a-zß-öø-ÿ][^\W\d_]*[A-ZÄÖÜ][^\W\d_]*[a-zß-öø-ÿ]", w) or len(w) < 4 or re.search(r"In(?:nen)?$", w): return ""
    n = often; k = next(i for i, c in enumerate(w) if c.isupper())
    if w[:k] in GLUED and len(w) - k > 3 and n(w[k:]) > 2 or w.lower() in ("differance", "différance"): return ""
    return w.lower() if n(w) >= (100 if len(w) < 6 else 5) else ""

def misread(t):
    """Signs of recognition errors that no layout rule can repair."""
    out, n = [], often
    for w in dict.fromkeys(re.findall(r"[^\W\d_]{2,}", t)):
        kinds = {"g" if "GREEK" in unicodedata.name(c, "") else "l" for c in w}
        if len(kinds) > 1: out.append(f"別の文字が混じった語「{w}」"); continue
        if alt := capital_inside(w): out.append(f"「{w}」は「{alt}」の読み違いらしい"); continue
        if WORDS and "di" in w:
            alt = w.replace("di", "ch")
            if n(alt) > 20 * max(1, n(w)): out.append(f"「{w}」は「{alt}」の読み違いらしい")
        if WORDS and "m" in w:
            alt = max((w[:i] + "rn" + w[i + 1:] for i, c in enumerate(w) if c == "m" and i), key=n, default="")
            if len(w) > 3 and n(alt) > 20 * max(1, n(w)): out.append(f"「{w}」は「{alt}」の読み違いらしい")
        if WORDS and "c" in w[1:]:  # "darstcllt"
            alt = max((w[:i] + "e" + w[i + 1:] for i, c in enumerate(w) if c == "c" and i), key=n)
            if len(w) > 3 and n(alt) > 20 * max(1, n(w)): out.append(f"「{w}」は「{alt}」の読み違いらしい")
        if WORDS and len(w) > 5:  # a letter too many: "Prazxis", "Bibliocthek"
            alt = max((w[:i] + w[i + 1:] for i in range(1, len(w) - 1) if not other_spelling(w, i)), default="", key=n)
            if n(alt) >= max(20, 200 * n(w)): out.append(f"「{w}」は「{alt}」の読み違いらしい")
    for m in re.finditer(r"(?<![^\W_])(?:\d+[iIloOJS]|[lJO]\d+)(?![^\W_])|\([\dIlo]*(?:[Ilo][\dIlo]|\d[Ilo])[\dIlo]*\)|\w-?!(?=[^\W\d_])", t): out.append(f"「{m[0]}」は数字か文字の読み違いらしい")
    for m in re.finditer(r"(?<![\w./])(?!www)[^\W\d_]+(?:-[^\W\d_]+)?\.[a-zäöüß]{3,}(?![\w./])", t): out.append(f"「{m[0]}」は文字の読み違いらしい")  # "b.etßjli"
    if len(re.findall(r"(?<!\S)[^\W\d_](?=\s|$)", t)) >= 4: out.append("字間の空いた語が残っているらしい")
    if re.search(r"[^\s.,;:!?…][”“\"'’«] [„»\"][A-ZÄÖÜ]", t): out.append("引用符が続く所で、文末の点が抜けているかもしれない")
    if re.search(r"[■♦●¬^~£ı]|(?<=\w)\*(?=\w)|[?!][.,](?![\w.])|(?<=[^\W\d_«]) ?[>®©°%](?=[\s.,;]|$)|\ba\. ?\d+a?\. ?O\b", t): out.append("読み違いらしい記号がある")
    return out

def text_of(par, edits=()):
    """chars: (char, x0, x1, sup, page, y), note marks: [position in text, number, char]"""
    out, marks, doubt, hyphens = [], [], [], []
    for k, r in enumerate(par["rows"]):
        cs = [row_char(r, i) for i in range(len(r["chars"]))]
        if par["kind"] == "note" and "lead" in r and "closing" not in r and "added" not in r and "more" not in r and not out: cs = cs[r["lead"]:]
        elif par["kind"] == "note" and r.get("starts"):
            m = re.match(r"\d+\s+", r["text"]); cs = cs[r["lead"]:] if "closing" in r or "added" in r else cs[m.end():] if m else cs
        cs = unspaced(cs)
        if out:
            text = "".join(c[0] for c in out[-200:])  # only its end counts; a paragraph may run over many pages
            m = re.search(r"([^\W\d_]+)[-\u00ad¬]$", text)
            nxt = re.match(r"[^\W\d_]+", "".join(c[0] for c in cs))
            if m and nxt:
                soft = text[-1] != "-"
                keep, unsure = (False, False) if soft else join_word(m[1], nxt[0], text[m.start() - 1:m.start()])
                e = find_edit(edits, ("hkeep", "hdrop"), out[-1])
                if e: keep, unsure = e == "hkeep", False
                if unsure or e: hyphens.append((len(out) - 2, dict(anchor(out[-1]), keep=keep, word=m[1] + "-" + nxt[0])))
                if not keep: out.pop()
                if unsure: doubt.append((len(out), f"行末の語のつなぎ方：{m[1]}{'-' if keep else ''}{nxt[0]}"))
            elif re.search(r"\S[-–/]$", text): pass  # "1919–" + "1945"
            else: out.append((" ",) + (out[-1][2], out[-1][2], False) + out[-1][4:])
        i = 0
        while i < len(cs):
            if isinstance(cs[i][3], tuple):
                mark = cs[i][3]; j = i
                while j < len(cs) and cs[j][3] == mark: j += 1
                if mark[2]: doubt.append((max(0, len(out) - 1), mark[2]))
                if mark[0] == "mark" and out and out[-1][0] == " " and j < len(cs) and cs[j][0] in ".,;:": out.pop()
                if mark[0] == "mark" or cs[j - 1][0] == ")": marks.append([len(out), mark[1], cs[i]])
                i = j
            elif cs[i][3]:
                j = i
                while j < len(cs) and cs[j][3]: j += 1
                word = "".join(c[0] for c in cs[i:j]).strip()
                if cs[i][3] == "loose": doubt.append((len(out) - 1, f"離れた数字{word}を注番号と見た"))
                if cs[i][3] == "stray":
                    doubt.append((max(0, len(out) - 1), f"注番号らしい数字{word}に合う注がない")); out += cs[i:j]
                elif re.fullmatch(r"\d{1,3}", word): marks.append([len(out), int(word), cs[i]])
                elif re.fullmatch(r"\d{1,3}(?:\s*[,;]\s*\d{1,3})+", word): marks += [[len(out), int(x), cs[i]] for x in re.findall(r"\d+", word)]
                else: out += cs[i:j]
                i = j
            else:
                if not (cs[i][0] == " " and (not out or out[-1][0] == " ")): out.append(cs[i])
                i += 1
    return out, marks, doubt, hyphens


# ---------- 5. sentences ----------

TITLE = "書名の中の点と見て、区切らなかった"

INDEX = re.compile(r"\s*(Index|(?:Personen|Sach|Namen)?register|(?:Name|Subject) index)\s*", re.I)

def in_title(t, a, end, start):
    """In a note: does this full stop belong to a title? Returns None, or (sure?)"""
    before, after = t[a:end], t[start:]
    if re.match(r"(?:Vgl|Siehe|Cf|See)\b", after) and re.search(r"[a-zäöüß]{4}\.$", before): return None
    if before.count("»") > before.count("«"):  # »Title. Subtitle« - a quoted sentence has its full stop inside
        close = after.find("«")
        if 0 < close < 160 and after[close - 1] not in ".!?…" and re.match(r",? ?(?:in\b|\(|,)", after[close + 1:]): return True
    if len(before) < 70 and re.match(r"[^.;]{3,80}, (?:aaO|a\.\s*a\.\s*O|ebd)\.", after): return True  # short title, "aaO."
    part = re.split(r";|\b[Vv]gl\.|\b[Ss]iehe\b", before)[-1]
    if ("," in part or re.match(r"[^,.]*(?:[A-Z]\. ?)+[^,.:]*: ", part)) and not re.search(r"\b(?:1[5-9]|20)[\dSOoIlz]{2}\b|\bS\.\s*\d", part) \
            and re.match(r"[^;]{3,200}?, (?:[A-ZÄÖÜ][\w./-]+ ?){1,3}(?:a\. ?M\. ?|am Main |u\. ?a\. ?)?(?:(?:1[5-9]|20)[\dSOoIlz]{2}\b|, S\. ?\d)", after): return False
    return None

def cuts(t, note=False):
    """[(end, start of next, reason for doubt or None)]; start None: not cut, but doubtful"""
    found, last = [], 0
    shut = "[" + re.escape(CLOSE) + "]"  # a page number may follow the quotation: "God.«(110) Aber"
    for m in re.finditer(rf"[.!?…](?:{shut}+\s?\(\s?(?:S\.\s?|p\.\s?)?[\dIlo]{{1,3}}(?:\s?ff?\.?)?\)|{shut}*)(?=\s)", t):
        end = m.end(); nxt = re.match(r"\s+((?:[–—] )?\S+)", t[end:])  # "wurde. – Wie stellt sich"
        if not nxt: continue
        word, start = nxt[1], end + nxt.start(1)
        core = word.lstrip(OPEN + "…–— ")
        slip = re.match(r"l[bcdfgkmnprst][a-z]", core)  # "lnstead"
        if not (core[:1].isupper() or slip or core[:1].isdigit() or word.startswith("[…]")): continue
        if t[m.start()] == "…" and t[max(0, m.start() - 1):m.start()] == "[": continue  # "[…]"
        doubt = "「I」が「l」と読み違えられているらしい" if slip else None
        if re.search(r"(?:\. ?\.|…) ?$", t[max(0, m.start() - 9):m.start()]) or t[m.start()] == "…":  # "the Platonic way ... Our efforts": left out inside a quotation, or an end?
            marks = re.findall(r"[»«„“”]", t[last:end])
            if marks and (marks[-1] in "»„" or marks[-1] == "“" and "„" not in t): found.append((end, None, "引用の中の省略記号の後で、区切らなかった")); continue
            if re.sub(r"\W", "", core) not in FUNCTION: doubt = doubt or "省略記号を文末と見た"
        if note and re.match(r"\((?:1[5-9]|20)\d\d\)", t[start:]): continue  # "Is Truth a Goal of Enquiry? (1996)"
        if t[m.start()] == ".":
            before = t[:m.start()]; tail = before[-200:]  # for all that is asked about its end
            if note and re.match(r"S\. ?\d", t[start:]): continue  # a page number belongs to what comes before
            group = re.match(r"\([^()]*(?:\([^()]*\)[^()]*)*\)\s?[;,]", t[start:])  # "S. 3 ff. (Die Antwort steht ...); H. Lefebvre: ..."
            if group: continue
            token = re.split(r"[\s(\[»›„“]", tail)[-1]
            if len(token) == 200: token = re.split(r"[\s(\[»›„“]", before)[-1]
            low = re.sub(r"['’‘]", "", token).lower().split(".")[-1].lstrip("-–")  # "S'Th.", "H.-X."
            closed = m.end() - m.start() > 1
            if not closed and re.fullmatch(r"[Vv][gq](?:l?[\]1I|!]|l)", token): continue  # "Vg]."
            if note and not closed and low not in ABBR_END and re.fullmatch(r"[a-zäöü]{1,3}", before[last:].strip()): continue  # "vv. Blumenthal": no sentence
            if note and not closed and token == "f" and not re.search(r"\d\s?f$", tail): continue  # "Institut f. Europ. Gesch."
            if note and not closed and before.rfind("(") > before.rfind(")") and re.fullmatch(r"[^\W\d_]{2,6}", token) and re.match(r"[^().]{1,25}\.?\s\d[^()]*\)", t[start:]):
                continue  # a series in brackets: "(Berliner Jurist. Abh. 25)"
            if not closed and re.search(r"/[A-Z]$", token) and core[:1].isdigit(): continue  # "Frankfurt/M. 1993"
            if not closed and re.fullmatch(r"\d{1,2}", token) and (re.match(r"\d{1,2}\. ?(?:1[5-9]|20)\d\d\b", t[start:]) or re.search(r"\b\d{1,2}\. ?\d{1,2}$", tail) and re.match(r"(?:1[5-9]|20)\d\d\b", core)): continue  # "18. 6. 1993"
            if note and not closed and low in ("ders", "dies") and re.search(r"(?:^|[;:,]|[Vv]gl\.)\s*$", before[last:len(before) - len(token)]): continue  # "; ders. Der Widerstreit"
            if note and not closed and re.search(r"\bin: [A-ZÄÖÜ][a-zäöü]{1,6}$", tail): continue  # "in: Dtsch. Z. Philos."
            if re.fullmatch(r"[IVXL]+", token) and not closed and re.match(r"(?:Aufl|Auflage|Jg|Jahrgang|Bd|Band|Teil|Buch|Kapitel|Abschnitt|Abteilung)\b", core): continue  # "Merkur, VI. Jahrgang"
            if re.fullmatch(r"\d{1,2}", token) and not closed:
                if re.match(MONTH, core): continue
                if token == "5" and re.search(r", 5$", tail) and core[:1].isdigit():  # "S. 360" misread
                    found.append((end, None, "「S.」が「5.」と読み違えられているらしい")); continue
                if re.match(r"(?:Aufl|Auflage|Ausg|Ausgabe|Jg|Jahrgang|Bd|Band)\b", core): continue
                counted = re.search(r"(?:\b(?:S|p|pp|Nr|Anm|Fn|Kap|Bd|Art)\.|Fußnote|Kapitel|,|und|–)\s*\d{1,2}$", tail)
                if not counted:
                    if re.sub(r"\W", "", core) not in STARTERS: continue
                    if not re.match(r"(?:Vgl|Siehe)\b", core): doubt = "数字の後の点を文末と見た"
                elif core[:1].isdigit(): doubt = "数字の後の点を文末と見た"
            elif re.fullmatch(r"[^\W\d_]", low) and not closed: 
                if low == "o" and re.search(r"a\.\s*a\.\s*O$", tail): doubt = "略語の後で文を区切った"
                elif token[-1:] == "f":
                    if not (core[:1].isalpha() or word[0] in "—–") or not re.search(r"\d\s?f$", tail): doubt = "略語の後で文を区切った"
                else: continue
            elif low in ABBR and not closed: continue
            elif low in ("jan", "feb", "febr", "apr", "jun", "jul", "aug", "sept", "sep", "okt", "oct", "nov", "dez", "dec") and core[:1].isdigit(): continue
            elif re.fullmatch(r"[A-Z][bcdfghjklmnpqrstvwxz]{1,2}", token) and not closed and core[:1].isupper(): continue  # first names: "Cl.", "Th.", "Chr."
            elif note and not closed and low not in ABBR_END and re.fullmatch(r"[^\W\d_]{2,5}", token) and re.match(r"\d|[IVXL]+(?:[\s,.;]|$)", core):
                # "Dig. 28, 5", "Matth. 22, 9", "Lex Vis. V 4": what a number follows is an abbreviation; few sentences begin with one
                continue
            elif low in ABBR_END:  # after "S. 39 ff." only a number leaves it open
                if not (core[:1].isalpha() or word[0] in "—–") or not (low in ("f", "ff") and re.search(r"\d\s?ff?$", tail) or re.sub(r"\W", "", core) in STARTERS): doubt = "略語の後で文を区切った"
        title = in_title(t, last, end, start) if note else None
        if title is not None:
            if not title: found.append((end, None, TITLE))
            continue
        found.append((end, start, doubt)); last = start
    for m in re.finditer(r"\. \. [*·•°](?=\s+[A-ZÄÖÜ„»])", t):  # ". . ." with its last stop misread
        nxt = m.end() + 1
        if all(b != nxt for _, b, _ in found): found.append((m.end(), nxt, "「. . .」の読み違いを文末と見た"))
    return sorted(found, key=lambda x: x[0])

def sentences(par, edits):
    chars, marks, doubts, hyphens = text_of(par, edits)
    t = "".join(c[0] for c in chars)
    auto = [] if par["kind"] in ("heading", "literature", "figure") else cuts(t, par["kind"] == "note")
    points = {s: d for _, s, d in auto if s is not None}
    doubts += [(e - 1, d) for e, s, d in auto if s is None]
    for i, n, _ in marks if par["kind"] in ("body", "quote") else []:  # "findet 28, Hier kommt": the full stop after a note number read as a comma
        m = re.match(r",\s+([A-ZÄÖÜ][^\W\d_]*)", t[i:])
        if m and m[1] in FUNCTION: points.setdefault(i + m.start(1), None); doubts.append((i, "注番号の後の点が「,」と読み違えられているらしい"))
        elif m: doubts.append((i, "注番号の後の「,」は点の読み違いかもしれない"))
    for i, c in enumerate(chars):  # corrections by hand
        if i and c[0] != " ":
            e = find_edit(edits, ("sjoin", "ssplit"), c)
            if e == "sjoin": points.pop(i, None)
            elif e == "ssplit": points[i] = None
    starts = [0] + sorted(points)
    out = []
    for k, a in enumerate(starts):
        b = starts[k + 1] if k + 1 < len(starts) else len(chars)
        cs = chars[a:b]
        while cs and cs[-1][0] == " ": cs.pop()
        if not cs: continue
        raw = "".join(c[0] for c in cs)
        text, fixes = repair(raw, WORDS) if WORDS else (raw, [])
        doubt = [d for i, d in doubts if a <= i < b] + ([points[a]] if points.get(a) else []) + (par["doubt"] if k == 0 else [])
        doubt += [f"割れた語をつないだ：{x} → {y}" for x, y in fixes]
        if par["kind"] != "figure": doubt += misread(text)
        doubt = list(dict.fromkeys(doubt))
        if par["kind"] == "body" and re.search(r"[a-zäöüß«], (?:Der|Die|Das|Es|Er|Wir|Im|In|Diese|Dieser|Dies|Aber|Doch) [a-zäöüßA-Z]", text): doubt.append("文末の点が「,」と読み違えられているかもしれない")
        if par["kind"] in ("body", "quote", "note"):
            if k == len(starts) - 1 and not re.search(r"[.!?:…][" + re.escape(CLOSE) + r"]*$", raw): doubt.append("文末の印がない")
            if raw.lstrip(OPEN)[:1].islower() and k == 0: doubt.append("小文字で始まる")
        rects = {}
        for c in cs:
            if c[0] == " ": continue
            r = rects.setdefault((c[4], c[5]), [c[1], c[2]]); r[0], r[1] = min(r[0], c[1]), max(r[1], c[2])
        rows = {(r["page"], r["y"]): r for r in par["rows"]}
        out.append(dict(kind=par["kind"], note=par["note"] if par["kind"] == "note" else None, first=k == 0, text=text,
            marks=[[max(0, i - a), n, c[3][3] if isinstance(c[3], tuple) and len(c[3]) > 3 else None] for i, n, c in marks if a < i <= b or i == a == 0], doubt=doubt,
            hyphens=[h for i, h in hyphens if a <= i < b],
            pages=sorted({p for p, _ in rects}), anchor=anchor(cs[0]), at_line_start=k == 0 or cs[0][1] - rows[cs[0][4], cs[0][5]]["x0"] - rows[cs[0][4], cs[0][5]].get("lean", 0) < 1.5,
            rects=[[p, round(x0, 1), round(rows[p, y]["y0"], 1), round(x1, 1), round(rows[p, y]["y1"], 1)] for (p, y), (x0, x1) in rects.items()],
            _chars=cs, **(dict(more=True) if par["kind"] == "note" and par["rows"][0].get("more") else {}), **(dict(part=par["rows"][0]["part"]) if "part" in par["rows"][0] and par["kind"] == "note" else {}), **(dict(endnote=True) if par["rows"][0].get("endnote") and par["kind"] == "note" else {})))
    return out


# ---------- 6. links, IDs ----------

def link(sents):
    """Mark every note number whose note is missing, doubled or never referred to."""
    problems = []
    notes, refs = Counter(), Counter()
    end = {(s["note"], s.get("part")): s["pages"][0] for s in reversed(sents) if s["kind"] == "note" and s["first"] and not s.get("more") and s.get("endnote")}
    for s in sents:
        if s["kind"] == "note" and s["first"] and not s.get("more"): notes[s["pages"][0], s["note"], s.get("part")] += 1
    for s in sents:
        s["links"] = []
        for i, n, part in s["marks"]:
            page = next((p for p in s["pages"] if notes[p, n, part]), end.get((n, part)))
            if page is None and notes[s["pages"][-1] + 1, n, part] and not end:  # the note was set at the foot of the next page
                page = s["pages"][-1] + 1; s["doubt"].append(f"注{n}は次のページの下にあると見た")
            s["links"].append(dict(at=i, note=n, page=page, **({} if part is None else dict(part=part))))
            if page is None and not notes: continue  # only a part was opened, its notes are elsewhere
            if page is None: s["doubt"].append(f"注{n}が{'論文の終わり' if end else '同じページ'}に見つからない")
            else: refs[page, n, part] += 1
        del s["marks"]
    for (p, n, part), k in notes.items():
        r = refs[p, n, part]
        why = "同じ番号の注が二つある" if k > 1 else "本文に注番号が見つからない" if r == 0 else "本文に同じ注番号が二度ある" if r > 1 else None
        if why:
            problems.append(dict(page=p, note=n, why=why))
            for s in sents:
                if s["kind"] == "note" and s["first"] and (s["pages"][0], s["note"], s.get("part")) == (p, n, part): s["doubt"].append(f"注{n}：{why}")
    return problems

STRAY = r"[*°•^®©#%~|\\{}<>=_■♦§]"

def suspect(sents, settled=False):
    """Checks that hold for any paper, whatever rule produced the sentences: a sentence that does not look like one is marked."""
    def mark(s, why):
        if why not in s["doubt"]: s["doubt"].append(why)
    owned, last = {}, None
    for s in sents:
        if s["kind"] == "note":
            if s["first"] and isinstance(s["note"], int) and not s.get("more"): last = s["note"]
            if last: owned.setdefault((s.get("part"), last), []).append(s)
    refs = {}
    for s in sents:
        for l in s["links"]:
            if isinstance(l["note"], int): refs.setdefault((l.get("part"), l["note"]), []).append(s)
    # note numbers run on, in a book chapter by chapter: a missing one lies between its neighbours
    whole = owned, refs
    for part in dict.fromkeys(k for k, _ in whole[0]):
        owned, refs = ({n: v for (k, n), v in t.items() if k == part} for t in whole)
        seq = [n for n in owned]
        rising = sum(b > a for a, b in zip(seq, seq[1:])) > .9 * max(1, len(seq) - 1)
        if rising and len(seq) > 3:
            for table, where in ((owned, "注"), (refs, "本文の注番号")):
                for n in range(1, max(seq) + 1):
                    if n in table: continue
                    a = max((k for k in table if k < n), default=None); b = min((k for k in table if k > n), default=None)
                    if where == "注":
                        for s in owned.get(a, []) + (owned[b][:1] if b else []): mark(s, f"注{n}が見つからない。この近くにあるはず")
                        continue
                    body = [s for s in sents if s["kind"] != "note"]; at = lambda k, d: next((i for i, s in enumerate(body) if any(l["note"] == k and l.get("part") == part for l in s["links"])), d)
                    i, j = at(a, 0), at(b, len(body) - 1)
                    here = [s for s in body[i:j + 1] if n not in owned or owned[n][0]["pages"][0] in s["pages"]]
                    for s in here if len(here) <= 12 else []: mark(s, f"本文の注番号{n}が見つからない。この近くにあるはず")
    slips = re.compile(r"「(.+)」は「(.+)」の読み違いらしい")
    often = Counter(w for s in sents for w in {m[1] for m in map(slips.fullmatch, s["doubt"]) if m and (len(m[1]) == len(m[2]) + 1 and "rn" not in m[2] or m[1].lower() == m[2])})
    for s in sents:  # a letter too many three times over is no slip but a name or another spelling
        s["doubt"] = [d for d in s["doubt"] if not (m := slips.fullmatch(d)) or often[m[1]] < 3]
    for i, s in enumerate(sents):
        t, note = s["text"].strip(), s["kind"] == "note"
        if s["kind"] == "heading" and t:
            near = next((x["text"] for x in reversed(sents[:i]) if x["kind"] == "body"), ".")
            if re.match(r"[a-zäöüß](?![.)]\s)", t) or len(t.split()) > 2 and re.search(r"[a-zäöüß»«\"]\.$|[,;-]$", t) and not re.match(r"[\dIVX]|[a-hA-H][.)]\s", t) or not re.search(r"[.!?:»«”“\"’')\d]\s*$", near): mark(s, "本文の一部が見出しと見られたかもしれない")
        if s["kind"] not in ("body", "quote", "note") or not t: continue
        before = sents[i - 1]["text"] if i and sents[i - 1]["kind"] == s["kind"] else ""
        if re.match(r"[»«„“\"'(\[]*(?:1[5-9]|20)\d\d\b[,.;:)]", t) or re.match(r"[»„“\"(\[]*[a-zäöüß]{2}", t) and not re.search(r"[:;,]$", before) or re.match(r"\d", t) and not (s["first"] if note else re.match(r"(?:1[5-9]|20)\d\d\s+[a-zäöü]", t)): mark(s, "文が数字か小文字で始まる")
        if not note and re.match(r"\W{0,2}(?:\d{1,3}\W{0,2}\s+)?(?:Vgl|Ebd|Cf|Ibid|Siehe|A\. ?a\. ?O)\b|S\. ?\d|\((?:FN|Fn|Anm)\b", t): mark(s, "注のような文が本文にある")
        if s["kind"] == "body" and len(t.split()) < 3: mark(s, "とても短い文")
        if not note and re.match(r"[B-Zb-z1|]\s+[A-ZÄÖÜ][a-zäöü]+", t): mark(s, "文の頭に一字だけ離れた字がある")
        if note and not s["first"] and len(t.split()) < 3 and not re.search(r"\d|^(?:Vgl|Ebd|Zit|Siehe|Ibid|Cf)\b", t): mark(s, "とても短い文")
        end = re.search(r"([^\W\d_]+)\.$", t); word = end[1] if end else ""
        day = re.search(r"(?:^|[\s,.])\d{1,2}\.$", t) and not re.search(r"(?:\b(?:S|s|p|pp|P|Anm|Fn|FN|Nr|No|Kap|c|a|q|Bd|Sp|Vol|u|und|f|n|or|and|Kapitel|Fußnote|note|Reg|Zif|chap|N|NN|nn|Z|Rn|Rz|Tz|lib|can|art|dist|tit|X)\.? ?|\d ?ff?\.?[,;] ?|\d[,;] ?|[§(–-] ?)\d{1,2}\.$", t)
        short = word and len(word) < 6 and word.lower() not in ("f", "ff", "nf", "ebd", "fff", "usw", "etc", "jh", "ns") and (word[0].isupper() and len(word) < 4 or not re.search(r"[aeiouyäöü]", word, re.I)) and not (word.isupper() and len(word) > 1)
        if day or short: mark(s, "略語か日付の途中で切れているかもしれない")
        if note and (not s["first"] and t[0] in "(,;" or re.match(r"(?:S\.|\((?:FN|Fn)) ?\d", t)): mark(s, "前の文の続きかもしれない")
        if not note and s["kind"] == "body" and not re.search(r"[.!?:;…][\s»«„“”\"'’‘)\]]*$", t): mark(s, "文末の記号がない")
        core = re.sub(r"[.,;:!?\s»«“”\"'’)\]]+$", "", t)
        if not note and (re.search(r"[^\W\d_]{2}[.,;«»“”\"]*(?:" + ("" if settled else r"\d|") + STRAY + r"){1,3}\)?(?=[\s.,;:!?«»“”\"]|$)", t) or re.search(r"[?!][?!.,]", t) or re.search(r"[^\W\d_]{2}[\"“”«»]?" + STRAY + "|" + STRAY + r"\d", t)): mark(s, "語に付いた数字か記号が残っている。注番号かもしれない")

def overlap(a, b):
    return sum(max(0, min(r[3], q[3]) - max(r[1], q[1])) for r in a for q in b if r[0] == q[0] and abs(r[2] - q[2]) < 3)

def deleted(sents, edits):
    """Sentences the reader has taken out: specks that were read as letters. They go when all else is settled, so that nothing else is read in another way. -> the others, those"""
    gone = []
    for e in edits:
        if e["op"] != "delete": continue
        s = next((s for s in sents if s["anchor"] == {k: e[k] for k in ("page", "x", "y")} and (s["text"] == e["text"] or difflib.SequenceMatcher(None, s["text"], e["text"], autojunk=False).ratio() > .8)), None)
        if s: e["lost"] = False; gone.append(s)
    if not gone: return sents, gone
    out, before = [s for s in sents if not any(s is g for g in gone)], None
    for a, b in zip(sents, sents[1:]):  # the one behind it begins the paragraph now
        if any(a is g for g in gone) and a["first"] and b["par"] == a["par"]: b["first"] = True
    for s in out:
        if before and s["par"] != before["par"] and re.search(r"[.!?:…][" + re.escape(CLOSE) + r"]*$", before["text"]): s["doubt"] = [d for d in s["doubt"] if d != "前の段落が文の途中で終わっている"]
        if s["kind"] == "body": before = s
    return out, gone

def keep_ids(sents, old):
    """Same place and text -> same ID. Returns next number and old sentences left without a successor."""
    nxt = old.get("next_id", 1) if old else 1
    before = {s["id"]: s for s in (old or {}).get("sentences", [])}
    free, bypage = set(before), {}
    for i, s in before.items():
        for p in s["pages"]: bypage.setdefault(p, []).append(i)
    pairs = []
    for k, s in enumerate(sents):
        for i in {i for p in s["pages"] for i in bypage.get(p, [])}:
            o = before[i]; w = overlap(s["rects"], o["rects"])
            if w > 0: pairs.append((w / max(overlap(s["rects"], s["rects"]), overlap(o["rects"], o["rects"])), k, i))
    given = {}
    for score, k, i in sorted(pairs, key=lambda x: (-x[0], x[1])):
        if k in given or i not in free: continue
        if score < 0.5 and difflib.SequenceMatcher(None, sents[k]["text"], before[i]["text"]).ratio() < 0.5: continue
        given[k] = i; free.discard(i)
    touched = {}
    for w, k, i in pairs: touched.setdefault(k, set()).add(i)
    absorbed = set()
    for k, s in enumerate(sents):
        if k in given:
            s["id"] = given[k]; s["from"] = list(before[given[k]].get("from", []))
            for i in touched.get(k, ()):  # merged into this one
                if i in free: s["from"] = sorted(set(s["from"]) | {i}); absorbed.add(i)
        else:
            s["id"] = f"s{nxt:05d}"; nxt += 1
            s["from"] = sorted(touched.get(k, ()))  # split off from these
    lost = [before[i] for i in sorted(free - absorbed)]
    return nxt, lost


# ---------- 7. all together ----------

def detect_language(t):
    if len(re.findall("[ぁ-んァ-ヶ]", t)) > .12 * len(re.findall(r"[^\W\d_]", t)) > 0: return "ja"  # however many foreign books it names
    from plamo_server import detect
    return detect(t)

@functools.lru_cache(1)
def ORDERED(): return hashlib.sha256(inspect.getsource(best_order).encode()).hexdigest()

CACHES = {}  # folder -> what the last run read: the rows of the PDF and the sentences of every paragraph

def code_key():
    return hashlib.sha256(b"".join(open(f, "rb").read() for f in (__file__, sys.modules[repair.__module__].__file__)) + repr((len(WORDS), sum(WORDS.values()), pymupdf.VersionBind)).encode()).hexdigest()

def known_parts(folder, sha):
    """The rules always run on the whole paper; only their unchanged inputs and results are taken from here."""
    c, want = CACHES.get(os.path.abspath(folder)), (code_key(), sha)
    if not c:
        try: c = pickle.load(open(os.path.join(folder, "cache.pkl"), "rb"))
        except Exception: c = None
    if c and c["key"] == want: return c
    kept = {}  # the rules are other ones, the PDF is the same: what takes longest does not depend on them
    if c and c["key"][1] == sha:
        if c.get("ordered") == ORDERED(): kept["orders"] = c.get("orders", {})
        if c.get("slant"): kept.update(slant=dict(c["slant"], old=True), measured=c.get("measured"))
    return dict(key=want, rows=None, sents={}, **kept)

ONE = threading.Lock()  # one paper is read at a time

def build(pdf, folder, save=True):
    with ONE:
        was = gc.isenabled(); gc.disable()  # millions of small tuples and no cycles: collecting only costs time
        try: return _build(pdf, folder, save)
        finally:
            if was: gc.enable()

def _build(pdf, folder, save, opened=None, right=None, cache=None, was=None):
    """right: the words that are put right by themselves (reread.likely). They are found in a first round, without the letters the reader wrote. was: which corrections there were when it began"""
    path = lambda n: os.path.join(folder, n)
    load = lambda n, d: json.load(open(path(n), encoding="utf-8")) if os.path.exists(path(n)) else d
    was = was or given.stamp(folder); edits, old = load("edits.json", []), load("doc.json", None)
    for e in edits: e["lost"] = e["op"] in ("kind", "pjoin", "psplit", "sjoin", "ssplit", "hkeep", "hdrop", "delete")
    doc = opened or pymupdf.open(pdf)
    sha = hashlib.sha256(open(pdf, "rb").read()).hexdigest()
    if opened is None and upright_pdf.stands(doc):  # Japanese in upright lines is read in a way of its own
        res = given.onto(upright_pdf.build(doc, pdf, folder, sha, old, keep_ids, edits), folder)
        if save: given.put(res, folder, was)
        return dict(res, sentences=[dict(s, _chars=[]) for s in res["sentences"]])
    cache = cache or known_parts(folder, sha); fresh = not cache["rows"]; ORDERS.update(cache.get("orders", {}))
    if fresh:
        dropped = []
        pages = {i + 1: read_rows(doc[i], i + 1, dropped) for i in range(len(doc))}
        rescale(pages, {i + 1: doc[i].rect.width for i in range(len(doc))})
        imaged = reread.scan(doc)
        if imaged: tidy(pages, {i + 1: (doc[i].rect.width, doc[i].rect.height) for i in range(len(doc))}, dropped)
        cache["rows"] = pickle.dumps((pages, dropped, imaged), 5)
    else: pages, dropped, imaged = pickle.loads(cache["rows"])
    OWN.clear(); OWN.update(own_words(pages))
    missing.add(pages, edits)
    words, reading = reread.apply(pages, folder, edits if right is not None else [e for e in edits if e["op"] != "letters"], sha, right or ())  # letters only; every rule below stays as it is
    if sum(len(r["text"]) for rows in pages.values() for r in rows) < 200 * max(1, len(doc) // 4):
        raise SystemExit("このPDFには文字情報がありません。先にOCRが必要です。")
    if imaged: straighten(pages)
    labels, body, style = classify(pages, edits, imaged)
    for rows in pages.values():
        for r in rows: r.setdefault("kind", "excluded"); r.setdefault("why", "分類できなかった行") if r["kind"] == "excluded" else None
    if imaged: margin_specks(pages, dropped)
    (closing_numbers if style == ")" else plain_numbers if style else glued_numbers)(pages)
    paras = paragraphs(pages, edits, imaged)
    sents = []
    seen, touched = {}, {e["page"] for e in edits if e["op"] in ("hkeep", "hdrop", "sjoin", "ssplit")}
    for n, par in enumerate(paras):
        if touched & {r["page"] for r in par["rows"]}: got = sentences(par, edits)  # a correction on this page: always anew
        else:
            k = hashlib.sha256(marshal.dumps(par, 2)).digest()  # version 2 writes values only, so equal paragraphs give equal bytes
            if k not in cache["sents"]: cache["sents"][k] = pickle.dumps(sentences(par, ()), 5); fresh = True
            seen[k] = cache["sents"][k]; got = pickle.loads(seen[k])
        for s in got: s["par"] = n; sents.append(s)
    # reading order: main text by page, each page's notes after it
    sents = [s for _, s in sorted(enumerate(sents), key=lambda x: (x[1]["pages"][0], x[1]["kind"] == "note" and "part" not in x[1] , x[0]))]
    ok = {(e["page"], e["x"], e["y"]): e.get("text") for e in edits if e["op"] == "ok"}
    problems = link(sents)
    suspect(sents, any(r.get("settled") for rows in pages.values() for r in rows))
    if right is None:
        for s in sents: a = s["anchor"]; s["checked"] = ok.get((a["page"], a["x"], a["y"])) == s["text"]
        right = reread.likely(sents, edits)
        if right or any(e["op"] == "letters" for e in edits): return _build(pdf, folder, save, doc, right, dict(cache, new=fresh), was)
    fresh = fresh or cache.pop("new", False); reread.righted(sents, right, edits)
    words = reread.attach(words, sents); sents, gone = deleted(sents, edits); words = [w for w in words if not any(w["_s"] is s for s in gone)]
    nxt, lost = keep_ids(sents, old)
    how = hashlib.sha256(b"".join(open(m.__file__, "rb").read() for m in (emphasis, emphasis.ink)) + pymupdf.VersionBind.encode()).hexdigest()  # measured in another way since: measure again
    if cache.get("measured") != how or "slant" not in cache: cache["slant"] = {}; cache["measured"] = how; fresh = True
    had = len(cache["slant"]); how = emphasis.add(dict(sentences=sents), doc, cache["slant"], WORDS)["emphasis"]; fresh = fresh or len(cache["slant"]) > had
    order = {}
    for k, s in enumerate(sents):
        s["order"] = k; s["par"] = order.setdefault(s["par"], len(order))
        s["labels"] = [labels[p][0] if p in labels else None for p in s["pages"]]
        a = s["anchor"]; s["checked"] = ok.get((a["page"], a["x"], a["y"])) == s["text"]
    excluded = [dict(page=r["page"], x=round(r["x0"] + r.get("lean", 0), 1), y=round(r["y"], 1), text=r["text"], why=r["why"])
                for rows in pages.values() for r in rows if r["kind"] == "excluded"] + dropped + [dict(page=s["anchor"]["page"], x=s["anchor"]["x"], y=s["anchor"]["y"], text=s["text"], why="手で削除した") for s in gone]
    total = sum(1 for rows in pages.values() for r in rows for c in r["chars"] if c[0] != " ")
    used = {(c[4], round(c[1], 2), round(c[5], 2)) for s in sents for c in s["_chars"] if c[0] != " "}
    placed = {(p, round(y, 2)) for p, y in {(c[4], c[5]) for s in sents + gone for c in s["_chars"] if c[0] != " "}}
    for p, rows in pages.items():  # nothing may vanish
        for r in rows:
            if r["kind"] != "excluded" and (p, round(r["y"], 2)) not in placed:
                excluded.append(dict(page=p, x=round(r["x0"] + r.get("lean", 0), 1), y=round(r["y"], 1), text=r["text"], why="どの文にも入らなかった行"))
    meta = next((e for e in reversed(edits) if e["op"] == "meta"), {})
    text = " ".join(s["text"] for s in sents if s["kind"] == "body")
    title = next((s["text"] for s in sents if s["kind"] == "heading"), os.path.basename(pdf))
    res = dict(version=1, pdf=os.path.abspath(pdf), sha256=sha, title=title,
        language=meta.get("language") or detect_language(text), language_by="hand" if meta.get("language") else "auto",
        authors=meta.get("authors"), body_size=body, next_id=nxt,
        pages=[dict(page=p, label=labels[p][0] if p in labels else None, how=labels[p][1] if p in labels else "不明") for p in pages],
        sentences=sents, emphasis=how, excluded=excluded, note_problems=problems,
        orphans=(old or {}).get("orphans", []) + [{k: v for k, v in s.items() if k in ("id", "text", "pages", "kind")} for s in lost],
        words=[dict({k: v for k, v in w.items() if k != "_s"}, id=w["_s"]["id"]) for w in words], reading=reading, righted=len(right), cases=True, straight=True,
        lost_edits=[e for e in edits if e.get("lost")], characters=dict(total=total, in_sentences=len(used)))
    given.onto(res, folder)
    if save:
        clean = dict(res, sentences=[{k: v for k, v in s.items() if k[0] != "_"} for s in sents])
        given.put(clean, folder, was)
        cache["sents"], cache["orders"], cache["ordered"] = seen, dict(ORDERS), ORDERED(); CACHES.clear(); CACHES[os.path.abspath(folder)] = cache
        if fresh:
            try:
                with disk.alone(path("cache.pkl")):
                    with open(path("cache.tmp"), "wb") as f: pickle.dump(cache, f, 5)
                    disk.replace(path("cache.tmp"), path("cache.pkl"))
            except OSError: pass  # the reading itself is kept; next time it only takes longer
    return res

def summary(d):
    k = Counter(s["kind"] for s in d["sentences"])
    doubts = [s for s in d["sentences"] if s["doubt"] and not s["checked"]]
    return (f'{d["title"]}\n言語 {d["language"]}  文 {len(d["sentences"])} {dict(k)}\n'
            f'自信なし {len(doubts)}  注の問題 {len(d["note_problems"])}  外した行 {len(d["excluded"])}  '
            f'行き先不明 {len(d["orphans"])}  効かなかった修正 {len(d["lost_edits"])}')

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    pdf = sys.argv[1]
    folder = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "data", os.path.splitext(os.path.basename(pdf))[0])
    print(summary(build(pdf, folder))); print(folder)
