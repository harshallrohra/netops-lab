# netops-lab

Intent-driven configuration and validation for a small routed network.

You describe the network you want in one YAML file. `netops` checks the design for mistakes,
generates the router configs and the lab topology from it, deploys four FRR routers with
[containerlab](https://containerlab.dev), and then checks the running network against the same
file: every OSPF adjacency up, every loopback reachable. If something drifts, it says exactly
which router and which neighbour.

CI does the whole loop on every push: it builds the real lab on a GitHub Actions runner, validates
it, takes a link down on purpose, checks that the failure is reported correctly, and checks that
the network recovers.

## Topology

```
        10.0.12.0/30
   r1 ---------------- r2
   |  \                 |
   |   \ 10.0.13.0/30   | 10.0.23.0/30
   |    \               |
   r4 ---------------- r3
        10.0.34.0/30
   (r4-r1: 10.0.14.0/30)
```

OSPF area 0 on every link (point-to-point network type), loopbacks `10.255.0.N/32` as router IDs.

## How it works

```
intent/lab.yml ──> netops check-intent   design checks: overlapping subnets, reused interfaces,
      │                                  unknown routers, non point-to-point subnets
      ├──────────> netops render         FRR configs (Jinja2) + containerlab topology
      │                                    └─> containerlab deploy
      └──────────> netops validate       expected state derived from the intent
                                           vs. live state collected with Nornir
                                           (show ip ospf neighbor json, show ip route json)
```

- **One source of truth.** Configs, topology and the expected state all come from `intent/lab.yml`,
  so they cannot disagree with each other.
- **Nornir with a custom connection plugin.** FRR containers have no SSH server, so
  `netops/nornir_plugins.py` adds a `docker_vtysh` connection that runs `vtysh` through
  `docker exec`. Nornir's threaded runner collects from all routers in parallel, and a router that
  fails to answer is reported as a finding instead of stopping the run.
- **Checks are pure functions.** `netops/checks.py` only compares dictionaries, so it is unit-tested
  without Docker. FRR has renamed the neighbour-state field between versions (`state`,
  `nbrState`); the parser accepts either.
- **Convergence-aware.** `validate --wait N` retries until the network matches or the time runs out,
  because OSPF needs a few seconds after deployment.

## Run it

Needs Linux with Docker and containerlab (on macOS, run it inside a Linux VM or devcontainer).

```bash
pip install -e .[dev]
pytest -q                                   # unit tests, no Docker needed
netops check-intent
netops render                               # writes build/
sudo containerlab deploy -t build/topology.clab.yml
netops validate --wait 120                  # PASS / table of findings + build/report.json
sudo containerlab destroy -t build/topology.clab.yml --cleanup
```

Example of a failure (r1–r2 link down):

```
ROUTER CHECK          ITEM             EXPECTED   ACTUAL
r1     ospf_neighbor  10.255.0.2       Full       missing
r2     ospf_neighbor  10.255.0.1       Full       missing
```

## Status and roadmap

Working now (v0.1): design checks, config and topology generation, live validation of OSPF
adjacencies and loopback routes, CI that deploys and tests the real lab including a failure case.

Next:
1. NetBox as the source of truth instead of the YAML file (same `Intent` model, new loader).
2. eBGP between two ASes and BGP session checks.
3. Drift remediation: push the intended config back with `vtysh` and re-validate.
4. A NetBox plugin page showing per-device compliance.

## License

MIT. Uses [FRRouting](https://frrouting.org), [containerlab](https://containerlab.dev) and
[Nornir](https://github.com/nornir-automation/nornir) (each under its own license; none of their
code is copied here).
