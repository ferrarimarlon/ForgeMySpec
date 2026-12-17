---
name: forgemyspec-spec
description: Turns a request that changes behaviour into requirements on the board, through a dedicated agent that only specifies. Use when the user asks for something to be built, changed or fixed, or calls /forgemyspec-spec with a request. Do not use for conversation, questions or lookups - those are answered directly, with no form and no new requirement.
---

# Specification

Conversation and specification are separate. A question, an opinion or a lookup is answered in the conversation.
A request that changes behaviour comes here, whether the user called the skill or you recognised the request.

The board command is `PYTHONPATH=src python3 -m forgemyspec.board` inside the ForgeMySpec repository; installed as
a plugin, the prompt hook gives the command for the project. It is `<command>` below.

1. Run `<command> mark`. It records the state of the code before the agent starts.
2. Start the `forgemyspec-spec` agent (Agent tool, `subagent_type: forgemyspec-spec`). Its prompt is the user's
   request, word for word, plus the board command. Add nothing of your own reading of the request.
3. When it returns, run `<command> since-mark`. If it lists any file, the agent touched code: say so in one line,
   show no form, and stop.
4. For each requirement the agent wrote, in order: run `<command> start R<n>` and `<command> intake R<n>`, paste the
   form whole as the only box of the reply, and wait for the user's own answer. One requirement per reply. The
   agent cannot show a form or receive an answer; only this conversation can.
5. A form that says FALTA RESOLVER or shows an open question is answered by the user, not by you. Write the answer
   into the requirement (`fixed`, an input, a definition) and show the form again.
6. No code before the user approves: the PreToolUse hook denies it.
