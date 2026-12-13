"""Nornir glue: an inventory built from the intent and a connection plugin that talks to
FRR inside containerlab containers with `docker exec ... vtysh` (FRR images ship no SSH server)."""
from __future__ import annotations

import json
import subprocess
from typing import Any, Optional

from nornir.core import Nornir
from nornir.core.configuration import Config
from nornir.core.inventory import ConnectionOptions, Defaults, Groups, Host, Hosts, Inventory
from nornir.core.plugins.connections import ConnectionPluginRegister
from nornir.core.task import Result, Task
from nornir.plugins.runners import ThreadedRunner

from .intent import Intent

CONNECTION = "docker_vtysh"


class DockerVtysh:
    """Runs vtysh commands in the container `clab-<lab>-<router>` and returns parsed JSON."""

    def open(self, hostname: Optional[str], username: Optional[str], password: Optional[str],
             port: Optional[int], platform: Optional[str], extras: Optional[dict[str, Any]] = None,
             configuration: Optional[Config] = None) -> None:
        self.container = hostname
        self.timeout = (extras or {}).get("timeout", 15)
        self.connection = self

    def run_json(self, command: str) -> dict:
        proc = subprocess.run(["docker", "exec", self.container, "vtysh", "-c", command],
                              capture_output=True, text=True, timeout=self.timeout)
        if proc.returncode != 0:
            raise RuntimeError(f"{self.container}: '{command}' failed: {proc.stderr.strip()}")
        return json.loads(proc.stdout or "{}")

    def close(self) -> None:
        pass


ConnectionPluginRegister.register(CONNECTION, DockerVtysh)


def build_nornir(intent: Intent, workers: int = 10, connection: str = CONNECTION) -> Nornir:
    hosts = Hosts({
        name: Host(name=name, hostname=f"clab-{intent.lab}-{name}", platform="frr",
                   connection_options={connection: ConnectionOptions(extras={"timeout": 15})})
        for name in intent.routers
    })
    inv = Inventory(hosts=hosts, groups=Groups(), defaults=Defaults())
    return Nornir(inventory=inv, runner=ThreadedRunner(num_workers=workers), config=Config())


def collect_state(task: Task, connection: str = CONNECTION) -> Result:
    conn = task.host.get_connection(connection, task.nornir.config)
    data = {"ospf": conn.run_json("show ip ospf neighbor json"),
            "routes": conn.run_json("show ip route json")}
    return Result(host=task.host, result=data)


def collect_all(nr: Nornir, connection: str = CONNECTION) -> dict[str, dict]:
    """Collect from every router in parallel; a failing router becomes {'error': ...} instead of aborting.

    Nornir remembers failed hosts between runs and skips them by default. When we retry while the
    network converges, a router that failed once (e.g. FRR still starting) must be asked again.
    """
    nr.data.reset_failed_hosts()
    results = nr.run(task=collect_state, connection=connection, on_failed=True)
    out: dict[str, dict] = {}
    for host, multi in results.items():
        if multi.failed:
            out[host] = {"error": str(multi[0].exception or multi[0].result).splitlines()[-1]}
        else:
            out[host] = multi[0].result
    nr.close_connections()
    return out
