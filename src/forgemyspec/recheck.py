"""Approving again after only a check changed: one short box instead of every form.

When the cases and the flow of approved requirements are as the user approved them and only the text of a check
changed, the user is shown what changed in each check, for every requirement at once, and one answer approves them
all. The hash in the box is made of its content, so the answer is only worth for the changes the user saw.
"""
from __future__ import annotations

import ast
import difflib
import hashlib
import subprocess
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

REVISIONS = 40          # how far back in the history of a test file the approved version is looked for
UNKNOWN = "versão aprovada não guardada"
Entry = Tuple[str, List[str]]   # (the check, or "" when the line is the check itself; the - and + lines)


def segment(text: str, parts: List[str]) -> str:
    """The source of the class or function `parts` names inside a module; the module when it names none."""
    try:
        node: Any = ast.parse(text)
    except SyntaxError:
        return text
    for name in parts:
        node = next((n for n in getattr(node, "body", []) if getattr(n, "name", None) == name), None)
        if node is None:
            return ""
    return (ast.get_source_segment(text, node) or "") if parts else text


def mark(source: str) -> str:
    return hashlib.sha256(source.encode()).hexdigest()


def approved_source(root: Path, check: str, locked: str, kept: Dict[str, str]) -> Optional[str]:
    """The text of a check as the user approved it: the copy kept with the lock, or the version in the history of
    the test file whose mark is the locked one. None when neither has it."""
    if check in kept and mark(kept[check]) == locked:
        return kept[check]
    kind, _, body = check.partition(":")
    parts = body.strip().split(".")
    if kind != "test":
        return None
    for base in ("tests/", ""):
        name = base + parts[0] + ".py"
        try:
            revs = subprocess.run(["git", "log", f"-n{REVISIONS}", "--format=%H", "--", name], cwd=str(root),
                                  capture_output=True, text=True, timeout=30).stdout.split()
        except (OSError, subprocess.TimeoutExpired):
            return None
        for rev in revs:
            shown = subprocess.run(["git", "show", f"{rev}:{name}"], cwd=str(root), capture_output=True, text=True)
            if shown.returncode == 0 and mark(segment(shown.stdout, parts[1:])) == locked:
                return segment(shown.stdout, parts[1:])
    return None


def swapped(old: str, new: str) -> List[str]:
    """Only the lines that changed: the old ones with -, the new ones with +."""
    before, after = [s.strip() for s in old.splitlines()], [s.strip() for s in new.splitlines()]
    out = []
    for op, a1, a2, b1, b2 in difflib.SequenceMatcher(None, before, after).get_opcodes():
        if op == "equal":
            continue
        out += ["- " + line for line in before[a1:a2] if line] + ["+ " + line for line in after[b1:b2] if line]
    return out


def changes(locked: Dict[str, str], now: Dict[str, str], old: Callable[[str], Optional[str]],
            new: Callable[[str], str]) -> List[Entry]:
    """What changed in the checks of one requirement since the approval. A check that is gone is a line with -,
    one that came is a line with +, and one whose text changed shows its swapped lines. Checks left as they were
    do not appear."""
    out: List[Entry] = []
    gone = sorted(c for c in locked if c not in now)
    came = sorted(c for c in now if c not in locked)
    if gone or came:
        out.append(("", ["- " + c for c in gone] + ["+ " + c for c in came]))
    for check in sorted(c for c in locked if c in now and now[c] != locked[c]):
        before = old(check)
        out.append((check, [UNKNOWN] if before is None else swapped(before, new(check))))
    return out


def digest(items: List[Tuple[str, str, List[Entry]]]) -> str:
    """Six hex digits over everything the box shows: another change, another hash."""
    text = "\n".join(f"{rid}\0{check}\0{line}" for rid, _, entries in items for check, lines in entries
                     for line in lines or [""])
    return hashlib.sha256(text.encode()).hexdigest()[:6]


def box(items: List[Tuple[str, str, List[Entry]]], wrap: Callable[..., List[str]], rule: str) -> str:
    """The one short box: each requirement, what changed in its checks, and the single line that approves all."""
    if not items:
        return ""
    count = f"{len(items)} requisito" + ("s" if len(items) > 1 else "")
    out = [f"TESTES ALTERADOS · {count}", rule]
    for rid, name, entries in items:
        out += wrap(f"{rid} {name}", " ", "     ")
        for check, lines in entries:
            if check:
                out += wrap(check, "   ", "     ")
            for line in lines:
                out += wrap(line, "   ", "     ")
    return "\n".join(out + [rule, f"CERTO?   aprovo testes {digest(items)}", " um único sim aprova todos"])
