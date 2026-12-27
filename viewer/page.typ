// One right-hand page. Its content comes from Python as JSON in sys.inputs.data; nothing in here knows the paper.
// The design is that of migi-page-test.typ. Python reads back <at>: where each sentence begins and ends.
#import "@preview/marginalia:0.3.1" as m
#let d = json(bytes(sys.inputs.data))
#let main = ("Noto Serif CJK JP", "Noto Serif JP", "Yu Mincho").filter(f => f in d.fonts)
#let latin = ("Palatino Linotype", ..main)  // for the original: its quotation marks are not Japanese ones
#let foreign(it) = text(font: latin, lang: d.language, hyphenate: true, it)
#show: m.setup.with(inner: (far: 8mm, width: 0mm, sep: 6mm), outer: (far: 6mm, width: 60mm, sep: 6mm), top: 15mm, bottom: 12mm, clearance: 5pt)
// A line of 32 letters: reading gets no faster beyond 20 to 29 of them, and 40 is the most a horizontal line should have (W3C, Japanese text layout).
#let wide = 32 * 11pt / 1mm
#set page(width: (86 + wide) * 1mm, height: auto, header: none)
#set text(font: main, size: 11pt, lang: "ja", top-edge: 0.8em, bottom-edge: -0.2em)
#set par(leading: 0.9em, spacing: 1.5em,  // a third of a line more between paragraphs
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
// The original above its translation (glossary). Wider than the translation: room is made for it; far too wide: it follows in brackets.
#let gloss(o, t, up: .78em) = context {
  let small = text(size: calc.max(.5em.to-absolute(), 4.6pt), foreign(box(o)))
  let (a, b) = (measure(small).width, measure(t).width)
  if a > 32mm { t + [（] + text(size: .8em, foreign(o)) + [）] } else {
    box(width: calc.max(b, a + .4em.to-absolute()), align(center, { place(top + center, dy: -up, box(width: a, small)); t }))
  }
}
#let part(p, lang) = if type(p) == str { p } else if p.at(2, default: none) == "ref" { foreign(p.at(0)) } else if p.at(2, default: none) == "gloss" { gloss(p.at(0), p.at(1)) } else if p.at(2, default: "") == "gloss-em" { gloss(p.at(0), dotted(p.at(1)), up: 1.04em) } else if p.at(2, default: "") == "em" { dotted(p.at(0)) } else if p.at(2, default: "") in ("italic", "spaced") { foreign(printed(p.at(0), p.at(2))) } else {
  let foreign(it) = text(font: latin, lang: d.language, hyphenate: true, if p.at(2, default: "") == "kept-em" { emph(it) } else { it })
  // a word kept in the original; its translation above it, or after it when the two are too long to stand on each other
  let small = text(size: .55em, p.at(1))
  context if p.at(1) == "" or not d.small { foreign(p.at(0)) } else if measure(p.at(0)).width < 55mm {
    box[#set par(first-line-indent: 0pt)  // else the box begins like a paragraph, with a gap before the word
      #foreign(p.at(0))#place(top + center, dy: -.72em, box(width: 55mm, align(center, small)))]
  } else { foreign(p.at(0)) + [（] + text(size: .8em, p.at(1)) + [）] }
}
#let raised(t) = super(typographic: false, size: .6em, t)
#let sentence(s, g, after: none) = {
  if s.id != "" { begin(s.id, g) }
  let body = s.parts.map(p => part(p, d.language)).join()
  if s.state == "raw" { text(fill: luma(d.pale), foreign(body)) } else if s.state == "ref" { foreign(body) } else { body }
  if s.state == "mine" { sym.wj + super(typographic: false, size: .5em, d.marks.mine) }
  if s.doubt { sym.wj + super(typographic: false, size: .6em, d.marks.doubt) }
  if s.warn { sym.wj + super(typographic: false, size: .5em, d.marks.warn) }
  if s.view != "" { sym.wj + super(typographic: false, size: .5em, s.view) }
  if s.he { sym.wj + super(typographic: false, size: .5em, d.marks.he) }
  if s.across != none { text(size: .7em)[〔#s.across〕] }
  after  // the numbers of its notes stay with the sentence
  if s.id != "" { mark(s.id, true, g) }
  if s.state in ("raw", "ref") [ ]
}
#let c = counter("note")
#let margin(n) = m.note(counter: c, anchor-numbering: (..) => raised(str(n.n) + if n.last { "" } else { "," }), numbering: (..) => none, shift: true, keep-order: true,
  text-style: (size: 8pt, font: main), par-style: (leading: .65em, spacing: .65em, justify: false, first-line-indent: 0pt),
  block-style: (width: 100%))[#strong(str(n.n))#h(.5em)#n.sentences.map(s => sentence(s, lines(20 + wide, 80 + wide, 8, .65))).join()#if n.label != none { text(size: .9em)[〔#n.label〕] }]
#let noted(s) = { for n in s.notes { sym.wj + margin(n) + sym.wj }; if s.numbers.len() > 0 { sym.wj + raised(s.numbers.map(str).join(",")) } }

#place(top + right, dy: -7mm, text(size: 8pt)[#d.label#h(1em)#text(fill: luma(d.pale))[#d.at("place", default: "PDF " + str(d.page))]])
#for p in d.paragraphs {
  let (inset, size) = if p.kind in ("quote", "literature", "note") { (6, 10) } else if p.kind == "lead" { (0, 8) } else { (0, 11) }
  let g = lines(14 + inset, 14 + wide, size, .9)
  set text(size: size * 1pt, weight: if p.kind == "heading" { "bold" } else { "regular" })
  pad(left: inset * 1mm, top: if p.kind == "heading" { 8pt } else { 0pt },
    par(justify: p.kind not in ("heading", "lead"), first-line-indent: if p.first and p.kind == "body" { (amount: 1em, all: true) } else { 0pt },
      { if p.n != none { raised(str(p.n)); h(.3em) }; for s in p.sentences { sentence(s, g, after: noted(s)) } }))
}
// notes longer than the text: Python has measured the page once and says how far down the last of them ends
#context { let here = here().position().y; if d.low * 1pt > here { v(d.low * 1pt - here) } }
