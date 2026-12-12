"""YAML inventory with groups, defaults and simple filtering."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .platforms import get_platform


@dataclass
class Device:
    name: str
    host: str
    platform: str
    port: int = 22
    groups: list[str] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)

    @property
    def vendor(self) -> str:
        return get_platform(self.platform).vendor


class InventoryError(ValueError):
    pass


def load_inventory(path: str | Path) -> list[Device]:
    """Load ``hosts`` from a YAML file, merging ``defaults`` and group data.

    Precedence (lowest to highest): defaults < groups (in listed order) < host.
    """
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    defaults = raw.get("defaults", {}) or {}
    groups = raw.get("groups", {}) or {}
    hosts = raw.get("hosts", {}) or {}
    if not hosts:
        raise InventoryError(f"{path}: no hosts defined")

    devices: list[Device] = []
    for name, spec in hosts.items():
        spec = spec or {}
        merged: dict[str, Any] = dict(defaults)
        for g in spec.get("groups", []):
            if g not in groups:
                raise InventoryError(f"{name}: unknown group '{g}'")
            merged.update(groups[g] or {})
        merged.update(spec)

        for key in ("host", "platform"):
            if key not in merged:
                raise InventoryError(f"{name}: missing '{key}'")
        get_platform(merged["platform"])  # validates platform early

        extra = {k: v for k, v in merged.items() if k not in {"host", "platform", "port", "groups"}}
        devices.append(
            Device(
                name=name,
                host=str(merged["host"]),
                platform=merged["platform"],
                port=int(merged.get("port", 22)),
                groups=list(spec.get("groups", [])),
                data=extra,
            )
        )
    return devices


def filter_devices(devices: list[Device], limit: str | None) -> list[Device]:
    """Keep devices whose name, group or platform matches any comma-separated term."""
    if not limit:
        return devices
    terms = {t.strip() for t in limit.split(",") if t.strip()}
    picked = [d for d in devices if d.name in terms or d.platform in terms or terms & set(d.groups)]
    if not picked:
        raise InventoryError(f"--limit '{limit}' matched no devices")
    return picked
