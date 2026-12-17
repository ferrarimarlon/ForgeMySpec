"""Constraint simulator: runs on a requirement's `model` before its form is shown.

The model is written by whoever writes the requirement; the answers come from this solver, not from prose. Nothing
here is arithmetic: every value is a category taken from a finite list, so a status, a role, a permission or a
deadline band is solved the same way as a number.

A requirement's `model` may hold:

    inputs:  [A, B]                                  what comes in
    steps:   [{step: JOIN, needs: 2, takes: [U], gives: T, ask: "join com quem?"}]
    terms:   {cliente: [comum, vip]}                 the cases that can happen (all of them must work)
    choices: {ordenada: {values: [sim, não], ask: "a saída é ordenada?"}}   decisions still open
    fixed:   {ordenada: sim}                         decisions already taken
    assumed: {txt que já existe: sobrescreve}         the usual choice, taken without asking; shown to be corrected
    uses:    {cliente antigo: "quanto tempo? quantas compras?"}   words the request leans on
    defs:    {cliente antigo: "comprou há mais de 1 ano"}         words this requirement defines
    rules:   [{when: {cliente: vip}, then: {aprovacao: na hora}, text: "cliente VIP é aprovado na hora", from: "caso 1"}]

Terms, choices, defs and rules of every requirement on the board are solved together: that is where two requests
that cannot both hold show up.

Verdicts, in order: `travado` (an input or a definition is missing), `conflito` (two rules give different results
for the same case, or no combination of choices satisfies the rules), `aberto` (more than one combination is still
possible; the question that splits them best is shown), `fechou`.
"""
from __future__ import annotations

from itertools import product
from typing import Any, Dict, List, Optional, Tuple

CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
BLOCKING = ("travado", "conflito")
WORLD_LIMIT = 50000


def _values(spec: Any) -> List[Any]:
    spec = spec.get("values") if isinstance(spec, dict) else spec
    return list(spec) if isinstance(spec, (list, tuple)) else [spec]


def _too_many(domains: List[List[Any]]) -> bool:
    """True when trying every combination of these values is more than the solver takes on."""
    size = 1
    for values in domains:
        size *= max(len(values), 1)
    return size > WORLD_LIMIT


def _allowed(value: Any) -> List[Any]:
    return list(value) if isinstance(value, (list, tuple)) else [value]


def _model(r: Dict[str, Any]) -> Dict[str, Any]:
    return r.get("model") if isinstance(r.get("model"), dict) else {}


def _rules(reqs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for r in reqs:
        for rule in _model(r).get("rules") or []:
            if isinstance(rule, dict) and isinstance(rule.get("then"), dict):
                out.append({"id": r["id"], "when": rule.get("when") or {}, "then": rule["then"],
                            "text": str(rule.get("text") or _say(rule)), "from": str(rule.get("from") or "")})
    return out


def _say(rule: Dict[str, Any]) -> str:
    when = ", ".join(f"{k} {'/'.join(str(v) for v in _allowed(vs))}" for k, vs in (rule.get("when") or {}).items())
    then = ", ".join(f"{k} {v}" for k, v in (rule.get("then") or {}).items())
    return f"{when} → {then}" if when else then


def _collect(reqs: List[Dict[str, Any]], key: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for r in reqs:
        for name, spec in (_model(r).get(key) or {}).items():
            out.setdefault(str(name), spec)
    return out


def _dataflow(model: Dict[str, Any]) -> Tuple[List[str], int]:
    """Each step against what it needs: an input that nobody gives is a hole the solver opens by itself."""
    have = {str(x) for x in model.get("inputs") or []}
    lines, missing = [], 0
    steps = [s for s in model.get("steps") or [] if isinstance(s, dict) and s.get("step")]
    wide = max((len(str(s["step"])) for s in steps), default=0)
    for n, step in enumerate(steps):
        takes = [str(t) for t in step.get("takes") or []]
        got = [t for t in takes if t in have]
        needs = int(step.get("needs") or len(takes))
        ok = len(got) >= needs and len(got) == len(takes)
        lines.append(f" {CIRCLED[n % 20]} {str(step['step']):<{wide}}  precisa {needs} · tem {len(got)}  {'✔' if ok else '✗'}")
        if not ok:
            missing += max(needs - len(got), 1)
            lost = [t for t in takes if t not in have]
            lines.append("    falta: " + str(step.get("ask") or (", ".join(lost) + " não vem de lugar nenhum" if lost
                                                               else f"{needs - len(got)} entrada")))
        if step.get("gives"):
            have.add(str(step["gives"]))
    return lines, missing


def _undefined(reqs: List[Dict[str, Any]], r: Dict[str, Any], domains: Dict[str, List[Any]]) -> List[str]:
    """Words and values the requirement leans on that no requirement defines."""
    known = set(domains) | {str(k) for k in _collect(reqs, "defs")}
    lines: List[str] = []
    uses = _model(r).get("uses") or {}
    uses = uses if isinstance(uses, dict) else {str(u): "" for u in uses}
    for word, ask in uses.items():
        if str(word) not in known:
            lines += [f" {word} não está definido em lugar nenhum" + (f": {ask}" if ask else "")]
    for rule in _rules([r]):
        for name, value in list(rule["when"].items()) + list(rule["then"].items()):
            if str(name) not in domains:
                lines.append(f" {name} não está definido em lugar nenhum ({rule['text']})")
                continue
            for v in _allowed(value):
                if v not in domains[str(name)]:
                    lines.append(f" {v} não é um valor definido de {name} ({rule['text']})")
    return list(dict.fromkeys(lines))


def _pair_conflict(a: Dict[str, Any], b: Dict[str, Any], domains: Dict[str, List[Any]]) -> Optional[Dict[str, Any]]:
    """A case where both rules apply and give different results; None when no such case exists."""
    if not any(k in b["then"] and b["then"][k] != v for k, v in a["then"].items()):
        return None
    case = {}
    for name in list(a["when"]) + [k for k in b["when"] if k not in a["when"]]:
        both = [v for v in domains.get(str(name), [])
                if (name not in a["when"] or v in _allowed(a["when"][name]))
                and (name not in b["when"] or v in _allowed(b["when"][name]))]
        if not both:
            return None
        case[name] = both[0]
    return case


def _chain_conflict(rules: List[Dict[str, Any]], domains: Dict[str, List[Any]],
                    free: List[str]) -> Optional[Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]]:
    """Tries every case, applying rules until nothing changes (one rule's result can trigger another): a term
    that ends with two values is a conflict no single pair shows."""
    if _too_many([domains[name] for name in free]):
        return None
    for combo in product(*(domains[name] for name in free)):
        world, source = dict(zip(free, combo)), {}
        changed = True
        while changed:
            changed = False
            for rule in rules:
                if not all(name in world and world[name] in _allowed(vs) for name, vs in rule["when"].items()):
                    continue
                for name, value in rule["then"].items():
                    if name in world and world[name] != value and name in source:
                        return dict(zip(free, combo)), source[name], rule
                    if name not in world:
                        world[name], source[name] = value, rule
                        changed = True
    return None


def _outcomes(rules: List[Dict[str, Any]], domains: Dict[str, List[Any]], free: List[str], limit: int = 4) -> List[str]:
    lines = []
    if not free or _too_many([domains[name] for name in free]):
        return lines
    for combo in product(*(domains[name] for name in free)):
        world = dict(zip(free, combo))
        derived: Dict[str, Any] = {}
        changed = True
        while changed:
            changed = False
            for rule in rules:
                if all(name in world and world[name] in _allowed(vs) for name, vs in rule["when"].items()):
                    for name, value in rule["then"].items():
                        if name not in world:
                            world[name] = derived[name] = value
                            changed = True
        if derived:
            lines.append(" " + ", ".join(str(v) for v in combo) + " → " + ", ".join(str(v) for v in derived.values()))
        if len(lines) == limit:
            break
    return lines


def _choices(reqs: List[Dict[str, Any]], rules: List[Dict[str, Any]]) -> Tuple[List[str], List[Dict[str, Any]]]:
    """Every combination of the open decisions that the rules allow."""
    specs = _collect(reqs, "choices")
    fixed: Dict[str, Any] = {}
    for r in reqs:
        fixed.update({str(k): v for k, v in (_model(r).get("fixed") or {}).items()})
    names = list(specs)
    domains = [[fixed[n]] if n in fixed else _values(specs[n]) for n in names]
    if not names or _too_many(domains):
        return names, [{}] if not names else []
    inside = [rule for rule in rules if all(k in specs for k in list(rule["when"]) + list(rule["then"]))]
    solutions = []
    for combo in product(*domains):
        world = dict(zip(names, combo))
        if all(world[k] == v for rule in inside
               if all(world[n] in _allowed(vs) for n, vs in rule["when"].items()) for k, v in rule["then"].items()):
            solutions.append(world)
    return names, solutions


def _best_question(names: List[str], solutions: List[Dict[str, Any]]) -> Tuple[str, int]:
    """The decision whose answer leaves the fewest combinations standing, on average (the most information)."""
    best, score, worst = "", None, len(solutions)
    for name in names:
        groups: Dict[Any, int] = {}
        for s in solutions:
            groups[s[name]] = groups.get(s[name], 0) + 1
        if len(groups) < 2:
            continue
        expected = sum(n * n for n in groups.values()) / len(solutions)
        if score is None or expected < score:
            best, score, worst = name, expected, max(groups.values())
    return best, worst


def simulate(reqs: List[Dict[str, Any]], r: Dict[str, Any]) -> Dict[str, Any]:
    result = _simulate(reqs, r)
    assumed = _model(r).get("assumed") or {}
    if isinstance(assumed, dict) and assumed:
        result["lines"] += ["ASSUMIDO · corrija se estiver errado"] + [f" {k}: {v}" for k, v in assumed.items()]
    return result


def _simulate(reqs: List[Dict[str, Any]], r: Dict[str, Any]) -> Dict[str, Any]:
    """{"verdict": travado | conflito | aberto | fechou | sem modelo, "lines": [...]} for one requirement, solved
    together with every other requirement's terms and rules."""
    if "model" not in r:
        return {"verdict": "sem modelo", "lines": ["SEM MODELO · escreva `model` no requisito"]}
    model = _model(r)
    title = f"SIMULADOR · {r.get('name') or r.get('title', '')}"
    domains = {name: _values(spec) for name, spec in {**_collect(reqs, "terms"), **_collect(reqs, "choices")}.items()}
    rules = _rules(reqs)
    flow, missing = _dataflow(model)
    undefined = _undefined(reqs, r, domains)
    if missing or undefined:
        lines = [title] + flow
        lines += [f"TRAVADO · falta {missing} entrada" + ("s" if missing > 1 else "")] if missing else []
        lines += ["TRAVADO · termo sem definição"] + undefined if undefined else []
        return {"verdict": "travado", "lines": lines}

    mine = [rule for rule in rules if rule["id"] == r["id"]]
    sound = [rule for rule in rules if all(str(k) in domains for k in list(rule["when"]) + list(rule["then"]))]
    for a in mine:
        for b in sound:
            case = None if a is b else _pair_conflict(a, b, domains)
            if case is not None:
                return {"verdict": "conflito", "lines": _conflict(case, a, b)}
    free = [name for name in _collect(reqs, "terms") if not any(name in rule["then"] for rule in sound)]
    chained = _chain_conflict(sound, domains, free)
    if chained and r["id"] in (chained[1]["id"], chained[2]["id"]):
        return {"verdict": "conflito", "lines": _conflict({k: v for k, v in chained[0].items()}, chained[1], chained[2])}

    names, solutions = _choices(reqs, sound)
    everywhere = bool(solutions) or not names
    names = [n for n in names if n in (model.get("choices") or {})]  # this requirement answers for its own decisions
    solutions = [dict(t) for t in dict.fromkeys(tuple((n, s[n]) for n in names) for s in solutions)]
    if not everywhere:
        return {"verdict": "conflito", "lines": [title] + flow + ["CONFLITO · não existe saída",
                                                                  " nenhuma combinação das decisões atende as regras"]}
    if names and len(solutions) > 1:
        name, worst = _best_question(names, solutions)
        spec = _collect(reqs, "choices").get(name)
        ask = spec.get("ask") if isinstance(spec, dict) and spec.get("ask") else f"{name}?"
        return {"verdict": "aberto", "lines": [title] + flow + [
            f"ABERTO · {len(solutions)} saídas possíveis", "pergunta que mais decide:",
            f" {ask}  ({len(solutions)} → {worst})"]}
    lines = [title] + flow + ["FECHOU · 1 saída possível" if names else "FECHOU · nada em aberto"]
    lines += [f" {k}: {v}" for k, v in (solutions[0] if solutions else {}).items()]
    own = [name for name in free if name in (model.get("terms") or {})]  # the cases shown are this requirement's own
    return {"verdict": "fechou", "lines": lines + _outcomes([rule for rule in sound if rule["id"] == r["id"]],
                                                            domains, own)}


def _conflict(case: Dict[str, Any], a: Dict[str, Any], b: Dict[str, Any]) -> List[str]:
    where = lambda rule: f"{rule['id']} {rule['from']}".strip()  # noqa: E731
    return ["CONFLITO · " + ", ".join(f"{k} {v}" for k, v in case.items()),
            f" {a['id']} {a['text']}", f" {b['id']} {b['text']}",
            "os dois valem ao mesmo tempo:",
            " " + " ou ".join(dict.fromkeys(str(v) for rule in (a, b) for v in rule["then"].values())) + "?",
            f"limitantes: {where(a)} · {where(b)}"]
