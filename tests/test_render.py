import yaml

from netops import render


def test_router_config_has_addresses_and_ospf(lab):
    cfg = render.router_config(lab, "r1")
    assert "hostname r1" in cfg
    assert " ip address 10.255.0.1/32" in cfg
    assert "interface eth3\n description to r3\n ip address 10.0.13.1/30" in cfg
    assert "ospf router-id 10.255.0.1" in cfg
    assert cfg.count("ip ospf network point-to-point") == 3


def test_render_all_writes_everything(lab, tmp_path):
    written = render.render_all(lab, tmp_path)
    assert len(written) == 4 * 3 + 1
    topo = yaml.safe_load((tmp_path / "topology.clab.yml").read_text())
    assert topo["name"] == "netops"
    assert topo["topology"]["links"][0] == {"endpoints": ["r1:eth1", "r2:eth1"]}
    assert "r1/frr.conf:/etc/frr/frr.conf" in topo["topology"]["nodes"]["r1"]["binds"]
    assert "ospfd=yes" in (tmp_path / "r2" / "daemons").read_text()
