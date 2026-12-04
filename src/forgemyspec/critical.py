"""Critical code: the part of a requirement that cannot be wrong is written in Dafny, and the human stays in the loop.

A requirement marked `critical: true` names its Dafny file and says its contract in the user's language:

    critical: true
    dafny: dafny/approval.dfy
    contract: ["aprovado só quando o hash que você digitou é o do formulário de agora"]

- contract: the sentences in `contract` plus the specification lines of the Dafny file (signatures, `requires`,
  `ensures`). Both are in the form the user approves and in the approval hash, so the model cannot change what is
  being proved without the approval falling. Bodies and proofs are not in it: Dafny checks them against the contract.
- check: `dafny: <file>` runs `dafny verify`. A file that tells the verifier to trust instead of prove (`assume`,
  `{:axiom}`, `{:verify false}`, `{:extern}`) fails before Dafny runs.
- closing: a critical requirement only counts as done with a Dafny file, a `dafny:` check that passed, and the
  user's approval over the contract as it is now.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Tuple

SPEC = re.compile(r"^\s*(?:(?:ghost|static|opaque)\s+)*(?:function|predicate|method|lemma|datatype|type|const|"
                  r"requires|ensures)\b|^\s*\|")
TRUST = re.compile(r"\bassume\b|\{:\s*axiom\b|\{:\s*verify\s+false|\{:\s*extern\b")
COMMENT = re.compile(r"//.*$")


def is_critical(r: Dict[str, Any]) -> bool:
    return r.get("critical") is True


def dafny_file(r: Dict[str, Any]) -> str:
    return str(r.get("dafny") or "")


def sentences(r: Dict[str, Any]) -> List[str]:
    value = r.get("contract") or []
    return [str(v) for v in (value if isinstance(value, list) else [value])]


def spec_lines(root: Path, r: Dict[str, Any]) -> List[str]:
    """What the Dafny file promises: its declarations and their requires/ensures, without bodies or proofs."""
    name = dafny_file(r)
    if not name:
        return []
    try:
        text = (root / name).read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        line = COMMENT.sub("", line).rstrip()
        if SPEC.search(line):
            out.append(re.sub(r"\s*\{\s*$", "", " ".join(line.split())))
    return out


def trusted(text: str) -> List[str]:
    """Places where the file asks the verifier to believe instead of prove."""
    found = []
    for n, line in enumerate(text.splitlines(), 1):
        match = TRUST.search(COMMENT.sub("", line))
        if match:
            found.append(f"linha {n}: {match.group(0).strip()}")
    return found


def verify(root: Path, name: str, timeout: int = 900) -> Tuple[bool, str]:
    """Runs `dafny verify` on one file of the project. False with the reason when it does not prove everything."""
    path = root / name
    if not path.is_file():
        return False, f"{name} não existe"
    holes = trusted(path.read_text(encoding="utf-8"))
    if holes:
        return False, "pede para confiar em vez de provar · " + holes[0]
    binary = shutil.which("dafny")
    if not binary:
        return False, "dafny não está instalado"
    try:
        done = subprocess.run([binary, "verify", str(path)], cwd=str(root), capture_output=True, text=True,
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"passou de {timeout}s"
    output = done.stdout + "\n" + done.stderr
    if done.returncode != 0:
        lines = [line.strip() for line in output.splitlines() if re.search(r"Error|Warning", line)]
        return False, lines[0] if lines else "não verificou"
    if not re.search(r"\b[1-9]\d* verified, 0 errors", output):
        return False, "nada foi provado"
    return True, ""


def dafny_checks(r: Dict[str, Any]) -> List[str]:
    return [str(s["check"]) for s in r.get("steps") or [] if isinstance(s, dict)
            and str(s.get("check", "")).startswith("dafny:")]


def state(r: Dict[str, Any], results: Dict[str, Dict[str, Any]]) -> str:
    """none (no Dafny yet) | unverified | verified - what the requirement shows about its critical code."""
    if not dafny_file(r):
        return "none"
    checks = [c for c in dafny_checks(r) if c.partition(":")[2].strip() == dafny_file(r)]
    return "verified" if checks and all((results.get(c) or {}).get("passed") for c in checks) else "unverified"


def tag(r: Dict[str, Any], results: Dict[str, Dict[str, Any]]) -> str:
    """The mark next to the requirement's name."""
    if not is_critical(r):
        return ""
    return {"none": "crítico", "unverified": "crítico · Dafny ✗", "verified": "crítico · Dafny ✔"}[state(r, results)]


def reasons(r: Dict[str, Any], results: Dict[str, Dict[str, Any]], approved: bool) -> List[str]:
    """Why a critical requirement cannot close as done without error."""
    if not is_critical(r):
        return []
    out = []
    now = state(r, results)
    if now == "none":
        out.append("crítico sem Dafny")
    elif now == "unverified":
        out.append("Dafny não verificado")
    if not approved:
        out.append("contrato não conferido por você")
    return out


def form_lines(r: Dict[str, Any]) -> List[Tuple[str, List[str]]]:
    """The contract as the form shows it: (heading, lines)."""
    if not is_critical(r):
        return []
    out = []
    if sentences(r):
        out.append(("CONTRATO · o que tem que ser verdade", sentences(r)))
    if r.get("_spec"):
        out.append((f"DAFNY · {dafny_file(r)}", list(r["_spec"])))
    return out
