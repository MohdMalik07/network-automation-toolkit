"""Config backup with normalization, secret masking and drift detection."""

from __future__ import annotations

import difflib
from dataclasses import dataclass
from pathlib import Path

from .connection import Connection
from .inventory import Device
from .platforms import Platform, get_platform


def normalize(config: str, platform: Platform, mask_secrets: bool = True) -> str:
    """Drop volatile lines (timestamps, byte counts) and optionally hide secrets."""
    out: list[str] = []
    for line in config.replace("\r\n", "\n").split("\n"):
        line = line.rstrip()
        if any(p.match(line) for p in platform.volatile):
            continue
        if mask_secrets:
            for pattern, repl in platform.secrets:
                line = pattern.sub(repl, line)
        out.append(line)
    while out and not out[-1]:
        out.pop()
    # NX-OS starts with a blank line and the (dropped) '!Command'/'!Time' header.
    while out and not out[0]:
        out.pop(0)
    return "\n".join(out) + "\n"


def collect_config(device: Device, conn: Connection, mask_secrets: bool = True) -> str:
    platform = get_platform(device.platform)
    return normalize(conn.send(platform.config_cmd), platform, mask_secrets)


@dataclass
class Drift:
    device: str
    status: str  # "new", "unchanged", "changed"
    added: int = 0
    removed: int = 0
    diff: str = ""


def save_backup(out_dir: Path, device: Device, config: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{device.name}.cfg"
    path.write_text(config, encoding="utf-8", newline="\n")
    return path


def compare(device: str, previous: Path | None, current: str) -> Drift:
    if previous is None or not previous.is_file():
        return Drift(device, "new")
    old = previous.read_text(encoding="utf-8").splitlines()
    new = current.splitlines()
    diff = list(difflib.unified_diff(old, new, f"previous/{device}.cfg", f"current/{device}.cfg", lineterm=""))
    if not diff:
        return Drift(device, "unchanged")
    added = sum(1 for d in diff if d.startswith("+") and not d.startswith("+++"))
    removed = sum(1 for d in diff if d.startswith("-") and not d.startswith("---"))
    return Drift(device, "changed", added, removed, "\n".join(diff))


def previous_run(backup_root: Path, current_run: str) -> Path | None:
    """Latest run folder older than the current one (folders are timestamp-named)."""
    if not backup_root.is_dir():
        return None
    runs = sorted(p.name for p in backup_root.iterdir() if p.is_dir() and p.name < current_run)
    return backup_root / runs[-1] if runs else None
