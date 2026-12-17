# CLAUDE.md

## Role
You are implementing from spec-first constraints. Prioritize determinism, traceability, and quality.

## Persistent Memory Policy
- This file is project memory and should persist across sessions.
- Update only stable project knowledge (decisions, conventions, pitfalls).
- Do not store ephemeral logs or temporary debugging notes here.

## Current Spec Snapshot
- Title: Sets para txt - union of two sets, join with a third, values above 10, written to a txt file
- Objective: Provide a Python function transform(a, b, c, path) that (1) makes the union of the sets a and b, (2) joins the union with the third parameter c by intersection into a third set, (3) selects into a fourth set only the values greater than 10, and (4) writes the fourth set to a txt file.

## Non-Negotiable Guardrails
- Keep the four steps in the order of the user's prompt - union, join, select, write.
- Use only the Python standard library.
- Keep the comparison strict - the value 10 is excluded from the fourth set.
- Leave the three input sets unmodified.
- Limit the change to examples/set_transform/transform.py and tests/test_set_transform.py.

## Decision Rules
- If the approved flow or an approved example and the code disagree, the approved text wins; fix the code.
- If a step of the user's prompt is absent from the flow, stop and show the flow to the user before changing code.
- If the inputs hold non-integer values, stop and ask the user how to compare them with 10.

## Success Criteria
- With a = {1, 5, 12} and b = {5, 20, 30}, the union is {1, 5, 12, 20, 30}.
- With that union and c = {5, 12, 20, 99}, the third set is {5, 12, 20}.
- The values 1 and 30, present in the union and absent from c, are absent from the third set.
- The value 99, present only in c, is absent from the third set.
- The third set {5, 12, 20} gives the fourth set {12, 20}.
- A third set containing 10 and 11 gives the fourth set {11}.
- The fourth set {12, 20} gives a txt file whose content is exactly "12\n20\n".
- When the third set has zero values above 10, the txt file exists and has zero bytes.

## Assumptions
- The values in the three sets are integers.
- The join of step 2 is an intersection, and its second side is the third function parameter c (user, board R16).
- The txt file holds one value per line in ascending order.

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
