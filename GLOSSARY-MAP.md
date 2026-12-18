# Glossary Map

## Contexts

- [Claims Handling](./docs/contexts/claims-handling/GLOSSARY.md): works residential flood Claims from submitted documents to approved settlement
- [Portfolio Analytics](./docs/contexts/portfolio-analytics/GLOSSARY.md): answers plain-language questions about the claims portfolio within each user's Entitlement

## Relationships

- **Claims Handling → Portfolio Analytics**: Claims Handling publishes each Settled Claim; Portfolio Analytics consumes it as a Loss Record alongside historical NFIP records. One-way; Analytics never changes a Claim.
- **Shared language**: Region, and the staff roles (Adjuster, Claims Supervisor, Analyst, Admin), mean the same in both contexts.
