from pathlib import Path

import pytest

from netops import intent as intent_mod

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def lab():
    return intent_mod.load(ROOT / "intent" / "lab.yml")


def healthy_state(lab):
    """Build FRR-9-style JSON for a fully converged network, from the intent."""
    exp = intent_mod.expected_state(lab)
    plan = intent_mod.interfaces(lab)
    rid = {n: str(r.loopback.ip) for n, r in lab.routers.items()}
    out = {}
    for name, e in exp.items():
        neighbors = {}
        for i in plan[name]:
            neighbors.setdefault(rid[i.peer], []).append({
                "nbrPriority": 1, "nbrState": "Full/-", "converged": "Full", "role": "DROther",
                "ifaceAddress": str(i.peer_address.ip), "ifaceName": f"{i.name}:{i.address.ip}",
            })
        routes = {p: [{"prefix": p, "protocol": "ospf", "selected": True, "installed": True}]
                  for p in e["routes"]}
        out[name] = {"ospf": {"neighbors": neighbors}, "routes": routes}
    return out


@pytest.fixture
def healthy(lab):
    return healthy_state(lab)
