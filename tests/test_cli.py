"""End-to-end: every command against the offline lab, as a user would run it."""

import csv
import json

from netauto.cli import main

from .conftest import INVENTORY, LAB, POST, RULES, STANDARDS

LABARGS = ["-i", str(INVENTORY), "--lab", str(LAB)]


def test_audit_writes_reports_and_fail_on_gates_ci(tmp_path):
    rc = main(["audit", *LABARGS, "-r", str(RULES), "-o", str(tmp_path), "--fail-on", "critical"])
    assert rc == 1  # edge-rtr-02 and fw-perim-01 have critical failures
    data = json.loads((tmp_path / "compliance.json").read_text())
    assert data["devices"]["edge-rtr-01"]["score"] == 100
    assert data["devices"]["edge-rtr-02"]["score"] < 20
    rows = list(csv.DictReader((tmp_path / "compliance.csv").open()))
    assert {r["result"] for r in rows} == {"PASS", "FAIL"}
    assert "Overall score" in (tmp_path / "compliance.md").read_text()


def test_audit_limited_to_clean_device_passes(tmp_path):
    assert main(["audit", *LABARGS, "--limit", "edge-rtr-01", "-r", str(RULES), "-o", str(tmp_path), "--fail-on", "low"]) == 0


def test_backup_twice_reports_drift(tmp_path):
    assert main(["backup", *LABARGS, "-o", str(tmp_path), "--run-id", "2026-12-12_2000"]) == 0
    assert main(["backup", *LABARGS, "--lab-overlay", str(POST), "-o", str(tmp_path), "--run-id", "2026-12-12_2215"]) == 0
    drift = (tmp_path / "2026-12-12_2215" / "DRIFT.md").read_text()
    assert "1 changed" in drift
    assert "+ neighbor 203.0.113.1 shutdown" in drift
    assert len(list((tmp_path / "2026-12-12_2215").glob("*.cfg"))) == 5


def test_inventory_flags_off_standard_version(tmp_path):
    assert main(["inventory", *LABARGS, "-s", str(STANDARDS), "-o", str(tmp_path)]) == 0
    rows = {r["device"]: r for r in csv.DictReader((tmp_path / "inventory.csv").open())}
    assert rows["edge-rtr-02"]["approved"] == "NO"
    assert rows["fw-perim-01"]["approved"] == "yes"


def test_snapshot_and_diff_catch_unplanned_regression(tmp_path):
    snaps = tmp_path / "snapshots"
    assert main(["snapshot", *LABARGS, "-t", "pre", "-o", str(snaps)]) == 0
    assert main(["snapshot", *LABARGS, "--lab-overlay", str(POST), "-t", "post", "-o", str(snaps)]) == 0
    rc = main(["diff", str(snaps / "pre"), str(snaps / "post"), "--expect", "edge-rtr-01:203.0.113.1", "-o", str(tmp_path)])
    report = (tmp_path / "validation.md").read_text()
    assert rc == 1
    assert "GigabitEthernet0/0/2" in report  # unplanned outage caught
    assert "Planned changes" in report


def test_unreachable_device_does_not_stop_the_run(tmp_path):
    inv = tmp_path / "inv.yml"
    inv.write_text(INVENTORY.read_text() + "  ghost-rtr-99:\n    host: 192.0.2.99\n    platform: cisco_xe\n")
    rc = main(["inventory", "-i", str(inv), "--lab", str(LAB), "-o", str(tmp_path)])
    assert rc == 2
    md = (tmp_path / "inventory.md").read_text()
    assert "5 devices collected" in md and "ghost-rtr-99" in md
