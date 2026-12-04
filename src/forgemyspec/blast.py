"""Blast: what the requirement in progress is changing, by module, and whether a specification signs it."""
from __future__ import annotations

import fnmatch
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Tuple

from . import board

BLAST_MARK = {"signed": "✔", "unapproved": "~", "none": "✗"}


def _count_lines(path: Path) -> int:
    try:
        return path.read_bytes().count(b"\n")
    except OSError:
        return 0


def blast_data(root: Path) -> Dict[str, Any]:
    """Files changed since the requirement in focus started (since the last commit when nothing is in focus), each
    with its share of lines changed and the requirement whose `files` patterns cover it."""
    board.harvest(root)  # an approval the user just gave counts before the files are marked
    reqs = board.load(root)
    focus = next((e for e in reversed(board._ledger(root)) if e.get("event") == "board-focus"), None) or {}
    base = focus.get("head") if focus.get("head") and board._git(root, "cat-file", "-t", focus["head"]) else "HEAD"
    if not board._git(root, "rev-parse", "--verify", "-q", base):
        return {"files": [], "modules": {}}
    changes: Dict[str, Tuple[int, int]] = {}
    for line in board._git(root, "diff", "--numstat", base, "--").splitlines():
        added, deleted, name = (line.split("\t") + ["", ""])[:3]
        if added.isdigit():  # a binary file has "-" in both columns
            changes[name] = (int(added), int(deleted))
    for name in board._git(root, "ls-files", "--others", "--exclude-standard").splitlines():
        changes[name] = (_count_lines(root / name), 0)
    skip = (str(board.BOARD_FILE), str(board.STATE_DIR))
    ordered = sorted(reqs, key=lambda r: (str(r["id"]).upper() == str(focus.get("id", "")).upper(),
                                          int(str(r["id"])[1:]) if str(r["id"])[1:].isdigit() else 0), reverse=True)
    states = {r["id"]: board.approval(root, r) for r in reqs}
    files = []
    for name, (added, deleted) in sorted(changes.items()):
        if name.startswith(skip) or not added + deleted:
            continue
        owner = next((r for r in ordered if any(fnmatch.fnmatch(name, str(pat)) for pat in r.get("files") or [])), None)
        state = "none" if owner is None else "signed" if states[owner["id"]] == "approved" else "unapproved"
        size = _count_lines(root / name) + deleted
        files.append({"name": name, "module": str(Path(name).parent), "changed": added + deleted,
                      "pct": min(100, round(100 * (added + deleted) / max(size, 1))), "state": state, "owner": owner})
    known = board._git(root, "ls-files").splitlines() + board._git(root, "ls-files", "--others", "--exclude-standard").splitlines()
    modules: Dict[str, int] = {}
    for module in {f["module"] for f in files}:
        size = sum(_count_lines(root / n) for n in known if str(Path(n).parent) == module)
        changed = sum(f["changed"] for f in files if f["module"] == module)
        modules[module] = min(100, round(100 * changed / max(size, changed, 1)))
    return {"files": files, "modules": modules}


def blast(root: Path) -> str:
    """The Blast as one narrow block; empty when nothing changed."""
    data = blast_data(root)
    files = data["files"]
    if not files:
        return ""
    plural = lambda n, one, many: f"{n} {one if n == 1 else many}"  # noqa: E731
    out = [f"BLAST · {plural(len(files), 'arquivo', 'arquivos')} · {plural(len(data['modules']), 'módulo', 'módulos')}"]
    for module in sorted(data["modules"]):
        pct = f"{data['modules'][module]}%"
        room = board.NARROW - len(pct) - 1
        out.append((module if len(module) <= room else "…" + module[-(room - 1):]).ljust(board.NARROW - len(pct)) + pct)
        for f in (x for x in files if x["module"] == module):
            owner = f["owner"]
            who = "sem spec" if owner is None else f"{owner.get('name') or owner.get('title', '')}"
            tail = "" if owner is None else f" ({owner['id']})"
            left = f"  {board._short(Path(f['name']).name, 13):<13} {f['pct']:>3}%  {BLAST_MARK[f['state']]} "
            out.append(left + board._short(who, board.NARROW - len(left) - len(tail)) + tail)
    total = sum(f["changed"] for f in files) or 1
    share = {k: round(100 * sum(f["changed"] for f in files if f["state"] == k) / total) for k in BLAST_MARK}
    out += [f"firmado {share['signed']}% · não aprovado {share['unapproved']}%", f"sem spec {share['none']}%"]
    return "\n".join(out)


def blast_if_new(root: Path) -> str:
    """The Blast only when the changed files differ from the last time the board showed it: a reply that changed
    no file gets no Blast."""
    data = blast_data(root)
    mark = hashlib.sha256(json.dumps([(f["name"], f["changed"], f["state"]) for f in data["files"]]).encode()).hexdigest()
    path = board.state_dir(root) / "blast-last.json"
    if not data["files"] or (board._read_json(path) or {}).get("mark") == mark:
        return ""
    path.write_text(json.dumps({"mark": mark}))
    return blast(root)
