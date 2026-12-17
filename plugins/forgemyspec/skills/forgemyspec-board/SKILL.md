---
name: forgemyspec-board
description: Requirements the harness checks. A request that changes behaviour becomes forgemyspec-bundle/R<n>/spec.yaml with the user's words, cases the user approves by hash, and steps whose checks the harness runs. Use in every ForgeMySpec session for requests that change behaviour; conversation and questions are answered directly.
---

# ForgeMySpec board

Claude's own plan (Update Plan) shows steps; this board checks them. Keep using the plan as you normally would.
The board is not pasted into replies: the Stop hook stays quiet while every check passes and nothing waits for the
user, and speaks only when a check fails or the requirement in focus waits for approval.

`<command>` is `PYTHONPATH=src python3 -m forgemyspec.board` inside this repository; installed as a plugin, the prompt
hook names it.

1. **Requirement.** For a request that changes behaviour, write `forgemyspec-bundle/R<n>/spec.yaml`:

   ```yaml
   name: "Sets para txt"            # 2-4 words, the user's language
   status: doing                    # done | doing | open | blocked
   request: "the user's own words"
   examples:                        # the cases the user approves, in the user's language
     - {given: "cart of R$ 100 with a 20% coupon", then: "closes at R$ 80"}
   success_criteria:
     - {do: "a step with proof", check: "test: test_x.Class.test_y", case: 1}   # or cmd: <shell>, dafny: <file>
   ```

   Run `<command> start R<n>`. What the request left undefined is written `???` in a case: a requirement with a
   hole cannot be approved. Ask only where two readings give different results.

2. **Approval.** Run `<command> intake R<n>` and paste its output whole, in a code block. The user approves by typing
   `aprovo R<n> <hash>`; only the user's own message counts (a hook records it). Until then the PreToolUse hook
   denies Write and Edit. Do not route around it through the shell.

3. **Checks.** Give every step a check. A step is done only when its check ran and passed on the current code.
   `<command> verify [R<n>]` runs them; `<command> test R<n>` shows one requirement's results; `<command> force R<n>`
   damages the code on purpose to measure whether the checks catch it. A check changed after approval sends the
   requirement back: run `<command> testes` and paste that box for one approval of all changed checks.

4. **On demand only.** `<command> R<n>` opens one requirement; `<command>` and `<command> full` print the board.

## Critical code

`critical: true` names a Dafny file (`dafny: dafny/<name>.dfy`) and the contract in the user's language
(`contract:`). The form shows the sentences and the Dafny declarations; both are in the approval hash. Write the
contract, get the approval, then the bodies. The check is `dafny: <file>`; `assume`, `{:axiom}`, `{:verify false}`
and `{:extern}` fail. After a compaction the SessionStart hook puts the requirement in focus first.
