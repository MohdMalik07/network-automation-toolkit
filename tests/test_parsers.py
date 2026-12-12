import pytest

from netauto.parsers import parse_bgp, parse_facts, parse_interfaces

from .conftest import POST, lab_text


@pytest.mark.parametrize(
    "device, platform, files, expected",
    [
        (
            "edge-rtr-01",
            "cisco_xe",
            {"show version": "show_version.txt"},
            {"model": "C8300-1N1S-4T2X", "serial": "LAB2601A001", "version": "17.12.04", "hostname": "edge-rtr-01"},
        ),
        (
            "dc-leaf-01",
            "cisco_nxos",
            {"show version": "show_version.txt"},
            {"model": "C93180YC-FX", "serial": "LAB2601B001", "version": "10.4(3)", "hostname": "dc-leaf-01"},
        ),
        (
            "campus-agg-01",
            "huawei",
            {"display version": "display_version.txt", "display esn": "display_esn.txt"},
            {"model": "S6730-H24X6C", "serial": "2102LAB0000000000001", "version": "V200R022C00SPC500"},
        ),
        (
            "fw-perim-01",
            "fortinet",
            {"get system status": "get_system_status.txt"},
            {"model": "FortiGate-200F", "serial": "FG200FLAB0000001", "version": "7.4.4", "hostname": "fw-perim-01"},
        ),
    ],
)
def test_facts(device, platform, files, expected):
    facts = parse_facts(platform, {cmd: lab_text(device, f) for cmd, f in files.items()})
    for key, value in expected.items():
        assert facts[key] == value


def test_interfaces_ios_xe():
    i = parse_interfaces("cisco_xe", lab_text("edge-rtr-01", "show_ip_interface_brief.txt"))
    assert i["GigabitEthernet0/0/0"] == "up"
    assert i["GigabitEthernet0/0/3"] == "admin-down"
    assert len(i) == 5


def test_interfaces_nxos():
    i = parse_interfaces("cisco_nxos", lab_text("dc-leaf-01", "show_ip_interface_brief.txt"))
    assert i == {"Vlan10": "up", "Vlan20": "up", "Eth1/1": "up", "Eth1/2": "up"}


def test_interfaces_huawei_admin_down_and_post_change():
    pre = parse_interfaces("huawei", lab_text("campus-agg-01", "display_interface_brief.txt"))
    assert pre["GigabitEthernet0/0/24"] == "admin-down"
    assert pre["LoopBack0"] == "up"
    assert "Interface" not in pre
    post = parse_interfaces("huawei", lab_text("campus-agg-01", "display_interface_brief.txt", POST))
    assert post["GigabitEthernet0/0/2"] == "down"


def test_bgp_cisco_established_and_admin_idle():
    pre = parse_bgp("cisco_xe", lab_text("edge-rtr-01", "show_ip_bgp_summary.txt"))
    assert pre["198.51.100.1"] == {"asn": 64500, "state": "Established", "prefixes": 980}
    post = parse_bgp("cisco_xe", lab_text("edge-rtr-01", "show_ip_bgp_summary.txt", POST))
    assert post["203.0.113.1"]["state"] == "Idle (Admin)"


def test_bgp_nxos_and_huawei():
    nx = parse_bgp("cisco_nxos", lab_text("dc-leaf-01", "show_ip_bgp_summary.txt"))
    assert nx["192.0.2.129"]["prefixes"] == 1001
    hw = parse_bgp("huawei", lab_text("campus-agg-01", "display_bgp_peer.txt"))
    assert hw == {"203.0.113.18": {"asn": 65040, "state": "Established", "prefixes": 312}}


def test_unsupported_platform_raises():
    with pytest.raises(ValueError):
        parse_bgp("fortinet", "")
