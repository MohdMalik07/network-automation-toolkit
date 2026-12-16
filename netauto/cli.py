"""Command line: ``netauto {backup,audit,inventory,snapshot,diff}``."""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

import yaml

from . import __version__
from .backup import collect_config, compare, previous_run, save_backup
from .compliance import evaluate, load_rules
from .inventory import filter_devices, load_inventory
from .parsers import parse_facts
from .platforms import get_platform
from .report import write_compliance, write_drift, write_inventory, write_validation
from .runner import run
from .validate import compare_state, load_snapshots, save_snapshot, snapshot

SEV_ORDER = ["low", "medium", "high", "critical"]


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("-i", "--inventory", required=True, type=Path, help="inventory YAML")
    p.add_argument("--limit", help="comma-separated device names, groups or platforms")
    p.add_argument("--lab", type=Path, help="offline mode: answer commands from this lab folder")
    p.add_argument("--lab-overlay", type=Path, help="lab folder checked first (simulates a changed network)")
    p.add_argument("--workers", type=int, default=10, help="parallel SSH sessions (default 10)")


def _devices(args: argparse.Namespace):
    return filter_devices(load_inventory(args.inventory), args.limit)


def _summary(results) -> None:
    ok = sum(r.ok for r in results)
    print(f"{ok}/{len(results)} devices OK", file=sys.stderr)


# ------------------------------------------------------------------ commands
def cmd_backup(args: argparse.Namespace) -> int:
    run_id = args.run_id or datetime.now().strftime("%Y-%m-%d_%H%M%S")
    run_dir = args.output / run_id
    prev = previous_run(args.output, run_id)

    results = run(_devices(args), lambda d, c: collect_config(d, c, not args.no_mask), args.lab, args.lab_overlay, args.workers)
    drifts = []
    for r in results:
        if r.ok:
            save_backup(run_dir, r.device, r.value)
            drifts.append(compare(r.device.name, prev / f"{r.device.name}.cfg" if prev else None, r.value))
    run_dir.mkdir(parents=True, exist_ok=True)
    report = write_drift(run_dir, run_id, prev.name if prev else None, drifts, results)
    _summary(results)
    print(report)
    return 0 if all(r.ok for r in results) else 2


def cmd_audit(args: argparse.Namespace) -> int:
    rules = load_rules(args.rules)

    def task(device, conn):
        # Rules match on structure, never on secret values, so audit the masked config:
        # evidence lines are copied into reports and must not carry community strings or keys.
        return evaluate(device.name, device.platform, collect_config(device, conn, mask_secrets=True), rules)

    results = run(_devices(args), task, args.lab, args.lab_overlay, args.workers)
    paths = write_compliance(args.output, results)
    _summary(results)
    print(paths["markdown"])
    if args.fail_on:
        threshold = SEV_ORDER.index(args.fail_on)
        bad = [f for r in results if r.ok for f in r.value if not f.passed and SEV_ORDER.index(f.rule.severity) >= threshold]
        if bad:
            print(f"{len(bad)} failed checks at or above '{args.fail_on}'", file=sys.stderr)
            return 1
    return 0 if all(r.ok for r in results) else 2


def cmd_inventory(args: argparse.Namespace) -> int:
    standards = {}
    if args.standards:
        standards = (yaml.safe_load(args.standards.read_text(encoding="utf-8")) or {}).get("approved", {})

    def task(device, conn):
        cmds = get_platform(device.platform).facts_cmds
        return parse_facts(device.platform, {c: conn.send(c) for c in cmds})

    results = run(_devices(args), task, args.lab, args.lab_overlay, args.workers)
    paths = write_inventory(args.output, results, standards)
    _summary(results)
    print(paths["markdown"])
    return 0 if all(r.ok for r in results) else 2


def cmd_snapshot(args: argparse.Namespace) -> int:
    folder = args.output / args.tag
    results = run(_devices(args), snapshot, args.lab, args.lab_overlay, args.workers)
    for r in results:
        if r.ok:
            save_snapshot(folder, r.value)
    _summary(results)
    print(folder)
    return 0 if all(r.ok for r in results) else 2


def cmd_diff(args: argparse.Namespace) -> int:
    pre, post = load_snapshots(args.pre), load_snapshots(args.post)
    changes = []
    for name in sorted(set(pre) & set(post)):
        changes += compare_state(pre[name], post[name], args.prefix_drop, set(args.expect))
    missing = sorted(set(pre) ^ set(post))
    path = write_validation(args.output, args.pre.name, args.post.name, changes, missing)
    print(path)
    return 1 if any(c.regression for c in changes) or missing else 0


# ---------------------------------------------------------------------- main
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="netauto", description="Read-only multi-vendor network automation toolkit")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="command", required=True)

    b = sub.add_parser("backup", help="back up running configs and report drift since last run")
    _common(b)
    b.add_argument("-o", "--output", type=Path, default=Path("backups"))
    b.add_argument("--run-id", help="folder name for this run (default: timestamp)")
    b.add_argument("--no-mask", action="store_true", help="keep secrets in saved configs (not recommended)")
    b.set_defaults(func=cmd_backup)

    a = sub.add_parser("audit", help="check configs against golden-config rules")
    _common(a)
    a.add_argument("-r", "--rules", type=Path, default=Path("rules/baseline.yml"))
    a.add_argument("-o", "--output", type=Path, default=Path("reports"))
    a.add_argument("--fail-on", choices=SEV_ORDER, help="exit 1 if a check of this severity or worse fails (for CI)")
    a.set_defaults(func=cmd_audit)

    n = sub.add_parser("inventory", help="collect model/serial/version and flag off-standard software")
    _common(n)
    n.add_argument("-s", "--standards", type=Path, help="YAML with approved versions per platform")
    n.add_argument("-o", "--output", type=Path, default=Path("reports"))
    n.set_defaults(func=cmd_inventory)

    s = sub.add_parser("snapshot", help="save interface/BGP state before or after a change")
    _common(s)
    s.add_argument("-t", "--tag", required=True, help="e.g. pre or post")
    s.add_argument("-o", "--output", type=Path, default=Path("snapshots"))
    s.set_defaults(func=cmd_snapshot)

    d = sub.add_parser("diff", help="compare two snapshots and list regressions")
    d.add_argument("pre", type=Path)
    d.add_argument("post", type=Path)
    d.add_argument("--prefix-drop", type=float, default=20.0, help="flag BGP prefix loss >= this %% (default 20)")
    d.add_argument(
        "--expect",
        action="append",
        default=[],
        metavar="DEVICE:ITEM",
        help="a change the plan expects (repeatable), e.g. edge-rtr-01:203.0.113.1",
    )
    d.add_argument("-o", "--output", type=Path, default=Path("reports"))
    d.set_defaults(func=cmd_diff)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="%(levelname)s %(message)s")
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError, PermissionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
