#!/usr/bin/env python3
"""beszel stack bootstrap: seed the admin superuser via the hub binary's
PocketBase CLI (`superuser upsert`), idempotent.

AUTO_LOGIN needs an existing user; without seeding, first boot shows the
create-admin screen and autologin never engages.

Modes:
  imported by stacks.py: ensure(env), recreate(env)
  standalone:            python3 bootstrap.py [up|--recreate]
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from lib import dockerx  # noqa: E402
from lib.env import parse_env  # noqa: E402
from lib.net import port_open, wait_port  # noqa: E402
from lib.xproc import run  # noqa: E402
import stacks  # noqa: E402

STACK = "beszel"
HUB_PORT = ("127.0.0.1", 8090)


def admin_email(env):
    uid = env.get("ADMIN_USER", "")
    tld = env.get("TOP_LEVEL_DOMAIN", "")
    if not (uid and tld):
        return ""
    return f"{uid}@{tld}"


def seeded(env):
    """Seed state = superuser upsert succeeded (password gets reset each run,
    which is the point: .env is the ground truth, like lldap's bind pw)."""
    email = admin_email(env)
    pw = env.get("ADMIN_PASSWORD", "")
    if not (email and pw):
        return False
    r = dockerx.docker_exec(run, "beszel-hub",
                            ["/beszel", "superuser", "upsert", email, pw])
    return r.returncode == 0


def ensure(env, compose_up):
    up_ok = compose_up() if compose_up else True
    if not up_ok:
        print("WARN: beszel failed to come up; skipping bootstrap", file=sys.stderr)
        return
    wait_port(*HUB_PORT, what="beszel hub")
    if not seeded(env):
        sys.exit("beszel: superuser seed failed (ADMIN_USER/ADMIN_PASSWORD/"
                 "TOP_LEVEL_DOMAIN missing in .env, or hub DB not writable)")


def recreate(env):
    stacks.compose(HERE, "down", check=False)
    data = Path("/srv/beszel")
    if data.exists():
        for f in ("data.db", "auxiliary.db"):
            p = data / f
            if p.exists():
                p.unlink()
    stacks.compose(HERE, "up", "-d")
    ensure(env, compose_up=None)


if __name__ == "__main__":
    if "--recreate" in sys.argv:
        recreate(parse_env())
    else:
        stacks.compose(HERE, "up", "-d")
        ensure(parse_env(), compose_up=None)
