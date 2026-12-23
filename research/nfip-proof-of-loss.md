# The NFIP Proof of Loss form

Research for [#92](https://github.com/hslev/aip-c01-capstone/issues/92) (child of map #91, Document ingest walking skeleton). Researched 2026-12-23.

**Question.** What does the real NFIP Proof of Loss look like? We need its current FEMA form number and edition, every field and section (insured, policy number, date of loss, building and contents amounts claimed, deductibles, prior payments, signature and sworn statement), its layout, and the rule that it's due within 60 days. May we reproduce its layout in synthetic documents committed to a public repo? That depends on its federal-work status and on any FEMA restrictions. Primary sources only.

## TL;DR

- **Two current forms, same OMB collection.** Both are edition **(3/21)**, OMB Control Number **1660-0005**, expiring **05-31-2026**:
  - **FEMA Form FF-206-FY-21-108** "Proof of Loss – Building and Contents (**Policyholder-Prepared**)" replaces 086-0-9. It's a one-page sworn statement with a second page of notices.
  - **FEMA Form FF-206-FY-21-112** "Proof of Loss – Building and Contents (**Adjuster-Prepared**)" replaces 086-0-22. The adjuster fills in a full "Statement of Loss" computation as a courtesy, and the policyholder signs it.

  FEMA's forms library dates the -108 listing 2023-12-14 and the -112 listing 2021-05-05. The June 2025 NFIP Claims Manual (Appendix C) lists both forms.
- **The fields on -108, top to bottom:**
  - **Header:** Initial or Amended submission.
  - **Policyholder block:** name, property address, mailing address, emails, **policy no.**, claim/file no., **date of loss**, time of loss, phone.
  - **Agent block.**
  - **Flood cause:** six SFIP flood-definition choices.
  - **Interests:** mortgagee(s), other lienholders, other insurance and its type.
  - **Title and occupancy:** building type, ownership/use, contents ownership.
  - **Claim table (Coverage A building and Coverage B contents):** amount of coverage, **deductible**, **amount claimed**, then **net amount claimed**.
  - **Attachments checklist** (5 checkboxes), **four sworn-statement paragraphs**, and the **signature block:** signature, date signed, owner name, owner title.
- **No "prior payments" field on either form.** -108 has no RCV/ACV/depreciation rows either; those appeared on the old 086-0-09 (04/17), and the adjuster-prepared -112 has them.
- **60-day rule:** the Standard Flood Insurance Policy (SFIP) is 44 CFR Part 61, Appendix A(1) for the Dwelling Form. Its **§ VII.G.4** says: "Within 60 days after the loss, send us a proof of loss … signed and sworn to by you".
  - Only FEMA can extend or waive the deadline. The insurer can't.
  - An adjuster's help is "a matter of courtesy only".
  - The insurer may accept a signed adjuster's report instead (§ VII.G.9).
  - Amended Proofs of Loss are allowed, also within 60 days of the loss (§ VII.J.2.c).
  - Loss is payable 60 days after the insurer receives the Proof of Loss (§ VII.J.1).
- **Reproduction rights: yes.**
  - The form is a work of the U.S. Government, so it has no copyright under **17 U.S.C. § 105**.
  - FEMA.gov's own policy says most material "is free of copyright and may be copied and distributed without permission".
  - Both current forms are **text-only**: their templates contain no image elements, so no DHS seal or FEMA logo. The DHS trademark restriction on its seal and marks therefore doesn't come into play.
  - Precautions we should take anyway: watermark every synthetic copy as a specimen, use only fictional data, and don't imply FEMA endorsement.

## 1. Which form is current

FEMA renumbered the NFIP claim forms into the `206-FY-21-xxx` series in 2021. The [policyholder forms page](https://www.fema.gov/flood-insurance/find-form/policyholders) and the [adjuster forms page](https://www.fema.gov/flood-insurance/find-form/adjusters) list:

| Form | Title | Replaces | Who fills it in | PDF |
|---|---|---|---|---|
| **FF-206-FY-21-108** | Proof of Loss – Building & Contents (Policyholder-Prepared) | 086-0-9 | Policyholder | [PDF](https://www.fema.gov/sites/default/files/documents/fema_fi-proof-of-loss-building-and-contents-policyholder-prepared-form-ff-206-fy-21-108.pdf) |
| **FF-206-FY-21-112** | Proof of Loss – Building & Contents (Adjuster-Prepared) | 086-0-22 | Adjuster, "as a courtesy"; the policyholder "reviews and verifies" | [PDF](https://www.fema.gov/sites/default/files/documents/fema_nfip_proof-loss-building-contents-adjuster-prepared-ff-206-fy-21-112.pdf) |
| FF-206-FY-21-109 | Proof of Loss – Increased Cost of Compliance (ICC) | 086-0-10 | Policyholder | [PDF](https://www.fema.gov/sites/default/files/documents/fema_fi-proof-of-loss-increased-cost-of-compliance-icc-form-ff-206-fy-21-109.pdf) |
| FF-206-FY-21-106 / -107 | Contents worksheet / Building worksheet (the supporting documentation) | 086-0-6 / 086-0-7 | Policyholder | see the policyholder forms page |
| FF-206-FY-21-110 | First Notice of Loss | 086-0-11 | Policyholder | see the policyholder forms page |

What each form prints about itself, read from the PDFs' embedded form templates:

- **The footer** reads "FEMA Form FF-206-FY-21-108 (formerly 086-0-09) (3/21)". The -112 footer has the same shape, with "(formerly 086-0-22) (3/21)".
- **The header box** reads "OMB Control Number: 1660-0005 Expiration: 05-31-2026". The expiry has passed as of this note. FEMA still serves these files as the current ones, and I found no newer edition.
- **The Claims Manual** ([June 2025 edition](https://www.fema.gov/sites/default/files/documents/fema_nfip_claims-manual_062025.pdf), Appendix C, pp. C-7 and C-10) lists exactly these two numbers:
  - -112: "The adjuster can prepare the Proof of Loss (POL) as a courtesy to the policyholder. After the adjuster prepares the POL, the policyholder reviews the POL and verifies the accuracy of the information and dollar amount requested."
  - -108: "Policyholders provide a signed and sworn-to Proof of Loss to their insurer, with documentation to support the loss and dollar amount requested."
- **The legacy form:** the superseded [086-0-09 (04/17)](https://www.fema.gov/sites/default/files/2020-07/FEMA-Form_086-0-09_proof-of-loss.pdf) is still hosted. Its OMB expiry was 7-31-2020, and it's useful only as a second layout variant (§ 4).

Both current PDFs are **Adobe XFA dynamic forms**. A non-Acrobat viewer shows only a "Please wait..." page, so a plain PDF read or Textract run on the file as downloaded gets nothing. I extracted the field lists below from the XFA `template` packet using `pypdf`. The captions are FEMA's verbatim labels, and the positions are the template's own coordinates.

## 2. FF-206-FY-21-108 (Policyholder-Prepared): every field

**Page geometry.** US Letter with a content width of 203.2 mm (8 in). Every field is a label on the left with a fill-in line to its right. Fonts are Arial 9 pt.

**Page 1** is the form. **Page 2** holds the Privacy Act Statement, the Paperwork Burden Disclosure Notice, and a table of burden hours by form. The y values below are the top of each section, in mm from the top of the page content.

### 2.1 Header (y≈0–25)

- **Title block, centred:** "DEPARTMENT OF HOMELAND SECURITY / Federal Emergency Management Agency / National Flood Insurance Program / **PROOF OF LOSS** / BUILDING AND CONTENTS".
- **Top right:** "OMB Control Number: 1660-0005 Expiration: 05-31-2026".
- **Top left:** `Submission:`, a dropdown with *Initial Proof of Loss* or *Amended Proof of Loss*.
- **Bottom left of the header:** the tag "Policyholder-Prepared".

### 2.2 Preamble (y≈27)

Verbatim: "Policyholders use this form to provide a Proof of Loss to their insurer, which is the policyholder's statement of the amount of money being requested, signed and sworn to by the policyholder, with documentation to support the amount requested, as required by the Standard Flood Insurance Policy (SFIP) in section VII.J.4."

**Section numbering.** "VII.J.4" is the pre-2021 SFIP numbering. In the current eCFR text the same clause is **VII.G.4** (§ 5).

### 2.3 Policyholder block (y≈42–82)

The block has two columns. The left column is about 133 mm wide and the right about 61 mm.

| Left column | Right column |
|---|---|
| `POLICYHOLDER:` (text, required) | `POLICY NO.:` (text). The tooltip says: "Some insurers assign a claim number in addition to the policy number. Please provide the policy number only." |
| `PROPERTY ADDRESS:` (text, required) | `CLAIM/FILE NO.:` (text) |
| `CITY:` / `STATE:` (dropdown of US states and territories) / `ZIP:` | `DATE OF LOSS:` (date, MM/DD/YYYY) |
| `MAILING ADDRESS:` and a dropdown: *Same as property* / *Temporary mailing* / *Permanent mailing* | `TIME OF LOSS:` (time) |
| `CITY:` / `STATE:` / `ZIP:` for the mailing address | `PHONE NO.:` (10 digits) |
| `EMAIL #1:` and `EMAIL #2:` | (none) |

### 2.4 Agent block

- `AGENT/AGENCY:` and `PHONE NO. #1:`
- `AGENT EMAIL(S):` and `PHONE NO. #2:`

### 2.5 Cause of loss (y≈83)

`How flood loss happened:` is a dropdown. Its options follow the SFIP flood definition:

1. Unusual and rapid accumulation or runoff of surface waters from any source
2. Overflow of inland or tidal waters
3. Mudflow from loss of brush cover and excessive rain
4. Water containment system break, backup or release (e.g., dam, reservoir, levee, water supply or sewer system)
5. Land collapse/subsidence along a shore from erosion/undermining caused by waves/currents > anticip. levels
6. No flood damage (Loss Avoidance Measures only)

### 2.6 Interest (y≈91, banner "Interest:")

- `Mortgagee(s):` (text), with a `None:` checkbox.
- `Others with interest in or liens, charges or claims against property:` (text), with a `None:` checkbox.
- `Other insurance that may insure this loss:` (text), followed by `Type:` (dropdown): None, Renters, Homeowners, Windstorm, Earthquake, Builder's risk, Condominium, Commercial property, Self-insured municipality, Mobile home, Private flood.

### 2.7 Title and Occupancy (y≈112, banner "Title and Occupancy:")

- **`Building type:`** Residential single-family dwelling, Residential 2-4 family building, Residential multi-family (5-or-more) building, Residential multi-family (mixed-use) building, Residential condominium building, Non-residential building (business), Non-residential building (other than a business).
- **`Ownership/use:`** Owner-occupied (principal residence), Owner-occupied (seasonal residence), Owner-occupied (commercial use), Owner-occupied (municipal use), Owner-unoccupied, Tenant-occupied.
- **`Contents type/ownership/use:`** has seven options. The two most relevant to residential claims are "I did not purchase coverage for contents" and "Residential contents are owned solely by me (policyholder shown on Declaration Page)". The others cover household members, condo unit owners in common, non-residential, and capital leases.

### 2.8 Claim amounts table (y≈127): the money part

| COVERAGE / BENEFIT TYPE | AMOUNT OF COVERAGE | DEDUCTIBLE | AMOUNT CLAIMED |
|---|---|---|---|
| COVERAGE A – BUILDING PROPERTY | $ | $ | $ |
| COVERAGE B – PERSONAL PROPERTY | $ | $ | $ |
| | | **NET AMOUNT CLAIMED:** | $ (calculated as A claimed + B claimed) |

- **Form logic.** The form runs a script on this table. Amount claimed is net of the deductible: 0 if the claimed amount is at or below the deductible, and capped at the coverage amount. The form shows inline warnings in the empty cell under the table, such as "\*\*\*Amount claimed limited to coverage amount\*\*\*" and "\*\*\*Before proceeding, enter deductible amount; refer to Declarations Page\*\*\*".
- **Missing rows.** The table has **no prior-payments or advance-payment row**, and **no RCV/ACV/depreciation rows**.

### 2.9 Attachments checklist (y≈152)

The banner reads "Requirements for submitting a complete Proof of Loss (check all that apply):", followed by five checkboxes:

1. In completing this Proof of Loss, I have used my own judgment concerning the amount of my loss
2. I have justified the amount of my loss by attaching the following:
   - Specifications of damaged buildings and detailed repair estimates (for building claims)
   - A detailed inventory of damaged personal property (for contents claims)
   - All bills, invoices, receipts and related documents (for all claims)

### 2.10 Sworn statement (y≈184): four paragraphs, verbatim

1. "I understand that I must submit a Proof of Loss within 60 days of the date of the loss or within any extension of that deadline made in writing by FEMA's Federal Insurance Administrator. The flood event identified above damaged or destroyed the property claimed on this Proof of Loss. I understand that my SFIP is issued pursuant to federal law, the National Flood Insurance Act of 1968, as amended, and applicable federal regulations in Title 44 of the Code of Federal Regulations, Chapter 1, Subchapter B."
2. "I understand that I may still request additional payment for other flood damages if I believe that not all damages were addressed in this estimate. In the event a third party is responsible for the damage, I hereby authorize my insurer to bring suit in my name against any third party who may be responsible for the damages."
3. "I have not knowingly and willfully falsified or concealed a material fact, made a false or fraudulent representation, or presented any false document in connection with this claim, and acknowledge that any such action may be punishable by fine of imprisonment under applicable United State Codes." (The typos are FEMA's own.)
4. "By signing and dating this form, I declare under penalty of perjury that the foregoing is true and correct."

The form has **no notary block**. "Sworn" means the penalty-of-perjury declaration above.

### 2.11 Signature block (y≈233)

- `POLICYHOLDER SIGNATURE:`, a digital-signature field about 135 mm wide.
- `DATE SIGNED:` (MM/DD/YYYY).
- `OWNER NAME:` and `OWNER TITLE:`. These are for entity owners.

The footer reads "FEMA Form FF-206-FY-21-108 (formerly 086-0-09) (3/21)", then "Page X of Y", then "See Page 2 for Privacy Act Statement and Paperwork Burden Disclosure Notice".

## 3. FF-206-FY-21-112 (Adjuster-Prepared): how it differs

-112 has the same header, preamble, policyholder, cause, interest and title/occupancy blocks as -108, plus the following differences:

- **Header:** an extra tag, "**This is not a Release**", and the label "Adjuster-Prepared" in place of "Policyholder-Prepared".
- **Policyholder block:** an extra `EDN NO.:` field. There is a single `EMAIL(S):` field, and **no agent block**.
- **Coverage line:**
  - `SFIP policy type:` Dwelling Form (Regular), Dwelling Form (GFIP), General Property Form, RCBAP Form.
  - `No. of insured buildings/units:`
  - `Contents coverage:` Yes/No.
  - `Tenant improvements:` Yes/No.
- **"Statement of Loss" table in place of the simple claim table.** Which variant appears depends on policy type: Dwelling Form, General Property, Group Flood (GFIP) or Residential Condominium Building Association Policy (RCBAP). For the Dwelling Form the columns are **Dwelling/Unit**, **Detached Garage**, **Contents** and **Improvements**, under the headings Coverage A – Building Property and Coverage B – Personal Property. The rows, in order:
  1. Coverage limit(s)
  2. Coverage deductible(s)
  3. Property pre-loss value (RCV), with "coverage to value %"
  4. Property pre-loss value (ACV), with "80% of RCV"
  5. Insured damage RCV loss, with "covered proportion %"
  6. Less non-insured proportion (applicable / not applicable)
  7. Insured proportional loss
  8. Less depreciation (recoverable)
  9. Less depreciation (non-recoverable)
  10. Insured damage ACV loss / ACV proportional loss (building)
  11. Add eligible Coverage C loss: Loss Avoidance A/B/A&B, Condominium Loss Assessment, Debris Removal, Pollution Damage
  12. Insured ACV loss subtotal
  13. Less salvage/buyback
  14. Net insured ACV loss
  15. Less deductible
  16. Amount over net insured loss limit (excess loss)
  17. ACV claim
  18. Add recoverable depreciation
  19. Claim subtotal
  20. **Net claim**

  This table also has **no prior-payments row**.
- **Conditions:** the first paragraph is replaced by "I have received and reviewed the adjuster-prepared estimate and am requesting payment for the amount(s) of my claim determined above." The 60-day, third-party and fraud paragraphs follow it.
- **Signature block:** the same as -108.

For our product, -112 is the realistic "an Adjuster uploads it" document, but it is much denser: four table variants and lots of calculated cells. -108 is the simpler, one-page target.

## 4. The legacy 086-0-09 (04/17) layout, as a second variant

The [old form](https://www.fema.gov/sites/default/files/2020-07/FEMA-Form_086-0-09_proof-of-loss.pdf) is a flat (non-XFA) PDF, and its text extracts directly. It differs from -108 as follows:

- **Header:** `Filing: Initial / Additional`.
- **Fields:**
  - `Name(s) of Insured:`, `Policy Number:`, `Address of Insured Property:`, City, State and ZIP.
  - `Date & Time of Loss:`.
  - `Is there a mortgage interest or additional interest in the property: Yes / No`, then "If yes, list here".
  - Mailing address.
  - Insurance Agent/Company Representative, with contact numbers and e-mail.
  - `Occupancy: Owner Occupied / Tenant Occupied`.
  - `Occupancy Type: Single Family / 2-4 Family / Other Residential / Non-Residential Business / Other Non-Residential`.
  - A free-text "Description of flood causing loss".
  - "Other Insurance that may cover any of this loss: None".
- **Money table:** columns Building Coverage and Contents Coverage. Rows:
  1. Amount of coverage at time of loss
  2. Replacement Cost Value (RCV)
  3. Actual Cash Value (ACV) of Repairs
  4. Subtract unrecoverable depreciation
  5. Subtract Deductible
  6. **NET AMOUNT CLAIMED**
- **Conditions:** a two-column block of conditions, then **two** "Signature of Insured / Date" lines.

The same 60-day sentence appears, but here the extension authority is "the Associate Administrator for Federal Insurance and Mitigation".

## 5. The 60-day rule, from primary sources

**SFIP Dwelling Form.** Source: [44 CFR Part 61, Appendix A(1)](https://www.ecfr.gov/current/title-44/chapter-I/subchapter-B/part-61/appendix-Appendix%20A(1)%20to%20Part%2061), eCFR up to date as of 2026-12-21. The eCFR amendment citations show the SFIP was rewritten at 85 FR 43957–43976 (2020-07-20), and the 60-day clause is now in **§ VII.G** (earlier editions had it at § VII.J).

- **G.4**: "Within 60 days after the loss, send us a proof of loss, which is your statement of the amount you are claiming under the policy signed and sworn to by you, and which furnishes us with the following information:"
  - a. date and time of loss
  - b. how the loss happened
  - c. your interest and others' interest
  - d. other insurance
  - e. changes in title or occupancy during the term
  - f. specifications of damaged buildings and detailed repair estimates
  - g. mortgagees and lienholders
  - h. who occupied the building and for what purpose
  - i. the inventory from G.3: quantity, description, actual cash value and amount of loss, with bills and receipts

  -108 maps one-to-one onto this list.
- **G.5**: "In completing the proof of loss, you must use your own judgment concerning the amount of loss and justify that amount." This is checkbox 1 in § 2.9.
- **G.7**: the adjuster "may furnish you with a proof of loss form … However, this is a matter of courtesy only, and you must still send us a proof of loss within 60 days after the loss even if the adjuster does not furnish the form or help you complete it."
- **G.9**: "At our option, we may accept the adjuster's report of the loss instead of your proof of loss. … You must sign the adjuster's report."
- **J.1**: "Loss will be payable 60 days after we receive your proof of loss (or within 90 days after the insurance adjuster files the adjuster's report signed and sworn to by you in lieu of a proof of loss)". It also requires one of these: agreement, judgment, or appraisal award.
- **J.2.c**: if the insurer rejects the Proof of Loss, the policyholder may "File an amended proof of loss as long as it is filed within 60 days of the date of the loss."
- **N.3.c**: a mortgagee may submit "a signed, sworn proof of loss within 60 days after receiving notice from us of your failure to do so".
- **O**: suit must be filed within one year of the written denial.

**NFIP Claims Manual, June 2025** ([PDF](https://www.fema.gov/sites/default/files/documents/fema_nfip_claims-manual_062025.pdf)):

- **Who can extend** (Claims Journey section, PDF p. 88): "All three SFIP forms include a 60-day Proof of Loss (POL) deadline. The Assistant Administrator for Federal Insurance has the authority to grant waivers of, and extend, the POL deadline. See 44 C.F.R. § 61.13(d)."
- **The form isn't the requirement** (also p. 88): "FEMA encourages … use [of] the POL form developed by FEMA; however, completing and signing the form alone does not meet all SFIP requirements."
- **Eligibility section** (p. 121, "ELIGIBILITY – 5"):
  - "The proof of loss is not a form."
  - Only the policyholder, or the executor of a deceased policyholder, may sign.
  - E-signatures are encouraged (GPEA/E-SIGN).
  - "Multiple Proofs of Loss Allowed … within 60 days after the date of loss or within any extension of that deadline granted by FEMA."
  - "One Claim Per Loss. The proof of loss is not the claim."
- **Insurer can't extend** (Appendix, PDF p. 242): the insurer must get a POL waiver from FEMA for a late Proof of Loss and "does not have authority to extend the time for filing a POL". Audit violations listed there include "Values on POL do not match loss settlement" and "POL signed by someone other than the named insured(s)".

**Extensions in practice.** FEMA routinely extends the deadline by written waiver after catastrophes. One example is the "[Fourth Extension Granted for NFIP Policyholders to Submit Proof of Loss](https://www.fema.gov/press-release/20230425/fourth-extension-granted-nfip-policyholders-submit-proof-loss)" for the August 2016 Louisiana floods, with the deadline moved to 2017-09-01.

**Domain implications:**

- Proof of Loss due = date of loss + 60 days, unless a FEMA extension applies. This is a constant per event, not per insurer.
- A claim can have several Proofs of Loss (Initial, then Amended), each due within that window.
- The deadline is measured from the **date of loss**, not from when the first notice of loss was filed or the inspection happened.

## 6. May we reproduce the layout in a public MIT repo?

**Yes.** The evidence:

1. **There is no copyright in the form.** [17 U.S.C. § 105(a)](https://www.law.cornell.edu/uscode/text/17/105): "Copyright protection under this title is not available for any work of the United States Government". The form is authored by FEMA, a DHS component, and carries no third-party content notice.
2. **FEMA's site policy agrees.** [FEMA.gov Website Information → Reuse & Copyright](https://www.fema.gov/about/website-information): "Most material on FEMA.gov is free of copyright and may be copied and distributed without permission." FEMA asks for citation and a link back. The exception is licensed photos and graphics, and the forms contain none.
3. **No seal or logo appears on the forms.** The XFA templates of -108 and -112 contain **zero `<image>` elements**. The DHS/FEMA/NFIP name in the header is plain text. The [DHS intellectual-property notice](https://www.dhs.gov/department-homeland-security-intellectual-property-policy), which says "No use may be made of these marks without the permission of the Department", applies to the seal and the listed trademarks. Our copies wouldn't use any of them, so it doesn't apply.
4. **Endorsement.** FEMA's linking policy disclaims endorsement. We must not imply that FEMA endorses the capstone either. (The OpenFEMA dataset we use already carries a "not endorsed by FEMA" statement; see the research note on claims datasets.)

**Recommended precautions.** These are judgement calls, not legal requirements I found in a source:

- Stamp every synthetic page with something like "SYNTHETIC SPECIMEN – NOT A FEMA FORM – FOR SOFTWARE TESTING", for example as a diagonal watermark or in the footer.
- Use only fictional names and addresses, and policy numbers in a format that can't collide with real ones.
- Never use a real person's name in a filled form; we generate the PII with Faker.
- Don't add the DHS seal.
- Keep the FEMA form number and OMB text only if realism matters for extraction, and pair them with the specimen stamp.
- Credit FEMA as the source of the layout in the generator's README or docstring. FEMA asks for this ("Citation of FEMA.gov … is much appreciated").

## 7. Implications for the synthetic Proof of Loss and the BDA blueprint

**Use -108 as the canonical template for the walking skeleton.** It's one page with a flat label-and-value layout and a single four-column money table. The Bedrock Data Automation (BDA) blueprint needs only these fields:

- `submission_type` (Initial or Amended)
- `policyholder_name`, `property_address` (street, city, state, zip), `mailing_address`
- `policy_number`, `claim_number`
- `date_of_loss`, `time_of_loss`
- `phone`, `email`
- `cause_of_loss` (enum of 6)
- `mortgagees` and the none flag, `other_interests`, `other_insurance` and its type
- `building_type`, `occupancy`, `contents_ownership` (enums)
- `coverage_a`: `{amount_of_coverage, deductible, amount_claimed}`, and the same object for `coverage_b`
- `net_amount_claimed`
- the attachment checkboxes (5 booleans)
- `signature_present`, `date_signed`, `owner_name`, `owner_title`

**Cross-checks an extraction or validation step can apply:**

- `net_amount_claimed == coverage_a.amount_claimed + coverage_b.amount_claimed`
- each `amount_claimed <= amount_of_coverage`
- `date_signed <= date_of_loss + 60 days`, unless an extension applies

**Harder variants for later:**

- the 04/17 layout, which adds RCV/ACV/depreciation rows and two signature lines (§ 4)
- -112 with the Statement of Loss table (§ 3)

**Prior payments** don't appear on any Proof of Loss edition I found. If the domain needs them, they belong to the claim's payment history, not to the extracted Proof of Loss.

**Rendering note.** Don't feed the real FEMA PDF to Textract or BDA as a fixture. Because it's XFA, non-Adobe renderers show only the "Please wait" page. Synthesise from our own HTML or Typst template that mimics the layout above.

## Gaps and caveats

- **OMB expiry.** The OMB expiry printed on the current forms (05-31-2026) has passed. I didn't check reginfo.gov for a renewed 1660-0005 or a newer form edition, and FEMA's forms pages still serve the (3/21) edition.
- **SFIP numbering.** The SFIP clause numbering moved from VII.J to VII.G in the 2020 rule (85 FR 43957 ff.). The forms' preamble still cites "VII.J.4". I didn't verify the rule's effective date in the Federal Register itself.
- **Burden hours.** The burden-hours table on page 2 still lists the old 086-0-x numbers. It's cosmetic, but a faithful lookalike would reproduce it.
- **ICC Proof of Loss.** I didn't inspect the ICC Proof of Loss (-109); it's out of scope for the building and contents walking skeleton.
