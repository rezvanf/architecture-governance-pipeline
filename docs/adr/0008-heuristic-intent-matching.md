# ADR-0008: Heuristic intent matching (word-start + negation) as an interim

- **Status:** Accepted
- **Date:** 2026-11-29
- **Deciders:** Ferdi
- **Phase(s):** 1, 2

## Context

Phase 2 checks whether design prose addresses each rule. The first version used substring
matching. A review showed "assess" satisfied `sse`, "Backstage" satisfied `tag`, and
"Encryption is not required" satisfied `encrypt`. A model that extracts intent would be
better, but real designs can't go to an LLM until Bedrock (ADR-0006).

## Decision

- Terms match at word starts (`encrypt` → "encryption"). Multi-word terms allow spaces and hyphens.
- A mention is **negated** by a negation word within four words before or three after it,
  **in the same clause** (commas, semicolons and "but" end a clause).
- A design addresses a rule only with a non-negated mention. Negated mentions are quoted
  in the finding. Satisfied rules are listed under `addressed`, with the evidence sentence,
  for human spot-checks.

## Consequences

- **Positive:** deterministic, explainable, offline, and testable (`tests/test_intent.py`).
- **Negative:** it's still a heuristic. It misses paraphrase ("data is protected with AES-256")
  and complex negation.
- **Risks:** false confidence. Hence the evidence output: reviewers check *why* a rule passed.

## Alternatives considered

| Option | Why not (for now) |
|---|---|
| LLM intent extraction into the metadata schema | Blocked for real designs until Bedrock |
| NLP library (spaCy etc.) | Heavy dependency for modest gain |
| Structured design template (YAML front matter) | Good complement; needs team adoption |

## Revisit when

Bedrock is available. Then make LLM extraction primary and keep this as the offline fallback.
