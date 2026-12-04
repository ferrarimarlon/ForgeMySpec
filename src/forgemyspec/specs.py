"""Requirements as spec bundles: each requirement of the board is `forgemyspec-bundle/R<n>/spec.yaml`.

The board reads everything about a requirement from that file: `title`, the user's words (`request`), the steps
(`success_criteria`: a sentence, or a mapping with `do` or `text` and its `check`), `status` and the `focus` mark.
There is no board file; `migrate` splits the old one into bundles and removes it.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

import yaml

SPECS_DIR = Path("forgemyspec-bundle")  # one folder per requirement: R<n>/spec.yaml
SPEC_NAME = "spec.yaml"
LEGACY_FILE = Path("forgemyspec-board.yaml")  # the old board file: only `migrate` reads it


def spec_path(root: Path, rid: str) -> Path:
    return root / SPECS_DIR / str(rid).upper() / SPEC_NAME


def has_board(root: Path) -> bool:
    return any((root / SPECS_DIR).glob("R*/" + SPEC_NAME))


def from_spec(rid: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """A requirement as the board uses it, from its spec.yaml: `request` is the user's words and each
    `success_criteria` entry (a sentence, or a mapping with its check) is a step."""
    r = {k: v for k, v in data.items() if k not in ("request", "success_criteria")}
    r["id"] = rid
    if "request" in data:
        r["quote"] = data["request"]
    r["steps"] = [{"do": c} if isinstance(c, str) else {("do" if k == "text" else k): v for k, v in c.items()}
                  for c in data.get("success_criteria") or [] if isinstance(c, (str, dict))]
    return r


def read(root: Path) -> List[Dict[str, Any]]:
    """Every requirement that has a spec.yaml, in the order of its number."""
    reqs = []
    folders = [f for f in (root / SPECS_DIR).glob("R*") if f.name[1:].isdigit() and (f / SPEC_NAME).is_file()]
    for folder in sorted(folders, key=lambda f: int(f.name[1:])):
        data = yaml.safe_load((folder / SPEC_NAME).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            reqs.append(from_spec(folder.name, data))
    return reqs


def create(root: Path, name: str, quote: str) -> str:
    """Writes a requirement with the next id as its own spec.yaml."""
    rid = "R%d" % (max([int(r["id"][1:]) for r in read(root)] or [0]) + 1)
    path = spec_path(root, rid)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("name: %s\nstatus: open\ntitle: %s\nrequest: %s\nsuccess_criteria: []\n" % (
        json.dumps(name, ensure_ascii=False), json.dumps(name, ensure_ascii=False),
        json.dumps(quote, ensure_ascii=False)), encoding="utf-8")
    return rid


def set_focus(root: Path, rid: str) -> None:
    """Marks `focus: true` in the spec.yaml of one requirement and takes the mark off every other."""
    for path in sorted((root / SPECS_DIR).glob("R*/" + SPEC_NAME)):
        text = path.read_text(encoding="utf-8")
        new = re.sub(r"(?m)^focus:.*\n?", "", text)
        if path == spec_path(root, rid):
            new += ("" if not new or new.endswith("\n") else "\n") + "focus: true\n"
        if new != text:
            path.write_text(new, encoding="utf-8")


def migrate(root: Path) -> int:
    """Splits the old board file into one spec.yaml per requirement and removes it. A requirement that already
    has a spec.yaml keeps it."""
    path = root / LEGACY_FILE
    if not path.is_file():
        return 0
    moved = 0
    for block in re.split(r"(?m)^(?=- id: )", path.read_text(encoding="utf-8")):
        found = re.match(r"- id: *[\"']?(R\d+)[\"']?[ \t]*\n", block)
        if not found:
            continue
        target = spec_path(root, found.group(1))
        if target.exists():
            continue
        body = "".join(line[2:] if line.startswith("  ") else line for line in block[found.end():].splitlines(True))
        body = re.sub(r"(?m)^quote:", "request:", re.sub(r"(?m)^steps:", "success_criteria:", body))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
        moved += 1
    path.unlink()
    return moved
