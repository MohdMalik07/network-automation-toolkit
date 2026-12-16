"""Golden-config compliance: YAML rules evaluated against running configs.

Rule kinds (any combination per rule):

* ``require`` - every regex must match at least one line in scope
* ``forbid``  - no line in scope may match any regex
* ``threshold`` - a captured number must stay within ``max`` / ``min``.
  ``default`` is the value the platform uses when it hides the line (IOS
  omits ``exec-timeout 10 0`` because 10 minutes is the default), and
  ``zero_disables: true`` treats ``0`` as "no limit" (``exec-timeout 0 0``
  never logs an idle session out), so it fails a ``max``.

``parent`` scopes a rule to config sections (e.g. every ``line vty`` block);
without it the rule looks at the whole config.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

SEVERITY_WEIGHT = {"critical": 10, "high": 5, "medium": 3, "low": 1}


@dataclass
class Rule:
    id: str
    title: str
    severity: str
    platforms: list[str]
    require: list[str] = field(default_factory=list)
    forbid: list[str] = field(default_factory=list)
    threshold: dict | None = None
    parent: str | None = None
    remediation: str = ""
    why: str = ""

    def applies_to(self, platform: str) -> bool:
        return platform in self.platforms


@dataclass
class Finding:
    device: str
    rule: Rule
    passed: bool
    detail: str = ""


def load_rules(path: str | Path) -> list[Rule]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    rules = []
    seen: set[str] = set()
    for item in raw.get("rules", []):
        rule = Rule(**item)
        if rule.id in seen:
            raise ValueError(f"duplicate rule id {rule.id}")
        if rule.severity not in SEVERITY_WEIGHT:
            raise ValueError(f"{rule.id}: unknown severity '{rule.severity}'")
        if not (rule.require or rule.forbid or rule.threshold):
            raise ValueError(f"{rule.id}: rule has no require/forbid/threshold")
        seen.add(rule.id)
        rules.append(rule)
    return rules


def sections(config: str, parent: str) -> list[list[str]]:
    """Return each block whose header matches ``parent``: header + indented children."""
    rx = re.compile(parent)
    lines = config.splitlines()
    blocks: list[list[str]] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if rx.search(line):
            indent = len(line) - len(line.lstrip())
            block = [line]
            j = i + 1
            while j < len(lines):
                nxt = lines[j]
                nind = len(nxt) - len(nxt.lstrip())
                if nxt.strip() and nind <= indent:
                    # FortiOS closes a block with 'end'/'next' at the same indent.
                    if nxt.strip() in ("end", "next"):
                        block.append(nxt)
                        j += 1
                    break
                block.append(nxt)
                j += 1
            blocks.append(block)
            i = j
        else:
            i += 1
    return blocks


def _check_scope(rule: Rule, lines: list[str]) -> list[str]:
    """Return a list of problems for one scope (empty = pass)."""
    problems = []
    for pattern in rule.require:
        if not any(re.search(pattern, ln) for ln in lines):
            problems.append(f"missing: /{pattern}/")
    for pattern in rule.forbid:
        for ln in lines:
            if re.search(pattern, ln):
                problems.append(f"found: '{ln.strip()}'")
    if rule.threshold:
        rx = re.compile(rule.threshold["pattern"])
        values = [int(m.group(1)) for ln in lines if (m := rx.search(ln))]
        if not values and "default" in rule.threshold:
            values = [int(rule.threshold["default"])]
        if not values and rule.threshold.get("required", True):
            problems.append(f"missing: /{rule.threshold['pattern']}/")
        for v in values:
            if v == 0 and rule.threshold.get("zero_disables") and "max" in rule.threshold:
                problems.append(f"value 0 disables the limit (max {rule.threshold['max']})")
                continue
            if "max" in rule.threshold and v > rule.threshold["max"]:
                problems.append(f"value {v} > max {rule.threshold['max']}")
            if "min" in rule.threshold and v < rule.threshold["min"]:
                problems.append(f"value {v} < min {rule.threshold['min']}")
    return problems


def evaluate(device: str, platform: str, config: str, rules: list[Rule]) -> list[Finding]:
    findings = []
    for rule in rules:
        if not rule.applies_to(platform):
            continue
        if rule.parent:
            blocks = sections(config, rule.parent)
            if not blocks:
                findings.append(Finding(device, rule, False, f"no section matching /{rule.parent}/"))
                continue
            problems = []
            for block in blocks:
                problems += [f"[{block[0].strip()}] {p}" for p in _check_scope(rule, block)]
        else:
            problems = _check_scope(rule, config.splitlines())
        findings.append(Finding(device, rule, not problems, "; ".join(problems)))
    return findings


def score(findings: list[Finding]) -> int:
    """Severity-weighted pass rate, 0-100."""
    total = sum(SEVERITY_WEIGHT[f.rule.severity] for f in findings)
    if total == 0:
        return 100
    passed = sum(SEVERITY_WEIGHT[f.rule.severity] for f in findings if f.passed)
    return round(100 * passed / total)
