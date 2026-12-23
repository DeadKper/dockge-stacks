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
# upstream bootstrap.sh: ONE JSON object per file in {group,user}-configs
GROUPS_DIR = HERE / "bootstrap" / "group-configs"
USERS_DIR = HERE / "bootstrap" / "user-configs"
GROUP_TEMPLATE = GROUPS_DIR / "group.json.j2"
USER_TEMPLATE = USERS_DIR / "user.json.j2"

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
    # clear generated jsons so stale entries (renamed groups/users) don't linger
    for d in (GROUPS_DIR, USERS_DIR):
        for f in d.glob("*.json"):
            f.unlink()
    for g in groups:
        stacks.render(GROUP_TEMPLATE, GROUPS_DIR / f"group-{g}.json", {"g": {"name": g}})
    for u in users:
        stacks.render(USER_TEMPLATE, USERS_DIR / f"user-{u['id']}.json", {"u": u})


def _lldap_url():
    return "http://localhost:17170"  # inside the container


def _sync_admin_password(env):
    """Reconcile .env's LLDAP_ADMIN_PASSWORD into the DB. lldap only sets the
    admin password from LLDAP_LDAP_USER_PASS on FIRST boot (fresh DB); later env
    changes are ignored, and the DB value is the bind ground truth for
    Jellyfin/NC. We always push (self-reset via API is impossible without valid
    creds), idempotent: resetting to the same value is a no-op for binds."""
    pw = env.get("LLDAP_ADMIN_PASSWORD", "")
    if not pw:
        return
    # auth needs the CURRENT DB password. The container env (LLDAP_LDAP_USER_PASS)
    # is only truth on a fresh DB — after our own sync (or Jellyfin-era resets) the
    # DB holds the LAST synced value, which lives in Jellyfin's LDAP-Auth.xml.
    # Try in order: .env value → container env value; 401 on both is fatal.
    # ponytail: values travel as container env (docker exec -e) — host-side "$VAR"
    # expansion in the exec argv has no value (empty string), the known 401 trap
    candidates = [pw]
    cur = stacks.run(["docker", "exec", "lldap", "printenv", "LLDAP_LDAP_USER_PASS"],
                     capture_output=True, text=True).stdout.strip()
    if cur:
        candidates.append(cur)
    ok = None
    last = ""
    for auth in candidates:
        # args must be expanded INSIDE the container shell: host-side "$AP" in
        # exec argv is expanded on the HOST where AP is unset (empty) → 401
        r = stacks.run(["docker", "exec",
                        "-e", f"AP={auth}",
                        "-e", f"NP={pw}",
                        "lldap", "sh", "-c",
                        "/app/lldap_set_password --base-url http://localhost:17170 "
                        "--admin-password \"$AP\" --username admin --password \"$NP\""],
                       capture_output=True, text=True)
        if r.returncode == 0:
            ok = auth
            break
        last = (r.stderr or "").strip().splitlines()[0] if r.stderr else "unknown error"
    if ok is None:
        sys.exit(f"admin password sync failed with every known credential: {last}")


def ensure(env, compose_up):
    up_ok = compose_up() if compose_up else True
    if not up_ok:
        print("WARN: lldap failed to come up; skipping bootstrap", file=sys.stderr)
        return
    _wait_port()
    _render_configs(env)
    if not env.get("ADMIN_USER", ""):
        print("WARN: ADMIN_USER empty in .env — human admin not created", file=sys.stderr)
    _sync_admin_password(env)  # DB is ground truth for admin's pw; .env drifts
    r = stacks.run(["docker", "exec",
                    "-e", f"LLDAP_URL={_lldap_url()}",
                    "-e", "LLDAP_ADMIN_USERNAME=admin",
                    "-e", f"LLDAP_ADMIN_PASSWORD={env['LLDAP_ADMIN_PASSWORD']}",
                    "lldap", "/app/bootstrap.sh"],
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
