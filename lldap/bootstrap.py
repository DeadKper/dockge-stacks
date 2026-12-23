#!/usr/bin/env python3
"""lldap stack bootstrap: render /bootstrap configs from .env via j2 templates,
run upstream /app/bootstrap.sh (idempotent), verify service-side state.

Modes:
  imported by stacks.py: ensure(env), recreate(env)
  standalone:            python3 bootstrap.py [up|--recreate]
"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from lib import dockerx  # noqa: E402
from lib.env import parse_env  # noqa: E402
from lib.net import port_open, wait_port  # noqa: E402
from lib.xproc import clear_glob, render, run  # noqa: E402
import stacks  # noqa: E402  (for compose/gen via stacks module)

STACK = "lldap"
LDAP_HOST = "127.0.0.1"
LDAP_PORT = ("127.0.0.1", 3890)

# upstream bootstrap.sh: ONE JSON object per file in {group,user}-configs
GROUPS_DIR = HERE / "bootstrap" / "group-configs"
USERS_DIR = HERE / "bootstrap" / "user-configs"
GROUP_TEMPLATE = GROUPS_DIR / "group.json.j2"
USER_TEMPLATE = USERS_DIR / "user.json.j2"


def _env(env=None):
    if env is not None:
        return env
    from lib.env import parse_env
    return parse_env()


def ldap_search(query, env=None):
    # lldap binary has no search subcommand; ldap-utils (host) binds as svc-apps
    # with the strict-readonly account (hostport 3890, localhost namespace)
    e = _env(env)
    base = e.get("LLDAP_BASE_DN", "dc=deadkper,dc=com")
    r = run(["ldapsearch", "-x", "-H", f"ldap://{LDAP_HOST}:{LDAP_PORT[1]}",
             "-D", f"uid=svc-apps,ou=people,{base}",
             "-w", e.get("LLDAP_SERVICE_ACCOUNT_PASSWORD", ""),
             "-b", base, query, "dn"], capture_output=True, text=True)
    return r.stdout


def user_exists(env, uid):
    return f"uid={uid}," in ldap_search(f"(uid={uid})", env)


def group_exists(env, name):
    return f"cn={name}," in ldap_search(f"(cn={name})", env)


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
    return all([
        user_exists(env, "svc-apps"),
        all(group_exists(env, g) for g in group_names),
        human_admin_ok(env),
    ])


def _render_configs(env):
    """Password-incident rule: passwords are ONLY included in configs for users
    that do NOT yet exist in the DB. bootstrap.sh applies configs wholesale, so
    a stale or wrong password field would reset a live account (bug of 2026-12-23)."""
    e = _env(env)
    groups = [env.get("LLDAP_APPS_ADMIN_GROUP", "lldap_apps_admin"),
              env.get("LLDAP_SERVICE_ACCOUNT_GROUPS", "lldap_strict_readonly"),
              "lldap_apps"]
    new_users = []   # get passwords
    old_users = []   # password stripped
    uid = env.get("ADMIN_USER", "")
    if uid:
        u = {
            "id": uid,
            "email": f"{uid}@{e.get('TOP_LEVEL_DOMAIN', 'deadkper.com')}",
            "displayName": uid,
            "password": env.get("ADMIN_PASSWORD", ""),
            "groups": [env.get("LLDAP_APPS_ADMIN_GROUP", "lldap_apps_admin")],
        }
        (old_users if port_open(*LDAP_PORT) and user_exists(env, uid) else new_users).append(u)
    svc = {
        "id": "svc-apps",
        "email": f"svc-apps@{e.get('TOP_LEVEL_DOMAIN', 'deadkper.com')}",
        "displayName": "Service Apps",
        "password": env.get("LLDAP_SERVICE_ACCOUNT_PASSWORD", ""),
        "groups": [env.get("LLDAP_SERVICE_ACCOUNT_GROUPS", "lldap_strict_readonly")],
    }
    (old_users if port_open(*LDAP_PORT) and user_exists(env, "svc-apps") else new_users).append(svc)
    # clear generated jsons so stale entries (renamed groups/users) don't linger
    clear_glob(GROUPS_DIR)
    clear_glob(USERS_DIR)
    for g in groups:
        render(GROUP_TEMPLATE, GROUPS_DIR / f"group-{g}.json", {"g": {"name": g}})
    for u in new_users + old_users:
        payload = dict(u)
        if u in old_users:
            payload.pop("password", None)
        render(USER_TEMPLATE, USERS_DIR / f"user-{u['id']}.json", {"u": payload})


def _sync_admin_password(env):
    """Reconcile .env's LLDAP_ADMIN_PASSWORD into the DB. lldap only sets the
    admin password from LLDAP_LDAP_USER_PASS on FIRST boot (fresh DB); later env
    changes are ignored, and the DB value is the bind ground truth for
    Jellyfin/NC (LDAP-Auth.xml). If .env's value fails to authenticate, the DB
    holds an older truth we cannot recover from here — fatal, with a hint to
    copy the working bind password from Jellyfin's LDAP-Auth.xml into .env."""
    pw = env.get("LLDAP_ADMIN_PASSWORD", "")
    if not pw:
        return
    r = dockerx.docker_exec(run, "lldap",
                            ["/app/lldap_set_password --base-url http://localhost:17170 "
                             "--admin-password \"$AP\" --username admin --password \"$NP\""],
                            env={"AP": pw, "NP": pw}, shell=True)
    if r.returncode != 0:
        sys.exit("admin password sync failed: .env's LLDAP_ADMIN_PASSWORD does not "
                 "match the DB and cannot self-reset. Copy the current bind password "
                 "from /srv/jellyfin/config/plugins/configurations/LDAP-Auth.xml "
                 "(LdapBindPassword) into .env, re-run.")


def ensure(env, compose_up):
    up_ok = compose_up() if compose_up else True
    if not up_ok:
        print("WARN: lldap failed to come up; skipping bootstrap", file=sys.stderr)
        return
    wait_port(*LDAP_PORT, what="lldap")
    _render_configs(env)
    if not env.get("ADMIN_USER", ""):
        print("WARN: ADMIN_USER empty in .env — human admin not created", file=sys.stderr)
    _sync_admin_password(env)  # DB is ground truth for admin's pw; .env drifts
    r = dockerx.docker_exec(run, "lldap", ["/app/bootstrap.sh"],
                            env={"LLDAP_URL": "http://localhost:17170",
                                 "LLDAP_ADMIN_USERNAME": "admin",
                                 "LLDAP_ADMIN_PASSWORD": env["LLDAP_ADMIN_PASSWORD"]})
    print(r.stdout, end="")
    if r.returncode != 0:
        sys.exit(f"bootstrap.sh failed: {r.stderr}")


def recreate(env):
    stacks.compose(HERE, "down", check=False)
    data = Path("/srv/lldap/data")
    if data.exists():
        try:
            shutil.rmtree(data)
        except OSError as e:
            sys.exit(f"cannot clear lldap data ({data}): {e} — clear it manually")
    stacks.compose(HERE, "up", "-d")
    ensure(env, compose_up=None)


if __name__ == "__main__":
    if "--recreate" in sys.argv:
        recreate(parse_env())
    else:
        stacks.compose(HERE, "up", "-d")
        ensure(parse_env(), compose_up=None)
