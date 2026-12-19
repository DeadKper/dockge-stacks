#!/usr/bin/env python3
"""Generate exitnodes/compose.yaml from /opt/wireguard/TS-CC-XX-NNN.conf files.

CC = country code (lowercased to the service name), XX-NNN = arbitrary index
suffix kept verbatim. Fails hard if .env lacks TS_EXIT_AUTHKEY or no confs
match. Deterministic: same inputs -> byte-identical output.
"""
import re
import sys
from pathlib import Path

WIREGUARD_DIR = Path("/opt/wireguard")
STACK_DIR = Path(__file__).resolve().parent
ENV_FILE = Path("/opt/stacks/.env")
CONF_RE = re.compile(r"^TS-(?P<cc>[A-Za-z]{2})-(?P<idx>.+)\.conf$")


def fail(msg: str) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def load_env_keys() -> set[str]:
    try:
        text = ENV_FILE.read_text()
    except FileNotFoundError:
        fail(f"{ENV_FILE} missing - run /opt/stacks/compose.sh once first")
        raise AssertionError("unreachable")
    lines = text.splitlines()
    return {
        k for line in lines
        if (k := line.split("=", 1)[0].strip()) and not line.lstrip().startswith("#")
    }


def collect_confs() -> list[tuple[str, str, Path]]:
    if not WIREGUARD_DIR.is_dir():
        fail(f"{WIREGUARD_DIR} does not exist - mount/restore the Proton confs first")
    pairs = []
    for conf in sorted(WIREGUARD_DIR.glob("TS-*.conf")):
        m = CONF_RE.match(conf.name)
        if m is None:
            fail(f"{conf.name} does not match TS-CC-XX-NNN.conf")
            raise AssertionError("unreachable")
        assert m is not None
        pairs.append((m["cc"].lower(), m["idx"], conf))
    if not pairs:
        fail(f"no TS-*.conf files in {WIREGUARD_DIR}")
    return pairs


def gluetun(conf: Path) -> dict:
    return {
        "image": "qmcgaw/gluetun:latest",
        "restart": "unless-stopped",
        "cap_add": ["NET_ADMIN"],
        "devices": ["/dev/net/tun"],
        "configs": [{"source": "post-rules", "target": "/iptables/post-rules.txt"}],
        "environment": {
            "VPN_SERVICE_PROVIDER": "custom",
            "VPN_TYPE": "wireguard",
            "FIREWALL_INPUT_PORTS": 41641,
            "FIREWALL_OUTBOUND_SUBNETS": "100.64.0.0/10",
        },
        "volumes": [f"{conf}:/gluetun/wireguard/wg0.conf:ro"],
        "sysctls": {
            "net.ipv4.conf.all.src_valid_mark": "1",
            "net.ipv4.tcp_mtu_probing": "1",
        },
    }


def ts(name: str, first_gluetun: str) -> dict:
    d = {
        "image": "tailscale/tailscale:latest",
        "restart": "unless-stopped",
        "network_mode": f"service:{first_gluetun}",
        "depends_on": [first_gluetun],
        "cap_add": ["NET_ADMIN", "NET_RAW"],
        "devices": ["/dev/net/tun"],
        "env_file": ["/opt/stacks/.env"],
        "environment": {
            "TS_AUTHKEY": "${TS_EXIT_AUTHKEY:-}",
            "TS_HOSTNAME": name,
            "TS_EXTRA_ARGS": "--advertise-exit-node",
            "TS_STATE_DIR": "/var/lib/tailscale",
            "TS_USERSPACE": "false",
            "PORT": "41641",
        },
        "volumes": [f"/srv/tailscale/{name}:/var/lib/tailscale"],
    }
    return d


def route_fix(first_gluetun: str) -> dict:
    script = """# Enforce the winning routing setup (learned live 2026-12-19):
# 1. tailnet traffic -> tailscaled's per-peer table 52 at priority 50,
#    ABOVE tailscaled's own rule 99 -> table 199, whose only route is
#    'via docker gw dev eth0' (poison: reply packets die on the host).
#    Table 52 has the real 'dev tailscale0' peer routes.
# 2. tailscaled keeps re-adding its bad 199 rule on restart, so delete
#    it each pass. Also keep the fwmark rule for tailscaled underlay.
while true; do
  ip rule show | grep -q 'to 100.64.0.0/10 lookup 52' || ip rule add to 100.64.0.0/10 lookup 52 priority 50
  ip rule del to 100.64.0.0/10 lookup 199 priority 99 2>/dev/null || true
  ip rule show | grep -q 'fwmark 0x80000.*lookup main' || ip rule add fwmark 0x80000/0xff0000 lookup main priority 99
  sleep 10
done"""
    return {
        "image": "alpine:3.21",
        "cap_add": ["NET_ADMIN"],
        "network_mode": f"service:{first_gluetun}",
        "restart": "unless-stopped",
        "depends_on": [first_gluetun],
        "command": ["sh", "-c", script],
    }


def build(confs: list[tuple[str, str, Path]]) -> dict:
    services: dict = {}
    first_gluetun = ""
    for cc, idx, conf in confs:
        g = f"gluetun-{cc}{idx}"
        t = f"ts-{cc}{idx}"
        if not first_gluetun:
            first_gluetun = g
            services["ts-route-fix"] = route_fix(g)
        services[g] = gluetun(conf)
        services[t] = ts(f"exit-{cc}{idx}", g)
    return {
        "services": services,
        "configs": {"post-rules": {"file": "post-rules.txt"}},
    }


def main() -> None:
    keys = load_env_keys()
    if "TS_EXIT_AUTHKEY" not in keys:
        fail("TS_EXIT_AUTHKEY not set in /opt/stacks/.env")
    confs = collect_confs()
    confs.sort(key=lambda p: (p[0], p[1]))
    doc = build(confs)
    import yaml
    if yaml is None:
        fail("python3-yaml missing - apt install python3-yaml")
    out = STACK_DIR / "compose.yaml"
    banner = "# GENERATED by gen.py - edit confs in /opt/wireguard, not this file.\n"
    out.write_text(banner + yaml.safe_dump(doc, sort_keys=False, default_flow_style=False, width=120))
    print(f"wrote {out} ({len(confs)} exit nodes: "
          + ", ".join(f"{cc}{idx}" for cc, idx, _ in confs) + ")")


if __name__ == "__main__":
    main()
