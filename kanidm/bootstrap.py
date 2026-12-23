"""Kanidm bootstrap: create the human admin account from ADMIN_USER/ADMIN_PASSWORD
(portable invariant: the active auth stack always creates the admin from these
vars; lldap did this via user-configs, Kanidm via CLI).

Idempotent like lldap/bootstrap.py: once ADMIN_USER exists in Kanidm, re-runs
do nothing. Admin break-glass password lives in .env as KANIDM_ADMIN_PASSWORD
(filled once by recover-account on first run — Kanidm generates it randomly;
it is NOT derivable, so .env is its only persistent home, same class as
LLDAP_ADMIN_PASSWORD).

Entry points used by stacks.py: prepare(env) [pre-up], ensure(env, compose_up),
recreate(env)."""
import subprocess
import sys

# 8443 is not published on the host; the loopback slot is 9091 (tunnel origin)
URL = "https://localhost:9091"
SERVER = ["docker", "exec", "kanidm", "/sbin/kanidmd", "recover-account"]


def _run(cmd, capture=True):
    r = subprocess.run(cmd, capture_output=capture, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"kanidm bootstrap: {' '.join(cmd[:6])} failed: "
                           f"{(r.stderr or r.stdout).strip()[:300]}")
    return (r.stdout or "").strip()


def _kcli_batch(env, commands):
    """Run multiple kanidm CLI commands in ONE container: login writes its token
    to container-local storage, so separate docker runs lose auth (docker run
    --rm). commands: list of ["person", "create", ...] arg lists."""
    pw = env.get("KANIDM_ADMIN_PASSWORD", "")
    if not pw:
        raise RuntimeError("kanidm bootstrap: KANIDM_ADMIN_PASSWORD empty in .env")
    script = " && ".join(
        "kanidm --url " + URL + " " + " ".join(args) for args in commands)
    return _run(["docker", "run", "--rm", "--network", "host",
                 "-e", "KANIDM_ACCEPT_INVALID_CERTS=true",
                 "-e", "KANIDM_NAME=admin",
                 "-e", "KANIDM_PASSWORD=" + pw,
                 "kanidm/tools:latest",
                 "sh", "-c",
                 f"kanidm login --url {URL} --name admin --password '$KANIDM_PASSWORD'"
                 f" >/dev/null && {script}"])


def _kcli(env, *args):
    """Single command variant of _kcli_batch."""
    return _kcli_batch(env, [list(args)])


def admin_exists(env, uid):
    out = _kcli(env, "person", "list")
    return f"name: {uid}" in out or f" {uid}," in out or uid in out.split()


def ensure_admin_password(env, set_kv):
    """First-run only: recover-account generates+prints the admin password;
    capture it into .env (KANIDM_ADMIN_PASSWORD). Never overwrites a set value
    (env.py's set_kv already enforces that invariant)."""
    if env.get("KANIDM_ADMIN_PASSWORD"):
        return env
    out = _run(SERVER + ["admin"])
    pw = None
    for line in out.splitlines():
        if "new_password" in line and '"' in line:
            pw = line.split('"')[1]
    if not pw:
        raise RuntimeError(f"kanidm bootstrap: could not parse recover-account "
                           f"output: {out[-200:]}")
    set_kv("KANIDM_ADMIN_PASSWORD", pw)
    print("kanidm: break-glass admin password captured into .env "
          "(KANIDM_ADMIN_PASSWORD)")
    return {**env, "KANIDM_ADMIN_PASSWORD": pw}


def ensure(env, compose_up=None, set_kv=None):
    uid = env.get("ADMIN_USER", "")
    pw = env.get("ADMIN_PASSWORD", "")
    if not uid or not pw:
        print("WARN: ADMIN_USER/ADMIN_PASSWORD empty in .env — kanidm human "
              "admin not created", file=sys.stderr)
        return
    if set_kv is None:  # set_kv comes from stacks wiring; fallback no-op guard
        raise RuntimeError("kanidm bootstrap: set_kv required")
    env = ensure_admin_password(env, set_kv)
    if admin_exists(env, uid):
        return  # bootstrapped
    tld = env.get("TOP_LEVEL_DOMAIN", "")
    _kcli(env, "person", "create", uid, uid)
    if tld:
        _kcli(env, "person", "update", uid, "--mail", f"{uid}@{tld}")
    _kcli(env, "person", "posix", "set", uid)   # LDAP bind needs posix account
    _kcli(env, "group", "create", "jellyfin_access")
    _kcli(env, "group", "posix", "set", "jellyfin_access")
    _kcli(env, "group", "add-members", "jellyfin_access", uid)
    # credential set: `kanidm person credential <uid> set-password` is
    # interactive (stdin prompt) in 1.12; feed the password via stdin.
    pwproc = subprocess.run(["docker", "run", "--rm", "--network", "host",
                            "-e", "KANIDM_ACCEPT_INVALID_CERTS=true",
                            "-e", "KANIDM_NAME=admin",
                            "-e", "KANIDM_PASSWORD=" + env["KANIDM_ADMIN_PASSWORD"],
                            "kanidm/tools:latest", "sh", "-c",
                            f"kanidm login --url {URL} --name admin "
                            f"--password '$KANIDM_PASSWORD' >/dev/null && "
                            f"kanidm person credential {uid} set-password"],
                           input=pw + "\n" + pw + "\n",
                           capture_output=True, text=True)
    if pwproc.returncode != 0:
        raise RuntimeError("kanidm bootstrap: set-password failed: "
                           f"{(pwproc.stderr or pwproc.stdout)[-300:]}")
    print(f"kanidm: created person {uid} + jellyfin_access group")


def recreate(env, compose_up=None, set_kv=None):
    ensure(env, compose_up, set_kv)
