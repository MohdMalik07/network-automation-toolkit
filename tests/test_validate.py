from netauto.validate import compare_state


def _snap(interfaces=None, bgp=None):
    return {"device": "r1", "interfaces": interfaces or {}, "bgp": bgp or {}}


def peer(state="Established", pfx=100):
    return {"asn": 65000, "state": state, "prefixes": pfx}


def test_interface_going_down_is_regression():
    [c] = compare_state(_snap({"Gi1": "up"}), _snap({"Gi1": "down"}))
    assert c.regression


def test_interface_coming_up_is_not_regression():
    [c] = compare_state(_snap({"Gi1": "down"}), _snap({"Gi1": "up"}))
    assert not c.regression


def test_bgp_peer_lost_is_regression():
    [c] = compare_state(_snap(bgp={"192.0.2.1": peer()}), _snap(bgp={"192.0.2.1": peer("Idle", 0)}))
    assert c.regression


def test_bgp_prefix_drop_threshold():
    pre = _snap(bgp={"192.0.2.1": peer(pfx=100)})
    assert compare_state(pre, _snap(bgp={"192.0.2.1": peer(pfx=75)}))[0].regression
    assert not compare_state(pre, _snap(bgp={"192.0.2.1": peer(pfx=90)}))[0].regression


def test_expected_change_is_not_regression():
    [c] = compare_state(
        _snap(bgp={"192.0.2.1": peer()}), _snap(bgp={"192.0.2.1": peer("Idle (Admin)", 0)}), expected={"r1:192.0.2.1"}
    )
    assert c.expected and not c.regression


def test_no_change_no_output():
    s = _snap({"Gi1": "up"}, {"192.0.2.1": peer()})
    assert compare_state(s, s) == []
