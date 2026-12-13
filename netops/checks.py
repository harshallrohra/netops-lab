"""Compare live router state (FRR JSON output) with the expected state. Pure functions, no I/O."""
from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Finding:
    router: str
    check: str        # "ospf_neighbor" | "route" | "collect"
    item: str         # neighbour router-id or prefix
    expected: str
    actual: str

    def to_dict(self) -> dict:
        return asdict(self)


def _neighbor_state(entries: list[dict]) -> str:
    """FRR has used 'state', 'nbrState' and 'converged' across versions; take the first present."""
    for e in entries:
        for key in ("nbrState", "state", "converged"):
            if key in e:
                return str(e[key]).split("/")[0]
    return "unknown"


def check_ospf_neighbors(router: str, expected: list[str], ospf_json: dict) -> list[Finding]:
    live = ospf_json.get("neighbors", {})
    findings = []
    for rid in expected:
        if rid not in live:
            findings.append(Finding(router, "ospf_neighbor", rid, "Full", "missing"))
        else:
            state = _neighbor_state(live[rid])
            if state != "Full":
                findings.append(Finding(router, "ospf_neighbor", rid, "Full", state))
    for rid in sorted(set(live) - set(expected)):
        findings.append(Finding(router, "ospf_neighbor", rid, "absent", "unexpected neighbour"))
    return findings


def check_routes(router: str, expected: list[str], route_json: dict) -> list[Finding]:
    findings = []
    for prefix in expected:
        entries = route_json.get(prefix, [])
        best = [e for e in entries if e.get("selected")]
        if not best:
            findings.append(Finding(router, "route", prefix, "ospf", "missing"))
        elif best[0].get("protocol") != "ospf":
            findings.append(Finding(router, "route", prefix, "ospf", str(best[0].get("protocol"))))
    return findings


def evaluate(expected: dict[str, dict], collected: dict[str, dict]) -> list[Finding]:
    """expected: from intent.expected_state(); collected: router -> {'ospf': {...}, 'routes': {...}} or {'error': str}."""
    findings: list[Finding] = []
    for router, exp in expected.items():
        data = collected.get(router)
        if data is None or "error" in data:
            findings.append(Finding(router, "collect", "-", "reachable",
                                    (data or {}).get("error", "no data")))
            continue
        findings += check_ospf_neighbors(router, exp["neighbors"], data["ospf"])
        findings += check_routes(router, exp["routes"], data["routes"])
    return findings
