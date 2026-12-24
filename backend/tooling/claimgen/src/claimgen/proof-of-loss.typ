// Page 1 of a synthetic Proof of Loss. Layout after FEMA form FF-206-FY-21-108
// (a US government work); no seal or logo, and stamped as a specimen.
// Three layouts: "typed"; "handwritten", the same form filled in with a pen; and
// "shifted", another edition: other box widths, spacing and order inside sections.
#let record = json(bytes(sys.inputs.record))
#let shifted = record.layout == "shifted"
#let handwritten = record.layout == "handwritten"
#let ink = if handwritten { rgb("#1b2a6b") } else { black }
// What the Policyholder filled in, as opposed to what the form says.
#let entry(value) = if value == none { [] } else if handwritten {
  text(font: "Caveat", size: 13.5pt, weight: 500, fill: ink, value)
} else { text(size: 9.5pt, value) }
#let printed(path) = entry(record.fields.at(path).printed)
#let in-order(..items) = if shifted { items.pos().rev() } else { items.pos() }

#set document(title: "Synthetic Proof of Loss " + record.id, date: none)
#set page(paper: "us-letter", margin: (x: 0.5in, y: 0.4in))
#set text(font: "Liberation Sans", size: 9pt, lang: "en", hyphenate: false)
#set par(leading: if shifted { 0.55em } else { 0.45em }, spacing: 0.6em)

#let line-field(label, value: []) = grid(
  columns: (auto, 1fr), column-gutter: 4pt, align: bottom,
  text(weight: "bold", label),
  box(width: 100%, stroke: (bottom: 0.5pt), inset: (bottom: 2pt, left: 2pt), height: 13pt, align(bottom, value)),
)
#let box-mark(marked) = box(width: 8pt, height: 8pt, stroke: 0.6pt, baseline: 1pt, if marked {
  // A pen doesn't stop at the edge of the box.
  let out = if handwritten { 2pt } else { 0pt }
  place(line(start: (1pt - out, 1pt), end: (7pt + out, 7pt), stroke: 1.1pt + ink))
  place(line(start: (7pt, 1pt - out), end: (1pt, 7pt + out / 2), stroke: 1.1pt + ink))
})
#let option(path, label) = [#box-mark(record.fields.at(path).printed == label) #h(2pt) #label]
#let options(path, columns, ..labels) = grid(
  columns: columns, column-gutter: 8pt, row-gutter: 5pt,
  ..in-order(..labels).map(label => option(path, label)),
)
#let section(title) = block(width: 100%, fill: luma(225), inset: 3pt, above: 7pt, below: 5pt, text(weight: "bold", title))

#place(top + right, text(size: 8pt)[Policyholder-Prepared])
#align(center)[
  DEPARTMENT OF HOMELAND SECURITY \
  Federal Emergency Management Agency \
  National Flood Insurance Program \
  #text(size: 13pt, weight: "bold")[PROOF OF LOSS] \
  BUILDING AND CONTENTS
]
#align(center, block(stroke: 1pt, inset: 4pt, text(weight: "bold")[SYNTHETIC SPECIMEN – NOT A FEMA FORM]))
*Submission:* #box-mark(true) #h(2pt) Initial #h(10pt) #box-mark(false) #h(2pt) Amended

#section[POLICYHOLDER]
#grid(
  columns: if shifted { (1fr, 1.2fr) } else { (1.35fr, 1fr) }, column-gutter: 16pt,
  ..in-order(
    stack(spacing: 5pt, ..in-order(
      line-field("POLICYHOLDER:", value: printed("policyholder_name")),
      line-field("PROPERTY ADDRESS:", value: printed("property_street")),
      grid(columns: (1.6fr, 0.8fr, 1fr), column-gutter: 6pt,
        line-field("CITY:", value: printed("property_city")),
        line-field("STATE:", value: printed("property_state")),
        line-field("ZIP:", value: printed("property_zip"))),
      line-field("MAILING ADDRESS:", value: entry("Same as property address")),
      line-field("EMAIL #1:", value: printed("email")),
      line-field("EMAIL #2:"),
    )),
    stack(spacing: 5pt, ..in-order(
      line-field("POLICY NO.:", value: printed("policy_number")),
      line-field("CLAIM/FILE NO.:"),
      line-field("DATE OF LOSS:", value: printed("date_of_loss")),
      line-field("TIME OF LOSS:"),
      line-field("PHONE NO.:", value: printed("phone")),
    )),
  ),
)

#section[How flood loss happened:]
#options("cause_of_loss", (1fr,),
  "Unusual and rapid accumulation or runoff of surface waters from any source",
  "Overflow of inland or tidal waters",
  "Mudflow from loss of brush cover and excessive rain",
  "Water containment system break, backup or release (e.g., dam, reservoir, levee, water supply or sewer system)",
  "Land collapse/subsidence along a shore from erosion/undermining caused by waves/currents > anticip. levels",
  "No flood damage (Loss Avoidance Measures only)",
)

#section[Building type:]
#options("building_type", (1fr, 1fr),
  "Residential single-family dwelling",
  "Residential 2-4 family building",
  "Residential multi-family (5-or-more) building",
  "Residential multi-family (mixed-use) building",
  "Residential condominium building",
  "Non-residential building (business)",
  "Non-residential building (other than a business)",
)

#section[Ownership/use:]
#options("occupancy", (1fr, 1fr),
  "Owner-occupied (principal residence)",
  "Owner-occupied (seasonal residence)",
  "Owner-occupied (commercial use)",
  "Owner-occupied (municipal use)",
  "Owner-unoccupied",
  "Tenant-occupied",
)

#section[AMOUNTS]
#table(
  columns: if shifted { (1.2fr, 1.1fr, 0.8fr, 1.2fr) } else { (1.6fr, 1fr, 1fr, 1fr) }, stroke: 0.5pt,
  inset: if shifted { 6pt } else { 5pt },
  align: (left, right, right, right),
  table.header([*COVERAGE / BENEFIT TYPE*], [*AMOUNT OF COVERAGE*], [*DEDUCTIBLE*], [*AMOUNT CLAIMED*]),
  [COVERAGE A – BUILDING PROPERTY],
  printed("coverage_a.amount_of_coverage"), printed("coverage_a.deductible"), printed("coverage_a.amount_claimed"),
  [COVERAGE B – PERSONAL PROPERTY],
  printed("coverage_b.amount_of_coverage"), printed("coverage_b.deductible"), printed("coverage_b.amount_claimed"),
  table.cell(colspan: 3, align: right)[*NET AMOUNT CLAIMED:*], printed("net_amount_claimed"),
)

#block(above: 8pt, below: 14pt)[
  I state under oath that the loss did not come from any act or design of mine, that nothing was
  done to break the terms of the policy, that everything named here belonged to the property at the
  time of the loss, and that no attempt was made to deceive the insurer.
]

// Drawn, not typed: a signature is ink, and the page also prints the name.
#let scribble = box(width: 130pt, height: 24pt, curve(
  stroke: 1.2pt + rgb("#1b2a6b"),
  curve.move((4pt, 18pt)),
  curve.cubic((10pt, -6pt), (18pt, 2pt), (14pt, 20pt)),
  curve.cubic((20pt, 2pt), (30pt, 0pt), (28pt, 18pt)),
  curve.cubic((34pt, 6pt), (42pt, 10pt), (40pt, 18pt)),
  curve.cubic((50pt, 4pt), (54pt, 22pt), (60pt, 12pt)),
  curve.cubic((70pt, 2pt), (72pt, 24pt), (82pt, 12pt)),
  curve.cubic((92pt, 6pt), (100pt, 20pt), (126pt, 8pt)),
))
#let signed = record.fields.signature_present.value == "true"
#grid(
  columns: if shifted { (1fr, 1.4fr) } else { (1.6fr, 1fr) }, column-gutter: 16pt, row-gutter: 8pt,
  ..in-order(
    grid(columns: (auto, 1fr), column-gutter: 4pt, align: bottom,
      text(weight: "bold")[POLICYHOLDER SIGNATURE:],
      box(width: 100%, height: 26pt, stroke: (bottom: 0.5pt), if signed { scribble })),
    align(bottom, line-field("DATE SIGNED:", value: printed("date_signed"))),
  ),
  line-field("OWNER NAME:", value: printed("policyholder_name")),
  line-field("OWNER TITLE:", value: entry("Policyholder")),
)
#place(bottom + left, text(size: 7pt)[Fictional data. Layout after FEMA form FF-206-FY-21-108. Source Record #record.id])
