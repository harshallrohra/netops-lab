import copy

from netops import checks, intent as intent_mod


def test_healthy_network_has_no_findings(lab, healthy):
    assert checks.evaluate(intent_mod.expected_state(lab), healthy) == []


def test_link_down_is_reported_on_both_sides(lab, healthy):
    state = copy.deepcopy(healthy)
    del state["r1"]["ospf"]["neighbors"]["10.255.0.2"]
    del state["r2"]["ospf"]["neighbors"]["10.255.0.1"]
    f = checks.evaluate(intent_mod.expected_state(lab), state)
    assert {(x.router, x.item, x.actual) for x in f} == {("r1", "10.255.0.2", "missing"),
                                                         ("r2", "10.255.0.1", "missing")}


def test_stuck_adjacency_state(lab, healthy):
    state = copy.deepcopy(healthy)
    state["r3"]["ospf"]["neighbors"]["10.255.0.4"][0]["nbrState"] = "ExStart/-"
    f = checks.evaluate(intent_mod.expected_state(lab), state)
    assert [(x.router, x.actual) for x in f] == [("r3", "ExStart")]


def test_older_frr_state_key_is_understood():
    live = {"neighbors": {"1.1.1.1": [{"state": "Full/DR"}]}}
    assert checks.check_ospf_neighbors("r1", ["1.1.1.1"], live) == []


def test_unexpected_neighbor_and_wrong_protocol(lab, healthy):
    state = copy.deepcopy(healthy)
    state["r4"]["ospf"]["neighbors"]["10.9.9.9"] = [{"nbrState": "Full/-"}]
    state["r4"]["routes"]["10.255.0.2/32"][0]["protocol"] = "static"
    f = {(x.check, x.item, x.actual) for x in checks.evaluate(intent_mod.expected_state(lab), state)}
    assert ("ospf_neighbor", "10.9.9.9", "unexpected neighbour") in f
    assert ("route", "10.255.0.2/32", "static") in f


def test_unreachable_router(lab, healthy):
    state = copy.deepcopy(healthy)
    state["r2"] = {"error": "container not running"}
    f = checks.evaluate(intent_mod.expected_state(lab), state)
    assert [(x.router, x.check) for x in f] == [("r2", "collect")]
