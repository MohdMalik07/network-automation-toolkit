"""Connections: an offline lab backend and a live Netmiko backend.

Both expose ``send(command) -> str``. Every command the toolkit sends is a
read-only ``show``/``display``/``get``; nothing here can change a device.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Protocol

from .inventory import Device

READ_ONLY = re.compile(r"^(show|display|get)\b")


class Connection(Protocol):
    def send(self, command: str) -> str: ...
    def close(self) -> None: ...


def _guard(command: str) -> None:
    if not READ_ONLY.match(command.strip()):
        raise PermissionError(f"refusing non read-only command: {command!r}")


def command_to_filename(command: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", command.lower()).strip("_") + ".txt"


class LabConnection:
    """Answers commands from text files: ``<root>/<device>/<command>.txt``.

    An optional ``overlay`` directory is checked first, which is how the lab
    simulates the network *after* a change without duplicating every file.
    """

    def __init__(self, device: Device, root: Path, overlay: Path | None = None):
        self.device = device
        self.dirs = [d / device.name for d in (overlay, root) if d is not None]
        if not any(d.is_dir() for d in self.dirs):
            raise ConnectionError(f"{device.name}: no lab data under {root}")

    def send(self, command: str) -> str:
        _guard(command)
        fname = command_to_filename(command)
        for d in self.dirs:
            f = d / fname
            if f.is_file():
                return f.read_text(encoding="utf-8")
        raise ConnectionError(f"{self.device.name}: lab has no output for '{command}'")

    def close(self) -> None:
        pass


class NetmikoConnection:
    """Live SSH via Netmiko. Credentials come only from environment variables."""

    def __init__(self, device: Device, timeout: int = 30):
        try:
            from netmiko import ConnectHandler
        except ImportError as exc:  # pragma: no cover - depends on optional extra
            raise RuntimeError("live mode needs netmiko: pip install '.[live]'") from exc

        username = os.environ.get("NETAUTO_USERNAME")
        password = os.environ.get("NETAUTO_PASSWORD")
        if not username or not password:
            raise RuntimeError("set NETAUTO_USERNAME and NETAUTO_PASSWORD (never store them in files)")

        self.device = device
        self.conn = ConnectHandler(  # pragma: no cover - needs a real device
            device_type=device.platform,
            host=device.host,
            port=device.port,
            username=username,
            password=password,
            timeout=timeout,
            fast_cli=False,
        )

    def send(self, command: str) -> str:  # pragma: no cover - needs a real device
        _guard(command)
        return self.conn.send_command(command, read_timeout=120)

    def close(self) -> None:  # pragma: no cover - needs a real device
        self.conn.disconnect()


def open_connection(device: Device, lab: Path | None, overlay: Path | None = None) -> Connection:
    if lab is not None:
        return LabConnection(device, lab, overlay)
    return NetmikoConnection(device)
