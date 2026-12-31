---
name: index-the-policy-as-passages-with-clause-ids
description: Read before changing how the Policy is cut into passages, indexed or searched, or before touching the Knowledge Base or the policy_kb schema.
type: context
kind: choice
scope: [backend/claims-handling/*, infra/stacks/claims-handling]
---

# Index the Policy as passages with clause ids

## Context

A Settlement Recommendation cites the exact clauses of the Policy it rests on, so a search must return text whose clause ids are known. A Bedrock Knowledge Base can cut documents itself (fixed size, hierarchical, semantic), but none of its ways labels a chunk with the clauses in it, and a cut can fall in the middle of one. Decided in [#156](https://github.com/hslev/aip-c01-capstone/issues/156), built in [#172](https://github.com/hslev/aip-c01-capstone/issues/172).

## Decision

- We cut the Policy ourselves, from the same clauses that `PolicyText` returns. A passage is one or more whole clauses with their lead-ins, and its clause ids are metadata.
- Each passage is one file in the agent bucket, with a metadata file beside it, and the data source's chunking is `NONE`.
- The vectors are in the Claims database, in a schema of their own, `policy_kb`. Bedrock and both functions around the index log in as a user that reaches only that schema. A hand-written migration makes it, because free Atlas manages neither extensions nor roles.
- `tofu apply` runs the ingestion function when the passages change, and fails when any passage isn't indexed.
- A search looks at meaning and words together (hybrid), fetches 20 passages, and Cohere Rerank 3.5 keeps the best 5. There is no score cut-off: an empty result is a normal answer, and the caller judges what it gets.
- **Open: does hybrid search work on Aurora?** AWS announced it, but its documents also say that a store that can't do it silently gets a search by meaning, so only a deploy can tell. The `cloud` test `test_hybrid_search_works_on_aurora` answers it by comparing the two. If it doesn't, the search uses meaning only with the same reranking, which is one constant in `adapters/knowledge_base/search.py`. Replace this line with the result.

## Considered Options

- **Bedrock's own chunking:** we would have to guess the clause ids from the text afterwards.
- **One clause per passage:** many clauses are half a sentence that means nothing without its lead-in.

## Consequences

- The index has to be woken with the database. A search waits up to 60 seconds for that, and says how long it waited.
- Bedrock can't change the chunking of a data source. Doing so replaces it, and everything is indexed again.
- Nothing compares the `policy_kb` schema with `schema.sql`; an `integration` test checks it instead.

## Revisit when

- Bedrock can label its own chunks with ids from the text → let it do the cutting.
- The Policy search evals show that the right clause is often missed → change the passages first, then the search.
