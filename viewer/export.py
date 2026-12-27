"""The paper as a Word document: the translation, or with both=True the original on the left and the translation on the right, paragraph by paragraph; the notes as footnotes.
Where the reader has made no translation of their own the draft stands, in another character style, so that in Word one change of the style changes all of them."""
import datetime, re, zipfile
from xml.sax.saxutils import escape
import pages, translate

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
LANG = dict(de="de-DE", en="en-US", fr="fr-FR", it="it-IT", es="es-ES", la="la-Latn")
STYLE = dict(mine="Mine", draft="Draft")
BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]")  # not allowed in XML; a bad recognition may contain them

WESTERN = re.compile("([\x21-\u024f\u2010-\u2019]*[A-Za-z\u00c0-\u024f](?:[\x20-\u024f\u2010-\u2019]*[\x21-\u024f\u2010-\u2019])?)")
def run(t, style="", how="", more=""):
    if how == "em" and WESTERN.search(t): return "".join(run(x, style, "italic" if k % 2 else "em-", more) for k, x in enumerate(WESTERN.split(t)))  # dots only over Japanese
    how = {"em": '<w:em w:val="dot"/>', "em-": '<w:em w:val="dot"/>', "italic": "<w:i/>", "spaced": '<w:spacing w:val="40"/>'}.get(how, "")
    return f'<w:r><w:rPr>{f"""<w:rStyle w:val="{style}"/>""" if style else ""}{how}{more}</w:rPr><w:t xml:space="preserve">{escape(BAD.sub("", t))}</w:t></w:r>' if t else ""
def small(n): return f'<w:r><w:rPr><w:rStyle w:val="Number"/></w:rPr><w:t>{escape(str(n))}</w:t></w:r>'
def para(inner, style=""): return f'<w:p>{f"""<w:pPr><w:pStyle w:val="{style}"/></w:pPr>""" if style else ""}{inner}</w:p>'
def how(p): return "" if isinstance(p, str) or len(p) < 3 else "em" if p[2].endswith("em") else p[2] if p[2] in ("italic", "spaced") else ""

class Export:
    def __init__(self, P, both=False):
        self.both = both; self.P, self.feet, self.done = P, [], set(); self.page = None; self.count = dict(mine=0, draft=0, raw=0)
        self.groups, by = [], {}  # paragraphs; a note may stand between two sentences of one
        for s in P.doc["sentences"]:
            k = (s["par"], s["kind"])
            if k not in by: by[k] = []; self.groups.append(by[k])
            by[k].append(s)
    def label(self, n): return self.P.doc["pages"][n - 1]["label"] or (self.P.label(n) if self.P.epub else f"PDF {n}")
    def made(self, S): return any(self.P.shown(s)[0] in STYLE for s in S)
    def turn(self, s):
        """-> what to write before and after the sentence: 〔389〕 where a page begins, 〔388/389〕 after a sentence that runs over"""
        a, b = s["pages"][0], s["pages"][-1]; before = f"〔{self.label(a)}〕" if a != self.page and not (self.page and self.P.epub and self.label(a) == self.label(self.page)) else ""; self.page = b
        return before, "〔" + "/".join(self.label(p) for p in s["pages"]) + "〕" if b != a else ""
    def left(self, s, numbers=True):
        """The original with its italics and the numbers of the notes where they are printed"""
        out, at, last = "", 0, -1; L = sorted((min(l["at"], len(s["text"])), l["note"]) for l in s["links"]) if numbers else []
        for p in pages.printed(s["text"], s.get("em", [])):
            t = pages.text(p); k = 0
            while L and L[0][0] <= at + len(t):
                a, n = L.pop(0); out += run(re.sub(r"^ (?=[,.])", "", t[k:a - at]) if not k else t[k:a - at], how=how(p)) + small("," * (a == last) + str(n)); k, last = a - at, a
            out += run(re.sub(r"^ (?=[,.])", "", t[k:]) if not k else t[k:], how=how(p)); at += len(t)
        return out + "".join(small(n) for _, n in L)
    def right(self, s):
        state, parts = self.P.shown(s)
        if state not in STYLE: return (run("〔未訳〕", "Raw") if self.both else "".join(run(pages.text(p), "Raw", how(p)) for p in parts)) if state == "raw" else self.left(s, False)
        return "".join(run(pages.text(p), STYLE[state], how(p)) for p in parts)
    def tally(self, s): k = self.P.shown(s)[0]; self.count[k if k in STYLE else "raw"] += k != "ref"
    def foot(self, par):
        """A footnote with the number it has in the original"""
        S = self.P.notes[par]; n = S[0]["note"] or "*"; self.done.add(par); [self.tally(s) for s in S]; k = len(self.feet) + 1; old = " ".join(filter(None, (self.left(s, False) for s in S))).replace("</w:r> <w:r>", "</w:r>" + run(" ") + "<w:r>")
        body = para(small(n) + run(" ") + old, "Foot") if self.both or not self.made(S) else para(small(n) + run(" ") + "".join(map(self.right, S)), "FootOne")
        if self.both and self.made(S): body += para("".join(map(self.right, S)), "FootJa")
        self.feet.append(f'<w:footnote w:id="{k}">{body}</w:footnote>')
        return f'<w:r><w:rPr><w:rStyle w:val="Number"/></w:rPr><w:footnoteReference w:customMarkFollows="1" w:id="{k}"/><w:t>{escape(str(n))}</w:t></w:r>'
    def refs(self, s):
        out = ""
        for l in s["links"]:
            g = self.P.goal(l); out += small(",") * bool(out); out += self.foot(g) if g is not None and g not in self.done and g in self.P.notes else small(l["note"])
        return out
    def pair(self, S):
        l = r = ""
        for k, s in enumerate(S):
            a, b = self.turn(s) if s["kind"] != "note" else ("", ""); self.tally(s); a, b = (run(x, "Page") for x in (a, b)); l += (run(" ") if k else "") + a + self.left(s) + b; r += a + self.right(s) + self.refs(s) + b
        return l, r
    def body(self):
        out, rows, left_out, begun, title = [], [], False, False, False
        def close():
            if rows: out.append('<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid><w:gridCol w:w="4680"/><w:gridCol w:w="400"/><w:gridCol w:w="4680"/></w:tblGrid>' + "".join(rows) + "</w:tbl>"); rows.clear()
        for S in self.groups:
            kind = S[0]["kind"]
            if kind == "note" and (S[0]["par"] in self.P.home or S[0]["par"] in self.done): continue
            bare = kind == "note" and begun and not left_out and all(self.P.shown(s)[0] == "ref" for s in S)  # its number was not found in the text, and it only names books
            if not self.made(S) and not bare: left_out = left_out or begun; continue  # not translated: it can be read in the PDF
            if left_out: close(); out.append(para(run("〔…〕", "Page"), "Gap")); left_out = False
            begun = True; l, r = self.pair(S)
            if kind == "note": n = small(S[0]["note"] or "*") + run(" "); l = n + l; r = ("" if bare else r) if self.both else n + r
            if kind == "heading": close(); out.append(para(l + "<w:r><w:br/></w:r>" + r if self.both else r, "Heading1" if title else "Title")); title = True; continue
            st = {"quote": "Quote", "note": "Small", "front": "Small", "figure": "Small", "literature": "Small"}.get(kind, "")
            if not self.both: out.append(para(r, "One" + st)); continue
            cell = lambda w, x, s: f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/></w:tcPr>{para(x, s)}</w:tc>'
            rows.append("<w:tr>" + cell(4680, l, "Old" + st) + cell(400, "", "") + cell(4680, r, "New" + st) + "</w:tr>")
        close(); return "".join(out)
    def styles(self):
        la = LANG.get(self.P.doc["language"], "de-DE"); roman = "Palatino Linotype"
        both = f'<w:rFonts w:ascii="{roman}" w:hAnsi="{roman}" w:eastAsia="游明朝" w:cs="{roman}"/>'; old = f'<w:rFonts w:ascii="{roman}" w:hAnsi="{roman}" w:eastAsia="{roman}" w:cs="{roman}"/><w:lang w:val="{la}" w:eastAsia="{la}"/>'
        def p(i, name, based, ppr="", rpr="", more=""): return f'<w:style w:type="paragraph" w:styleId="{i}"{more}><w:name w:val="{name}"/>{f"""<w:basedOn w:val="{based}"/>""" if based else ""}<w:qFormat/><w:pPr>{ppr}</w:pPr><w:rPr>{rpr}</w:rPr></w:style>'
        def c(i, name, rpr): return f'<w:style w:type="character" w:styleId="{i}"><w:name w:val="{name}"/><w:qFormat/><w:rPr>{rpr}</w:rPr></w:style>'
        gap = lambda n, line: f'<w:spacing w:after="{n}" w:line="{line}" w:lineRule="auto"/>'; size = lambda n: f'<w:sz w:val="{n}"/><w:szCs w:val="{n}"/>'; ind = '<w:ind w:left="280"/>'
        return (f'<w:styles {W}><w:docDefaults><w:rPrDefault><w:rPr>{both}{size(20)}<w:lang w:val="{la}" w:eastAsia="ja-JP"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr>{gap(0, 260)}</w:pPr></w:pPrDefault></w:docDefaults>'
            + p("Normal", "Normal", "", more=' w:default="1"') + p("Title", "Title", "Normal", gap(240, 300), "<w:b/>" + size(28)) + p("Heading1", "heading 1", "Normal", "<w:keepNext/>" + '<w:spacing w:before="320" w:after="140" w:line="290" w:lineRule="auto"/><w:outlineLvl w:val="0"/>', "<w:b/>" + size(22))
            + p("Old", "原文", "Normal", '<w:spacing w:after="140" w:line="290" w:lineRule="exact"/>', old) + p("New", "訳文", "Normal", '<w:spacing w:after="140" w:line="320" w:lineRule="exact"/>') + p("OldQuote", "原文（引用）", "Old", ind, size(18)) + p("NewQuote", "訳文（引用）", "New", ind, size(18)) + p("OldSmall", "原文（小）", "Old", "", size(17)) + p("NewSmall", "訳文（小）", "New", "", size(17))
            + p("One", "本文", "New", '<w:spacing w:after="0" w:line="360" w:lineRule="exact"/><w:ind w:firstLine="210"/><w:jc w:val="both"/>', size(21)) + p("OneQuote", "引用", "One", '<w:spacing w:before="120" w:after="120" w:line="330" w:lineRule="exact"/><w:ind w:left="420" w:firstLine="0"/>', size(19)) + p("OneSmall", "小さい字", "One", '<w:spacing w:after="80" w:line="300" w:lineRule="exact"/><w:ind w:firstLine="0"/>', size(18)) + p("FootOne", "注", "Normal", '<w:spacing w:after="30" w:line="260" w:lineRule="exact"/>', size(17))
            + p("Foot", "footnote text", "Normal", gap(0, 240), old + size(16)) + p("FootJa", "注の訳", "Normal", '<w:spacing w:after="60" w:line="250" w:lineRule="exact"/><w:ind w:left="200"/>', size(16)) + p("Gap", "省略", "Normal", '<w:spacing w:before="120" w:after="120"/><w:jc w:val="center"/>') + p("Legend", "凡例", "Normal", gap(200, 260), size(16)) + p("Footer", "footer", "Normal", '<w:jc w:val="center"/>', size(16))
            + c("Mine", "私訳", '<w:color w:val="000000"/>') + c("Draft", "下訳", '<w:color w:val="595959"/>') + c("Raw", "未訳", '<w:color w:val="A0A0A0"/>') + c("Page", "ページ", '<w:color w:val="7A5AA6"/><w:sz w:val="15"/>') + c("Number", "footnote reference", '<w:vertAlign w:val="superscript"/>') + "</w:styles>")
    def save(self, path, name=""):
        side = 1073 if self.both else 1640; body = self.body(); n = self.count; day = datetime.date.today().isoformat()
        engines = {self.P.store.drafts[s["id"]].get("engine", translate.FULL) for S in self.groups for s in S if self.P.shown(s)[0] == "draft"}; engines = "・".join(x for x, y in (("8B", translate.FULL), ("2B", translate.LIGHT)) if y in engines)
        legend = para(run("私訳" + f" {n['mine']}", "Mine") + run("　") + run("下訳" + (f"（PLaMo {engines}）" if engines else "") + f" {n['draft']}", "Draft") + (run("　") + run("未訳" + f" {n['raw']}", "Raw") if n["raw"] else "") + run(f"　{day}"), "Legend")
        head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'; T_ = "application/vnd.openxmlformats-officedocument.wordprocessingml."; R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"; sep = lambda i, k: f'<w:footnote w:type="{k}" w:id="{i}"><w:p><w:r><w:{k}/></w:r></w:p></w:footnote>'
        files = {
            "[Content_Types].xml": f'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="{T_}document.main+xml"/>' + "".join(f'<Override PartName="/word/{x}.xml" ContentType="{T_}{x.rstrip("1")}+xml"/>' for x in ("styles", "settings", "footnotes", "footer1")) + '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>',
            "_rels/.rels": f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{R}officeDocument" Target="word/document.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>',
            "docProps/core.xml": f'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{escape(BAD.sub("", name or self.P.name))}</dc:title></cp:coreProperties>',
            "word/_rels/document.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(f'<Relationship Id="rId{k}" Type="{R}{x.rstrip("1")}" Target="{x}.xml"/>' for k, x in enumerate(("styles", "settings", "footnotes", "footer1"), 1)) + "</Relationships>",
            "word/styles.xml": self.styles(),
            "word/settings.xml": f'<w:settings {W}><w:autoHyphenation/><w:footnotePr><w:footnote w:id="-1"/><w:footnote w:id="0"/></w:footnotePr><w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat></w:settings>',
            "word/footnotes.xml": f'<w:footnotes {W}>{sep(-1, "separator")}{sep(0, "continuationSeparator")}{"".join(self.feet)}</w:footnotes>',
            "word/footer1.xml": f'<w:ftr {W}><w:p><w:pPr><w:pStyle w:val="Footer"/></w:pPr><w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText>PAGE</w:instrText></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:ftr>',
            "word/document.xml": f'<w:document {W}><w:body>{legend}{body}<w:p/><w:sectPr><w:footerReference w:type="default" r:id="rId4"/><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="{side + 60}" w:right="{side}" w:bottom="{side + 60}" w:left="{side}" w:header="600" w:footer="600" w:gutter="0"/></w:sectPr></w:body></w:document>'}
        import io; b = io.BytesIO()  # made whole before the file is touched
        with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z: [z.writestr(k, head + v) for k, v in files.items()]
        with open(path, "wb") as f: f.write(b.getvalue())
        return n
