# Claims Handling

Working residential flood **Claims**: from the documents a **Claimant** submits, through extraction and human review, to an approved settlement.

## Language

### Parties and roles

**Claimant**:
The policyholder who suffered the flood loss and is owed a settlement. Appears only as data on a **Claim**; never a user of the system.
_Avoid_: Customer, insured, user

**Adjuster**:
Staff member who works the **Claims** assigned to them and settles them up to their **Settlement Authority**.
_Avoid_: Agent, handler, examiner

**Claims Supervisor**:
Staff member who manages the **Adjusters** of one **Region** and approves what exceeds an **Adjuster's** **Settlement Authority**. Never adjusts **Claims** themselves.
_Avoid_: Manager, reviewer, approver

**Analyst**:
Staff member who studies the claims portfolio in aggregate, never as identifiable **Claimants**.
_Avoid_: Actuary, BI user

**Admin**:
Staff member who manages users and their roles; has no special access to **Claims**.
_Avoid_: Superuser, operator

Every staff member holds exactly one of these roles.

**Region**:
One US state, the District of Columbia, or one US territory; the unit a **Claims Supervisor** oversees and **Claims** are grouped by.
_Avoid_: Territory, area, branch

### Claims

**Claim**:
A **Claimant's** request for payment for one flood loss under their policy.
_Avoid_: Case, ticket, file

**Claim Number**:
The human-readable identifier of a **Claim**, shown wherever a person reads it.
_Avoid_: Claim id, reference, ticket number

**Proof of Loss**:
The **Claimant's** signed, sworn statement of the flood loss and the amount claimed under the **Policy**. An **Adjuster** can open a **Claim** by uploading one, or attach one to a **Claim** they opened by hand. Until the **Review** is submitted, a new one can supersede it.
_Avoid_: Claim form, POL, FNOL

**Extracted Field**:
One value read from a **Proof of Loss**, with how confident the reading is and where on the page it was found.
_Avoid_: Extraction, data point, result

**Redacted Copy**:
The text of a **Proof of Loss** with every personal detail of the **Claimant** masked; dates stay. A **Claim** goes to **Review** without one when making it fails.
_Avoid_: Anonymised document, sanitised text

**Review**:
The assigned **Adjuster's** check of every **Extracted Field** on a **Claim**, accepting or correcting each, submitted once. Every **Claim** has one, whatever the confidence; a failed extraction reaches **Review** with its fields blank.
_Avoid_: Verification, approval, QA

**Likely Duplicate**:
Another **Claim** with the same policy number and date of loss. Shown to the **Adjuster** at **Review** for acknowledgement; never merged.
_Avoid_: Duplicate claim, match

**Claim Lifecycle**:
The sequence of states a **Claim** passes through, from being opened to becoming a **Settled Claim**. It begins **Opened** → **Extracting** → **Awaiting Review** → **Reviewed**.
_Avoid_: Workflow, pipeline, status flow

**Settlement Authority**:
The highest settlement amount an **Adjuster** may approve without a **Claims Supervisor**.
_Avoid_: Approval limit, threshold

**Damaged Item**:
One thing the flood damaged, or one piece of repair work, that the **Adjuster** lists on a **Reviewed** **Claim** with its location and replacement cost.
_Avoid_: Line item, loss item, asset

**Item Outcome**:
The judgement on one **Damaged Item**: Covered, Not Covered, or Undetermined when a needed fact is missing or the **Policy** doesn't settle it.
_Avoid_: Verdict, status, excluded

**Item Class**:
The kind of thing a **Damaged Item** is, which sets how fast it depreciates.
_Avoid_: Category, item type

**Settlement Facts**:
What a **Settlement Recommendation** needs to know about the building and coverage that the **Review** doesn't hold, supplied by the **Adjuster**.
_Avoid_: Building facts, extra fields

**Settlement Recommendation**:
A proposed payout for a **Claim**, itemised as covered, excluded or depreciated against the **Policy**, which an **Adjuster** accepts or edits.
_Avoid_: Quote, estimate, offer

**Policy**:
The Standard Flood Insurance Policy (Dwelling Form) whose coverage terms, exclusions and limits every **Claim** is judged against. A **Claimant's** own limits and deductibles are facts of the **Claim**, not part of the **Policy**.
_Avoid_: Contract, coverage document

**Settled Claim**:
A **Claim** whose settlement has been approved; the only form in which a **Claim** leaves this context.
_Avoid_: Closed claim, paid claim

### Knowledge

**Clause**:
One numbered provision of the **Policy**, named by its printed path, such as III.A.8; what a **Settlement Recommendation** cites.
_Avoid_: Section, paragraph, chunk

**Claims Graph**:
The entities named in **Claims** (**Claimant**, property, contractor, inspector, flood event) and how they link across **Claims**.
_Avoid_: Knowledge graph, entity graph

**Related Claims**:
The **Claims** that share an entity with a given **Claim** in the **Claims Graph**.
_Avoid_: Similar claims, linked claims

**Policy Graph**:
The clauses, definitions, exclusions and limits of the **Policy** and how they refer to one another.
_Avoid_: Policy tree, clause graph
