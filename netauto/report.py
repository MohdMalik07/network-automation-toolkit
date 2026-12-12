"""Write results as Markdown (for humans / tickets), CSV (for Excel) and JSON (for tools)."""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

from .backup import Drift
from .compliance import Finding, score
from .runner import Result
from .validate import Change


def _md_table(headers: list[str], rows: list[list[str]]) -> str:
    def esc(v: object) -> str:
        return str(v).replace("|", "\\|").replace("\n", " ")

    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def _errors_section(results: list[Result]) -> str:
    failed = [r for r in results if not r.ok]
    if not failed:
        return ""
    rows = [[r.device.name, r.device.host, r.error or ""] for r in failed]
    return "\n## Unreachable / failed devices\n\n" + _md_table(["Device", "Address", "Error"], rows) + "\n"


# ---------------------------------------------------------------- compliance
def write_compliance(out: Path, results: list[Result]) -> dict[str, Path]:
    out.mkdir(parents=True, exist_ok=True)
    findings: list[Finding] = [f for r in results if r.ok for f in r.value]
    by_dev: dict[str, list[Finding]] = defaultdict(list)
    for f in findings:
        by_dev[f.device].append(f)

    overall = score(findings)
    lines = [
        "# Configuration compliance report",
        "",
        f"**Overall score: {overall}%** (severity-weighted) across {len(by_dev)} devices, "
        f"{sum(1 for f in findings if not f.passed)} failed checks.",
        "",
        "## Score per device",
        "",
    ]
    rows = []
    for r in results:
        if not r.ok:
            continue
        fs = by_dev[r.device.name]
        failed = [f for f in fs if not f.passed]
        worst = max((f.rule.severity for f in failed), key=["low", "medium", "high", "critical"].index, default="-")
        rows.append([r.device.name, r.device.vendor, f"{score(fs)}%", f"{len(fs) - len(failed)}/{len(fs)}", worst])
    lines += [_md_table(["Device", "Platform", "Score", "Passed", "Worst failure"], rows), ""]

    failed = [f for f in findings if not f.passed]
    if failed:
        lines += ["## Failed checks", ""]
        for f in sorted(failed, key=lambda x: (["critical", "high", "medium", "low"].index(x.rule.severity), x.device)):
            lines += [
                f"### {f.device} - {f.rule.id} {f.rule.title} ({f.rule.severity})",
                "",
                f"- **Why it matters:** {f.rule.why}" if f.rule.why else "",
                f"- **Evidence:** {f.detail}",
                "- **Fix:**",
                "",
                "```",
                f.rule.remediation.strip(),
                "```",
                "",
            ]
    lines.append(_errors_section(results))
    md = out / "compliance.md"
    md.write_text("\n".join(ln for ln in lines if ln is not None) + "\n", encoding="utf-8")

    csv_path = out / "compliance.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["device", "rule_id", "title", "severity", "result", "detail"])
        for f in findings:
            w.writerow([f.device, f.rule.id, f.rule.title, f.rule.severity, "PASS" if f.passed else "FAIL", f.detail])

    js = out / "compliance.json"
    js.write_text(
        json.dumps(
            {
                "overall_score": overall,
                "devices": {
                    d: {
                        "score": score(fs),
                        "checks": [
                            {"rule": f.rule.id, "severity": f.rule.severity, "passed": f.passed, "detail": f.detail} for f in fs
                        ],
                    }
                    for d, fs in by_dev.items()
                },
                "errors": {r.device.name: r.error for r in results if not r.ok},
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return {"markdown": md, "csv": csv_path, "json": js}


# ----------------------------------------------------------------- inventory
def write_inventory(out: Path, results: list[Result], standards: dict[str, list[str]]) -> dict[str, Path]:
    out.mkdir(parents=True, exist_ok=True)
    cols = ["device", "address", "platform", "model", "serial", "version", "approved", "uptime", "site", "role"]
    rows = []
    for r in results:
        if not r.ok:
            continue
        f = r.value
        approved_list = standards.get(r.device.platform)
        approved = "-" if approved_list is None else ("yes" if f["version"] in approved_list else "NO")
        rows.append(
            [
                r.device.name,
                r.device.host,
                r.device.vendor,
                f["model"],
                f["serial"],
                f["version"],
                approved,
                f["uptime"],
                str(r.device.data.get("site", "")),
                str(r.device.data.get("role", "")),
            ]
        )

    csv_path = out / "inventory.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        w.writerows(rows)

    off = [r for r in rows if r[6] == "NO"]
    md_lines = [
        "# Hardware & software inventory",
        "",
        f"{len(rows)} devices collected; **{len(off)} not on an approved software version**.",
        "",
        _md_table(cols, rows),
        "",
    ]
    if off:
        md_lines += ["## Off-standard software", ""]
        platform_of = {x.device.name: x.device.platform for x in results}
        md_lines += [f"- **{r[0]}** runs {r[5]}; approved for {r[2]}: {', '.join(standards[platform_of[r[0]]])}" for r in off]
        md_lines.append("")
    md_lines.append(_errors_section(results))
    md = out / "inventory.md"
    md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return {"markdown": md, "csv": csv_path}


# --------------------------------------------------------------------- drift
def write_drift(out: Path, run_id: str, previous: str | None, drifts: list[Drift], results: list[Result]) -> Path:
    changed = [d for d in drifts if d.status == "changed"]
    lines = [
        f"# Config backup {run_id}",
        "",
        f"Compared with previous run: **{previous or 'none (first run)'}**. "
        f"{len(drifts)} configs saved, **{len(changed)} changed**.",
        "",
        _md_table(["Device", "Status", "+ lines", "- lines"], [[d.device, d.status, d.added, d.removed] for d in drifts]),
        "",
    ]
    for d in changed:
        lines += [f"## {d.device}", "", "```diff", d.diff, "```", ""]
    lines.append(_errors_section(results))
    path = out / "DRIFT.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------- validation
def write_validation(out: Path, pre_tag: str, post_tag: str, changes: list[Change], missing: list[str]) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    regressions = [c for c in changes if c.regression]
    verdict = "FAIL - regressions found, consider rollback" if regressions else "PASS - no regressions"
    lines = [
        f"# Change validation: {pre_tag} vs {post_tag}",
        "",
        f"**Verdict: {verdict}**  ",
        f"{len(regressions)} regressions, {sum(c.expected for c in changes)} planned changes, "
        f"{sum(not c.regression and not c.expected for c in changes)} other state changes.",
        "",
    ]
    if regressions:
        lines += ["## Regressions", ""]
        lines += [
            _md_table(
                ["Device", "Type", "Item", "Before", "After"],
                [[c.device, c.kind, c.item, c.before, c.after] for c in regressions],
            ),
            "",
        ]
    planned = [c for c in changes if c.expected]
    if planned:
        lines += ["## Planned changes (declared with --expect)", ""]
        lines += [
            _md_table(
                ["Device", "Type", "Item", "Before", "After"], [[c.device, c.kind, c.item, c.before, c.after] for c in planned]
            ),
            "",
        ]
    other = [c for c in changes if not c.regression and not c.expected]
    if other:
        lines += ["## Other changes (review, not necessarily bad)", ""]
        lines += [
            _md_table(
                ["Device", "Type", "Item", "Before", "After"], [[c.device, c.kind, c.item, c.before, c.after] for c in other]
            ),
            "",
        ]
    if missing:
        lines += ["## Devices missing from one snapshot", "", *[f"- {m}" for m in missing], ""]
    path = out / "validation.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
