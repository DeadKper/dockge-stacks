#!/usr/bin/env python3
"""lldap stack bootstrap: render /bootstrap configs from .env via j2 templates,
run upstream /app/bootstrap.sh (idempotent), verify service-side state.

Modes:
  imported by stacks.py: ensure(env), recreate(env)
  standalone:            python3 bootstrap.py [up|--recreate]
"""
import socket
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import stacks  # noqa: E402

STACK = "lldap"
LDAP_PORT = ("127.0.0.1", 3890)
WAIT_SECS = 60

# upstream bootstrap.sh expects /bootstrap/{group,user}-configs/*.json
GROUPS_TEMPLATE = HERE / "bootstrap" / "group-configs" / "groups.json.j2"
USERS_TEMPLATE = HERE / "bootstrap" / "user-configs" / "users.json.j2"
GROUPS_OUT = HERE / "bootstrap" / "group-configs" / "groups.json"
USERS_OUT = HERE / "bootstrap" / "user-configs" / "users.json"

# LDAP client seam for tests: monkeypatch ldap_* module-level functions.


def port_open(host, port, timeout=2):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def ldap_search(query):
    r = stacks.run(["docker", "exec", "lldap", "/app/lldap", "search", "-q", query],
                   capture_output=True, text=True)
    return r.stdout


def user_exists(env, uid):
    return f"uid={uid}," in ldap_search(f"(uid={uid})")


def group_exists(env, name):
    return f"cn={name}," in ldap_search(f"(cn={name})")


def human_admin_ok(env):
    uid = env.get("ADMIN_USER", "")
    if not uid:
        return True  # nothing configured → not required
    return user_exists(env, uid)


def is_bootstrapped(env):
    if not port_open(*LDAP_PORT):
        return False
    group_names = [env.get("LLDAP_APPS_ADMIN_GROUP", "lldap_apps_admin"),
                   env.get("LLDAP_SERVICE_ACCOUNT_GROUPS", "lldap_strict_readonly"),
                   "lldap_apps"]
    checks = [
        user_exists(env, "svc-apps"),
        all(group_exists(env, g) for g in group_names),
        human_admin_ok(env),
    ]
    return all(checks)


def _wait_port(secs=WAIT_SECS):
    import time
    for _ in range(secs // 2):
        if port_open(*LDAP_PORT):
            return
        time.sleep(2)
    sys.exit(f"lldap not reachable on {LDAP_PORT} after {secs}s")


def _render_configs(env):
    groups = [env.get("LLDAP_APPS_ADMIN_GROUP", "lldap_apps_admin"),
              env.get("LLDAP_SERVICE_ACCOUNT_GROUPS", "lldap_strict_readonly"),
              "lldap_apps"]
    users = []
    uid = env.get("ADMIN_USER", "")
    if uid:  # empty ADMIN_USER → skip human admin (WARN at ensure)
        users.append({
            "id": uid,
            "email": f"{uid}@deadkper.com",
            "displayName": uid,
            "password": env.get("ADMIN_PASSWORD", ""),
            "groups": [env.get("LLDAP_APPS_ADMIN_GROUP", "lldap_apps_admin")],
        })
    users.append({
        "id": "svc-apps",
        "email": "svc-apps@deadkper.com",
        "displayName": "Service Apps",
        "password": env.get("LLDAP_SERVICE_ACCOUNT_PASSWORD", ""),
        "groups": [env.get("LLDAP_SERVICE_ACCOUNT_GROUPS", "lldap_strict_readonly")],
    })
    stacks.render(GROUPS_TEMPLATE, GROUPS_OUT,
                  {"groups": [{"name": g} for g in groups]})
    stacks.render(USERS_TEMPLATE, USERS_OUT, {"users": users})


def ensure(env, compose_up):
    up_ok = compose_up() if compose_up else True
    if not up_ok:
        print("WARN: lldap failed to come up; skipping bootstrap", file=sys.stderr)
        return
    _wait_port()
    _render_configs(env)
    if not env.get("ADMIN_USER", ""):
        print("WARN: ADMIN_USER empty in .env — human admin not created", file=sys.stderr)
    r = stacks.run(["docker", "exec", "lldap", "/app/bootstrap.sh"],
                   capture_output=True, text=True)
    print(r.stdout, end="")
    if r.returncode != 0:
        sys.exit(f"bootstrap.sh failed: {r.stderr}")


def recreate(env):
    stacks.compose(HERE, "down", check=False)
    data = Path("/srv/lldap/data")
    if data.exists():
        import shutil
        try:
            shutil.rmtree(data)
        except OSError as e:
            sys.exit(f"cannot clear lldap data ({data}): {e} — clear it manually")
    stacks.compose(HERE, "up", "-d")
    ensure(env, compose_up=None)


if __name__ == "__main__":
    if "--recreate" in sys.argv:
        recreate(stacks.parse_env())
    else:
        stacks.compose(HERE, "up", "-d")
        ensure(stacks.parse_env(), compose_up=None)
