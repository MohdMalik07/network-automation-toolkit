import pytest

from netauto.backup import normalize
from netauto.compliance import Rule, evaluate, load_rules, score, sections
from netauto.platforms import get_platform

from .conftest import RULES, lab_text

CONFIGS = {
    "edge-rtr-01": ("cisco_xe", "show_running_config.txt"),
    "edge-rtr-02": ("cisco_xe", "show_running_config.txt"),
    "dc-leaf-01": ("cisco_nxos", "show_running_config.txt"),
    "campus-agg-01": ("huawei", "display_current_configuration.txt"),
    "fw-perim-01": ("fortinet", "show.txt"),
}


def _findings(device):
    platform, fname = CONFIGS[device]
    cfg = normalize(lab_text(device, fname), get_platform(platform), mask_secrets=False)
    return {f.rule.id: f for f in evaluate(device, platform, cfg, load_rules(RULES))}


def test_rules_file_is_valid_and_covers_every_platform():
    rules = load_rules(RULES)
    platforms = {p for r in rules for p in r.platforms}
    assert platforms == {"cisco_xe", "cisco_nxos", "huawei", "fortinet"}


def test_hardened_router_passes_everything():
    f = _findings("edge-rtr-01")
    assert all(x.passed for x in f.values()), [x.detail for x in f.values() if not x.passed]
    assert score(list(f.values())) == 100


@pytest.mark.parametrize(
    "rule_id, evidence",
    [
        ("XE-MGMT-01", "line vty 0 4"),
        ("XE-MGMT-03", "value 60 > max 15"),
        ("XE-SNMP-01", "snmp-server community public RO"),
        ("XE-MGMT-04", "ip http server"),
        ("XE-NTP-01", "missing: /^ntp authenticate/"),
    ],
)
def test_weak_router_failures_have_evidence(rule_id, evidence):
    f = _findings("edge-rtr-02")[rule_id]
    assert not f.passed
    assert evidence in f.detail


def test_huawei_idle_timeout_threshold():
    f = _findings("campus-agg-01")
    assert not f["HW-MGMT-02"].passed
    assert "value 30 > max 15" in f["HW-MGMT-02"].detail
    assert f["HW-SNMP-01"].passed


def test_fortinet_nested_interface_section():
    f = _findings("fw-perim-01")
    assert not f["FG-MGMT-01"].passed
    assert "http telnet" in f["FG-MGMT-01"].detail
    assert f["FG-MGMT-02"].passed and f["FG-MGMT-03"].passed


def test_nxos_clean():
    assert all(x.passed for x in _findings("dc-leaf-01").values())


def test_sections_split_by_indentation():
    cfg = "line con 0\n exec-timeout 5 0\nline vty 0 4\n transport input ssh\nline vty 5 15\n transport input all\n!"
    blocks = sections(cfg, r"^line vty")
    assert [b[0] for b in blocks] == ["line vty 0 4", "line vty 5 15"]
    assert blocks[1] == ["line vty 5 15", " transport input all"]


def test_missing_section_fails_rule():
    rule = Rule(id="T1", title="t", severity="low", platforms=["cisco_xe"], parent="^line vty", require=["x"])
    [f] = evaluate("r", "cisco_xe", "hostname r\n", [rule])
    assert not f.passed and "no section" in f.detail


def test_rule_validation(tmp_path):
    bad = tmp_path / "r.yml"
    bad.write_text("rules:\n  - {id: A, title: t, severity: urgent, platforms: [cisco_xe], require: [x]}\n")
    with pytest.raises(ValueError, match="severity"):
        load_rules(bad)
    bad.write_text("rules:\n  - {id: A, title: t, severity: low, platforms: [cisco_xe]}\n")
    with pytest.raises(ValueError, match="no require"):
        load_rules(bad)


def test_score_is_severity_weighted():
    crit = Rule(id="C", title="c", severity="critical", platforms=["x"], require=["a"])
    low = Rule(id="L", title="l", severity="low", platforms=["x"], require=["a"])
    from netauto.compliance import Finding

    assert score([Finding("d", crit, True), Finding("d", low, False)]) == round(100 * 10 / 11)
    assert score([Finding("d", crit, False), Finding("d", low, True)]) == round(100 * 1 / 11)
