"""Regression tests built from real device output (Cisco CML 2.11, see docs/real-lab/).

Each test pins a bug that only showed up against real IOS-XE, IOL-XE and NX-OS
output, not against the hand-written offline lab.
"""

import json

import pytest

from netauto.backup import normalize
from netauto.cli import main
from netauto.compliance import Rule, evaluate, load_rules
from netauto.parsers import _xe_canonical, parse_bgp, parse_facts, parse_interfaces
from netauto.platforms import get_platform

from .conftest import ROOT, RULES

REAL = ROOT / "lab" / "real" / "devices"
SCENARIOS = ROOT / "lab" / "real" / "scenarios"
CML_INVENTORY = ROOT / "inventory" / "cml.yml"
REALARGS = ["-i", str(CML_INVENTORY), "--lab", str(REAL)]


def real(device: str, filename: str, root=REAL) -> str:
    return (root / device / filename).read_text(encoding="utf-8")


# --------------------------------------------------------------------- facts
@pytest.mark.parametrize(
    "device, platform, expected",
    [
        ("edge-rtr-01", "cisco_xe", {"model": "C8000V", "serial": "LAB-C8KV-0001", "version": "26.02.01"}),
        # Bug: IOL-XE has no 'Cisco IOS XE Software, Version' line and no 'cisco <model>' line,
        # so model and version came back empty.
        ("edge-rtr-02", "cisco_xe", {"model": "IOL-XE", "serial": "LAB-IOL-0002", "version": "26.02.01"}),
        # Bug: NX-OS uptime was the raw '0 day(s), 0 hour(s), 12 minute(s), 8 second(s)'.
        ("dc-leaf-01", "cisco_nxos", {"model": "C9300v", "serial": "LAB-N9KV-0003", "version": "10.6(4)", "uptime": "0d 0h 12m"}),
    ],
)
def test_real_facts(device, platform, expected):
    facts = parse_facts(platform, {"show version": real(device, "show_version.txt")})
    assert facts["hostname"] == device
    for key, value in expected.items():
        assert facts[key] == value


@pytest.mark.parametrize(
    "raw, canonical",
    [("26.02.1", "26.02.01"), ("17.3.8a", "17.03.08a"), ("17.12.04", "17.12.04"), ("", ""), ("16.9", "16.9")],
)
def test_xe_version_is_canonical(raw, canonical):
    # Bug: the same release read '26.02.1' on IOL-XE and '26.02.01' on Cat8000v,
    # so the approved-version check flagged one of two identical devices.
    assert _xe_canonical(raw) == canonical


def test_inventory_same_release_on_iol_and_cat8000v_is_approved(tmp_path):
    standards = ROOT / "docs" / "real-lab" / "software_standards.yml"
    assert main(["inventory", *REALARGS, "-s", str(standards), "-o", str(tmp_path)]) == 0
    assert "**0 not on an approved software version**" in (tmp_path / "inventory.md").read_text()


# --------------------------------------------------------- interfaces / bgp
def test_real_interfaces():
    xe = parse_interfaces("cisco_xe", real("edge-rtr-02", "show_ip_interface_brief.txt"))
    assert xe["Ethernet0/1"] == "up"
    assert xe["Ethernet0/3"] == "admin-down"
    nx = parse_interfaces("cisco_nxos", real("dc-leaf-01", "show_ip_interface_brief.txt"))
    assert nx == {"Lo0": "up", "Lo10": "up", "Lo11": "up", "Lo12": "up", "Eth1/1": "up", "Eth1/2": "up"}
    shut = parse_interfaces("cisco_nxos", real("dc-leaf-01", "show_ip_interface_brief.txt", SCENARIOS / "nxos-admin-shutdown"))
    assert shut["Lo12"] == "admin-down"


def test_real_bgp_established():
    xe = parse_bgp("cisco_xe", real("edge-rtr-01", "show_ip_bgp_summary.txt"))
    assert xe == {
        "198.51.100.2": {"asn": 65002, "state": "Established", "prefixes": 6},
        "198.51.100.6": {"asn": 65101, "state": "Established", "prefixes": 6},
    }
    # NX-OS pads the State/PfxRcd column with trailing spaces.
    nx = parse_bgp("cisco_nxos", real("dc-leaf-01", "show_ip_bgp_summary.txt"))
    assert {p["state"] for p in nx.values()} == {"Established"} and len(nx) == 2


def test_real_bgp_admin_shutdown_on_both_platforms():
    xe = parse_bgp("cisco_xe", real("edge-rtr-01", "show_ip_bgp_summary.txt", SCENARIOS / "bgp-neighbor-shutdown"))
    assert xe["198.51.100.6"] == {"asn": 65101, "state": "Idle (Admin)", "prefixes": 0}
    nx = parse_bgp("cisco_nxos", real("dc-leaf-01", "show_ip_bgp_summary.txt", SCENARIOS / "nxos-admin-shutdown"))
    assert nx["198.51.100.9"]["state"] == "Shut (Admin)"
    assert nx["198.51.100.5"]["state"] == "Idle"


# ------------------------------------------------------------------- backup
def test_nxos_backup_has_no_header_or_leading_blank_lines():
    cfg = normalize(real("dc-leaf-01", "show_running_config.txt"), get_platform("cisco_nxos"))
    assert cfg.startswith("version 10.6(4)")
    assert "!Time:" not in cfg and "!Running configuration" not in cfg


REAL_DEVICES = [("edge-rtr-01", "cisco_xe"), ("edge-rtr-02", "cisco_xe"), ("dc-leaf-01", "cisco_nxos")]


@pytest.mark.parametrize("device, platform", REAL_DEVICES)
def test_real_configs_are_masked(device, platform):
    cfg = normalize(real(device, "show_running_config.txt"), get_platform(platform))
    for secret in ("LAB-HASH-REMOVED", "LABKEYREMOVED", "LAB-RO-COMMUNITY"):
        assert secret not in cfg
    assert "<removed>" in cfg


def test_real_backup_twice_is_stable(tmp_path):
    assert main(["backup", *REALARGS, "-o", str(tmp_path), "--run-id", "a"]) == 0
    assert main(["backup", *REALARGS, "-o", str(tmp_path), "--run-id", "b"]) == 0
    assert "**0 changed**" in (tmp_path / "b" / "DRIFT.md").read_text()


# --------------------------------------------------------------- compliance
def test_ios_hidden_default_exec_timeout_is_not_a_finding():
    # Bug: IOS never shows 'exec-timeout 10 0' (the default), so a correctly configured
    # VTY was reported as "missing exec-timeout".
    rules = [r for r in load_rules(RULES) if r.id == "XE-MGMT-03"]
    cfg = normalize(real("edge-rtr-01", "show_running_config.txt"), get_platform("cisco_xe"))
    detail = evaluate("edge-rtr-01", "cisco_xe", cfg, rules)[0].detail
    assert "[line vty 0 4]" not in detail


def test_exec_timeout_zero_means_never_and_fails():
    # Bug: 'exec-timeout 0 0' (never time out) passed 'max 15' because 0 <= 15.
    rules = [r for r in load_rules(RULES) if r.id == "XE-MGMT-03"]
    cfg = normalize(real("edge-rtr-01", "show_running_config.txt"), get_platform("cisco_xe"))
    finding = evaluate("edge-rtr-01", "cisco_xe", cfg, rules)[0]
    assert not finding.passed
    assert finding.detail == "[line con 0] value 0 disables the limit (max 15)"


def test_threshold_default_and_zero_options():
    threshold = {"pattern": r"timeout (\d+)", "max": 15, "default": 10, "zero_disables": True}
    rule = Rule("T", "t", "low", ["cisco_xe"], threshold=threshold)
    assert evaluate("d", "cisco_xe", "hostname d\n", [rule])[0].passed
    assert not evaluate("d", "cisco_xe", "timeout 0\n", [rule])[0].passed
    assert not evaluate("d", "cisco_xe", "timeout 30\n", [rule])[0].passed
    plain = Rule("P", "p", "low", ["cisco_xe"], threshold={"pattern": r"timeout (\d+)", "max": 15})
    assert evaluate("d", "cisco_xe", "timeout 0\n", [plain])[0].passed


def test_audit_reports_never_contain_secrets(tmp_path):
    # Bug: audit ran on the unmasked config and copied the matching line into the
    # evidence, so the SNMP community string landed in compliance.md/json/csv.
    assert main(["audit", *REALARGS, "-r", str(RULES), "-o", str(tmp_path)]) == 0
    for name in ("compliance.md", "compliance.json", "compliance.csv"):
        text = (tmp_path / name).read_text()
        assert "LAB-RO-COMMUNITY" not in text
    data = json.loads((tmp_path / "compliance.json").read_text())
    evidence = [c["detail"] for c in data["devices"]["edge-rtr-02"]["checks"] if c["rule"] == "XE-SNMP-01"]
    assert evidence == ["found: 'snmp-server community <removed> RO'"]


# --------------------------------------------------------- change validation
def test_real_unplanned_bgp_shutdown_fails_the_change(tmp_path):
    snaps = tmp_path / "snapshots"
    overlay = SCENARIOS / "bgp-neighbor-shutdown"
    assert main(["snapshot", *REALARGS, "-t", "pre", "-o", str(snaps)]) == 0
    assert main(["snapshot", *REALARGS, "--lab-overlay", str(overlay), "-t", "post", "-o", str(snaps)]) == 0
    rc = main(["diff", str(snaps / "pre"), str(snaps / "post"), "-o", str(tmp_path)])
    assert rc == 1
    row = "| edge-rtr-01 | bgp | 198.51.100.6 | Established (6 pfx) | Idle (Admin) (0 pfx) |"
    assert row in (tmp_path / "validation.md").read_text()
