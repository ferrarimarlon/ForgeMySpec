"""The conversation board: every request the user makes is a requirement, shown as status bars in the chat.

Each requirement is a spec bundle: `forgemyspec-bundle/R<n>/spec.yaml`. Its title, the user's words (`request`),
its steps (`success_criteria`, each with its check), its status and the focus mark are read from that file; there is
no board file. Each step of a requirement is its contract; a
step may name a check (`test: <unittest id>` or `cmd: <shell command>`). A step is verified only when its check ran and passed: the board runs
every stale or new check itself (within a time budget) each time it prints, and `verify` runs them all; and the result holds while the code is unchanged (a fingerprint of every project file except the
board). A step marked `ok: true` without a check is only claimed. Activity, tokens and context come from the
current Claude Code session transcript.

Usage (from the project root):
  python3 -m forgemyspec.board                 the board, compact (4-5 lines)
  python3 -m forgemyspec.board full            the full board with bars
  python3 -m forgemyspec.board R7              one requirement in full
  python3 -m forgemyspec.board start R7        mark the requirement being worked on
  python3 -m forgemyspec.board verify [R7]     run the checks
  python3 -m forgemyspec.board intake R7       what the approval form in the chat must show
  python3 -m forgemyspec.board hook-prompt     Claude Code UserPromptSubmit hook: records the user's approval
  python3 -m forgemyspec.board hook-stop       Claude Code Stop hook: a reply without the board, or with more than two lines of text when the user asked nothing, goes back once
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import textwrap
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from . import critical, proved, recheck, specs
from .specs import SPECS_DIR, has_board, migrate, spec_path  # noqa: F401

STATE_DIR = Path(".forgemyspec") / "state"
CHECKS_FILE = "board-checks.json"
STATUSES = ("done", "doing", "open", "blocked")
STATUS_PT = {"done": "feito", "doing": "fazendo", "open": "aberto", "blocked": "travado"}
WIDTH = 20
NARROW = 44  # widest line of the compact board and of the form: fits a phone or a tablet split view
# The plugin's launcher exports its own path, so messages name a command that works in the host project.
COMMAND = os.getenv("FORGEMYSPEC_BOARD_CMD") or "PYTHONPATH=src python3 -m forgemyspec.board"
PROMPT_BOARD = "ForgeMySpec board command in this project: `{command}` (use it wherever the skill says `PYTHONPATH=src python3 -m forgemyspec.board`)."
PROMPT_NONE = (PROMPT_BOARD + " No board here yet: when the request is a requirement, create it with "
               "`{command} add \"<short name>\" \"<the user's words>\"`.")
# Harness work: the ForgeMySpec CLI, its linter and the test runners it relies on.
TESTS = re.compile(r"\bforgemyspec\b|\bunittest\b|\bpytest\b")
WRITES = {"Write", "Edit", "MultiEdit", "NotebookEdit"}

TITLE = "ForgeMySpec · {n} requisitos"
ROW = "{label:<9} {bar} {value}"
ICON = {"done": "✅", "doing": "🔵", "open": "⚪", "blocked": "🔴"}
MARK = {"verified": "✔", "stale": "↻", "failed": "✗", "claimed": "?", "todo": "·"}
VERIFIED = "{p}%  ✔ check rodou e passou ({n}/{total} passos; checks escritos pelo modelo)"
CLAIMED = "{p}%  ? só a palavra do modelo, sem check ({n})"
REFRESHED = "          o board rodou {n} check(s) novos ou desatualizados agora"
REFRESH_SECONDS = 30
STRENGTH_SECONDS = 120  # a check still running after this on damaged code is stuck: the damage was noticed
REST_ITEM = {"stale": "↻ {n} desatualizados", "failed": "✗ {n} falhando", "todo": "· {n} a fazer"}
ACTIVITY = "atividade {runs} testes rodados · {writes} escritas do modelo · {tokens} tokens de saída (sessão)"
MEMORY = "memória   contexto {context} tokens"
ACTIVE = "{icon} {id} {bar} {p:>3}%  {marks:<10} {effort}  {tokens:>4}  {title}"
EFFORT = "T{h:>3}% W{m:>3}%"
EFFORT_NONE = "T   –  W   – "
APPROVE = re.compile(r"(?i)\b(?:aprovo|approve)\s+(R\d+|testes)\s+\[?([0-9a-f]{6})\]?")
REJECT = re.compile(r"(?i)\b(?:errado|errada|wrong)\b")
APPROVAL_MARK = {"approved": " A✔", "waiting": " A?", "stale": " A↻", "rejected": " A✗"}
PLAIN_YES = re.compile(r"(?i)^\W*(?:aprovad[oa]|aprov[ao]|approved?)\W*$")  # a bare yes: approves the form last shown
FORM_LINE = re.compile(r"CERTO\?\s+aprovo\s+(R\d+|testes)\s+([0-9a-f]{6})")
HOLE = "???"
APPROVAL_TEXT = {"holes": "tem um buraco para preencher", "approved": "aprovado por você",
                 "waiting": "falta você aprovar", "stale": "mudou, aprove de novo",
                 "rejected": "você marcou um caso errado", "sim": "travado pelo simulador",
                 "tampered": "check alterado depois da aprovação"}
APPROVAL_STATE = {"State_Waiting": "waiting", "State_Stale": "stale", "State_Rejected": "rejected",
                  "State_Approved": "approved"}
BOARD_MARK = re.compile(r"feitos \d+ de \d+|ForgeMySpec · \d+ requi\w+")  # the line the Stop hook looks for
FORM_MARKS = ("CERTO?", "FALTA PREENCHER", "FALTA RESOLVER", "FALTA O MODELO")  # the lines that close a form
# A form is recognised by its closing line, whole and at the start of a line, never by a word quoted in prose.
FORM_CLOSE = re.compile(r"(?m)^(?:CERTO\?\s+aprovo\s+(?:R\d+|testes)\s+[0-9a-f]{6}|FALTA (?:PREENCHER|RESOLVER|O MODELO))\s*$")
RISKS = ("leve", "normal", "crítico")
STOP_SECONDS = 8   # the Stop hook has 15 s: what is left after this goes to reading the session
RULE = "━" * NARROW
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
STOP_FAILING = "A check is failing. Fix the code (not the check) or tell the user why it fails:\n{lines}"
STOP_WAITING = ("{rid} is in focus and {state}. Show its form (`{command} intake {rid}`) whole, in a code block, "
                "and wait for the user's own approval.")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def find_root(start: Optional[str] = None) -> Path:
    env = os.getenv("CLAUDE_PROJECT_DIR")
    if env and Path(env).is_dir():
        return Path(env).resolve()
    base = Path(start or os.getcwd()).resolve()
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=str(base), capture_output=True, text=True)
    return Path(top.stdout.strip()).resolve() if top.returncode == 0 and top.stdout.strip() else base


def state_dir(root: Path) -> Path:
    path = root / STATE_DIR
    path.mkdir(parents=True, exist_ok=True)
    if not (path / ".gitignore").exists():
        (path / ".gitignore").write_text("*\n")  # state never enters the host project's history
    return path


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _ledger(root: Path) -> List[Dict[str, Any]]:
    path = root / STATE_DIR / "ledger.jsonl"
    out = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def _append_ledger(root: Path, entry: Dict[str, Any]) -> None:
    with open(state_dir(root) / "ledger.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def bar(part: float, total: float, width: int = WIDTH) -> str:
    full = max(0, min(width, round(width * part / total) if total else 0))
    return "█" * full + "░" * (width - full)


def load(root: Path) -> List[Dict[str, Any]]:
    reqs = specs.read(root)
    marked = [r for r in reqs if critical.is_critical(r)]
    results = _checks(root) if marked else {}
    for r in marked:   # what the form and the approval hash need from the Dafny file, and the mark by the name
        r["_spec"] = critical.spec_lines(root, r)
        r["_tag"] = critical.tag(r, results)
    return reqs


def in_focus(root: Path) -> Dict[str, str]:
    """The requirement being worked on: the one whose spec.yaml says `focus: true`, with the commit it started
    from. A requirement started without a spec.yaml is in focus too, so that code for it can be refused."""
    events = [e for e in _ledger(root) if e.get("event") == "board-focus" and e.get("id")]
    marked = [str(r["id"]) for r in load(root) if r.get("focus") is True]
    last = str(events[-1]["id"]).upper() if events else ""
    rid = marked[-1] if marked else last if last and not spec_path(root, last).is_file() else ""
    if not rid:
        return {}
    return {"id": rid, "head": next((str(e.get("head") or "") for e in reversed(events)
                                     if str(e["id"]).upper() == rid.upper()), "")}


# ---------------------------------------------------------------------------
# Checks: the only way a step becomes verified
# ---------------------------------------------------------------------------


def fingerprint(root: Path) -> str:
    """Hash of every tracked and untracked project file except the requirements' bundles and the board state."""
    listed = subprocess.run(["git", "-C", str(root), "ls-files", "-co", "--exclude-standard"],
                            capture_output=True, text=True).stdout.split("\n")
    files = sorted(f for f in listed if f and not f.startswith((SPECS_DIR.as_posix() + "/", STATE_DIR.as_posix()))
                   and (root / f).is_file())
    digest = hashlib.sha256()
    if files:
        blobs = subprocess.run(["git", "-C", str(root), "hash-object", "--stdin-paths"], input="\n".join(files),
                               capture_output=True, text=True).stdout.split()
        for name, blob in zip(files, blobs):
            digest.update(f"{name}\0{blob}\n".encode("utf-8"))
    return digest.hexdigest()


def _checks(root: Path) -> Dict[str, Dict[str, Any]]:
    data = _read_json(root / STATE_DIR / CHECKS_FILE)
    return data if isinstance(data, dict) else {}


def run_check(root: Path, check: str, timeout: int = 900) -> bool:
    return run_check_with_error(root, check, timeout)[0]


def run_check_with_error(root: Path, check: str, timeout: int = 900) -> Tuple[bool, str]:
    """Runs one check; on failure also gives the line that says why."""
    kind, _, body = check.partition(":")
    body = body.strip()
    env = dict(os.environ)
    if kind == "test":
        env["PYTHONPATH"] = os.pathsep.join(str(root / p) for p in ("src", "tests"))
        argv = [sys.executable, "-m", "unittest", body]
    elif kind == "cmd":
        argv = ["/bin/sh", "-c", body]
    elif kind == "dafny":   # the file, and the approved cases of the critical requirements that name it
        cases = [c for r in specs.read(root) if critical.is_critical(r) and critical.dafny_file(r) == body
                 for c in critical.case_exprs(r)]
        return critical.verify(root, body, timeout, cases=cases)
    else:
        return False, "check desconhecido"
    try:
        done = subprocess.run(argv, cwd=str(root), env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"passou de {timeout}s"
    lines = [line.strip() for line in (done.stdout + "\n" + done.stderr).splitlines() if line.strip()]
    why = next((line for line in reversed(lines) if re.search(r"Error|error|✗|❯", line)), lines[-1] if lines else "")
    return done.returncode == 0, "" if done.returncode == 0 else why


def verify(root: Path, rid: Optional[str] = None) -> List[Tuple[str, str, bool]]:
    """Runs the checks of every step (or of one requirement) and records each result with the code fingerprint."""
    fp = fingerprint(root)
    results = _checks(root)
    ran: List[Tuple[str, str, bool]] = []
    done: Dict[str, bool] = {}
    for r in load(root):
        if rid and str(r["id"]).lower() != rid.lower():
            continue
        for step in r.get("steps") or []:
            check = step.get("check") if isinstance(step, dict) else None
            if not check:
                continue
            if check not in done:
                started = time.time()
                done[check] = run_check(root, check)
                results[check] = {"passed": done[check], "fingerprint": fp, "ran_at": _now(),
                                  "seconds": round(time.time() - started, 1)}
            ran.append((r["id"], check, done[check]))
    (state_dir(root) / CHECKS_FILE).write_text(json.dumps(results, indent=1), encoding="utf-8")
    return ran


def test_box(root: Path, rid: str, progress_to: Any = None) -> str:
    """Runs one requirement's checks now and gives the single box of the reply: a bar, each check passed or
    failed with the line that failed, the verdict, and the board's count last. The bar moves on `progress_to` as
    each check ends."""
    r = next((x for x in load(root) if str(x["id"]).lower() == rid.lower()), None)
    if r is None:
        return f"Não existe {rid} no board."
    steps = [s for s in r.get("steps") or [] if isinstance(s, dict) and s.get("check")]
    width = NARROW - 12
    head = _wrap(f"TESTE · {r.get('name') or r.get('title', '')} ({r['id']})")
    fp, results, rows, passed = fingerprint(root), _checks(root), [], 0
    for n, step in enumerate(steps, 1):
        started = time.time()
        ok, why = run_check_with_error(root, step["check"])
        results[step["check"]] = {"passed": ok, "fingerprint": fp, "ran_at": _now(),
                                  "seconds": round(time.time() - started, 1)}
        passed += ok
        rows += _wrap(str(step.get("do", step["check"])), f" {'✔' if ok else '✗'} ", "   ")
        if not ok:
            rows += _wrap(why, "   erro: ", "   ", max_lines=3)
        if progress_to:
            print(f"{bar(n, len(steps), width)}  {n} de {len(steps)}", file=progress_to, flush=True)
    if steps:
        (state_dir(root) / CHECKS_FILE).write_text(json.dumps(results, indent=1), encoding="utf-8")
    failed = len(steps) - passed
    verdict = "SEM TESTE · nenhum check neste requisito" if not steps else \
        f"FALHOU · {failed} de {len(steps)}" if failed else f"PASSOU · {passed} de {len(steps)}"
    body = [f"{bar(passed, len(steps), width)}  {passed} de {len(steps)}"] + rows if steps else []
    return "\n".join(head + body + [verdict, "", render(root).splitlines()[-1]])


def step_state(step: Dict[str, Any], results: Dict[str, Dict[str, Any]], fp: str) -> str:
    """verified | stale | failed | claimed | todo"""
    check = step.get("check")
    result = results.get(check) if check else None
    if result:
        if not result.get("passed"):
            return "failed"
        return "verified" if result.get("fingerprint") == fp else "stale"
    return "claimed" if step.get("ok") else "todo"


def progress(r: Dict[str, Any], results: Dict[str, Dict[str, Any]], fp: str) -> int:
    steps = [x for x in r.get("steps") or [] if isinstance(x, dict)]
    if not steps:
        return 100 if r.get("status") == "done" else 0
    states = [step_state(x, results, fp) for x in steps]
    return round(100 * sum(1 for s in states if s in ("verified", "stale", "claimed")) / len(states))


# ---------------------------------------------------------------------------
# Activity: the current session transcript
# ---------------------------------------------------------------------------


def add(root: Path, name: str, quote: str) -> str:
    """Writes a requirement with the next id as its own spec.yaml."""
    return specs.create(root, name, quote)


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=str(root), capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else ""


def start(root: Path, rid: str) -> None:
    """Marks the requirement now being worked on: actions from here on count toward it."""
    _append_ledger(root, {"event": "board-focus", "id": rid.upper(), "ts": _now(), "head": _git(root, "rev-parse", "HEAD")})
    specs.set_focus(root, rid)   # the focus is kept in the spec.yaml itself


def transcript(root: Path) -> Optional[Path]:
    """The session the Stop hook last saw, else the newest transcript of this project folder."""
    saved = _read_json(root / STATE_DIR / "session.json") or {}
    path = Path(saved.get("transcript_path") or "")
    if saved.get("transcript_path") and path.exists():
        return path
    folder = Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(root))
    found = sorted(folder.glob("*.jsonl"), key=lambda p: p.stat().st_mtime) if folder.is_dir() else []
    return found[-1] if found else None


def activity(root: Path) -> Dict[str, Any]:
    """Harness runs against model writes, model output tokens, the last context size, and the same per requirement
    while it was in focus (`start R<n>`)."""
    focuses = sorted((str(e.get("ts", "")), e["id"]) for e in _ledger(root)
                     if e.get("event") == "board-focus" and e.get("id"))
    runs = writes = tokens = context = 0
    per: Dict[str, Dict[str, int]] = {}
    seen = set()
    path = transcript(root)
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines() if path else []
    for line in lines:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("type") != "assistant":
            continue
        message = entry.get("message") or {}
        stamp = str(entry.get("timestamp") or "")
        rid = next((i for ts, i in reversed(focuses) if ts <= stamp), None)
        bucket = per.setdefault(rid, {"runs": 0, "writes": 0, "tokens": 0}) if rid else None
        usage = message.get("usage") or {}
        if message.get("id") not in seen:
            seen.add(message.get("id"))
            out = int(usage.get("output_tokens") or 0)
            tokens += out
            if bucket is not None:
                bucket["tokens"] += out
            size = sum(int(usage.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens",
                                                        "cache_creation_input_tokens"))
            context = size or context
        for block in message.get("content") or []:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            kind = None
            if block.get("name") == "Bash" and TESTS.search((block.get("input") or {}).get("command") or ""):
                runs += 1
                kind = "runs"
            elif block.get("name") in WRITES:
                writes += 1
                kind = "writes"
            if kind and bucket is not None:
                bucket[kind] += 1
    return {"runs": runs, "writes": writes, "tokens": tokens, "context": context, "per": per,
            "focus": in_focus(root).get("id")}


def effort(act: Dict[str, Any], rid: str) -> str:
    bucket = act["per"].get(rid)
    if not bucket or not (bucket["runs"] + bucket["writes"]):
        return EFFORT_NONE
    h = round(100 * bucket["runs"] / (bucket["runs"] + bucket["writes"]))
    return EFFORT.format(h=h, m=100 - h)


def _tokens(n: int) -> str:
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{round(n / 1000)}k"


def _short(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 1].rstrip() + "…"


def _changed(root: Path, reqs: List[Dict[str, Any]]) -> List[str]:
    path = state_dir(root) / "board-last.json"
    before = _read_json(path) or {}
    now = {r["id"]: r.get("status", "open") for r in reqs}
    path.write_text(json.dumps(now), encoding="utf-8")
    return [i for i, s in now.items() if before.get(i) != s]


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def _marks(states: List[str]) -> str:
    return " ".join(f"{MARK[s]}{states.count(s)}" for s in MARK if states.count(s))


def refresh(root: Path, budget: float = REFRESH_SECONDS) -> int:
    """Runs, within a time budget, every check that never ran or ran on older code, so a tick does not depend on
    the model choosing to run `verify`. Returns how many ran."""
    fp = fingerprint(root)
    results = _checks(root)
    pending = list(dict.fromkeys(s["check"] for r in load(root) for s in r.get("steps") or []
                                 if isinstance(s, dict) and s.get("check")
                                 and (results.get(s["check"]) or {}).get("fingerprint") != fp))
    started, ran = time.time(), 0
    for check in pending:
        left = budget - (time.time() - started)
        if left <= 0:
            break
        t0 = time.time()
        passed = run_check(root, check, timeout=max(1, int(left)))
        results[check] = {"passed": passed, "fingerprint": fp, "ran_at": _now(), "seconds": round(time.time() - t0, 1)}
        ran += 1
    if ran:
        (state_dir(root) / CHECKS_FILE).write_text(json.dumps(results, indent=1), encoding="utf-8")
    return ran


def _wrap(text: str, first: str = "", rest: str = "", max_lines: int = 0) -> List[str]:
    lines = textwrap.wrap(str(text), NARROW, initial_indent=first, subsequent_indent=rest) or [first.rstrip()]
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][:NARROW - 1].rstrip() + "…"
    return lines


def label(r: Dict[str, Any]) -> str:
    """A requirement as the user reads it: its short name first, the id only as a reference."""
    text = f"{r['name']} ({r['id']})" if r.get("name") else f"{r['id']} {r.get('title', '')}"
    return text + (" [critical]" if r.get("critical") is True else "")


def _row(r: Dict[str, Any], tail: str = "") -> List[str]:
    """One requirement on the board: id, then the name the user gave it."""
    text = f"{r['id']:<3} {r.get('name') or r.get('title', '')}" + (f" [{r.get('_tag') or 'crítico'}]" if r.get("critical") is True else "")
    return _wrap(text + (f" {tail}" if tail else ""), " ", "     ")


def _compact(counts: Dict[str, int], total: int, every: List[str], rest: Dict[str, int], refreshed: int,
             act: Dict[str, Any], focus: Optional[Dict[str, Any]], waiting: List[Dict[str, Any]],
             active: List[Dict[str, Any]], states_by_req: Dict[str, List[str]], progress_of: Any,
             unverified: List[str], changed: List[str], approvals: Dict[str, Optional[str]],
             loose: Optional[Dict[str, List[str]]] = None, done: Optional[List[Dict[str, Any]]] = None) -> str:
    """The default board: what is being done now, then what waits for the user, then the rest; one fact per line,
    no line wider than NARROW. The count comes last and is the line the Stop hook looks for."""
    lines: List[str] = []
    if focus:
        state = approvals.get(focus["id"])
        lines += ["AGORA"] + _row(focus)
        if state:
            lines.append(f" {APPROVAL_TEXT[state]}")
        if state in ("waiting", "stale", "rejected", "tampered"):
            lines.append(f" aprovo {focus['id']} {intake_hash(focus)}")
        if focus.get("quote"):
            lines += _wrap(focus["quote"], " você disse: ", "   ", max_lines=4)
        if focus.get("next"):
            lines += _wrap(focus["next"], " próximo: ", "   ")
        lines.append("")
    asking = [r for r in active if r is not focus
              and approvals.get(r["id"]) in ("holes", "sim", "waiting", "stale", "rejected", "tampered")]
    if asking:
        lines.append(f"FALTA VOCÊ APROVAR · {len(asking)}")
        for r in asking:
            state = approvals[r["id"]]
            lines += _row(r, "" if state == "waiting" else f"· {APPROVAL_TEXT[state]}")
        lines.append("")
    if waiting:
        lines.append(f"ESPERANDO VOCÊ · {len(waiting)}")
        for r in waiting:
            lines += _row(r, f"· {r['waiting']}")
        lines.append("")
    others = [r for r in active if r not in asking and r is not focus and r not in waiting]
    moving = [r for r in others if r.get("status") == "doing" or progress_of(r)]
    for title, group in (("EM ANDAMENTO", moving), ("EM ABERTO", [r for r in others if r not in moving])):
        if not group:
            continue
        lines.append(f"{title} · {len(group)}")
        for r in group:
            failed = states_by_req[r["id"]].count("failed")
            tail = (f"{progress_of(r)}%" if group is moving else "") + (f" · {failed} check falhando" if failed else "")
            lines += _row(r, tail.strip())
        lines.append("")
    loose = loose or {}
    if loose:
        lines.append(f"SEM PROVA · {len(loose)}")
        for r in done or []:
            if r["id"] in loose:
                lines += _row(r) + [line for reason in loose[r["id"]] for line in _wrap(reason, "     ", "       ")]
        lines.append("")
    if unverified:
        lines += _wrap(", ".join(str(i) for i in unverified), "feito sem check: ", "  ")
    if changed:
        lines += _wrap(", ".join(changed), "mudou: ", "  ")
    count = [f"feitos {counts['done'] - len(loose)} de {total}"]
    count += [f"{rest[s]} {word}" for s, word in (("failed", "checks falhando"), ("stale", "checks desatualizados"))
              if rest.get(s)]
    return "\n".join(lines + [" · ".join(count)])


def _loose(root: Path, reqs: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    known = _known(root)
    found = {r["id"]: ([APPROVAL_TEXT["tampered"] + ": aprove de novo"] if approval(root, r) == "tampered" else [])
             + unproven(root, r, known) for r in reqs if r.get("status") == "done"}
    return {rid: reasons for rid, reasons in found.items() if reasons}


def render(root: Path, full: bool = False) -> str:
    harvest(root)
    reqs = load(root)
    act = activity(root)
    refreshed = refresh(root)
    results, fp = _checks(root), fingerprint(root)
    total = len(reqs)
    counts = {s: sum(1 for r in reqs if r.get("status", "open") == s) for s in STATUSES}
    lines = [TITLE.format(n=total), ROW.format(label="feitos", bar=bar(counts["done"], total),
                                               value=f"{counts['done']}/{total}")]
    for status in ("doing", "open", "blocked"):
        lines.append(ROW.format(label=STATUS_PT[status], bar=bar(counts[status], total), value=str(counts[status])))

    states_by_req = {r["id"]: [step_state(s, results, fp) for s in r.get("steps") or [] if isinstance(s, dict)]
                     for r in reqs}
    every = [s for states in states_by_req.values() for s in states]
    steps, verified, claimed = len(every), every.count("verified"), every.count("claimed")
    pct = lambda n: round(100 * n / steps) if steps else 0  # noqa: E731
    lines += ["", ROW.format(label="checado", bar=bar(verified, steps),
                             value=VERIFIED.format(p=pct(verified), n=verified, total=steps)),
              ROW.format(label="só dito", bar=bar(claimed, steps), value=CLAIMED.format(p=pct(claimed), n=claimed))]
    rest = {s: every.count(s) for s in ("stale", "failed", "todo") if every.count(s)}
    if rest:
        lines.append(" " * 10 + " · ".join(REST_ITEM[s].format(n=n) for s, n in rest.items()))
    if refreshed:
        lines.append(REFRESHED.format(n=refreshed))
    lines.append(ACTIVITY.format(runs=act["runs"], writes=act["writes"], tokens=_tokens(act["tokens"])))
    if act["context"]:
        lines.append(MEMORY.format(context=_tokens(act["context"])))

    by_id = {r["id"]: r for r in reqs}
    focus = by_id.get(act["focus"]) if act["focus"] else None
    focus = focus if focus and focus.get("status") != "done" else None
    waiting = [r for r in reqs if r.get("waiting") and r.get("status") != "done"]
    if focus or waiting:
        lines.append("")
    if focus:
        lines.append(f"AGORA     {focus['id']} {_short(str(focus.get('title', '')), 44)}")
    for r in waiting:
        lines.append(f"ESPERA    {r['id']} {_short(str(r['waiting']), 44)}")

    active = sorted((r for r in reqs if r.get("status", "open") != "done"),
                    key=lambda r: (("doing", "blocked", "open").index(r.get("status", "open")), str(r["id"])))
    if active:
        lines.append("")
        for r in active:
            p = progress(r, results, fp)
            bucket = act["per"].get(r["id"]) or {}
            lines.append(ACTIVE.format(icon=ICON[r.get("status", "open")], id=r["id"], bar=bar(p, 100, 10), p=p,
                                       marks=_marks(states_by_req[r["id"]]), effort=effort(act, r["id"]),
                                       tokens=_tokens(bucket["tokens"]) if bucket.get("tokens") else "–",
                                       title=_short(str(r.get("title", "")), 28)))
    unverified = [r["id"] for r in reqs if r.get("status") == "done"
                  and not any(s == "verified" for s in states_by_req[r["id"]])]
    if unverified:
        lines += ["", "feito sem check: " + ", ".join(str(i) for i in unverified)]
    changed = _changed(root, reqs)
    if not full:
        return _compact(counts, total, every, rest, refreshed, act, focus, waiting, active, states_by_req,
                        progress_of=lambda r: progress(r, results, fp), unverified=unverified, changed=changed,
                        approvals={r["id"]: approval(root, r) for r in reqs},
                        loose=_loose(root, reqs), done=[r for r in reqs if r.get("status") == "done"])
    if changed:
        lines += ["", "mudou:"] + [f"{ICON[by_id[i].get('status', 'open')]} {i} {by_id[i].get('title', '')}"
                                     for i in changed]
    return "\n".join(lines)


def detail(root: Path, rid: str) -> str:
    r = next((x for x in load(root) if str(x["id"]).lower() == rid.lower()), None)
    if r is None:
        return f"Não existe {rid} no board."
    results, fp = _checks(root), fingerprint(root)
    name = str(r.get("name") or r.get("title", "")).upper() + (f" [{(r.get('_tag') or 'crítico').upper()}]" if r.get("critical") is True else "")
    out = _wrap(name)
    if len(out[-1]) + len(str(r["id"])) < NARROW:
        out[-1] += " " * (NARROW - len(out[-1]) - len(str(r["id"]))) + str(r["id"])
    out += [f"{STATUS_PT[r.get('status', 'open')]} · {progress(r, results, fp)}%", RULE]
    out += _contract(r)
    for key, field in (("quote", "você disse"), ("done", "feito"), ("evidence", "evidência"),
                       ("waiting", "espera você"), ("next", "próximo")):
        if r.get(key):
            out += _wrap(str(r[key]), f"{field}: ", "  ")
    steps = [s for s in r.get("steps") or [] if isinstance(s, dict)]
    if steps:
        out += ["", "PASSOS"]
    for step in steps:
        out += _wrap(str(step.get("do", "")), f" {MARK[step_state(step, results, fp)]} ", "   ")
    if examples(r):
        out += ["", f"CASOS · {APPROVAL_TEXT[approval(root, r)]}"]
    for n, e in enumerate(examples(r), 1):
        out += _wrap(e.get("given", ""), f" {n} ", "   ")
        if e.get("inputs"):
            out += _wrap(critical.inputs_line(e), "   ", "     ")
        out += _wrap(e.get("then", ""), "   → ", "     ")
    if steps:
        out += [RULE, "✔ passou  ✗ falhou  ↻ desatualizado", "? só a palavra do modelo  · a fazer"]
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Blast: what the requirement in progress is changing, by module, and whether a specification signs it
# ---------------------------------------------------------------------------

def blast(root: Path) -> str:
    from . import blast as module
    return module.blast(root)


def blast_if_new(root: Path) -> str:
    from . import blast as module
    return module.blast_if_new(root)


# ---------------------------------------------------------------------------
# Intake: examples the user approves in the chat, before any work
# ---------------------------------------------------------------------------


def examples(r: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [e for e in r.get("examples") or [] if isinstance(e, dict) and e.get("given")]


def flow(r: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The requirement as the path the data takes: `{in: [...]}` for what comes in, then `{step, shows}` in order."""
    return [f for f in r.get("flow") or [] if isinstance(f, dict) and (f.get("step") or f.get("in"))]


def _flow_lines(item: Dict[str, Any]) -> List[str]:
    shows = item.get("in") if item.get("in") else item.get("shows")
    return [str(x) for x in (shows if isinstance(shows, list) else [shows] if shows else [])]


def holes(r: Dict[str, Any]) -> int:
    """What the request left undefined, written as ??? in the flow. A requirement with a hole cannot be approved."""
    return sum((str(f.get("step", "")) + " ".join(_flow_lines(f))).count(HOLE) for f in flow(r))


def flow_diagram(r: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    number = 0
    for item in flow(r):
        if item.get("step"):
            out += _wrap(str(item["step"]), f" {CIRCLED[number % len(CIRCLED)]} ", "   ")
            number += 1
        for line in _flow_lines(item):
            out += _wrap(line, "   " if item.get("step") else " ", "   ")
    return [line.replace(HOLE, "[ ??? ]") for line in out]


def intake_hash(r: Dict[str, Any]) -> str:
    """Binds an approval to the exact flow and examples: any change to them gives another hash."""
    body = [str(r.get("title", "")), [[str(e.get("given", "")), str(e.get("then", ""))]
                                      + ([str(e["dafny"])] if e.get("dafny") else [])
                                      + ([json.dumps(e["inputs"], ensure_ascii=False, sort_keys=True)]
                                         if e.get("inputs") else []) for e in examples(r)]]
    if flow(r):
        body.append([[str(f.get("step", "")), _flow_lines(f)] for f in flow(r)])
    if critical.form_lines(r):   # the contract of critical code: changing what is proved asks for approval again
        body.append(critical.form_lines(r))
    return hashlib.sha256(json.dumps(body, ensure_ascii=False).encode("utf-8")).hexdigest()[:6]


def intake_tag(r: Dict[str, Any]) -> str:
    return f"{r['id']} [{intake_hash(r)}]"


def _known(root: Path) -> List[str]:
    return _git(root, "ls-files", "-co", "--exclude-standard").splitlines()


def unproven(root: Path, r: Dict[str, Any], known: Optional[List[str]] = None) -> List[str]:
    """Why a requirement cannot close as done: an approved case without a check, or checks that do not notice
    damaged code (or whose strength was never measured on the code as it is now)."""
    from . import proof
    reasons = []
    missing = [str(n) for n, ok in proof.coverage(r) if not ok]
    if missing and len(missing) == len(proof.coverage(r)):
        reasons.append("nenhum caso ligado a um check")
    elif missing:
        reasons.append(("casos " if len(missing) > 1 else "caso ") + ", ".join(missing) + " sem check")
    names = proof.code_files(root, r, _known(root) if known is None else known)
    tests = [s for s in r.get("steps") or [] if isinstance(s, dict) and str(s.get("check", "")).startswith("test:")]
    if names and tests:
        record = (_read_json(state_dir(root) / "strength.json") or {}).get(r["id"])
        if not record or record.get("mark") != proof.files_mark(root, names):
            reasons.append("força não medida")
        elif record["missed"]:
            reasons.append(f"check fraco: {len(record['missed'])} de {record['total']} estragos não pegos")
    if critical.is_critical(r):
        reasons += critical.reasons(r, _checks(root), approval(root, r) == "approved")
    return reasons


def force_box(root: Path, rid: str) -> str:
    """Damages the requirement's code on purpose and shows what the checks noticed, plus case coverage."""
    from . import proof
    r = next((x for x in load(root) if str(x["id"]).lower() == rid.lower()), None)
    if r is None:
        return f"Não existe {rid} no board."
    out = _wrap(f"FORÇA · {r.get('name') or r.get('title', '')} ({r['id']})")
    result = proof.strength(root, r, _known(root), lambda check: run_check(root, check, STRENGTH_SECONDS))
    if result is None:
        out.append("SEM TESTE DE FORÇA · sem código ou sem teste")
    else:
        path = state_dir(root) / "strength.json"
        saved = _read_json(path) or {}
        saved[r["id"]] = result
        path.write_text(json.dumps(saved, indent=1), encoding="utf-8")
        caught = result["total"] - len(result["missed"])
        out.append(f"{bar(caught, result['total'], NARROW - 24)}  {caught} de {result['total']} estragos pegos")
        for m in result["missed"]:
            out += _wrap(f"{Path(m['file']).name} linha {m['line']}: {m['from']} virou {m['to']} e nada falhou",
                         " ✗ ", "   ")
    cases = proof.coverage(r)
    if cases:
        out.append("COBERTURA")
        out += [f" caso {n} {'✔ tem check' if ok else '✗ sem check'}" for n, ok in cases]
    reasons = unproven(root, r)
    out += ["NÃO FECHA"] + [line for reason in reasons for line in _wrap(reason, " ", "   ")] if reasons else ["PROVADO"]
    return "\n".join(out + ["", render(root).splitlines()[-1]])


def simulation(root: Path, r: Dict[str, Any]) -> Dict[str, Any]:
    """The constraint simulator's verdict and its lines, wrapped to the narrow width."""
    from . import simulator
    result = simulator.simulate(load(root), r)
    lines: List[str] = []
    for line in result["lines"]:
        pad = " " * (len(line) - len(line.lstrip()))
        lines += _wrap(line.strip(), pad, pad + "  ")
    return {"verdict": result["verdict"], "lines": lines}


def risk(r: Dict[str, Any]) -> str:
    """leve | normal | crítico: how much ceremony the requirement gets. Critical code is always crítico; a
    requirement with no cases has nothing to approve and is leve; otherwise what it declares, normal by default."""
    if r.get("critical") is True or str(r.get("risk", "")).lower() in ("crítico", "critico"):
        return "crítico"
    if str(r.get("risk", "")).lower() == "leve" or (not examples(r) and not flow(r)):
        return "leve"
    return "normal"


def approval(root: Path, r: Dict[str, Any]) -> Optional[str]:
    """approved | waiting | stale | rejected, or None when the requirement has no examples.

    Only a message the user sent counts: the UserPromptSubmit hook records it, the model cannot send one."""
    state, approved_at = _decided(root, r)
    return _locked(root, r, approved_at) if state == "approved" else state


def _decided(root: Path, r: Dict[str, Any]) -> Tuple[Optional[str], str]:
    """What the user's answers say about the form as it is now, and when the last one came. The lock is not in it."""
    if risk(r) == "leve":
        return None, ""   # nothing to approve: one line in the reply and any yes
    if holes(r):
        return "holes", ""
    if "model" in r and simulation(root, r)["verdict"] in ("travado", "conflito"):
        return "sim", ""
    rule = proved.rule("approval")   # dafny/approval.dfy: the decision itself is the code Dafny proved
    said, approved_at = [], ""
    for entry in _ledger(root):
        if entry.get("event") != "user-approval":
            continue
        text = str(entry.get("text", ""))
        for rid, digest in APPROVE.findall(text):
            if rid.upper() == str(r["id"]).upper():
                said.append(rule.Message_Message(digest.lower(), bool(REJECT.search(text))))
                approved_at = str(entry.get("ts", ""))
    return APPROVAL_STATE[type(rule.default__.Decide(intake_hash(r), said)).__name__], approved_at


def _lock_now(root: Path, r: Dict[str, Any], marks: Dict[str, str]) -> Dict[str, Any]:
    """A lock: the mark of each check and its text, so a later change can be shown line by line."""
    from . import proof
    return {"checks": marks, "sources": {c: proof.check_source(root, c) for c in marks}, "ts": _now()}


def _locked(root: Path, r: Dict[str, Any], approved_at: str) -> str:
    """Keeps the source of each check of an approved requirement. A check changed or removed after the approval
    sends the requirement back to the user, unless the user approved the box that shows that change; new checks
    are simply added to the lock."""
    from . import proof
    path = state_dir(root) / "locks.json"
    locks = _read_json(path) or {}
    now, lock = proof.checks_mark(root, r), locks.get(r["id"])
    if not now and not lock:
        return "approved"
    if lock and proof.tampered(lock["checks"], now) and approved_at <= lock["ts"]:
        return "approved" if _settle(root) else "tampered"
    merged = now if lock is None or proof.tampered(lock["checks"], now) else {**lock["checks"], **now}
    if lock is None or merged != lock["checks"]:
        locks[r["id"]] = _lock_now(root, r, merged)
        path.write_text(json.dumps(locks, indent=1), encoding="utf-8")
    return "approved"


def changed_checks(root: Path) -> List[Tuple[Dict[str, Any], List[recheck.Entry]]]:
    """Requirements whose cases and flow are as approved and whose checks changed after it, with what changed."""
    from . import proof
    locks = _read_json(state_dir(root) / "locks.json") or {}
    out = []
    for r in load(root):
        lock = locks.get(r["id"])
        if not lock:
            continue
        state, approved_at = _decided(root, r)
        now = proof.checks_mark(root, r)
        if state != "approved" or not proof.tampered(lock["checks"], now) or approved_at > lock["ts"]:
            continue
        old = lambda c, lock=lock: recheck.approved_source(root, c, lock["checks"][c], lock.get("sources") or {})  # noqa: E731
        out.append((r, recheck.changes(lock["checks"], now, old, lambda c: proof.check_source(root, c))))
    return out


def _check_items(found: List[Tuple[Dict[str, Any], List[recheck.Entry]]]) -> List[Tuple[str, str, List[recheck.Entry]]]:
    return [(str(r["id"]), str(r.get("name") or r.get("title", "")), entries) for r, entries in found]


def check_box(root: Path) -> str:
    """The one short box for every requirement whose checks changed after the approval; empty when none did."""
    return recheck.box(_check_items(changed_checks(root)), _wrap, RULE)


def _settle(root: Path) -> bool:
    """True when the user approved the box as it is now: every requirement in it is locked again, at once."""
    from . import proof
    found = changed_checks(root)
    wanted = recheck.digest(_check_items(found))
    said = [str(e.get("text", "")) for e in _ledger(root) if e.get("event") == "user-approval"]
    if not found or not any(rid.lower() == "testes" and digest.lower() == wanted and not REJECT.search(text)
                            for text in said for rid, digest in APPROVE.findall(text)):
        return False
    path = state_dir(root) / "locks.json"
    locks = _read_json(path) or {}
    for r, _ in found:
        locks[r["id"]] = _lock_now(root, r, proof.checks_mark(root, r))
    path.write_text(json.dumps(locks, indent=1), encoding="utf-8")
    return True


def harvest(root: Path) -> int:
    """Copies the user's approvals from the session transcript into the ledger. Two sources count, both written by
    Claude Code and not by the model: a message the user typed, and the option the user picked in an
    AskUserQuestion dialog (its `answers`). Output of other tools never counts."""
    path = transcript(root)
    if not path:
        return 0
    seen = {e.get("uuid") for e in _ledger(root) if e.get("event") == "user-approval"}
    found = 0
    shown: Optional[Tuple[str, str]] = None  # the form last printed in the session: what a bare "aprovado" refers to
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not APPROVE.search(line) and not re.search(r"(?i)aprov|approve", line):
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("type") != "user" or entry.get("isSidechain"):
            continue
        result, content = entry.get("toolUseResult"), (entry.get("message") or {}).get("content")
        forms = FORM_LINE.findall(str(result.get("stdout", ""))) if isinstance(result, dict) else []
        if forms:
            shown = forms[-1]
        if entry.get("uuid") in seen:
            continue
        if isinstance(result, dict) and isinstance(result.get("questions"), list) \
                and isinstance(result.get("answers"), dict):
            text = " · ".join(str(v) for v in result["answers"].values())
        elif result is None and isinstance(content, str):
            text = content
        elif result is None and isinstance(content, list) and not any(
                isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            text = "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
        else:
            continue
        if shown and PLAIN_YES.match(text) and not (isinstance(result, dict)):
            text = f"aprovo {shown[0]} {shown[1]} (the user said: {text.strip()})"
        if APPROVE.search(text):
            _append_ledger(root, {"event": "user-approval", "text": text[:4000], "uuid": entry.get("uuid"),
                                  "ts": entry.get("timestamp") or _now()})
            found += 1
    return found


def _contract(r: Dict[str, Any]) -> List[str]:
    """The contract of critical code, as the user reads and approves it."""
    out = []
    for heading, lines in critical.form_lines(r):
        out += _wrap(heading) + [row for line in lines for row in _wrap(line, " ", "   ")]
    return out


def intake(root: Path, rid: str) -> str:
    """The approval form for one requirement, as plain text: it must be readable in any client (terminal, Remote
    Control, phone), so it is vertical, no line wider than NARROW, and pasted whole in a code block. A drawn form
    is only an extra on top of it."""
    harvest(root)
    r = next((x for x in load(root) if str(x["id"]).lower() == rid.lower()), None)
    if r is None:
        return f"Não existe {rid} no board."
    name = str(r.get("name") or r.get("title", "")).upper() + (f" [{(r.get('_tag') or 'crítico').upper()}]" if r.get("critical") is True else "")
    out = _wrap(name)
    if len(out[-1]) + len(str(r["id"])) < NARROW:
        out[-1] += " " * (NARROW - len(out[-1]) - len(str(r["id"]))) + str(r["id"])
    level = risk(r)
    if level == "leve":
        return "\n".join(out + _wrap("leve: sem formulário. Diga numa linha o que vai fazer e siga com o sim "
                                     "do usuário."))
    state = approval(root, r)
    if state == "tampered":
        return check_box(root)   # only the check changed: the short box takes the place of the form
    out += [APPROVAL_TEXT[state], RULE]
    whole = level == "crítico"
    if "model" in r:
        sim = simulation(root, r)
        if whole or sim["verdict"] in ("travado", "conflito", "aberto"):   # normal: only when it found something
            out += sim["lines"] + [""]
    if flow(r) and (whole or holes(r)):   # normal: the flow only when it has a hole to fill
        out += ["COMO FUNCIONA"] + flow_diagram(r) + [""]
    if examples(r):
        out.append("CASOS")
    for n, e in enumerate(examples(r), 1):
        out += _wrap(e.get("given", ""), f" {n} ", "   ")
        if e.get("inputs"):
            out += _wrap(critical.inputs_line(e), "   ", "     ")
        out += _wrap(e.get("then", ""), "   → ", "     ")
    if critical.form_lines(r):
        out += [""] + _contract(r)
    questions = [q for q in r.get("questions") or [] if isinstance(q, dict) and q.get("ask") and not q.get("answer")]
    if questions:
        out += ["", "PERGUNTAS"]
        for letter, q in zip("abcdefghij", questions):
            out += _wrap(q["ask"], f" {letter}) ", "    ")
            for n, option in enumerate(q.get("options") or [], 1):
                out += _wrap(option, f"    {n}. ", "       ")

    while out[-1] == "":
        out.pop()
    if state == "holes":
        out += [RULE, "FALTA PREENCHER", " responda o que vai em [ ??? ]"]
    elif state == "sim":
        out += [RULE, "FALTA RESOLVER", " responda o que o simulador apontou"]
    elif state != "approved" and whole and "model" not in r:
        out += [RULE, "FALTA O MODELO", " o simulador ainda não rodou neste", " requisito: escreva `model` nele"]
    elif state != "approved":
        out += [RULE, f"CERTO?   aprovo {r['id']} {intake_hash(r)}", "ERRADO?  nº do caso + como é"]
    return "\n".join(out)


COMPACT_FIRST = ("The conversation was compacted. Before anything else: the requirement being implemented is {rid}. "
                 "Its text below comes from the board (`{command} {rid}`), not from the summary; when they differ, "
                 "the board is right.")
PRE_DENY = ("{name} ({rid}) is in focus and {state}. No code before the user approves: show its form "
            "(`{command} intake {rid}`) and wait for the user's own approval.")


PRE_NO_SPEC = ("{rid} is in focus and has no spec.yaml. No code change without one: write {path} first "
               "(the requirement, the user's words, the success criteria).")


def _snapshot(root: Path) -> Dict[str, str]:
    out = {}
    for name in _git(root, "ls-files", "-co", "--exclude-standard").splitlines():
        if name.startswith((SPECS_DIR.as_posix() + "/", str(STATE_DIR))):
            continue
        try:
            out[name] = hashlib.sha256((root / name).read_bytes()).hexdigest()
        except OSError:
            out[name] = "gone"
    return out


def mark(root: Path) -> None:
    """Records every file but the board, before the specification agent starts."""
    (state_dir(root) / "mark.json").write_text(json.dumps(_snapshot(root)))


def since_mark(root: Path) -> List[str]:
    """Files other than the board that were created, changed or removed since `mark`: the agent may touch none."""
    before, now = _read_json(state_dir(root) / "mark.json") or {}, _snapshot(root)
    return sorted(name for name in set(before) | set(now) if before.get(name) != now.get(name))


def hook_pre(event: Dict[str, Any]) -> Dict[str, Any]:
    """PreToolUse hook on the file-writing tools: while the requirement in focus is not approved by the user,
    writing code is denied. The board file itself and files outside the project stay writable."""
    root = find_root(event.get("cwd"))
    if not has_board(root):
        return {}
    target = str((event.get("tool_input") or {}).get("file_path") or (event.get("tool_input") or {}).get("notebook_path") or "")
    if target:
        path = Path(target) if Path(target).is_absolute() else root / target
        try:
            inside = path.resolve().relative_to(root.resolve())
        except ValueError:
            return {}
        if inside.parts[:1] == (SPECS_DIR.name,):
            return {}
    focus = in_focus(root)
    r = next((x for x in load(root) if focus and str(x["id"]).upper() == focus["id"].upper()), None)
    if focus and r is None:   # started without a spec.yaml: no code for it
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": PRE_NO_SPEC.format(
                                           rid=focus["id"], path=spec_path(root, focus["id"]).relative_to(root))}}
    if r is None or r.get("status") == "done":
        return {}
    if target and critical.dafny_file(r) and str(inside) == critical.dafny_file(r):
        return {}   # the contract has to exist to be shown; Dafny holds the body to it
    harvest(root)
    state = approval(root, r)
    if state in (None, "approved"):
        return {}
    reason = PRE_DENY.format(name=r.get("name") or r.get("title", ""), rid=r["id"], state=APPROVAL_TEXT[state],
                             command=COMMAND)
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def hook_compact(event: Dict[str, Any]) -> Dict[str, Any]:
    """SessionStart hook after a compaction: the requirement being implemented comes first in the new context,
    with its contract when it is critical."""
    root = find_root(event.get("cwd"))
    focus = in_focus(root)
    r = next((x for x in load(root) if focus and str(x["id"]).upper() == focus["id"].upper()), None)
    if r is None or r.get("status") == "done":
        return {}
    note = COMPACT_FIRST.format(rid=r["id"], command=COMMAND) + "\n\n" + detail(root, r["id"])
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": note}}


def hook_prompt(event: Dict[str, Any]) -> Dict[str, Any]:
    """UserPromptSubmit hook: keeps the user's own message when it approves a requirement's examples."""
    text, root = event.get("prompt"), find_root(event.get("cwd"))
    has_board_now = has_board(root)
    if has_board_now and isinstance(text, str) and APPROVE.search(text):
        _append_ledger(root, {"event": "user-approval", "text": text[:4000], "ts": _now()})
    if not os.getenv("FORGEMYSPEC_BOARD_CMD"):
        return {}
    note = (PROMPT_BOARD if has_board_now else PROMPT_NONE).format(command=COMMAND)
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": note}}


# ---------------------------------------------------------------------------
# Stop hook
# ---------------------------------------------------------------------------


def _last_reply(event: Dict[str, Any]) -> str:
    text = event.get("last_assistant_message")
    if isinstance(text, str):
        return text
    try:
        lines = Path(event.get("transcript_path") or "").read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("type") == "assistant":
            texts = [b.get("text", "") for b in (entry.get("message") or {}).get("content") or []
                     if isinstance(b, dict) and b.get("type") == "text"]
            if texts:
                return "\n".join(texts)
    return ""



PRINTED_FILE = "printed.json"
STOP_EDITED = ("The {what} in the reply is not what the harness printed. Run `{command}{arg}` again and paste its "
               "output whole, unchanged, in one code block. Do not retype, shorten or translate it.")
STOP_COVERED = ("A form was shown and a question dialog was opened in the same turn: the dialog hides the form. "
                "Show the form whole again as the only box of the reply and let the user answer by typing.")


def _remember(root: Path, kind: str, text: str) -> str:
    """Keeps what the harness last printed (board, form, test box): the Stop hook compares the reply against it."""
    path = state_dir(root) / PRINTED_FILE
    saved = _read_json(path) or {}
    saved[kind] = text
    path.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
    return text


def _same(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.strip().splitlines())


def edited(root: Path, reply: str) -> Optional[str]:
    """The reason to send the reply back when its box is not the harness output, whole; None when it is."""
    saved = _read_json(state_dir(root) / PRINTED_FILE) or {}
    if not saved:
        return None
    reply = _same(reply)
    has = lambda kind: bool(saved.get(kind)) and _same(saved[kind]) in reply  # noqa: E731
    if FORM_CLOSE.search(reply):
        return None if has("form") else STOP_EDITED.format(what="form", command=COMMAND, arg=" intake R<n>")
    if not BOARD_MARK.search(reply):
        return None   # no board in the reply: nothing to compare
    return None if has("board") or has("test") else STOP_EDITED.format(what="board", command=COMMAND, arg="")


def covered(event: Dict[str, Any]) -> bool:
    """True when, since the user's last message, a form was written and a question dialog opened after it."""
    try:
        lines = Path(event.get("transcript_path") or "").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return False
    form = hit = False
    for line in lines:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        content = (entry.get("message") or {}).get("content")
        if entry.get("type") == "user" and entry.get("toolUseResult") is None and not entry.get("isMeta") \
                and not (isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_result"
                                                           for b in content)):
            form = hit = False  # the user spoke: a new turn
        if entry.get("type") != "assistant" or not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text" and FORM_CLOSE.search(block.get("text", "")):
                form = True
            if block.get("type") == "tool_use" and block.get("name") == "AskUserQuestion" and form:
                hit = True
    return hit


def failing(root: Path) -> List[str]:
    """The checks of the board's requirements whose last run failed, as ` ✗ R<n>  <check>` lines."""
    results = _checks(root)
    return [f" ✗ {r['id']}  {st['check']}" for r in load(root) for st in r.get("steps") or []
            if isinstance(st, dict) and st.get("check") and (results.get(st["check"]) or {}).get("passed") is False]


def hook_stop(event: Dict[str, Any]) -> Dict[str, Any]:
    """Quiet unless something needs the user. Reruns, within a few seconds, the checks that are new or ran on older
    code; then speaks only when a check fails or the requirement in focus waits for approval. A form or board that
    is pasted must be the harness output, whole."""
    root = find_root(event.get("cwd"))
    if not has_board(root):
        return {}  # a project without a board is left alone: nothing written, nothing blocked
    if event.get("transcript_path"):
        (state_dir(root) / "session.json").write_text(json.dumps({"transcript_path": event["transcript_path"]}))
    if event.get("stop_hook_active"):
        return {}
    reply = _last_reply(event)
    reason = STOP_COVERED if covered(event) else edited(root, reply)
    if reason:
        return {"decision": "block", "reason": reason}
    refresh(root, budget=STOP_SECONDS)
    bad = failing(root)
    if bad:
        return {"decision": "block", "reason": STOP_FAILING.format(lines="\n".join(bad))}
    focus = in_focus(root)
    r = next((x for x in load(root) if focus and str(x["id"]).upper() == focus["id"].upper()), None)
    if r is not None and r.get("status") != "done" and not FORM_CLOSE.search(reply):
        harvest(root)
        state = approval(root, r)
        if state not in (None, "approved"):
            return {"decision": "block", "reason": STOP_WAITING.format(rid=r["id"], state=APPROVAL_TEXT[state],
                                                                       command=COMMAND)}
    return {}


def main(argv: List[str]) -> int:
    if argv[:1] in (["hook-stop"], ["hook-prompt"], ["hook-pre"], ["hook-compact"]):
        try:
            event = json.loads(sys.stdin.read() or "{}")
        except json.JSONDecodeError:
            event = {}
        print(json.dumps({"hook-stop": hook_stop, "hook-prompt": hook_prompt, "hook-pre": hook_pre,
                          "hook-compact": hook_compact}[argv[0]](event)))
        return 0
    root = find_root()
    if argv[:1] == ["verify"]:
        ran = verify(root, argv[1] if len(argv) > 1 else None)
        for rid, check, passed in ran:
            print(f"{'✔' if passed else '✗'} {rid}  {check}")
        print(f"{sum(1 for *_, ok in ran if ok)}/{len(ran)} checks passed")
        return 0 if all(ok for *_, ok in ran) else 1
    if argv[:1] == ["add"] and len(argv) == 3:
        rid = add(root, argv[1], argv[2])
        start(root, rid)
        print(detail(root, rid))
        return 0
    if argv[:1] in (["test"], ["testa"]) and len(argv) == 2:
        print(_remember(root, "test", test_box(root, argv[1], progress_to=sys.stderr)))
        return 0
    if argv[:1] == ["start"] and len(argv) == 2:
        start(root, argv[1])
        print(detail(root, argv[1]))
        return 0
    if argv[:1] == ["intake"] and len(argv) == 2:
        print(_remember(root, "form", intake(root, argv[1])))
        return 0
    if argv[:1] in (["checks"], ["testes"]):
        harvest(root)
        found = check_box(root)
        print(_remember(root, "form", found) if found else "TESTES ALTERADOS · nenhum")
        return 0
    if argv[:1] == ["full"]:
        print(render(root, full=True))
        return 0
    if argv[:1] in (["simulate"], ["simula"]) and len(argv) == 2:
        r = next((x for x in load(root) if str(x["id"]).lower() == argv[1].lower()), None)
        print("\n".join(simulation(root, r)["lines"]) if r else f"Não existe {argv[1]} no board.")
        return 0
    if argv[:1] in (["force"], ["forca"], ["força"]) and len(argv) == 2:
        print(_remember(root, "test", force_box(root, argv[1])))
        return 0
    if argv[:1] == ["migrate"]:
        print(f"{migrate(root)} requisitos migrados para {SPECS_DIR}/")
        return 0
    if argv[:1] == ["mark"]:
        mark(root)
        print("marcado")
        return 0
    if argv[:1] == ["since-mark"]:
        touched = since_mark(root)
        print("\n".join(["CÓDIGO TOCADO · " + str(len(touched))] + [" " + t for t in touched]) if touched
              else "só o board mudou")
        return 1 if touched else 0
    if argv[:1] == ["blast"]:
        print(blast(root) or "BLAST · nada mudou")
        return 0
    if not argv:
        fresh = blast_if_new(root)
        print(_remember(root, "board", (fresh + "\n\n" if fresh else "") + render(root)))
        return 0
    print(detail(root, argv[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
