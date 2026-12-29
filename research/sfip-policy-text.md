# The Policy text: clause structure and payout rules

Research for [#149](https://github.com/hslev/aip-c01-capstone/issues/149) (child of map #148, Settlement Recommendation). Researched 2026-12-29. Findings, not decisions: § 9 lists what later tickets must decide.

## Short answer

- **Edition.** The current Policy is the Standard Flood Insurance Policy (SFIP), Dwelling Form, **F-122 / October 2021**. The authoritative text is **44 CFR part 61, Appendix A(1)**, last amended with effect from 2021-10-01.
- **Reuse.** We may commit and redistribute it. The eCFR XML of the appendix (79 KB) is beside this file.
- **Structure.** Ten articles, I to X, with nested numbered clauses. The printed numbering gives **492 unique clause paths**, such as `III.A.8.a.3` and `VII.R.4.a.2`, in the style the Policy uses to cite itself. About 35 paragraphs have no number and need a rule.
- **Payout.** Decide per item: is it insured, under Coverage A or B, does a location limit apply, is it excluded, and is it settled at replacement cost (RC) or actual cash value (ACV)? Then apply special limits, the deductible and the coverage limit, in that order (§ 3.9).
- **Missing facts.** None of the 21 fields describes an item or where it stood. They also lack the dwelling's full replacement cost, basement or elevated-building status, flood zone, manufactured-home status, detached-garage use and other insurance.
- **Buildings.** The Dwelling Form insures buildings of one to four families and single condominium units. It doesn't insure our `multi_family` or `non_residential` buildings. `condominium` is ambiguous.
- **Proof of Loss.** It must be sent within 60 days after the loss, signed and sworn to by the policyholder. Only FEMA can extend that. The insurer can't.

## 1. Edition, source and reuse

| Question | Finding | Source |
|---|---|---|
| Edition | "F-122 / October 2021". FEMA applies it to "All NFIP claims reported on or after" 2021-10-01 | [FEMA PDF](https://www.fema.gov/sites/default/files/documents/fema_F-122-Dwelling-SFIP_2021.pdf), [underwriting forms page](https://www.fema.gov/flood-insurance/find-form/underwriting) |
| Legal text | 44 CFR part 61, Appendix A(1), current as of 2026-12-23 | [eCFR](https://www.ecfr.gov/current/title-44/chapter-I/subchapter-B/part-61/appendix-Appendix%20A(1)%20to%20Part%2061) |
| Last substantive change | 2021-10-01. The three later eCFR entries (2023, 2024) are marked non-substantive | [eCFR versions API](https://www.ecfr.gov/api/versioner/v1/versions/title-44.json?part=61) |
| Machine-readable form | XML, using `HD1`–`HD3` for headings and one `P` per clause. The request must allow compression | [eCFR XML](https://www.ecfr.gov/api/versioner/v1/full/2026-12-23/title-44.xml?part=61) |

**The two texts match.** A word-level comparison of the PDF and the eCFR found two differences besides titles, the citation line and the signature block:

- The PDF numbers the "combined coverage payment" paragraph as `VII.B.3`. The eCFR leaves it unnumbered after `VII.B.2.b`.
- In `VIII.D.3.c` the PDF refers to "VIII.D.4.b" and the eCFR to "VIII.D.3.b". The eCFR reference is the one that points at an existing clause.

**Redistribution is allowed:**

- Copyright "is not available for any work of the United States Government" ([17 U.S.C. § 105](https://www.law.cornell.edu/uscode/text/17/105)).
- "Any person may reproduce or republish, without restriction, any material appearing in any regular or special edition of the Federal Register" ([1 CFR 2.6](https://www.law.cornell.edu/cfr/text/1/2.6)). The CFR is one of those special editions, and the SFIP rules were published in the Federal Register itself ([85 FR 43946](https://www.federalregister.gov/documents/2020/07/20/2020-09260/national-flood-insurance-program-conforming-changes-to-reflect-the-biggert-waters-flood-insurance)).
- FEMA says most of its site "is free of copyright and may be copied and distributed without permission", and appreciates a citation and link. The DHS seal and marks have separate rules ([reuse policy](https://www.fema.gov/about/website-information)). The XML contains no images.

The committed file is the unmodified `DIV9` element for Appendix A(1), cut from the part 61 XML. SHA-256: `76d2bd2ef72c2221b4d17dd23b4eaa3eb6531345dfa279c4d54db41cf0c837e0`.

**The text may later leave the CFR.** FEMA proposed a separate Homeowner Flood Form in 2024 ([89 FR 8282](https://www.federalregister.gov/documents/2024/02/06/2024-02204/national-flood-insurance-program-standard-flood-insurance-policy-homeowner-flood-form)). The 2026 regulatory agenda now plans a second proposal "to remove the text of each SFIP from regulation", dated 11/2027 and listed under Long-Term Actions ([RIN 1660-AB06](https://www.reginfo.gov/public/do/eAgendaViewRule?pubId=202510&RIN=1660-AB06)). A pinned copy with its date protects us from that.

## 2. Structure and citation ids

| Article | Content | Numbered clauses |
|---|---|---|
| I | Agreement | 14 |
| II | Definitions | 50 |
| III | Property Insured: A Building, B Personal Property, C Other Coverages, D Increased Cost of Compliance | 157 |
| IV | Property Not Insured | 19 |
| V | Exclusions | 38 |
| VI | Deductibles | 7 |
| VII | General Conditions (G Requirements in Case of Loss, J Loss Payment, R Loss Settlement) | 167 |
| VIII | Nullification, Cancellation, Non-Renewal | 38 |
| IX, X | Liberalization; What Law Governs | 1 each |

Counts come from a script over the eCFR XML and include every level, headings too.

**Candidate id.** Join the printed labels from article to clause with dots and drop the brackets: `III.B.8.c`, `IV.5.a`, `V.D.5.a`. In the current text:

- All 492 paths are unique, and 381 of them are leaves.
- The Policy cites itself this way ("III.C.2.b", "II.C.6.a", "R.4.a.2"), and so does the Claims Manual, so an Adjuster can look an id up in the PDF.
- Paths are only stable within an edition. The Proof of Loss clause was VII.J.4 in the earlier edition and is VII.G.4 now, and [FEMA's own form still cites the old number](https://github.com/hslev/aip-c01-capstone/blob/research/nfip-proof-of-loss/research/nfip-proof-of-loss.md). An id therefore needs the edition with it.

**Traps for a parser or chunker:**

- **Labels are plain text.** The XML has no nesting below the headings, so depth must be worked out from the label style (`A.`, `1.`, `a.`, `(1)`, `(a)`, `(i)`).
- **The levels are uneven.** Article IV goes straight to `1.`, and `VII.C` goes straight to `a.`.
- **`I.` is ambiguous.** It's Article I and also section `VII.I`. The heading tag tells them apart.
- **About 35 paragraphs have no label.** Most are lead-ins ("We do not insure any of the following:"). Some change the outcome:
  - after `V.D.5.c`: the "unless there is a flood in the area" exception, which covers all of `V.D.5`
  - after `V.C.6`: the mudflow exception to the earth-movement exclusion
  - after `VI.A`: the double deductible for a building without walls and a roof
  - after `VII.R.4.a.2`: the proportion formula
- **A leaf often means nothing alone.** `III.A.8.a.3` is a list entry that needs the lead-in at `III.A.8`.

**Size.** About 13,000 words (77 KB as plain text).

## 3. Rules that decide a payout

Clause numbers are the eCFR's. All quotes in this section are from [Appendix A(1)](https://www.ecfr.gov/current/title-44/chapter-I/subchapter-B/part-61/appendix-Appendix%20A(1)%20to%20Part%2061) unless a manual page is given. "Manual" is the [NFIP Claims Manual, June 2025](https://www.fema.gov/sites/default/files/documents/fema_nfip_claims-manual_062025.pdf), cited by PDF page.

### 3.1 The basic test

- `I.C`: "We will pay you for direct physical loss by or from flood to your insured property", if premiums are paid, the terms are met and the information given was accurate.
- `II.C.14`: "There must be evidence of physical changes to the property."
- `II.B` defines flood: two or more acres of normally dry land, or two or more properties, one of them yours.

### 3.2 Coverage A or Coverage B

| Rule | Clause |
|---|---|
| Dwelling, attached additions, materials stored in an enclosed building | `III.A.1`, `.2`, `.4` |
| Detached garage: at most 10% of the dwelling limit, which it uses up. None if used for residential, business or farming purposes | `III.A.3` |
| Coverage A only: among others, built-in dishwashers and microwaves, carpet permanently installed over **unfinished** flooring, central air conditioners, furnaces, hot water heaters, light fixtures, installed cabinets, ranges, **refrigerators** | `III.A.7.a`–`t` |
| Coverage B: property inside a building at the described location, owned by the policyholder or household family | `III.B.1` |
| Coverage B only: among others, window air conditioners, carpet over **finished** flooring, **clothes washers and dryers**, food freezers other than walk-in, portable microwaves and dishwashers | `III.B.4.a`–`g` |
| Tenant: own stove and refrigerator fall under Coverage B. Improvements up to 10% of the B limit | `III.B.6` |
| Condominium unit owner: interior walls, floor and ceiling up to 10% of the B limit | `III.B.7` |

So the same item can change sides on how it's installed, what lies under it, or whether the policyholder is a tenant.

### 3.3 Basement and elevated-building limits

These apply "in a basement regardless of the zone", and below the lowest elevated floor of an elevated **post-FIRM** building in Zones A1-A30, AE, AH, AR, AR/A, AR/AE, AR/AH, AR/A1-A30, V1-V30 or VE. (FIRM is the Flood Insurance Rate Map.)

- **Basement** (`II.C.5`): "Any area of a building, including any sunken room or sunken portion of a room, having its floor below ground level on **all sides**" (emphasis mine). A walk-out lower level isn't one.
- **Building items** (`III.A.8`): "Coverage is limited to the following": 17 listed kinds, "if installed in their functioning locations and, if necessary for operation, connected to a power source", plus clean-up. The list includes furnaces and hot water heaters, central air conditioners, sump pumps, breaker boxes, outlets, stairways and foundations.
- **Drywall** (`III.A.8.a.3`): only "Drywall for walls and ceilings **in a basement** and the cost of labor to nail it, unfinished and unfloated and not taped, to the framing" (emphasis mine).
- **Contents** (`III.B.5`): only window air conditioners, washers and dryers, and food freezers with their food.
- **Everything else there is unpaid**, since the lists are closed. The manual says "The SFIP only covers items specifically listed under this provision" (p. 137).
- An item that starts at or below the lowest elevated floor is limited as a whole, but some finishes above the line can be paid (p. 137).

### 3.4 Property not insured, and exclusions

`IV` lists 16 kinds. The likeliest on a household claim:

- `IV.1` personal property not inside a building
- `IV.5` self-propelled vehicles, except unlicensed ones used mainly to service the location or to assist handicapped persons, while inside a building
- `IV.6` land, lawns, trees, plants, animals
- `IV.7` money, securities, valuable papers
- `IV.8` underground structures, wells and septic systems
- `IV.9` walks, decks, driveways and patios "located outside the perimeter, exterior walls of the insured building"
- `IV.10` containers such as fuel tanks (but `III.A.8.a.7` insures fuel tanks in a basement or below an elevated floor)
- `IV.12` fences, retaining walls, docks
- `IV.13` aircraft and watercraft
- `IV.14` hot tubs that aren't bathroom fixtures, and swimming pools

`V` excludes causes and kinds of loss:

- `V.A` economic loss: revenue, loss of use, additional living expenses, code upgrades
- `V.B` a flood already in progress when cover was bought
- `V.C` earth movement, even if caused by flood
- `V.D.3` rain, snow and water spray
- `V.D.4` moisture or mold mainly from a condition confined to the dwelling or within the policyholder's control, including "Failure to inspect and maintain the property after a flood recedes"
- `V.D.5` sewer backup, sump overflow and seepage, "unless there is a flood in the area and the flood is the proximate cause"
- `V.D.7` power failure, unless flood damaged equipment on the described location
- `V.D.8` theft, fire, wind

### 3.5 Special limits

- `III.B.8`: "We will pay no more than **$2,500 for any one loss to one or more** of the following kinds" (emphasis mine): art, photographs and collectibles; rare books; jewelry, watches and precious metals; furs; "Personal property used in any business". It's **one shared cap**, not one per kind. The manual applies it to "the aggregate ACV of all applicable contents" (p. 146).
- `III.B.9`: "We will pay only for the functional value of antiques."
- `VII.A` pair and set: replacement less depreciation, or a fair proportion of the set's value, at the insurer's option. The manual doesn't pay "To replace undamaged upper cabinets to match damaged lower cabinets" (p. 164).

### 3.6 Replacement cost or actual cash value

ACV is "The cost to replace an insured item of property at the time of loss, less the value of its physical depreciation" (`II.C.2`).

| Property | Method | Clause |
|---|---|---|
| Single-family dwelling, principal residence, insured to at least 80% of full replacement cost **or** to the NFIP maximum | Replacement cost | `VII.R.1.a`, `R.2` |
| The same, insured below both | The greater of ACV and a proportion of the repair cost | `VII.R.4.a` |
| Manufactured home or travel trailer, principal residence, at least 16 ft wide and 600 sq ft, beyond economic repair | The least of replacement cost, 1.5 × ACV and the limit | `VII.R.3` |
| Dwelling that isn't the principal residence | ACV | `VII.R.4.i` |
| Two-, three- or four-family dwelling | ACV | `VII.R.4.b` |
| Unit not used only as a single-family dwelling | ACV | `VII.R.4.c` |
| Detached garage | ACV | `VII.R.4.d` |
| **All personal property** | ACV | `VII.R.4.e` |
| **Appliances, carpets and carpet pads**, even under Coverage A | ACV | `VII.R.4.f` |
| Outdoor awnings, antennas and equipment; abandoned debris | ACV | `VII.R.4.g`, `.h` |

- **Principal residence** (`II.C.25`): lived in for at least 80% of the 365 days before the loss, or of the ownership period if shorter.
- **NFIP maximum**: $250,000 building and $100,000 residential contents in the Regular Program. For a single-family building, a community in the Emergency Program has $35,000, or $50,000 in Alaska, Guam, Hawaii and the U.S. Virgin Islands ([44 CFR 61.6](https://www.ecfr.gov/current/title-44/section-61.6)).
- **Paying before repair**: `VII.R.2.c` says no replacement-cost liability "unless and until actual repair or replacement is completed" once the cost passes $1,000 or 5% of the insurance. The manual relaxes this: the insurer "does not have to withhold the recoverable depreciation" (p. 171).
- **Proportion** (`VII.R.4.a.2`): insurance carried ÷ the lesser of 80% of full replacement cost and the NFIP maximum. Manual example, p. 172: ($92,000 ÷ $108,000) × $50,500 − $2,000 = $41,018.52.
- **Depreciation has no table.** The manual asks for a rate "based on the age and physical condition of each item", forbids one lump-sum rate, and applies depreciation to material, labor, overhead, profit and tax (pp. 80–81). I found no useful-life schedule in the Policy or the manual.
- **Replacement-cost items are depreciated too**, so the recoverable part can be shown (p. 81).

### 3.7 Deductibles and limits

- `VI.A`: "we will pay only that part of the loss that exceeds your deductible amount, subject to the limit of liability that applies."
- `VI.B`: separate deductibles for building and personal property.
- **Deductible first, then the limit.** Manual, p. 168: a $110,000 loss, $5,000 deductible and $100,000 limit pays $100,000.
- **Special-limit excess doesn't absorb the deductible** (pp. 146, 168).
- `VI.C`: no deductible for loss avoidance, condominium loss assessments or Coverage D. Debris removal isn't on that list.
- `VII.L`: salvage the policyholder keeps reduces the payment.
- `VII.B`: other flood insurance shares the loss.

**Don't deduct twice.** The amount claimed on form -108 is already net of the deductible and capped at the coverage amount ([earlier findings, § 2.8](https://github.com/hslev/aip-c01-capstone/blob/research/nfip-proof-of-loss/research/nfip-proof-of-loss.md)). A payout built from items must start from gross item costs and be compared with the claimed amount only at the end.

### 3.8 Coverage C and Coverage D

| Benefit | Limit | Clause |
|---|---|---|
| Debris removal | Within the A or B limit. Own labor at the Federal minimum wage | `III.C.1` |
| Sandbags, supplies, labor | $1,000, and only if flood is imminent and there is flooding nearby or an official order | `III.C.2.a` |
| Property removed to safety | $1,000 for moving it. Property stays insured there for 45 days | `III.C.2.b` |
| Condominium loss assessments | Up to the A limit, with exclusions | `III.C.3` |
| Coverage D, Increased Cost of Compliance | $30,000, for elevating, floodproofing, relocating or demolishing | `III.D` |

- None of Coverage C raises the A or B limit.
- Coverage A plus D can't exceed the statutory maximum (`III.D.2`).
- Coverage D needs a building damaged to at least 50% of market value, or a repetitive loss, and a local ordinance being enforced (`III.D.3.a`). It pays only once the work is done (`III.D.5.e`), and has its own Proof of Loss (manual, p. 88).

### 3.9 Order of calculation

My synthesis of the clauses above, for each coverage:

1. Drop items that are not insured, excluded, or outside a basement or elevated-floor list.
2. Price each remaining item at replacement cost.
3. Subtract depreciation. Mark it recoverable only for building items settled at replacement cost.
4. Cap the special-limit group at $2,500, and garages and improvements at their 10%. The manual confirms cap-before-deductible for the special limits only; I found no stated order for the 10% caps.
5. Subtract the coverage's deductible once.
6. Cap at the coverage limit.

## 4. Facts each rule needs, against our 21 fields

The fields are in `backend/claims-handling/core/src/claims_handling/domain/field_definition.py`.

### Facts about an item (all missing)

| Fact | Rules that need it |
|---|---|
| Description and category | `III.A.7`, `III.B.4`, `III.B.8`, `IV`, `VII.R.4.f` |
| Quantity and replacement cost | `VII.G.3`, `VII.R` |
| **Age and condition** | `II.C.2` ACV |
| **Location**: basement, below the lowest elevated floor, above it, detached garage, outside, moved to safety | `III.A.8`, `III.B.1`, `III.B.5`, `IV.1`, `IV.9`, `III.A.3`, `III.C.2.b` |
| Building or contents, and how installed: built-in or portable, carpet over finished or unfinished floor | `III.A.7`, `III.B.4` |
| Installed in its functioning location and connected to power | `III.A.8.a`, `III.B.5` |
| Used in a business; antique; part of a set | `III.B.8.e`, `III.B.9`, `VII.A` |
| Owner: household, guest, tenant, association | `III.B.1`, `III.B.6`, `IV.16` |
| Cause of this item's damage: flood, seepage, wind, neglect | `V.C`, `V.D` |
| Already damaged and unrepaired from an earlier flood | `VII.H.2.e`; manual, p. 81 |

The first two rows are close to what the Policy already asks of the policyholder: an inventory "showing the quantity, description, actual cash value, and amount of loss" (`VII.G.3`). It doesn't ask for age or location.

### Facts about the building or the Policy

| Fact | Have it? | Rules |
|---|---|---|
| Limits and deductibles for A and B | Yes | `VI`, `VII.R` |
| Date and cause of loss | Yes, one cause for the whole claim | `II.B`, `V` |
| Single-family or two-to-four | Yes, `building_type` | `VII.R.1.a`, `R.4.b` |
| Principal residence | Partly: `occupancy` has a claimed "principal residence", not the 80% test | `II.C.25` |
| Policyholder is a tenant | Unclear: `tenant_occupied` could be a landlord's or a renter's claim | `III.B.6` |
| **Full replacement cost of the dwelling** | No | 80% test, `VII.R.1.a.2` |
| **Has a basement; is elevated** | No | `III.A.8`, `III.B.5` |
| **Post-FIRM, and flood zone** | No | the same limits, for elevated buildings |
| Manufactured home, and its size | No | `VII.R.3` |
| Detached garage and its use | No | `III.A.3` |
| Under construction | No | `III.A.5`, `VI.A` |
| Other insurance, including the condominium association's policy | No, though form -108 asks for other insurance | `VII.B`, `I.G` |
| Policy application or effective date | No | `V.B` |
| Regular or Emergency Program | No | NFIP maximum |
| Mortgagees | No, though the form asks. They affect who is paid, not how much | `VII.N` |

**The 80% test has a shortcut.** A Coverage A amount at the NFIP maximum passes without knowing the replacement cost. Below it, the method can't be settled from our data.

## 5. Buildings, against our building types

The Policy "insures the following types of property only" (`I.A`):

1. "A one to four family residential building, not under a condominium form of ownership;"
2. "A single-family dwelling unit in a condominium building; and"
3. "Personal property in a building."

| Our code | Under the Dwelling Form |
|---|---|
| `single_family` | Building insured. RC, proportional, special or ACV. A manufactured home can't be told apart |
| `two_to_four_family` | Building insured, always ACV |
| `multi_family` | **Building not insured**: five or more units belong on the General Property Form. A renter's contents can be |
| `condominium` | **Ambiguous.** One unit is insured. The whole building belongs on the Residential Condominium Building Association Policy (RCBAP). The form's box says only "Residential condominium building" |
| `non_residential` | **Building not insured**: General Property Form |

- FEMA issues the Dwelling Form to "homeowners, residential renters and condominium unit-owners or owners of residential buildings containing two to four units", and the General Property Form for residential buildings of five or more units and non-residential ones ([forms page](https://www.fema.gov/flood-insurance/find-form/underwriting)).
- `I.A.3` read alone would allow contents in any building, so a rule should turn on **building coverage**, not reject the whole Claim.
- Our `multi_family` also holds the form's "mixed-use" choice.
- A unit insured by both this Policy and an RCBAP gets at most $250,000 combined, and no item is paid twice (`I.G`).
- In a cooperative, shareholders can insure contents but not their unit (manual, p. 63).

Also never insured, whatever the type: buildings entirely over water built or substantially improved after 1982-09-30 (`IV.2`), boathouses and open structures (`IV.3`), most recreational vehicles (`IV.4`), most buildings with over 49% of their value below ground (`IV.11`), and property barred by the coastal barrier acts (`IV.15`). A building needs "two or more outside rigid walls and a fully secured roof" and a permanent site (`II.C.6.a`).

## 6. What the Policy requires of a Proof of Loss

**The clause, `VII.G.4`:** "Within 60 days after the loss, send us a proof of loss, which is your statement of the amount you are claiming under the policy signed and sworn to by you, and which furnishes us with the following information:" (a) date and time of loss, (b) how it happened, (c) interests in the property, (d) other insurance, (e) changes in title or occupancy, (f) building specifications and detailed repair estimates, (g) mortgagees and lienholders, (h) who occupied the building and why, (i) the inventory of damaged personal property.

- **Deadline.** 60 days after the **loss**. An adjuster failing to supply the form is no excuse (`VII.G.7`).
- **Signature.** The policyholder, or a deceased policyholder's executor, "is the only person who can sign" (manual, p. 121). Electronic signatures are fine.
- **Sworn.** The policyholder signs "under penalty of perjury" (p. 88). "POL forms do not have to be notarized" (p. 89). Form -108 prints that declaration above the signature.
- **More than one.** An amended Proof of Loss is due "within 60 days of the date of the loss" too (`VII.J.2.c`). So is one for additional payment (manual, p. 88).
- **Amount.** FEMA's oversight lists "Values on POL do not match loss settlement" as a violation (p. 214), and paying for further damage needs a supplemental Proof of Loss (p. 89).
- **Replacement.** The insurer may accept the adjuster's report instead, but the policyholder "must sign" it (`VII.G.9`).
- **A separate clock.** A policyholder paid at ACV first has 180 days after the loss to give notice of a replacement-cost claim (`VII.R.2.d`).

**How the deadline moves:**

- No provision can be waived "without the express written consent of the Federal Insurance Administrator" (`VII.C`; also [44 CFR 61.13(d)](https://www.ecfr.gov/current/title-44/section-61.13)).
- "The NFIP insurer does not have authority to extend the time for filing a POL" (manual, p. 89).
- **For one claim:** the insurer asks FEMA for a waiver and needs approval "before issuing payment" (pp. 89, 97).
- **For an event:** FEMA extends it for everyone affected. For Hurricane Helene it went "from the standard 60 days to 120 days from the date of loss", and insurers could pay on the adjuster's report without a signed Proof of Loss ([FEMA release, 2024-10-10](https://www.fema.gov/press-release/20241010/fema-extends-renewal-period-flood-insurance-policyholders-seven-states)).

**What our fields can check:**

- `signature_present` shows a signature, not whose it is.
- `date_signed` − `date_of_loss` > 60 proves lateness, barring an extension. **It can't prove timeliness**, because the Policy counts when the Proof of Loss was sent, and we record no sent or received date from the policyholder.
- `date_signed` before `date_of_loss` is an error worth flagging.

## 7. Surprises

1. **The deadline check is one-sided** (§ 6), and a fixed 60 days would wrongly flag claims from events FEMA extended.
2. **Location matters as much as category.** Without a basement or elevated-floor answer, an item on the lowest level can't be judged. A flood zone and post-FIRM status are needed only for elevated buildings.
3. **RC and ACV mix within one building.** Appliances and carpets are ACV even when the dwelling is RC.
4. **"Policy" is narrower in our glossary than in the text.** `II.C.22` says it's the printed form **plus** the application, Declarations Page, endorsements and renewal certificates. We hold only the form. Limits and deductibles come from the Proof of Loss, not the Declarations Page.
5. **Some deciding text has no clause number** (§ 2).

## 8. Not verified

- **FEMA bulletins.** `agents.floodsmart.gov` and `nfipservices.floodsmart.gov` returned 403, so I read no bulletin, and not the June 2025 SFIP Commentary. Helene rests on FEMA's press release.
- **A newer Claims Manual.** June 2025 is the newest I found, but I couldn't open the page that would list a later one.
- **Counting the 60 days.** I found no rule for a deadline that falls on a weekend, or for a flood lasting several days.
- **Condominium units at replacement cost.** `II.C.15` counts a unit as a dwelling and `VII.R.4.c` sends only units not used solely as single-family dwellings to ACV. That implies RC is open to other units, but no source I read says so outright.
- **Deductible on debris removal.** Inferred from its absence in `VI.C`.
- **Case law.** Not researched.

## 9. For later tickets to decide

- **Citation id:** the format, whether it carries the edition, and how unnumbered paragraphs are cited.
- **Source file:** eCFR XML or FEMA PDF, given their two differences, and how to chunk lead-ins with their lists.
- **Item table:** which facts the Adjuster enters. Age or condition, location, and building or contents carry the most rules.
- **Building facts:** where basement, elevated, post-FIRM, zone and replacement cost come from, or whether the recommendation names them as missing.
- **Depreciation:** where a rate comes from, since FEMA gives no table.
- **Code or model:** the arithmetic in § 3.7 and § 3.9 is fixed. Classifying items and causes takes judgement.
- **Building types:** what happens to a `multi_family`, `non_residential` or `condominium` Claim.
- **Deadline warning:** its wording, which date it uses, and whether an Adjuster can record a FEMA extension.
- **Scope of Coverage C and D:** neither fits the item table without extra facts.
- **Payout above the Proof of Loss amount:** whether to warn, since FEMA expects a supplemental one.
