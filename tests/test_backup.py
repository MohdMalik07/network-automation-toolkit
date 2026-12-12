from netauto.backup import compare, normalize, previous_run
from netauto.platforms import get_platform

from .conftest import lab_text


def test_volatile_lines_removed_so_reruns_do_not_drift():
    cfg = lab_text("edge-rtr-01", "show_running_config.txt")
    out = normalize(cfg, get_platform("cisco_xe"))
    assert "Last configuration change" not in out
    assert "Current configuration :" not in out
    assert "ntp clock-period" not in out
    assert "hostname edge-rtr-01" in out


def test_secrets_masked_for_every_platform():
    cases = {
        "edge-rtr-01": ("cisco_xe", "show_running_config.txt"),
        "dc-leaf-01": ("cisco_nxos", "show_running_config.txt"),
        "campus-agg-01": ("huawei", "display_current_configuration.txt"),
        "fw-perim-01": ("fortinet", "show.txt"),
    }
    for device, (platform, fname) in cases.items():
        out = normalize(lab_text(device, fname), get_platform(platform))
        assert "LABONLY" not in out and "NOTAREAL" not in out, device
        assert "<removed>" in out, device


def test_no_mask_keeps_secrets():
    out = normalize(lab_text("edge-rtr-01", "show_running_config.txt"), get_platform("cisco_xe"), mask_secrets=False)
    assert "LABONLY" in out


def test_fortinet_resalted_enc_values_do_not_cause_drift():
    p = get_platform("fortinet")
    a = normalize("config system admin\n    set password ENC AAAA\nend\n", p)
    b = normalize("config system admin\n    set password ENC BBBB\nend\n", p)
    assert a == b


def test_compare_new_unchanged_changed(tmp_path):
    prev = tmp_path / "r1.cfg"
    assert compare("r1", None, "a\n").status == "new"
    prev.write_text("a\nb\n")
    assert compare("r1", prev, "a\nb\n").status == "unchanged"
    d = compare("r1", prev, "a\nc\n")
    assert (d.status, d.added, d.removed) == ("changed", 1, 1)
    assert "+c" in d.diff and "-b" in d.diff


def test_previous_run_picks_latest_older_folder(tmp_path):
    for name in ["2026-12-01_0800", "2026-12-05_0800", "2026-12-09_0800"]:
        (tmp_path / name).mkdir()
    assert previous_run(tmp_path, "2026-12-09_0800").name == "2026-12-05_0800"
    assert previous_run(tmp_path, "2026-12-01_0800") is None
