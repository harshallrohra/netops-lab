import pytest
import yaml

from netops import intent as intent_mod
from netops.intent import IntentError


def make(**overrides):
    base = {
        "lab": "t", "image": "frr",
        "routers": {"r1": {"loopback": "10.255.0.1/32"}, "r2": {"loopback": "10.255.0.2/32"}},
        "links": [{"a": "r1:eth1", "b": "r2:eth1", "subnet": "10.0.12.0/30"}],
    }
    base.update(overrides)
    return base


def load_dict(tmp_path, data):
    p = tmp_path / "i.yml"
    p.write_text(yaml.safe_dump(data))
    return intent_mod.load(p)


def test_repo_intent_is_valid(lab):
    assert set(lab.routers) == {"r1", "r2", "r3", "r4"}
    assert len(lab.links) == 5


def test_addresses_split_between_sides(lab):
    plan = intent_mod.interfaces(lab)
    r1_eth1 = next(i for i in plan["r1"] if i.name == "eth1")
    assert str(r1_eth1.address) == "10.0.12.1/30"
    assert str(r1_eth1.peer_address) == "10.0.12.2/30" and r1_eth1.peer == "r2"


def test_expected_state_from_topology(lab):
    exp = intent_mod.expected_state(lab)
    assert exp["r1"]["neighbors"] == ["10.255.0.2", "10.255.0.3", "10.255.0.4"]
    assert exp["r2"]["neighbors"] == ["10.255.0.1", "10.255.0.3"]
    assert "10.255.0.1/32" not in exp["r1"]["routes"] and len(exp["r1"]["routes"]) == 3


@pytest.mark.parametrize("bad,msg", [
    ({"links": [{"a": "r1:eth1", "b": "r9:eth1", "subnet": "10.0.12.0/30"}]}, "unknown router"),
    ({"links": [{"a": "r1:eth1", "b": "r2:eth1", "subnet": "10.0.12.0/30"},
                {"a": "r1:eth1", "b": "r2:eth2", "subnet": "10.0.13.0/30"}]}, "already used"),
    ({"links": [{"a": "r1:eth1", "b": "r2:eth1", "subnet": "10.0.12.0/30"},
                {"a": "r1:eth2", "b": "r2:eth2", "subnet": "10.0.12.0/31"}]}, "overlaps"),
    ({"routers": {"r1": {"loopback": "10.0.12.1/32"}, "r2": {"loopback": "10.255.0.2/32"}}}, "overlaps"),
    ({"links": [{"a": "r1:eth1", "b": "r1:eth2", "subnet": "10.0.12.0/30"}]}, "linked to itself"),
])
def test_design_errors_are_caught(tmp_path, bad, msg):
    with pytest.raises(IntentError, match=msg):
        load_dict(tmp_path, make(**bad))


@pytest.mark.parametrize("bad", [
    {"links": [{"a": "r1:eth1", "b": "r2:eth1", "subnet": "10.0.12.0/24"}]},
    {"routers": {"r1": {"loopback": "10.255.0.1/24"}, "r2": {"loopback": "10.255.0.2/32"}}},
    {"links": [{"a": "r1eth1", "b": "r2:eth1", "subnet": "10.0.12.0/30"}]},
])
def test_schema_errors(tmp_path, bad):
    with pytest.raises(ValueError):
        load_dict(tmp_path, make(**bad))


def test_slash31_uses_both_addresses(tmp_path):
    it = load_dict(tmp_path, make(links=[{"a": "r1:eth1", "b": "r2:eth1", "subnet": "10.0.12.0/31"}]))
    a, b = it.links[0].addresses()
    assert (str(a), str(b)) == ("10.0.12.0/31", "10.0.12.1/31")
