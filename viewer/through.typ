// A piece of the translation that is read through (flow.py puts the pieces under each other): the paragraphs that begin on one page of the original. Its content comes from Python as JSON in sys.inputs.data; nothing in here knows the paper.
// The design is that of migi-page-test.typ. Python reads back <at>: where each sentence begins and ends.
#let d = json(bytes(sys.inputs.data))
#let main = ("Noto Serif CJK JP", "Noto Serif JP", "Yu Mincho").filter(f => f in d.fonts)
#let latin = ("Palatino Linotype", ..main)  // for the original: its quotation marks are not Japanese ones
#let foreign(it) = text(font: latin, lang: d.language, hyphenate: true, it)
// A line of 32 letters: reading gets no faster beyond 20 to 29 of them, and 40 is the most a horizontal line should have (W3C, Japanese text layout).
#let wide = 32 * 11pt / 1mm
#set page(width: (96 + wide) * 1mm, height: auto, margin: (left: 14mm, right: 82mm, top: 20.35pt, bottom: 12mm), header: none)
#set text(font: main, size: 11pt, lang: "ja", top-edge: 0.8em, bottom-edge: -0.2em)
#set par(leading: 0.9em, spacing: 1.85em,  // half a line more between paragraphs, so that each is seen as one
  first-line-indent: (amount: 1em, all: true), justify: true)

// Stress: a dot over every letter, as Japanese books have it, well clear of the letter; what stands there in Latin letters is slanted, as in the original.
// The dot is drawn, so it is not copied along with the words.
#let western = regex("[\\x21-\\u{24f}\\u{2010}-\\u{2019}]+(?:[ \\u{a0}]+[\\x21-\\u{24f}\\u{2010}-\\u{2019}]+)*")
#let dots(t) = for c in t.clusters() {
  if c.match(regex("[\\p{P}\\s]")) != none { c } else {
    if c in "ぁぃぅぇぉっゃゅょァィゥェォッャュョー々" { sym.wj }
    box(width: 0pt, height: 0pt, place(bottom + left, dy: -.98em, box(width: 1em, align(center, circle(radius: .065em, fill: black, stroke: none))))) + sym.wj + c
  }
}
#let dotted(t) = {
  let k = 0
  for m in t.matches(western) {
    dots(t.slice(k, m.start)); k = m.end
    if m.text.match(regex("\\p{L}")) != none { foreign(emph(m.text)) } else { m.text }
  }
  dots(t.slice(k))
}
#let printed(t, how) = if how == "spaced" { text(tracking: .12em, t) } else { emph(t) }
// The mark must stay on the line of the last character: a zero-width space after it takes the line break. g: the lines it stands in
#let mark(id, end, g) = [#metadata((id: id, end: end, g: g))<at>#sym.zws]
#let begin(id, g) = [#sym.zws#metadata((id: id, end: false, g: g))<at>#sym.wj]
#let lines(x0, x1, size, lead) = (x0: x0 * 1mm / 1pt, x1: x1 * 1mm / 1pt, size: size, lead: lead)
// What is small above a word stands on the top of its line, as ruby does (JLREQ), not higher.
// The original above its translation (glossary). Wider than the translation: room is made for it; far too wide: it follows in brackets.
#let gloss(o, t, up: .12em) = context {
  let small = text(size: calc.max(.5em.to-absolute(), 4.6pt), foreign(box(o)))
  let (a, b, h) = (measure(small).width, measure(t).width, measure(small).height)
  if a > 32mm { t + [（] + text(size: .8em, foreign(o)) + [）] } else {
    box(width: calc.max(b, a + .4em.to-absolute()), align(center, { place(top + center, dy: -h - up.to-absolute(), box(width: a, small)); t }))
  }
}
#let part(p, lang) = if type(p) == str { p } else if p.at(2, default: none) == "ref" { foreign(p.at(0)) } else if p.at(2, default: none) == "gloss" { gloss(p.at(0), p.at(1)) } else if p.at(2, default: "") == "gloss-em" { gloss(p.at(0), dotted(p.at(1)), up: .38em) } else if p.at(2, default: "") == "em" { dotted(p.at(0)) } else if p.at(2, default: "") in ("italic", "spaced") { foreign(printed(p.at(0), p.at(2))) } else {
  let foreign(it) = text(font: latin, lang: d.language, hyphenate: true, if p.at(2, default: "") == "kept-em" { emph(it) } else { it })
  // a word kept in the original; its translation above it, or after it when the two are too long to stand on each other
  let small = text(size: .55em, p.at(1))
  context if p.at(1) == "" or not d.small { foreign(p.at(0)) } else if measure(p.at(0)).width < 55mm {
    box[#set par(first-line-indent: 0pt)  // else the box begins like a paragraph, with a gap before the word
      #foreign(p.at(0))#place(top + center, dy: -.586em, box(width: 55mm, align(center, small)))]
  } else { foreign(p.at(0)) + [（] + text(size: .8em, p.at(1)) + [）] }
}
#let raised(t) = super(typographic: false, size: .6em, t)
// Where a page of the original begins: its number, right of the text, in the line of the first sentence that begins there
#let turned(t) = sym.wj + box(width: 0pt, height: 0pt, context place(left + bottom, dx: (18 + wide) * 1mm - here().position().x, box(width: 10mm, text(size: 8.5pt, weight: "regular", t)))) + sym.wj
#let sentence(s, g, after: none) = {
  if s.id != "" { begin(s.id, g) }
  if s.at("turn", default: none) != none { turned(s.turn) }
  let body = s.parts.map(p => part(p, d.language)).join()
  if s.state == "raw" { text(fill: luma(d.pale), foreign(body)) } else if s.state == "ref" { foreign(body) } else { body }
  if s.doubt { sym.wj + super(typographic: false, size: .6em, text(fill: luma(d.faint), d.marks.doubt)) }
  if s.warn { sym.wj + super(typographic: false, size: .5em, text(fill: luma(d.faint), d.marks.warn)) }
  if s.across != none { text(size: .7em)[〔#s.across〕] }
  after  // the numbers of its notes stay with the sentence
  if s.id != "" { mark(s.id, true, g) }
  if s.state in ("raw", "ref") [ ]
}
// The notes stand beside the text. Where, Python says (d.tops) after it has seen once where their numbers fall and how high they are: so they never lie on each other, however many there are.
#let note(n) = block(width: 60mm, { set text(size: 8pt); set par(leading: .65em, spacing: .65em, justify: false, first-line-indent: 0pt)
  [#strong(str(n.n))#h(.5em)#n.sentences.map(s => sentence(s, lines(30 + wide, 90 + wide, 8, .65))).join()#if n.label != none { text(size: .9em)[〔#n.label〕] }] })
#let margin(n) = { raised(str(n.n) + if n.last { "" } else { "," }); context [#metadata((k: n.k, h: measure(note(n)).height / 1pt))<note>] }
#let noted(s) = { for n in s.notes { sym.wj + margin(n) + sym.wj }; if s.numbers.len() > 0 { sym.wj + raised(s.numbers.map(str).join(",")) } }

#if d.tops != none { for p in d.paragraphs { for s in p.sentences { for n in s.notes { place(top + left, dx: (16 + wide) * 1mm, dy: d.tops.at(n.k) * 1pt - 20.35pt, note(n)) } } } }
// A quotation, a list or a picture stands apart from the text by a whole line (JLREQ 3.5.2, 4.5.2): half of it is there between any two paragraphs.
#for p in d.paragraphs { if p.at("gap", default: false) { v(5.3pt, weak: false) }; if p.kind == "picture" {
  let k = calc.min(1.05, wide * 1mm / (p.w * 1pt), 560 / p.h); let (w, h) = (p.w * k, p.h * k)
  block(width: w * 1pt, height: h * 1pt, [#metadata((pdf: p.pdf, page: p.page, rect: p.rect, w: w, h: h))<picture>])
} else {
  let (inset, size) = if p.kind in ("quote", "literature", "note", "figure") { (6, 10) } else if p.kind == "heading" { (0, (14, 12.5, 11).at(p.at("rank", default: 2))) } else { (0, 11) }
  let g = lines(14 + inset, 14 + wide, size, .9)
  set text(size: size * 1pt, weight: if p.kind == "heading" { "bold" } else { "regular" })
  pad(left: inset * 1mm, top: if p.kind == "heading" { 8pt } else { 0pt }, bottom: if p.kind == "heading" { -3.85pt } else { 0pt },  // a heading stands nearer to what it is over
    par(justify: p.kind != "heading", first-line-indent: if p.at("indent", default: p.first and p.kind == "body") { (amount: 1em, all: true) } else { 0pt },
      { if p.n != none { raised(str(p.n)); h(.3em) }; for s in p.sentences { sentence(s, g, after: noted(s)) } }))
} }
// notes longer than the text
#context { let here = here().position().y; if d.low * 1pt > here { v(d.low * 1pt - here) } }
