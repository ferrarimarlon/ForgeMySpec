---
name: forgemyspec-board
description: Requirements the harness checks, with ceremony in proportion to risk (leve, normal, crítico). A request that changes behaviour becomes a requirement with the user's words and checkable steps; the board stays out of the reply and the Stop hook speaks only when a check fails or an approval is missing. Use in every ForgeMySpec session for requests that change behaviour.
---

**Ceremony follows risk.** Set `risk:` in each requirement and say it in one line; the user corrects it.

| risk | when | ceremony |
|---|---|---|
| `leve` | revert, delete, docs, config; any requirement without cases | no form, no gate: say in one line what you will do and go on the user's yes |
| `normal` (default) | new behaviour | the form shows only the cases (plus the flow if it has a `???`, the simulator if it found a problem); the user types `aprovo` |
| `crítico` | `critical: true` or code that cannot be wrong | the whole form: flow, simulator, Dafny contract, hash |

**The board stays out of the reply.** The Stop hook reruns stale checks itself and is quiet while every check passes and nothing waits; it speaks only when a check fails or the requirement in focus waits for approval. Print the board only when the user asks.

**At most one box per reply.** A form or the test box, pasted whole, never two. Approval and "run the test" are asked with a tap (AskUserQuestion: `Aprovo R<n> <hash>`, `Testar R<n>`), with the whole case in the question itself, because the dialog hides the text above it. On `Testar R<n>` run `<command> test R<n>` and paste its output whole as the box.

**Simulator.** For `normal` and `crítico` requirements, write the requirement's `model` (schema at the top of `src/forgemyspec/simulator.py`: inputs and steps with what each needs, the cases as `terms`, open decisions as `choices`, business rules as `rules`, words the request leans on as `uses`). The form runs the solver on it: a missing input, an undefined word or two rules colliding block approval; an open decision shows the one question that decides most - ask that one, not your own. Never guess a value to make it close. `<command> simula R<n>` prints it alone.

**Blast.** Give each requirement `files:` (glob patterns of what it may touch). The board command prints the Blast above the board, in the same box, whenever the changed files differ from the last reply: module > file, share of lines changed since the requirement in focus started, and who signs each file (✔ approved requirement, ~ not approved, ✗ no requirement). `<command> blast` prints it on demand.

**Command.** Inside the ForgeMySpec repository the board is `PYTHONPATH=src python3 -m forgemyspec.board`. Installed as a plugin in another project, the prompt hook tells you the command for that project each turn: use it in every place below. There, the first requirement creates the board: `<command> add "<short name>" "<the user's words>"`.

# ForgeMySpec board

Answer plainly and briefly. The requirement holds the spec; the reply does not need to repeat it.

1. For each user request, write a requirement as its own spec bundle, `forgemyspec-bundle/R7/spec.yaml` (the folder
   name is the id; there is no board file, and a requirement without a spec.yaml gets no code):

   ```yaml
     name: "Sets para txt"   # 2-4 words, the user's language: how the user will recognise it everywhere
     status: doing        # done | doing | open | blocked
     title: "Short name of the requirement"
     request: "the user's own words"
     success_criteria:
       - {do: "a step with proof", check: "test: test_x.Class.test_y"}   # or check: "cmd: <shell command>"
       - {do: "a step only the user can confirm", ok: true}            # shown as claimed (?)
     evidence: "test or command output that shows it"
     next: "what happens next"
   ```

   **Intake form, before any work.** A prompt is open and error-prone, so the user approves concrete examples in the
   chat instead of editing files. For a request that changes behaviour, also write in the requirement:

   ```yaml
     critical: true          # omit to ask the user in the form; critical = code that cannot be wrong
     questions:              # what the prompt left open; never assume, ask
       - {ask: "What happens with two coupons?", options: ["Only the larger", "Sum both", "Refuse the second"]}
     flow:                   # FIRST: the request as the path the data takes, with small real values.
       - {in: ["A = {1, 5, 12}", "B = {5, 20, 30}"]}          # every step the user said, in the user's order
       - {step: "UNION (tudo de A e de B)", shows: "{1, 5, 12, 20, 30}"}
       - {step: "JOIN = interseção", shows: ["{1, 5, 12, 20, 30} com ???", "resultado -> TERCEIRA SET"]}
                             # what the request left undefined is written ???: it is drawn as a hole, and a
                             # requirement with a hole cannot be approved. Show the hole, do not ask around it.
     examples:               # behaviour in the user's language, one line each
       - {given: "cart of R$ 100 with a 20% coupon", then: "closes at R$ 80"}
   ```

   **How to ask.** The user is often busy (in a meeting, on a phone) and the request made sense to them. A
   question must never make them answer wrong:
   - Restate first: the request as numbered steps, in order, in the user's own words. What the prompt says
     explicitly is locked: never ask about it, never let an answer remove or replace it.
   - Ask only where two readings give different results. Otherwise take the literal reading and say so.
   - One doubt per question. No jargon and no either/or between words the user used ("union or join?"). Each
     option shows what happens with the same small data: what goes in, what comes out.
   - The first option is the most literal reading of the user's words.
   - Removing something the user asked for is its own plain question ("you asked for X; drop X?"), never a
     clause inside an approval.

   Then run `PYTHONPATH=src python3 -m forgemyspec.board intake R7` and paste its output whole, in a code block,
   in the reply. That text is the form: it is the only thing sure to reach the user in every client (terminal,
   Remote Control, phone). Then ask with `AskUserQuestion`, so the user can tap instead of type: one question per
   open question, and a last one for the approval whose first option label is exactly `Aprovo R7 <hash>` (add
   "crítico" / "comum" variants when `critical` is not set). The board reads the picked option from the session
   record, which you cannot write. A drawn form (`show_widget`) is only an extra: over Remote Control it does not
   appear. The user approves by replying
   `aprovo R7 <hash>` as the form says, or asks for a fix by example number. The approval counts only when it
   arrives in a message the user sent (a hook
   records it; you cannot record it yourself). After the reply: write the answers into `questions[].answer`, fix
   any example marked wrong, add examples the answers call for, and show the form again if `intake` no longer
   says "approved by you". Start the work only when it does. Skip the form for questions, lookups and requests
   with no behaviour to get wrong. When only a check changed after the approval (cases and flow as approved),
   do not show the forms again: run `PYTHONPATH=src python3 -m forgemyspec.board testes` and paste that one box,
   which lists the changed lines of every affected requirement; one answer from the user approves them all.

2. The steps are the requirement's **contract**. Mark the requirement being worked on, so every action counts
   toward it (harness runs against model writes, and output tokens):

   ```bash
   PYTHONPATH=src python3 -m forgemyspec.board start R7
   ```

   Give every step a check whenever one exists. A step is checked (✔) only when its check ran and passed on the
   current code; it turns stale (↻) when the code changes. The board reruns stale and new checks itself each time it
   prints; `verify` runs all of them:

   ```bash
   PYTHONPATH=src python3 -m forgemyspec.board verify      # or: verify R7
   ```

   Mark a step `ok: true` only when there is evidence. A requirement's percent is its done steps over all steps;
   never estimate it.

3. Do not end replies with the board. `PYTHONPATH=src python3 -m forgemyspec.board` prints it when the user asks;
   the Stop hook speaks for it when a check fails or an approval is missing.

4. When the user asks for detail ("abre R7", "open R7"), answer with `python3 -m forgemyspec.board R7`; for the full board with bars ("board completo"), `python3 -m forgemyspec.board full`.

## Critical code

A requirement with `critical: true` has the part that cannot be wrong written in Dafny. It names the file
(`dafny: dafny/<name>.dfy`) and says the contract in the user's language (`contract:` sentences). The form shows the
sentences and the Dafny declarations with their `requires`/`ensures`; both are in the approval hash, so changing what
is proved asks the user again. Order: write the contract (sentences and bodyless Dafny declarations), show the form,
wait for the approval, then write the bodies. The step check is `dafny: dafny/<name>.dfy`; a file with `assume`,
`{:axiom}`, `{:verify false}` or `{:extern}` fails. A critical requirement closes only with Dafny verified and the
contract approved. After a compaction the SessionStart hook (`hook-compact`) puts the requirement in focus first.
