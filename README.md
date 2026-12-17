# ForgeMySpec

Claude already plans. Its **Update Plan** tool takes a list of items, each with `content` and a `status`
(`pending`, `in_progress`, `completed`), and answers `Plan shown`. That is a plan on screen: every status in it is
the model's own word.

ForgeMySpec keeps only what that plan does not do: **it checks**. It does not call, mirror or intercept the Update
Plan; it sits next to it as a set of Claude Code hooks and one command.

## Where the Update Plan stops and ForgeMySpec adds

| Topic | Update Plan (Claude) | ForgeMySpec |
|---|---|---|
| "completed" | The model marks it; nobody checks | A step is done when its `test:` or `cmd:` check ran and passed on the current code, run by the harness |
| What is being built | A line of `content` the model wrote | The user's own words (`request`) and approved cases, in `forgemyspec-bundle/R<n>/spec.yaml`, kept in git |
| Approval | None in the tool; plan mode approves a whole plan once | The user approves concrete cases with `aprovo R<n> <hash>`; the hash covers the cases, so changing them drops the approval |
| Checks changed after approval | Not tracked | Locked: a check edited after approval sends the requirement back for approval |
| How good the tests are | Not measured | Strength test: the harness damages the requirement's code on purpose and counts what the checks caught |
| Code that cannot be wrong | Same plan as everything else | `critical: true` requires a Dafny proof that passed and a contract the user approved |
| Code before approval | Nothing stops it | The PreToolUse hook denies Write and Edit while the requirement in focus is not approved |
| Edits through the shell | Nothing stops them | Not covered either: the gate watches Write and Edit, so a script run through Bash gets past it |
| Who writes the checks | Not applicable | Still the model: the harness runs them and measures their strength, it does not write them |
| Lost context | The plan lives in the session | After a compaction the SessionStart hook puts the requirement in focus back first |
| What it costs the reply | Shown by the app, outside the text | Nothing while all is green; the Stop hook speaks only when a check fails or an approval is missing |

## What is kept

```
src/forgemyspec/
├── board.py     ← requirements, checks, approval by hash, the four hooks
├── recheck.py   ← one short box when only a check changed
├── proof.py     ← coverage of the approved cases, strength test, lock on checks
├── critical.py  ← Dafny for critical code
├── specs.py     ← reads forgemyspec-bundle/R<n>/spec.yaml
└── proved/      ← the approval rule, compiled from dafny/approval.dfy
```

## Use

```
/plugin marketplace add ferrarimarlon/ForgeMySpec
/plugin install forgemyspec@forgemyspec
```

Inside this repository the command is `PYTHONPATH=src python3 -m forgemyspec.board`:

- `board intake R<n>`: the form with the cases to approve
- `board verify [R<n>]`: runs the checks and records the results
- `board test R<n>`: runs one requirement's checks and shows each result
- `board force R<n>`: strength test of its checks
- `board R<n>` / `board full`: one requirement / the whole board, on demand

A requirement is a `spec.yaml` with the user's words, the cases (`examples`) and the steps
(`success_criteria`, each with its `check`). Needs `python3` with PyYAML.
