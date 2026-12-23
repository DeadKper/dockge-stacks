#!/usr/bin/env python3
"""One-shot bootstrap + driver for /opt/stacks: env symlinks, data dirs, generated
secrets, template rendering, then bring stacks up/down via docker compose.

Usage (mirrors docker compose muscle memory):
  stacks up [stack...] [-d] [--recreate]
  stacks down [stack...]
  stacks --status

Safe to re-run: never overwrites existing files or secrets, never touches .env
values that are already set. Shared plumbing lives in lib/.
"""
import argparse
import shutil
import sys
import time
from pathlib import Path

STACKS = Path(__file__).resolve().parent  # resolve(): /usr/local/bin/stacks is a symlink
sys.path.insert(0, str(STACKS))

from lib import dockerx, upprep  # noqa: E402
from lib.env import (ENV, ensure_env_file, guard_lost_values, has_secret,  # noqa: E402
                     link_envs, parse_env, render_env, set_kv)
from lib.net import port_open  # noqa: E402
from lib.secrets import gen_secrets  # noqa: E402
from lib.xproc import run  # noqa: E402

# exit codes: usage/validation/gate/gen.py/no-such-stack -> 1 (argparse usage -> 2);
# down of valid targets -> 0; up with stack WARNs -> 0.
EX_USAGE = 1


# --- env update: reconcile .env with .env.example + generators ---

def cmd_env_update():
    """Refresh .env: back it up, ensure every .env.example key exists, generate
    values for new generateable keys. Existing values (even empty) are kept."""
    env = parse_env()
    bkp = ENV.with_name(f".env.bkp-{time.strftime('%Y%m%d-%H%M%S')}")
    try:
        shutil.copy(ENV, bkp)
        bkp.chmod(0o600)
    except OSError as e:
        sys.exit(f"cannot back up {ENV}: {e}")
    print(f"backup: {bkp}")
    gen_secrets()  # fills what it can before render
    before = parse_env()
    render_env()
    guard_lost_values(before)  # password-incident rule: loss is fatal, not silent
    env = parse_env()
    template_keys = [ln.split("{{", 1)[1].split("}}", 1)[0].strip()
                     for ln in (STACKS / ".env.j2").read_text().splitlines()
                     if "{{" in ln and "}}" in ln]
    for k in template_keys:
        if not has_secret(k, env):
            print(f"TODO: {k} still empty — fill manually")


# --- stack resolution + docker ops ---

def stack_dirs(names=None):
    """Resolve targets: named stacks must have gen.py or compose.yaml (else exit 1);
    no names = all stack dirs (dirs with neither file are skipped)."""
    valid = sorted(d for d in STACKS.iterdir()
                   if d.is_dir() and d.name != ".git" and d.name != "lib"
                   and ((d / "gen.py").exists() or (d / "compose.yaml").exists()))
    if names is None:
        return valid
    out = []
    for n in names:
        match = [d for d in valid if d.name == n]
        if not match:
            sys.exit(f"no such stack: {n}")
        out.append(match[0])
    return out


def compose(d, *args, check=True):
    return dockerx.compose(run, d, *args, check=check)


def gen_compose(d):
    if (d / "gen.py").exists():  # generated stacks rebuild their compose.yaml first
        r = run([sys.executable, str(d / "gen.py")])
        if r.returncode:
            sys.exit(f"gen.py failed for {d.name} - aborting")


def load_bootstrap(d):
    """Import <stack>/bootstrap.py if present, else None. Module exposes
    ensure(env, compose_up)/recreate(env) (and optionally prepare(env) pre-up)."""
    b = d / "bootstrap.py"
    if not b.exists():
        return None
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"{d.name}_bootstrap", b)
    if spec is None or spec.loader is None:
        sys.exit(f"cannot load {b}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def status():
    run(["docker", "compose", "ls"])


def cmd_up(names, recreate, no_docker=False):
    if not parse_env().get("ENV_SETUP") == "true":
        sys.exit(f"ENV_SETUP is not true — edit {ENV}, set ENV_SETUP=true, re-run")
    env = parse_env()
    gen_secrets()
    env = parse_env()  # re-read: gen_secrets may have filled keys
    link_envs()
    upprep.lstu_conf()
    upprep.srv_prep()
    # Jellyfin now authenticates via Authelia OIDC (SSO plugin), not LDAP.
    # Keep plugin + LDAP-Auth.xml.j2 in repo; LDAP-Auth.xml is disabled server-side.
    upprep.jellyfin_ldap_disable(env)
    if no_docker:  # sandbox hook for verification: skip all real docker ops
        return
    for d in stack_dirs(names):
        print(f"=== {d.name}")
        boot = load_bootstrap(d)
        try:
            if boot and hasattr(boot, "prepare"):
                boot.prepare(env)
            gen_compose(d)
            if recreate:
                if boot and hasattr(boot, "recreate"):
                    compose(d, "down", check=False)
                    boot.recreate(env)  # owns delete-state + up + ensure
                    continue
                if compose(d, "ps", "-q", check=False).stdout.strip():
                    compose(d, "down")
                compose(d, "up", "-d", "--force-recreate", "--remove-orphans")
            else:
                compose(d, "up", "-d", "--remove-orphans")
            if boot:
                boot.ensure(env, compose_up=lambda d=d: compose(d, "up", "-d"),
                            set_kv=set_kv)
        except RuntimeError as e:
            print(f"WARN: {e}", file=sys.stderr)  # up WARNs keep exit 0
            if boot and hasattr(boot, "ensure"):
                print(f"WARN: skipping {d.name} bootstrap (stack not up)", file=sys.stderr)


def cmd_down(names, no_docker=False):
    for d in stack_dirs(names):
        print(f"=== down {d.name}")
        if not no_docker:
            compose(d, "down", check=False)  # || true semantics
    status()


USAGE = __doc__.splitlines()[0] if __doc__ else "bootstrap and driver for /opt/stacks"


def main():
    ap = argparse.ArgumentParser(prog="stacks", description=USAGE)
    ap.add_argument("cmd", choices=["up", "down", "env"], nargs="?", default=None,
                    help="bring stacks up/down, or env update (default: required unless --status)")
    ap.add_argument("stacks", nargs="*", help="stack name(s); none = all")
    ap.add_argument("-d", "--detach", action="store_true",
                    help="accepted for docker compose muscle memory; up is already detached")
    ap.add_argument("--recreate", action="store_true",
                    help="per-stack down + up --force-recreate; requires stack name(s)")
    ap.add_argument("--status", action="store_true",
                    help="print container status table")
    ap.add_argument("--no-docker", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()

    ensure_env_file()
    if a.status:
        status()
        return
    if not a.cmd:
        ap.error("nothing to do: give a command (up/down/env) or --status")
    if a.cmd == "env":
        if a.stacks not in ([], ["update"]):
            ap.error("usage: stacks env update")
        cmd_env_update()
        return
    if a.cmd == "up":
        if a.recreate and not a.stacks:
            ap.error("--recreate needs a stack name")
        cmd_up(a.stacks, a.recreate, a.no_docker)
    else:
        if a.recreate:
            ap.error("--recreate and down are exclusive")
        cmd_down(a.stacks, a.no_docker)


if __name__ == "__main__":
    main()
