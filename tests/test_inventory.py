import pytest

from netauto.inventory import InventoryError, filter_devices, load_inventory

from .conftest import INVENTORY


def test_loads_all_hosts_with_group_and_default_data():
    devices = {d.name: d for d in load_inventory(INVENTORY)}
    assert len(devices) == 5
    assert devices["campus-agg-01"].data["site"] == "lab-campus1"  # group overrides default
    assert devices["edge-rtr-01"].data["site"] == "lab-dc1"  # default
    assert devices["edge-rtr-01"].data["role"] == "wan-edge"
    assert devices["fw-perim-01"].vendor == "Fortinet FortiOS"


@pytest.mark.parametrize(
    "limit, expected",
    [
        ("edge-rtr-01", {"edge-rtr-01"}),
        ("wan_edge", {"edge-rtr-01", "edge-rtr-02"}),
        ("huawei,fortinet", {"campus-agg-01", "fw-perim-01"}),
    ],
)
def test_filter_by_name_group_platform(limit, expected):
    assert {d.name for d in filter_devices(load_inventory(INVENTORY), limit)} == expected


def test_filter_without_match_is_an_error():
    with pytest.raises(InventoryError):
        filter_devices(load_inventory(INVENTORY), "nope")


def test_unknown_platform_rejected(tmp_path):
    f = tmp_path / "inv.yml"
    f.write_text("hosts:\n  r1: {host: 192.0.2.1, platform: junos_typo}\n")
    with pytest.raises(ValueError, match="unsupported platform"):
        load_inventory(f)


def test_unknown_group_rejected(tmp_path):
    f = tmp_path / "inv.yml"
    f.write_text("hosts:\n  r1: {host: 192.0.2.1, platform: cisco_xe, groups: [ghost]}\n")
    with pytest.raises(InventoryError, match="unknown group"):
        load_inventory(f)
