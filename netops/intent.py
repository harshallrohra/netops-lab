"""Load the intended design and catch design mistakes before anything is deployed."""
from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel, field_validator


class IntentError(ValueError):
    """The intent file describes a network that cannot work."""


class Router(BaseModel):
    loopback: ipaddress.IPv4Interface

    @field_validator("loopback")
    @classmethod
    def host_route(cls, v: ipaddress.IPv4Interface) -> ipaddress.IPv4Interface:
        if v.network.prefixlen != 32:
            raise ValueError("loopback must be a /32")
        return v


class Link(BaseModel):
    a: str
    b: str
    subnet: ipaddress.IPv4Network

    @field_validator("a", "b")
    @classmethod
    def endpoint_format(cls, v: str) -> str:
        if v.count(":") != 1 or not all(v.split(":")):
            raise ValueError(f"endpoint {v!r} must look like 'router:iface'")
        return v

    @field_validator("subnet")
    @classmethod
    def p2p_size(cls, v: ipaddress.IPv4Network) -> ipaddress.IPv4Network:
        if v.prefixlen not in (30, 31):
            raise ValueError(f"{v} is not a point-to-point subnet (/30 or /31)")
        return v

    def endpoints(self) -> list[tuple[str, str]]:
        return [tuple(e.split(":")) for e in (self.a, self.b)]  # type: ignore[misc]

    def addresses(self) -> list[ipaddress.IPv4Interface]:
        """First usable address goes to side a, second to side b."""
        hosts = list(self.subnet.hosts()) if self.subnet.prefixlen == 30 else list(self.subnet)
        return [ipaddress.IPv4Interface(f"{h}/{self.subnet.prefixlen}") for h in hosts[:2]]


class Intent(BaseModel):
    lab: str
    image: str
    ospf_area: int = 0
    routers: dict[str, Router]
    links: list[Link]


@dataclass(frozen=True)
class Interface:
    name: str
    address: ipaddress.IPv4Interface
    peer: str          # neighbour router name
    peer_address: ipaddress.IPv4Interface


def load(path: str | Path) -> Intent:
    data = yaml.safe_load(Path(path).read_text())
    intent = Intent.model_validate(data)
    check(intent)
    return intent


def check(intent: Intent) -> None:
    """Cross-object checks a schema cannot express. Raises IntentError listing every problem."""
    problems: list[str] = []
    used: dict[tuple[str, str], int] = {}
    pairs: set[frozenset[str]] = set()
    nets: list[tuple[ipaddress.IPv4Network, str]] = [
        (r.loopback.network, f"loopback of {n}") for n, r in intent.routers.items()
    ]
    for i, link in enumerate(intent.links):
        (ra, ia), (rb, ib) = link.endpoints()
        for r in (ra, rb):
            if r not in intent.routers:
                problems.append(f"link {i}: unknown router {r!r}")
        if ra == rb:
            problems.append(f"link {i}: {ra} is linked to itself")
        for key in ((ra, ia), (rb, ib)):
            if key in used:
                problems.append(f"link {i}: {key[0]}:{key[1]} already used by link {used[key]}")
            used[key] = i
        if frozenset((ra, rb)) in pairs:
            # Allowed, but worth knowing: parallel links change the expected neighbour count.
            pass
        pairs.add(frozenset((ra, rb)))
        nets.append((link.subnet, f"link {i} ({link.a} - {link.b})"))
    for x in range(len(nets)):
        for y in range(x + 1, len(nets)):
            if nets[x][0].overlaps(nets[y][0]):
                problems.append(f"{nets[x][1]} {nets[x][0]} overlaps {nets[y][1]} {nets[y][0]}")
    if problems:
        raise IntentError("; ".join(problems))


def interfaces(intent: Intent) -> dict[str, list[Interface]]:
    """Per-router interface plan derived from the links."""
    out: dict[str, list[Interface]] = {r: [] for r in intent.routers}
    for link in intent.links:
        (ra, ia), (rb, ib) = link.endpoints()
        aa, ab = link.addresses()
        out[ra].append(Interface(ia, aa, rb, ab))
        out[rb].append(Interface(ib, ab, ra, aa))
    for ifaces in out.values():
        ifaces.sort(key=lambda i: i.name)
    return out


def expected_state(intent: Intent) -> dict[str, dict]:
    """What a healthy network looks like, per router: OSPF neighbours (by router-id) and loopback routes."""
    plan = interfaces(intent)
    rid = {n: str(r.loopback.ip) for n, r in intent.routers.items()}
    state = {}
    for name in intent.routers:
        state[name] = {
            "router_id": rid[name],
            "neighbors": sorted({rid[i.peer] for i in plan[name]}),
            "routes": sorted(str(r.loopback.network) for n, r in intent.routers.items() if n != name),
        }
    return state
