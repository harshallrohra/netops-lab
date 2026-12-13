"""Runs the real Nornir path (inventory, threaded runner, connection plugin) with a fake transport."""
from nornir.core.plugins.connections import ConnectionPluginRegister

from netops import checks, intent as intent_mod
from netops.nornir_plugins import build_nornir, collect_all

FAKE = "fake_vtysh"
STATE = {}


class FakeVtysh:
    def open(self, hostname, username, password, port, platform, extras=None, configuration=None):
        self.router = hostname.rsplit("-", 1)[-1]
        self.connection = self

    def run_json(self, command):
        data = STATE[self.router]
        if data is None:
            raise RuntimeError("container not running")
        return data["ospf"] if "ospf" in command else data["routes"]

    def close(self):
        pass


ConnectionPluginRegister.register(FAKE, FakeVtysh)


def test_collect_and_evaluate_end_to_end(lab, healthy):
    STATE.clear(); STATE.update(healthy)
    nr = build_nornir(lab, connection=FAKE)
    assert checks.evaluate(intent_mod.expected_state(lab), collect_all(nr, connection=FAKE)) == []


def test_one_dead_router_does_not_stop_the_others(lab, healthy):
    STATE.clear(); STATE.update(healthy); STATE["r3"] = None
    nr = build_nornir(lab, connection=FAKE)
    collected = collect_all(nr, connection=FAKE)
    assert "error" in collected["r3"] and "container not running" in collected["r3"]["error"]
    assert "ospf" in collected["r1"]


def test_router_that_failed_once_is_retried(lab, healthy):
    """Regression: Nornir skips previously failed hosts unless the failure list is reset."""
    STATE.clear(); STATE.update(healthy); STATE["r2"] = None
    nr = build_nornir(lab, connection=FAKE)
    assert "error" in collect_all(nr, connection=FAKE)["r2"]
    STATE["r2"] = healthy["r2"]  # FRR finished starting
    assert checks.evaluate(intent_mod.expected_state(lab), collect_all(nr, connection=FAKE)) == []
