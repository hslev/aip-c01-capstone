# Portfolio Analytics

Read-only analysis of the flood claims portfolio: questions asked in plain language and answered as charts, within what each staff member is entitled to see.

## Language

**Loss Record**:
One flood loss as history: either a **Settled Claim** received from Claims Handling or a historical NFIP record. It has no lifecycle.
_Avoid_: Claim, row, case

**Portfolio**:
The whole body of **Loss Records** available for analysis.
_Avoid_: Dataset, book, warehouse

**Entitlement**:
The slice of the **Portfolio** a staff member may see: an Adjuster's own **Loss Records**, a Claims Supervisor's **Region**, or an Analyst's de-identified view of everything.
_Avoid_: Permission, access level, scope

**Refusal**:
An answer withheld because it needs data beyond the asker's **Entitlement**.
_Avoid_: Error, denial, block

**Region**:
One US state, the District of Columbia, or one US territory; the unit **Loss Records** roll up to. A historical NFIP record with an unknown location has no **Region**. Means the same as in Claims Handling.
_Avoid_: Territory, area
