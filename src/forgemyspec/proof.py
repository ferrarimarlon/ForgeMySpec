"""Independent verification: what a passing check is worth.

Three questions the harness answers by itself, without the model's word:

- coverage: does every case the user approved have a check? A step names the cases it proves with `case: 2` or
  `case: [2, 3]`.
- strength: does the check notice when the code is wrong? The harness damages the requirement's code on purpose,
  one small change at a time, and runs the checks again. Damage no check notices is a weak check.
- lock: was a check changed after the user approved? The source of each check is recorded; a later change or
  removal sends the requirement back for approval.
"""
from __future__ import annotations

import ast
import fnmatch
import hashlib
import io
import tokenize
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

MAX_DAMAGE = 20
SWAP = {">": ">=", ">=": ">", "<": "<=", "<=": "<", "==": "!=", "!=": "==", "+": "-", "-": "+",
        "and": "or", "or": "and", "True": "False", "False": "True", "|": "&", "&": "|"}


def _cases(step: Dict[str, Any]) -> List[int]:
    value = step.get("case")
    return [int(v) for v in (value if isinstance(value, list) else [value]) if str(v).isdigit()]


def coverage(r: Dict[str, Any]) -> List[Tuple[int, bool]]:
    """Each approved case, in order, and whether a step with a check proves it."""
    total = len([e for e in r.get("examples") or [] if isinstance(e, dict) and e.get("given")])
    proven = {n for s in r.get("steps") or [] if isinstance(s, dict) and s.get("check") for n in _cases(s)}
    return [(n, n in proven) for n in range(1, total + 1)]


def code_files(root: Path, r: Dict[str, Any], known: List[str]) -> List[str]:
    """The requirement's own Python code: what its `files` patterns cover, tests left out."""
    patterns = [str(p) for p in r.get("files") or []]
    return sorted(name for name in known if name.endswith(".py") and not Path(name).name.startswith("test_")
                  and not name.startswith("tests/") and any(fnmatch.fnmatch(name, p) for p in patterns)
                  and (root / name).is_file())


def damages(source: str) -> List[Tuple[int, str, str, str]]:
    """(line, from, to, damaged source) for every operator or keyword the harness knows how to break."""
    out = []
    lines = source.splitlines(keepends=True)
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return out
    for tok in tokens:
        if tok.type not in (tokenize.OP, tokenize.NAME) or tok.string not in SWAP:
            continue
        row, col = tok.start
        line = lines[row - 1]
        if tok.string in ("-", "+") and line[:col].rstrip().endswith(("(", ",", "=", "[", "return", ":")):
            continue  # a sign, not an operation
        new = line[:col] + SWAP[tok.string] + line[col + len(tok.string):]
        out.append((row, tok.string, SWAP[tok.string], "".join(lines[:row - 1] + [new] + lines[row:])))
    return out


def files_mark(root: Path, names: List[str]) -> str:
    digest = hashlib.sha256()
    for name in names:
        digest.update(name.encode() + b"\0" + (root / name).read_bytes())
    return digest.hexdigest()


def strength(root: Path, r: Dict[str, Any], known: List[str],
             run: Callable[[str], bool]) -> Optional[Dict[str, Any]]:
    """Damages the requirement's code, one change at a time, and runs its test checks. None when the requirement
    has no code or no test to run. Every damaged file is put back, whatever happens."""
    names = code_files(root, r, known)
    checks = [str(s["check"]) for s in r.get("steps") or [] if isinstance(s, dict)
              and str(s.get("check", "")).startswith("test:")]
    if not names or not checks:
        return None
    todo = [(name, d) for name in names for d in damages((root / name).read_text(encoding="utf-8"))]
    step = max(1, -(-len(todo) // MAX_DAMAGE))
    todo = todo[::step][:MAX_DAMAGE]
    missed = []
    for name, (row, old, new, damaged) in todo:
        path = root / name
        original = path.read_bytes()
        try:
            path.write_text(damaged, encoding="utf-8")
            if all(run(check) for check in checks):
                missed.append({"file": name, "line": row, "from": old, "to": new})
        finally:
            path.write_bytes(original)
    return {"total": len(todo), "missed": missed, "mark": files_mark(root, names)}


def check_source(root: Path, check: str) -> str:
    """What a check is, as text: the command, or the source of the test it names."""
    kind, _, body = check.partition(":")
    body = body.strip()
    if kind != "test":
        return check
    parts = body.split(".")
    for base in ("tests", "."):
        path = root / base / (parts[0] + ".py")
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        try:
            node: Any = ast.parse(text)
        except SyntaxError:
            return text
        for name in parts[1:]:
            node = next((n for n in getattr(node, "body", []) if getattr(n, "name", None) == name), None)
            if node is None:
                return ""
        return ast.get_source_segment(text, node) or "" if parts[1:] else text
    return ""


def checks_mark(root: Path, r: Dict[str, Any]) -> Dict[str, str]:
    return {str(s["check"]): hashlib.sha256(check_source(root, str(s["check"])).encode()).hexdigest()
            for s in r.get("steps") or [] if isinstance(s, dict) and s.get("check")}


def tampered(locked: Dict[str, str], now: Dict[str, str]) -> List[str]:
    """Checks that were locked and are now gone or different. New checks are not tampering."""
    return sorted(check for check, mark in locked.items() if now.get(check) != mark)
