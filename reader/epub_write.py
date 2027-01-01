"""Writes an EPUB 3 for an e-book reader: upright or across, with the page numbers of the printed book and notes one can jump to and back from.

book: dict(title, author, language, id, source="", cover=None or the bytes of a JPEG or PNG, chapters=[dict(title, level=1, paragraphs=[P], notes=[dict(n="1", label="1", paragraphs=[P])])])
P: dict(kind="body"|"go on"|"quote"|"heading"|"title"|"right"|"small", runs=[str | ("ruby", word, reading) | ("em", text) | ("italic", text) | ("foreign", text, language) | ("small", text) | ("page", "123") | ("note", "1") | ("note", "1", under, after)])
under: the last letters before the note; its number stands beside them like a reading, and the full stop (after) follows.
The title is printed over the chapter unless a paragraph of the kind "title" stands in it. label: the number to show, where n is only a name.
Upright and across can be changed in most readers: what a number needs to stand upright in an upright line is always there.
The notes of a chapter are a file of their own behind it, with across=True not upright, for they are full of foreign titles. The page number stands beside a thin stroke where the page begins, like a reading.
Made for honto on a BOOX (it sets with Morisawa's MCBook), tried there: a selector with :not() makes it drop the whole stylesheet, so only plain selectors here; position and the margins named by the direction of the line (margin-inline-start …) do nothing, so an upright book gets margin-top and the like as well; each file may have its own direction.
A note belongs to the chapter it is in; ("page", …) stands where the page begins, also in the middle of a sentence or of a note."""
import datetime, html, re, zipfile
BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")  # what must not stand in XML: with one of them no reader opens the book
esc = lambda t: html.escape(BAD.sub("", t), quote=True)
CSS = """@charset "utf-8";
html { %s }
body { margin: 0; line-height: 1.8; text-align: justify; }
p { margin: 0; text-indent: 1em; }
.foreign { -webkit-hyphens: auto; -epub-hyphens: auto; hyphens: auto; }
h1 { font-size: 1.25em; line-height: 1.5; margin: 0; margin-block-end: 1.5em; padding-inline-start: 2em; text-align: start; }
h2 { font-size: 1.05em; line-height: 1.5; margin: 0; margin-block-start: 1.5em; margin-block-end: .5em; padding-inline-start: 2em; text-align: start; }
p.quote { margin-inline-start: 2em; }
p.right { text-align: end; text-indent: 0; }
em { font-style: normal; -webkit-text-emphasis: filled sesame; -epub-text-emphasis-style: filled sesame; text-emphasis: filled sesame; }
p.go-on, p.small { text-indent: 0; }
p.small { font-size: .85em; }
.small { font-size: .65em; vertical-align: super; line-height: 1; }
.page { font-weight: normal; }
a.note { font-size: .7em; }
a.beside { font-size: 1em; }
a.beside rt { font-weight: normal; }
.keep { white-space: nowrap; }
a.note, a.back { text-decoration: none; color: inherit; }
.notes { font-size: .85em; text-align: start; }
aside p { text-indent: 0; }
ruby { ruby-align: center; }
.upright { -webkit-text-combine: horizontal; -epub-text-combine: horizontal; text-combine-upright: all; }
"""
SIDES = "h1 { margin-top: 2em; margin-left: 1.5em; padding: 0; }\nh2 { margin-top: 2em; margin-right: 1.5em; margin-left: .5em; padding: 0; }\np.quote { margin-top: 2em; }\n"  # for a line that runs down
UP = "writing-mode: vertical-rl; -webkit-writing-mode: vertical-rl; -epub-writing-mode: vertical-rl;"
XHTML = '<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="{lang}" lang="{lang}">\n<head><meta charset="utf-8"/><title>{title}</title><link rel="stylesheet" type="text/css" href="style.css"/></head>\n<body>\n{body}\n</body>\n</html>\n'

WIDE = str.maketrans("0123456789", "０１２３４５６７８９")
def write(path, book, upright=True, across=False):
    """-> the labels of the pages in it"""
    lang = book["language"]; flat = not upright; files, contents, pages = {}, [], []
    small = lambda t: f'<span class="upright">{t}</span>' if re.fullmatch(r"\d{1,3}", t) else esc(t)  # a number stands upright in an upright line
    def text(t): return "".join(small(x) if re.fullmatch(r"\d\d", x) else x.translate(WIDE) if not flat and re.fullmatch(r"\d+", x) else esc(x) for x in re.split(r"(?<![!-~])(?<![!-~] )(\d{1,4})(?! ?[!-~])", t))  # 12 side by side, １９６２ one below the other; not within foreign words: S. 37 f.
    for k, c in enumerate(book["chapters"], 1):
        name = f"c{k:03}.xhtml"; apart = f"c{k:03}n.xhtml"; have = {n["n"]: n.get("label", n["n"]) for n in c.get("notes", [])}; used = set(); here = [name]
        def run(r):
            if isinstance(r, str): return text(r)
            what, t = r[:2]
            if what == "ruby": return f"<ruby>{esc(t)}<rp>（</rp><rt>{esc(r[2])}</rt><rp>）</rp></ruby>"
            if what == "em": return f"<em>{esc(t)}</em>"
            if what == "italic": return f"<i>{esc(t)}</i>"
            if what == "small": return f'<span class="small">{esc(t)}</span>'
            if what == "foreign": return f'<span class="foreign" xml:lang="{r[2]}" lang="{r[2]}">{esc(t)}</span>'
            if what == "page": pages.append((t, f"{here[0]}#p{len(pages) + 1}")); return f'<span epub:type="pagebreak" role="doc-pagebreak" id="p{len(pages)}" class="page" title="{esc(t)}"><ruby>|<rp>（</rp><rt>{small(t)}</rt><rp>）</rp></ruby></span>'
            if what == "note":
                if t not in have: raise ValueError(f"no note {t} in {c['title']}")
                back = "" if t in used else f' id="r{esc(t)}"'; used.add(t); link = f'<a epub:type="noteref" role="doc-noteref" class="note{" beside" if r[2:] else ""}" href="{apart}#n{esc(t)}"{back}>'
                return f'{link}（{small(have[t])}）</a>' if not r[2:] else f'<span class="keep">{link}<ruby>{esc(r[2])}<rt>（{small(have[t])}）</rt></ruby></a>{esc(r[3])}</span>'
            raise ValueError(what)
        def par(p, before=""):
            inner = before + "".join(map(run, p["runs"])); kind = p.get("kind", "body")
            if not flat and kind in ("title", "heading"): inner = re.sub(r"^(\d{1,2})\.(?!\d)", lambda m: small(m[1]) + "．", inner)
            return f"<h2>{inner}</h2>" if kind == "heading" else f"<h{level}>{inner}</h{level}>" if kind == "title" else f"<p>{inner}</p>" if kind == "body" else f'<p class="{kind.replace(" ", "-")}">{inner}</p>'
        level = min(2, c.get("level", 1)); body = [f'<section epub:type="chapter">', *([] if any(p.get("kind") == "title" for p in c["paragraphs"]) else [f"<h{level}>{text(c['title'])}</h{level}>"])] + [par(p) for p in c["paragraphs"]]
        body.append("</section>"); files[name] = XHTML.format(lang=lang, title=esc(c["title"]), body="\n".join(body)); contents.append((c["title"], name))
        if have:
            here[0] = apart; flat = across or not upright; body = ['<section epub:type="footnotes" class="notes">']
            for n in c["notes"]:
                t = n["n"]; back = f'<a class="back" href="{name}#r{esc(t)}">{small(have[t])}</a>　' if t in used else f"{small(have[t])}　"
                body.append(f'<aside epub:type="footnote" role="doc-footnote" id="n{esc(t)}">' + "".join(par(p, back if j == 0 else "") for j, p in enumerate(n["paragraphs"])) + "</aside>")
            body.append("</section>"); files[apart] = XHTML.format(lang=lang, title=esc(c["title"]), body="\n".join(body)).replace("style.css", "notes.css" if across else "style.css"); flat = not upright
    item = lambda t, to: f'<li><a href="{to}">{esc(t)}</a></li>'
    nav = '<nav epub:type="toc" id="toc"><h1>目次</h1><ol>' + "".join(item(*x) for x in contents) + "</ol></nav>" + ('\n<nav epub:type="page-list" hidden="hidden"><h1>ページ</h1><ol>' + "".join(item(*x) for x in pages) + "</ol></nav>" if pages else "")
    files["nav.xhtml"] = XHTML.format(lang=lang, title="目次", body=nav); files["style.css"] = CSS.replace("%s", UP if upright else "") + (SIDES if upright else "");
    if across: files["notes.css"] = CSS.replace("%s", "")
    cover = book.get("cover"); image = "cover." + ("png" if (cover or b"")[:4] == b"\x89PNG" else "jpg")
    if cover: files["cover.xhtml"] = XHTML.format(lang=lang, title="表紙", body=f'<div class="cover"><img src="{image}" alt="{esc(book["title"])}"/></div>').replace("style.css", "cover.css"); files["cover.css"] = "body { margin: 0; }\n.cover { text-align: center; }\nimg { max-width: 100%; max-height: 100%; }\n"
    point = lambda tag, k, t, to, more="": f'<{tag} id="{tag}{k}" playOrder="{k}"{more}><navLabel><text>{esc(t)}</text></navLabel><content src="{to}"/></{tag}>'
    order = {to: k for k, to in enumerate(sorted({to for _, to in (*contents, *pages)}, key=lambda x: (x.split("#")[0], int(x.split("#p")[1]) if "#" in x else 0)), 1)}  # for older readers
    files["toc.ncx"] = f'<?xml version="1.0" encoding="utf-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head><meta name="dtb:uid" content="{esc(book["id"])}"/><meta name="dtb:depth" content="1"/><meta name="dtb:totalPageCount" content="{len(pages)}"/><meta name="dtb:maxPageNumber" content="{max((int(t) for t, _ in pages if t.isdigit()), default=0)}"/></head><docTitle><text>{esc(book["title"])}</text></docTitle><navMap>' + "".join(point("navPoint", order[to], t, to) for t, to in contents) + "</navMap>" + ("<pageList><navLabel><text>ページ</text></navLabel>" + "".join(point("pageTarget", order[to], t, to, f' type="{"normal" if t.isdigit() else "front"}" value="{j}"') for j, (t, to) in enumerate(pages, 1)) + "</pageList>" if pages else "") + "</ncx>\n"
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"); docs = ["cover.xhtml"] * bool(cover) + [n for n in files if re.match(r"c\d+n?\.xhtml", n)]
    opf = f'<?xml version="1.0" encoding="utf-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id" xml:lang="{lang}">\n<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">{esc(book["id"])}</dc:identifier><dc:title>{esc(book["title"])}</dc:title><dc:creator>{esc(book["author"])}</dc:creator><dc:language>{lang}</dc:language>' + (f'<dc:source id="src">{esc(book["source"])}</dc:source><meta property="pageBreakSource">{esc(book["source"])}</meta>' if book.get("source") else "") + f'<meta property="dcterms:modified">{now}</meta>' + ('<meta name="cover" content="cover-image"/>' if cover else "") + ('<meta name="primary-writing-mode" content="vertical-rl"/>' if upright else "") + '</metadata>\n<manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/><item id="css" href="style.css" media-type="text/css"/>' + ('<item id="css2" href="notes.css" media-type="text/css"/>' if across else "") + (f'<item id="cover-image" href="{image}" media-type="image/{"png" if image.endswith("png") else "jpeg"}" properties="cover-image"/><item id="css3" href="cover.css" media-type="text/css"/>' if cover else "") + "".join(f'<item id="{n[:-6]}" href="{n}" media-type="application/xhtml+xml"/>' for n in docs) + f'</manifest>\n<spine toc="ncx"{" page-progression-direction=" + chr(34) + "rtl" + chr(34) if upright else ""}>' + "".join(f'<itemref idref="{n[:-6]}"/>' for n in docs) + "</spine>\n</package>\n"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", zipfile.ZIP_STORED)  # must come first and not be packed
        z.writestr("META-INF/container.xml", '<?xml version="1.0" encoding="utf-8"?>\n<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>\n')
        z.writestr("OEBPS/content.opf", opf); [z.writestr("OEBPS/" + n, t) for n, t in files.items()]
        if cover: z.writestr("OEBPS/" + image, cover, zipfile.ZIP_STORED)
    return [t for t, _ in pages]
