"""Pre/post change validation: snapshot operational state, then diff it.

The question every change window has to answer is "did we break anything?".
This module captures interface and BGP state before the change, captures it
again after, and lists every regression in one report.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .connection import Connection
from .inventory import Device
from .parsers import parse_bgp, parse_interfaces
from .platforms import get_platform


def snapshot(device: Device, conn: Connection) -> dict:
    platform = get_platform(device.platform)
    state: dict = {"device": device.name, "platform": device.platform}
    if platform.interfaces_cmd:
        state["interfaces"] = parse_interfaces(device.platform, conn.send(platform.interfaces_cmd))
    if platform.bgp_cmd:
        state["bgp"] = parse_bgp(device.platform, conn.send(platform.bgp_cmd))
    return state


def save_snapshot(folder: Path, state: dict) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{state['device']}.json"
    path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


@dataclass
class Change:
    device: str
    kind: str  # interface | bgp
    item: str
    before: str
    after: str
    regression: bool
    expected: bool = False


def compare_state(pre: dict, post: dict, prefix_drop_pct: float = 20.0, expected: set[str] | None = None) -> list[Change]:
    """Diff two snapshots of one device.

    ``expected`` holds items the change plan says will change, written as
    ``device:item`` (e.g. ``edge-rtr-01:203.0.113.1``); they are reported but
    never counted as regressions.
    """
    dev = pre["device"]
    expected = expected or set()
    changes: list[Change] = []

    pre_if, post_if = pre.get("interfaces", {}), post.get("interfaces", {})
    for name in sorted(set(pre_if) | set(post_if)):
        b, a = pre_if.get(name, "absent"), post_if.get(name, "absent")
        if b != a:
            changes.append(Change(dev, "interface", name, b, a, regression=(b == "up")))

    pre_bgp, post_bgp = pre.get("bgp", {}), post.get("bgp", {})
    for peer in sorted(set(pre_bgp) | set(post_bgp)):
        b, a = pre_bgp.get(peer), post_bgp.get(peer)
        bs = f"{b['state']} ({b['prefixes']} pfx)" if b else "absent"
        as_ = f"{a['state']} ({a['prefixes']} pfx)" if a else "absent"
        if bs == as_:
            continue
        regression = False
        if b and b["state"] == "Established":
            if not a or a["state"] != "Established":
                regression = True
            elif b["prefixes"] and (b["prefixes"] - a["prefixes"]) / b["prefixes"] * 100 >= prefix_drop_pct:
                regression = True
        changes.append(Change(dev, "bgp", peer, bs, as_, regression))
    for c in changes:
        if f"{c.device}:{c.item}" in expected:
            c.expected, c.regression = True, False
    return changes


def load_snapshots(folder: Path) -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))}
