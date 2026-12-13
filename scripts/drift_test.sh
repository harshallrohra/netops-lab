#!/usr/bin/env bash
# Takes down r2's link to r1 inside the running lab and expects `netops validate` to fail
# with exactly the right findings. Then restores the link and expects a pass again.
set -uo pipefail

docker exec clab-netops-r2 ip link set eth1 down
netops validate --wait 60 --interval 5 --report build/report-drift.json && {
  echo "ERROR: validation passed with r1-r2 link down"; exit 1; }

python3 - <<'PY'
import json, sys
r = json.load(open("build/report-drift.json"))
got = {(f["router"], f["check"], f["item"]) for f in r["findings"]}
want = {("r1", "ospf_neighbor", "10.255.0.2"), ("r2", "ospf_neighbor", "10.255.0.1")}
missing = want - got
print("findings:", sorted(got))
sys.exit(f"expected findings not reported: {missing}" if missing else 0)
PY
status=$?
[ $status -ne 0 ] && exit $status

docker exec clab-netops-r2 ip link set eth1 up
netops validate --wait 120 --report build/report-recovered.json
