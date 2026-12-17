# CLAUDE.md — Project Memory

ForgeMySpec is the verification layer next to Claude's own plan: it does not plan, it checks. See `README.md` for
where it adds to the Update Plan.

## Rules

- A request that changes behaviour gets a requirement, `forgemyspec-bundle/R<n>/spec.yaml` (user's words, cases,
  steps with checks), and goes through the `forgemyspec-board` skill. Conversation and questions do not.
- No code before the user's own `aprovo R<n> <hash>`. The PreToolUse hook enforces it for Write and Edit; do not
  route around it with shell edits.
- A step is done only when its check ran and passed. Do not weaken a check to make it pass.
- The board is not pasted into replies. The Stop hook speaks when a check fails or an approval is missing.

## Layout

```
src/forgemyspec/   board.py, recheck.py, proof.py, critical.py, specs.py, proved/
dafny/             approval.dfy (the approval rule, proved)
plugins/forgemyspec/  hooks, bin/forgemyspec-board, lib -> ../../src, agent, forgemyspec-board skill
forgemyspec-bundle/   one folder per requirement
tests/             test_board.py, test_recheck.py
```

## Known pitfalls

- Checks that read a moment of git history (a commit on main, which branches exist) go red later for no real
  reason. Check what keeps holding.
- No external dependencies beyond PyYAML.
