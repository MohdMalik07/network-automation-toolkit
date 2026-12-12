import pytest

from netauto.connection import LabConnection, command_to_filename
from netauto.inventory import load_inventory

from .conftest import INVENTORY, LAB, POST


def _dev(name):
    return next(d for d in load_inventory(INVENTORY) if d.name == name)


def test_command_to_filename():
    assert command_to_filename("show ip bgp summary") == "show_ip_bgp_summary.txt"
    assert command_to_filename("display current-configuration") == "display_current_configuration.txt"


@pytest.mark.parametrize("cmd", ["configure terminal", "reload", "write memory", "system-view"])
def test_write_commands_are_refused(cmd):
    conn = LabConnection(_dev("edge-rtr-01"), LAB)
    with pytest.raises(PermissionError):
        conn.send(cmd)


def test_overlay_wins_and_falls_back():
    conn = LabConnection(_dev("edge-rtr-01"), LAB, POST)
    assert "Idle (Admin)" in conn.send("show ip bgp summary")  # from overlay
    assert "C8300" in conn.send("show version")  # falls back to base lab
