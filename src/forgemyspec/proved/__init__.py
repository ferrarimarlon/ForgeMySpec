"""Code Dafny proved, as Python. Nothing here is written by hand.

Each folder is the output of `dafny translate py dafny/<name>.dfy --include-runtime`, kept as generated (the Dafny
runtime `_dafny` comes with it, so there is nothing to install). The contract each one obeys is in its `.dfy` file
and in the requirement that owns it; a test regenerates the folder and fails when it differs from the proof.
"""
from __future__ import annotations

import importlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Optional

HERE = Path(__file__).parent


def rule(name: str) -> Any:
    """The proved module `name` (the default module of dafny/<name>.dfy)."""
    folder = str(HERE / name)
    sys.path.insert(0, folder)
    try:
        sys.modules.pop("module_", None)
        return importlib.import_module("module_")
    finally:
        sys.path.remove(folder)


def generated(root: Path, name: str) -> Optional[str]:
    """What Dafny generates now for dafny/<name>.dfy (verified first), or None when Dafny refuses."""
    binary = shutil.which("dafny")
    if not binary:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        done = subprocess.run([binary, "translate", "py", str(root / "dafny" / f"{name}.dfy"), "--output",
                               str(Path(tmp) / name)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if done.returncode != 0:
            return None
        return (Path(tmp) / f"{name}-py" / "module_.py").read_text(encoding="utf-8")


def current(name: str) -> str:
    return (HERE / name / "module_.py").read_text(encoding="utf-8")
