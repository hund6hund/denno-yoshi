// A right-hand page laid out like the original beside it: the same size of page, the text above, the notes at the foot,
// every paragraph and every note beginning as high as on the left as long as there is room. For reading side by side; through.typ is for reading the translation alone.
#let d = json(bytes(sys.inputs.data))
#let main = ("Noto Serif CJK JP", "Noto Serif JP", "Yu Mincho").filter(f => f in d.fonts)
#let latin = ("Palatino Linotype", ..main)
#set page(width: d.w * 1pt, height: auto, margin: 0pt)
#set text(font: main, lang: "ja", top-edge: 0.8em, bottom-edge: -0.2em)
#let foreign(it) = text(font: latin, lang: d.language, hyphenate: true, it)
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
// g: where the lines of this block begin and end and how far apart they are, for the areas of the sentences
#let mark(id, end, g) = [#metadata((id: id, end: end, g: g))<at>]
#let sentence(s, g) = {
  if s.id != "" [#sym.zws#mark(s.id, false, g)#sym.wj]
  if s.before { text(fill: luma(d.pale))[…] }
  let body = s.parts.map(p => if type(p) == str { p } else {
    let how = p.at(2, default: "")
    if how == "em" { dotted(p.at(0)) } else if how == "gloss" { p.at(1) } else if how == "gloss-em" { dotted(p.at(1)) }
    else if how in ("italic", "spaced", "kept-em") { foreign(printed(p.at(0), how)) } else { foreign(p.at(0)) }
  }).join()
  if s.state == "raw" { text(fill: luma(d.pale), foreign(body)) } else if s.state == "ref" { foreign(body) } else { body }
  if s.after { text(fill: luma(d.pale))[…] }
  if s.state == "mine" { sym.wj + super(typographic: false, size: .5em, d.marks.mine) }
  if s.doubt { sym.wj + super(typographic: false, size: .6em, d.marks.doubt) }
  if s.warn { sym.wj + super(typographic: false, size: .5em, d.marks.warn) }
  if s.view != "" { sym.wj + super(typographic: false, size: .5em, s.view) }
  if s.at("second", default: false) { sym.wj + super(typographic: false, size: .5em, if s.view != "" { h(.5em) } + "Konj.\u{a0}II") }
  if s.he { sym.wj + super(typographic: false, size: .5em, d.marks.he) }
  if s.across != none and not s.after { text(size: .7em)[〔#s.across〕] }
  for (k, n) in s.numbers.enumerate() { sym.wj + super(typographic: false, size: .6em, str(n) + if k + 1 < s.numbers.len() { "," }) }
  if s.id != "" [#mark(s.id, true, g)#sym.zws]
  if s.state == "raw" or s.state == "ref" [ ]
}
#let scale(i) = if i.kind in ("quote", "note") and not i.foot { .9 } else { 1 }
#let make(i, size, lead) = if i.kind == "picture" { block(width: i.w * 1pt, height: i.h * 1pt, [#metadata((pdf: i.pdf, page: i.page, rect: i.rect, w: i.w, h: i.h))<picture>]) } else {  // the picture itself is put in by typeset.py
  let z = size * scale(i); let g = (x0: i.x0, x1: i.x1, size: z / 1pt, lead: lead)
  block(width: (i.x1 - i.x0) * 1pt, {
    set text(size: z, weight: if i.kind == "heading" { "bold" } else { "regular" })
    set par(leading: lead * 1em, justify: not i.center, first-line-indent: if i.first and i.kind not in ("heading", "figure") and not i.center { (amount: 1em, all: true) } else { 0pt })
    set align(if i.center { center } else { left })
    par({ if i.n != none { super(typographic: false, size: .75em, str(i.n)); h(.4em) }; i.sentences.map(s => sentence(s, g)).join() })
  })
}
// The gap between lines comes first, then the size of the letters: a line of 35 letters and more asks for three quarters of a letter or more, half a letter is the least.
// tries: ((size, gap, how far down it may go), …), the best first
#let fit(items, tries, shift) = {
  let last = none
  for (size, lead, limit) in tries {
    let y = 0.0; let at = (); let col = 0; let end = 0.0
    for i in items {
      if i.at("col", default: 0) != col { col = i.col; y = 0.0 }  // the other page of a spread
      y = calc.max(y, i.y + shift); at.push(y); y += measure(make(i, size, lead)).height / 1pt + lead * size / 1pt; end = calc.max(end, y)
    }
    last = (size: size, lead: lead, at: at, end: end)
    if end <= limit { return last }
  }
  last
}
#let u = d.unit * 1pt  // the letters follow the size of those in the original
#context {
  let foot = d.foot - 6
  let room = if d.notes.len() == 0 { 0 } else { calc.max(0, d.bottom - fit(d.notes, ((7.5 * u, .5, d.bottom),), 0).end) }  // the notes can move down so far
  let b = fit(d.body, ((10.5, .95), (10.5, .85), (10, .85), (10, .75), (9.5, .8), (9.5, .75), (9, .8), (9, .72), (8.5, .75)).map(((z, l)) => (z * u, l, foot))
    + ((9, .72), (8.5, .75), (8.5, .68), (8.5, .6), (8.5, .55)).map(((z, l)) => (z * u, l, foot + room)), 0)
  let shift = calc.max(0, b.end + 6 - d.foot)
  let n = fit(d.notes, ((8, .65), (8, .55), (7.5, .55), (7.5, .5), (7, .5), (7, .42), (6.5, .42), (6.5, .35)).map(((z, l)) => (z * u, l, d.bottom)), shift)
  block(width: 100%, height: calc.max(d.h, n.end + 20, b.end + 20) * 1pt, {
    place(top + left, dx: d.x0 * 1pt, dy: d.top * 1pt - 20pt, box(width: (d.x1 - d.x0) * 1pt, align(if d.even { left } else { right }, text(size: 8.5 * u, d.label))))
    for (i, y) in d.body.zip(b.at) { place(top + left, dx: i.x0 * 1pt, dy: y * 1pt, make(i, b.size, b.lead)) }
    if d.notes.len() > 0 { place(top + left, dx: d.x0 * 1pt, dy: (d.foot + shift) * 1pt, line(length: 48pt, stroke: .5pt)) }
    for (i, y) in d.notes.zip(n.at) { place(top + left, dx: i.x0 * 1pt, dy: y * 1pt, make(i, n.size, n.lead)) }
  })
}
