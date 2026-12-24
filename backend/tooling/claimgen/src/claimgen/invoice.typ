// The decoy: a contractor's invoice, sent in where a Proof of Loss belongs. It names
// the customer and the property, but holds none of the form's own fields.
#let record = json(bytes(sys.inputs.record))
#let printed(path) = record.fields.at(path).printed

#set document(title: "Synthetic invoice " + record.id, date: none)
#set page(paper: "us-letter", margin: 0.8in)
#set text(font: "Liberation Sans", size: 10pt, lang: "en", hyphenate: false)

#grid(columns: (1fr, auto),
  [#text(size: 16pt, weight: "bold")[Example Restoration & Drying] \
   Water removal, drying and repairs \
   (555) 555-0100],
  align(right)[#text(size: 20pt, weight: "bold")[INVOICE] \ No. 4471 \ Payable within 30 days],
)
#v(10pt)
#align(center, block(stroke: 1pt, inset: 5pt, text(weight: "bold")[SYNTHETIC SPECIMEN – NOT A REAL INVOICE]))
#v(10pt)
*Bill to* \
#printed("policyholder_name") \
#printed("property_street") \
#printed("property_city"), #printed("property_state") #printed("property_zip") \
#printed("phone") \
#printed("email")
#v(4pt)
Insurance policy: #printed("policy_number")
#v(14pt)
#table(
  columns: (1fr, auto, auto, auto), stroke: 0.5pt, inset: 6pt,
  align: (left, right, right, right),
  table.header([*Work*], [*Quantity*], [*Rate*], [*Total*]),
  [Pump out standing water], [6 h], [\$145.00], [\$870.00],
  [Remove wet drywall and insulation], [420 sq ft], [\$3.25], [\$1,365.00],
  [Dehumidifiers and air movers], [5 days], [\$310.00], [\$1,550.00],
  [Antimicrobial treatment], [420 sq ft], [\$1.10], [\$462.00],
  table.cell(colspan: 3, align: right)[*Total due*], [\$4,247.00],
)
#v(14pt)
Thank you for your business.
#place(bottom + left, text(size: 7pt)[Fictional data. Source Record #record.id])
