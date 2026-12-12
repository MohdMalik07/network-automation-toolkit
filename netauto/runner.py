"""Run a task against many devices in parallel; one failure never stops the run."""

from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .connection import Connection, open_connection
from .inventory import Device

log = logging.getLogger("netauto")


@dataclass
class Result:
    device: Device
    ok: bool
    value: Any = None
    error: str | None = None


def run(
    devices: list[Device],
    task: Callable[[Device, Connection], Any],
    lab: Path | None = None,
    overlay: Path | None = None,
    workers: int = 10,
) -> list[Result]:
    def one(device: Device) -> Result:
        conn = None
        try:
            conn = open_connection(device, lab, overlay)
            return Result(device, True, task(device, conn))
        except Exception as exc:  # noqa: BLE001 - report per device, keep going
            log.warning("%s: %s", device.name, exc)
            return Result(device, False, error=str(exc))
        finally:
            if conn is not None:
                conn.close()

    results: list[Result] = []
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = [pool.submit(one, d) for d in devices]
        for fut in as_completed(futures):
            results.append(fut.result())
    order = {d.name: i for i, d in enumerate(devices)}
    return sorted(results, key=lambda r: order[r.device.name])
