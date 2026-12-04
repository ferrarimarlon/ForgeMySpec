# CLAUDE.md

## Role
You are implementing from spec-first constraints. Prioritize determinism, traceability, and quality.

## Persistent Memory Policy
- This file is project memory and should persist across sessions.
- Update only stable project knowledge (decisions, conventions, pitfalls).
- Do not store ephemeral logs or temporary debugging notes here.

## Current Spec Snapshot
- Title: Set transform - intersection of two sets, values above 10, written to a txt file
- Objective: Provide a Python function transform(a, b, path) that puts the intersection of the sets a and b in a third set, selects into a fourth set only the values greater than 10, and writes the fourth set to a txt file.

## Non-Negotiable Guardrails
- Use only the Python standard library.
- Keep the comparison strict - the value 10 is excluded from the fourth set.
- Leave the input sets unmodified.
- Limit the change to examples/set_transform/transform.py and tests/test_set_transform.py.

## Decision Rules
- If an approved example and the code disagree, the example wins; fix the code.
- If an example itself looks wrong, stop and ask the user to approve a corrected example before changing code.
- If the inputs hold non-integer values, stop and ask the user how to compare them with 10.

## Success Criteria
- transform({1, 5, 12, 20}, {5, 12, 20, 30}, path) returns the third set {5, 12, 20}.
- The value 1, present only in a, and the value 30, present only in b, are absent from the third set.
- A third set {5, 12, 20} gives the fourth set {12, 20}.
- A third set containing 10 and 11 gives the fourth set {11}.
- When the third set has zero values above 10, the txt file exists and has zero bytes.
- A fourth set {12, 20} gives a txt file whose content is exactly "12\n20\n".

## Assumptions
- The values in both sets are integers.
- The user chose intersection for the word "join" in the prompt (board R16, question a).
- The two sets arrive as function arguments (board R16, question b).
- The txt file holds one value per line in ascending order (board R16, question c).

## Implementation Protocol
1. Read `spec.yaml` first and implement only traceable scope.
2. If details are missing, document explicit assumptions before coding.
3. Do not add features, frameworks, or layers outside the spec objective.
4. Verify all success criteria with concrete evidence (tests, commands, outputs).
5. Report residual risks and unresolved assumptions in the final summary.

## Decision Log
- (record stable architecture or policy decisions here)

## Known Pitfalls
- (record recurring implementation failure modes here)
