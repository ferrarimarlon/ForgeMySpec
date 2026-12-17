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
import tempfile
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


FUNCTION = re.compile(r"^(\s*)((?:ghost\s+)?)function\b", re.M)


def _value(template: Any, value: Any) -> str:
    """One plain value of a case, as Dafny. A list is encoded item by item. With a template, `{1}`, `{2}` are the
    item's words and `{word}` is true when the item has that word; a mapping turns words into Dafny names; without
    one, a number stays a number and anything else becomes a Dafny string."""
    if isinstance(value, list):
        return "[" + ", ".join(_value(template, v) for v in value) + "]"
    text = str(value)
    if isinstance(template, dict):
        return str(template.get(text, text))
    if isinstance(template, str):
        words = text.split()
        filled = re.sub(r"\{(\d+)\}", lambda m: words[int(m.group(1)) - 1] if int(m.group(1)) <= len(words) else "",
                        template)
        return re.sub(r"\{([^{}]+)\}", lambda m: "true" if m.group(1) in words else "false", filled)
    return text if re.fullmatch(r"-?\d+", text) else '"' + text.replace('"', '\\"') + '"'


def build_case(r: Dict[str, Any], e: Dict[str, Any]) -> str:
    """The Dafny expression of one case, built by the harness from the case's plain values (`inputs` and `then`)
    and the requirement's `dafny_case` rule, written once: `ensures` with `{name}` slots, plus how each name is
    encoded. Empty when the case or the requirement has no such rule."""
    rule = r.get("dafny_case")
    if not isinstance(rule, dict) or not rule.get("ensures") or not isinstance(e.get("inputs"), dict):
        return ""
    values = dict(e["inputs"], resultado=e.get("then", ""))
    return re.sub(r"\{([^{}]+)\}", lambda m: _value(rule.get(m.group(1)), values.get(m.group(1), "")),
                  str(rule["ensures"]))


def case_exprs(r: Dict[str, Any]) -> List[Tuple[int, str]]:
    """The approved cases of a critical requirement as Dafny expressions: (case number, expression). Built by the
    harness from the plain values; a case may also carry a raw `dafny:` expression."""
    out = []
    for n, e in enumerate([e for e in r.get("examples") or [] if isinstance(e, dict) and e.get("given")], 1):
        expr = build_case(r, e) or str(e.get("dafny") or "").strip()
        if expr:
            out.append((n, " ".join(expr.split())))
    return out


def inputs_line(e: Dict[str, Any]) -> str:
    """The plain values of a case as the form shows them."""
    shown = []
    for key, value in (e.get("inputs") or {}).items():
        shown.append(f"{key}: " + ((", ".join(str(v) for v in value) or "nenhuma") if isinstance(value, list)
                                   else str(value)))
    return " · ".join(shown)


def cases_without_proof(r: Dict[str, Any]) -> List[int]:
    """Case numbers of a critical requirement that have no Dafny expression: they cannot be proved."""
    if not is_critical(r):
        return []
    have = {n for n, _ in case_exprs(r)}
    every = [e for e in r.get("examples") or [] if isinstance(e, dict) and e.get("given")]
    return [n for n in range(1, len(every) + 1) if n not in have]


def with_cases(text: str, cases: List[Tuple[int, str]]) -> Tuple[str, Dict[int, int]]:
    """A copy of the file where every function is opaque (its body hidden from callers) and each case is a lemma
    proved from the contracts alone. Returns the text and the line of each case's lemma."""
    hidden = FUNCTION.sub(lambda m: m.group(1) + ("" if "opaque" in m.group(0) else "opaque ") + m.group(2)
                          + "function", text)
    lines, at = hidden.rstrip("\n").split("\n"), {}
    lines.append("")
    for n, expr in cases:
        lines.append(f"lemma Caso{n}() ensures {expr} {{}}")
        at[len(lines)] = n
    return "\n".join(lines) + "\n", at


def _run(binary: str, path: Path, root: Path, timeout: int) -> Tuple[int, str]:
    done = subprocess.run([binary, "verify", str(path)], cwd=str(root), capture_output=True, text=True,
                          timeout=timeout)
    return done.returncode, done.stdout + "\n" + done.stderr


def verify(root: Path, name: str, timeout: int = 900, cases: List[Tuple[int, str]] = ()) -> Tuple[bool, str]:
    """Runs `dafny verify` on one file of the project, then proves each approved case from the contracts alone, on
    a temporary copy where the bodies are hidden. False with the reason when anything is not proved."""
    path = root / name
    if not path.is_file():
        return False, f"{name} não existe"
    text = path.read_text(encoding="utf-8")
    holes = trusted(text)
    if holes:
        return False, "pede para confiar em vez de provar · " + holes[0]
    binary = shutil.which("dafny")
    if not binary:
        return False, "dafny não está instalado"
    try:
        code, output = _run(binary, path, root, timeout)
        if code != 0:
            lines = [line.strip() for line in output.splitlines() if re.search(r"Error|Warning", line)]
            return False, lines[0] if lines else "não verificou"
        if not re.search(r"\b[1-9]\d* verified, 0 errors", output):
            return False, "nada foi provado"
        if not cases:
            return True, ""
        copy, at = with_cases(text, list(cases))
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / Path(name).name
            target.write_text(copy, encoding="utf-8")
            code, output = _run(binary, target, root, timeout)
    except subprocess.TimeoutExpired:
        return False, f"passou de {timeout}s"
    failed = sorted({at[int(m.group(1))] for m in re.finditer(r"\((\d+),\d+\): Error", output)
                     if int(m.group(1)) in at})
    if failed:
        return False, "o contrato não obriga " + ", ".join(f"o caso {n}" for n in failed)
    if code != 0:
        lines = [line.strip() for line in output.splitlines() if re.search(r"Error", line)]
        return False, "casos: " + (lines[0] if lines else "não verificou")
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
    missing = cases_without_proof(r)
    if missing:
        out.append("caso sem prova Dafny: " + ", ".join(str(n) for n in missing))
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
    rule = r.get("dafny_case")
    if isinstance(rule, dict) and rule.get("ensures"):   # written once: how every case becomes Dafny
        lines = [str(rule["ensures"])]
        for key, how in rule.items():
            if key != "ensures":
                lines.append(f"{key}: " + (", ".join(f"{a} = {b}" for a, b in how.items()) if isinstance(how, dict)
                                           else str(how)))
        out.append(("COMO CADA CASO VIRA DAFNY", lines))
    return out
