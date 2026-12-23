#!/usr/bin/env python3
"""Generate exitnodes/compose.yaml from /opt/wireguard/TS-CC-XX-NNN.conf files.

CC = country code (lowercased to the service name), XX-NNN = arbitrary index
suffix kept verbatim. Fails hard if .env lacks TAILSCALE_EXIT_AUTHKEY or no confs
match. Deterministic: same inputs -> byte-identical output.
"""
import re
import sys
from pathlib import Path

import os as _os
WIREGUARD_DIR = Path(_os.environ.get("WG_DIR", "/opt/wireguard"))
STACK_DIR = Path(__file__).resolve().parent
import os
ENV_FILE = Path(os.environ.get("ENV_FILE", "/opt/stacks/.env"))
CONF_RE = re.compile(r"^TS-(?P<cc>[A-Za-z]{2})(?:-.+)?-(?P<idx>\d+)\.conf$")


def fail(msg: str) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def load_env_keys() -> set[str]:
    try:
        text = ENV_FILE.read_text()
    except FileNotFoundError:
        fail(f"{ENV_FILE} missing - run /opt/stacks/stacks.py (or init.sh) once first")
        raise AssertionError("unreachable")
    lines = text.splitlines()
    return {
        k for line in lines
        if (k := line.split("=", 1)[0].strip()) and not line.lstrip().startswith("#")
    }


def collect_confs() -> list[tuple[str, Path, bool]]:
    if not WIREGUARD_DIR.is_dir():
        fail(f"{WIREGUARD_DIR} does not exist - mount/restore the Proton confs first")
    pairs = []
    for conf in sorted(WIREGUARD_DIR.glob("TS-*.conf")):
        m = CONF_RE.match(conf.name)
        if m is None:
            fail(f"{conf.name} does not match TS-CC[-MIDDLE]-NN.conf (e.g. TS-MX-1.conf, TS-CA-VA-1072.conf)")
            raise AssertionError("unreachable")
        assert m is not None
        cc = m["cc"].lower()
        pairs.append((f"{cc}-{m['idx']}", conf, conf_has_v6(conf)))
    if not pairs:
        fail(f"no TS-*.conf files in {WIREGUARD_DIR}")
    return pairs


def conf_has_v6(conf: Path) -> bool:
    """True if the Proton wg conf hands out an IPv6 tunnel Address."""
    for line in conf.read_text().splitlines():
        k = line.split("=", 1)[0].strip().lower()
        if k == "address" and ":" in line:
            return True
    return False


def conf_address_line(conf: Path) -> str | None:
    """Verbatim Address line (uncommented), for WIREGUARD_ADDRESSES env."""
    for line in conf.read_text().splitlines():
        line = line.strip()
        if line.startswith("Address = "):
            return line[len("Address = "):]
    return None


def conf_v6_endpoint(conf: Path) -> str | None:
    """Active (uncommented) bracketed IPv6 endpoint, if any. gluetun's custom
    provider chokes on bracketed endpoints in wg0.conf (#3316), so gen.py
    lifts it into VPN_ENDPOINT_IP/PORT env instead."""
    for line in conf.read_text().splitlines():
        line = line.strip()
        if line.startswith("Endpoint = [") and "]:" in line:
            host = line[len("Endpoint = ["):line.rindex("]")]  # strips :port
            return host
    return None


def gluetun(conf: Path, v6: bool) -> dict:
    env = {
        "VPN_SERVICE_PROVIDER": "custom",
        "VPN_TYPE": "wireguard",
        "FIREWALL_INPUT_PORTS": "41641",
        "FIREWALL_OUTBOUND_SUBNETS": "100.64.0.0/10",
    }
    if v6:
        env["IPV6"] = "1"
        # resolver runs v4-only by default; AAAA lookups then fail inside the
        # netns and apps fall back to v4 even though the tunnel is dual-stack
        env["DNS_UPSTREAM_IPV6"] = "on"
        env["DNS_PLAIN_IPV6_ADDRESSES"] = "2606:4700:4700::1111,2606:4700:4700::1001"
        ep = conf_v6_endpoint(conf)
        if ep:
            env["VPN_ENDPOINT_IP"] = ep
            env["VPN_ENDPOINT_PORT"] = "51820"
        # gluetun's wg setup skips the conf's v6 Address (tun0 comes up v4-only,
        # no v6 route in the netns); WIREGUARD_ADDRESSES forces both families
        addr = conf_address_line(conf)
        if addr:
            env["WIREGUARD_ADDRESSES"] = addr
    return {
        "image": "qmcgaw/gluetun:latest",
        "restart": "unless-stopped",
        "cap_add": ["NET_ADMIN"],
        "devices": ["/dev/net/tun"],
        "configs": [{"source": "post-rules", "target": "/iptables/post-rules.txt"}],
        "environment": env,
        "volumes": [f"{conf}:/gluetun/wireguard/wg0.conf:ro"],
        "sysctls": {
            "net.ipv4.conf.all.src_valid_mark": "1",
            "net.ipv4.tcp_mtu_probing": "1",
            "net.ipv6.conf.all.forwarding": "1",
            **({"net.ipv6.conf.all.disable_ipv6": "0"} if v6 else {}),
        },
    }


ROUTE_FIX_SH = """#!/bin/sh
# Routing fix learned live 2026-12-19: tailscaled re-adds a bad rule
# (99: to 100.64.0.0/10 lookup 199) whose only route is 'via docker gw dev
# eth0' — reply packets die on the host. Table 52 holds the real
# 'dev tailscale0' peer routes; enforce it at priority 50, delete 199 each
# pass, keep the fwmark underlay rule. Patrol runs in bg so it survives
# tailscaled restarts inside the same container.
( while true; do
    ip rule show | grep -q 'to 100.64.0.0/10 lookup 52' || \
      ip rule add to 100.64.0.0/10 lookup 52 priority 50
    ip rule del to 100.64.0.0/10 lookup 199 priority 99 2>/dev/null || true
    ip rule show | grep -q 'fwmark 0x80000.*lookup main' || \
      ip rule add fwmark 0x80000/0xff0000 lookup main priority 99
    sleep 10
  done ) &
exec containerboot
"""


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
            "TS_AUTHKEY": "${TAILSCALE_EXIT_AUTHKEY:-}",
            "TS_HOSTNAME": name,
            "TS_EXTRA_ARGS": "--advertise-exit-node",
            "TS_STATE_DIR": "/var/lib/tailscale",
            "TS_USERSPACE": "false",
            "PORT": "41641",
        },
        "volumes": [f"/srv/tailscale/{name}:/var/lib/tailscale",
                    f"{STACK_DIR}/route-fix.sh:/route-fix.sh:ro"],
        "entrypoint": ["/bin/sh", "/route-fix.sh"],
    }
    return d


def build(confs: list[tuple[str, Path, bool]]) -> dict:
    services: dict = {}
    for cc, conf, v6 in confs:
        g = f"gluetun-{cc}"
        services[g] = gluetun(conf, v6)
        services[f"ts-{cc}"] = ts(f"exit-{cc}", g)
    # v6 egress requires a v6-capable stack network (gluetun wiki ipv6.md):
    # without enable_ipv6 the netns can't hold v6 addrs at all and gluetun
    # silently leaves the tunnel v4-only
    net = {
        "driver": "bridge",
        "enable_ipv6": True,
        "ipam": {"config": [
            {"subnet": "172.31.200.0/24"},
            {"subnet": "fd00:dead:beef:aa::/64"},
        ]},
    }
    return {
        "services": services,
        "configs": {"post-rules": {"file": "post-rules.txt"}},
        "networks": {"default": net},
    }


def main() -> None:
    keys = load_env_keys()
    if "TAILSCALE_EXIT_AUTHKEY" not in keys:
        fail("TAILSCALE_EXIT_AUTHKEY not set in /opt/stacks/.env")
    confs = collect_confs()
    confs.sort(key=lambda p: p[0])
    v6_nodes = [n for n, _, v in confs if v]
    print("v6-capable exit nodes:", ", ".join(v6_nodes) if v6_nodes else "none")
    doc = build(confs)
    import yaml
    if yaml is None:
        fail("python3-yaml missing - apt install python3-yaml")
    out = STACK_DIR / "compose.yaml"
    banner = "# GENERATED by gen.py - edit confs in /opt/wireguard, not this file.\n"
    out.write_text(banner + yaml.safe_dump(doc, sort_keys=False, default_flow_style=False, width=120))
    print(f"wrote {out} ({len(confs)} exit nodes: "
          + ", ".join(name for name, _, _ in confs) + ")")


if __name__ == "__main__":
    main()
