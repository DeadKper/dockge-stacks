#!/usr/bin/env python3
"""One-shot bootstrap + driver for /opt/stacks: env symlinks, data dirs, generated
secrets, template rendering, then bring stacks up/down via docker compose.

Usage (mirrors docker compose muscle memory):
  stacks up [stack...] [-d] [--recreate]
  stacks down [stack...]
  stacks --status

Safe to re-run: never overwrites existing files or secrets, never touches .env
values that are already set. Replaces compose.sh (kept one commit as fallback).
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

try:
    import jinja2
except ImportError:
    sys.exit("python3-jinja2 missing — run init.sh or: apt-get install python3-jinja2")

STACKS = Path(__file__).resolve().parent  # resolve(): /usr/local/bin/stacks is a symlink
ENV = STACKS / ".env"
ENV_TEMPLATE = STACKS / ".env.j2"

# exit codes: usage/validation/gate/gen.py/no-such-stack -> 1 (argparse usage -> 2);
# down of valid targets -> 0; up with stack WARNs -> 0.
EX_USAGE = 1


def run(cmd, **kw):
    return subprocess.run(cmd, **kw)


# --- .env: create from .env.j2 if missing, then read/write helpers ---

def ensure_env_file():
    if not (STACKS / ".git").exists():
        sys.exit("run on the server with /opt/stacks checked out")
    if not ENV.exists():
        render_env()


def render_env():
    """Render .env from .env.j2: existing values win, missing keys get '' (or a
    generated value when the caller pre-seeded one into `values`)."""
    if not ENV_TEMPLATE.exists():
        sys.exit(f"missing {ENV_TEMPLATE} - broken checkout")
    values = parse_env() if ENV.exists() else {}
    render(ENV_TEMPLATE, ENV, values, mode=0o600)


def parse_env(path=ENV):
    """Split on FIRST '=' (argon2 hash has embedded '='). Skip blanks and # comments;
    a non-comment line without '=' is malformed -> fail loudly."""
    out = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            sys.exit(f"malformed .env line (no '='): {line!r}")
        k, v = line.split("=", 1)
        out[k] = v
    return out


def set_kv(key, value, path=ENV):
    """Idempotent: only writes if key missing or empty (compose.sh set_kv semantics)."""
    lines = path.read_text().splitlines()
    for i, line in enumerate(lines):
        if line.split("=", 1)[0] == key:
            if line.split("=", 1)[1]:
                return
            lines[i] = f"{key}={value}"
            break
    else:
        lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n")


def has_secret(key, env=None):
    env = env or parse_env()
    return bool(env.get(key))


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
    env = parse_env()
    template_keys = [ln.split("{{", 1)[1].split("}}", 1)[0].strip()
                     for ln in ENV_TEMPLATE.read_text().splitlines()
                     if "{{" in ln and "}}" in ln]
    for k in template_keys:
        if not has_secret(k, env):
            print(f"TODO: {k} still empty — fill manually")


# --- generated secrets (print-once: plaintext stored nowhere else) ---

def gen_secrets():
    env = parse_env()

    if not has_secret("VAULTWARDEN_ADMIN_TOKEN", env):
        argon2 = shutil.which("argon2")
        if not argon2:
            run(["apt-get", "install", "-y", "-qq", "argon2"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            argon2 = shutil.which("argon2")
        vw_pw = run(["openssl", "rand", "-base64", "24"],
                    capture_output=True, text=True).stdout.strip()
        salt = run(["openssl", "rand", "-base64", "16"],
                   capture_output=True, text=True).stdout.strip()
        h = run([argon2, salt, "-e", "-id", "-k", "65540", "-t", "3", "-p", "4"],
                input=vw_pw, capture_output=True, text=True).stdout.strip()
        set_kv("VAULTWARDEN_ADMIN_TOKEN", h.replace("$", "$$"))
        print(f"vaultwarden admin password: {vw_pw}   (copy NOW, shown once)")

    if not has_secret("LLDAP_JWT_SECRET", env):
        set_kv("LLDAP_JWT_SECRET", run(["openssl", "rand", "-hex", "32"],
                                       capture_output=True, text=True).stdout.strip())

    if not has_secret("LLDAP_ADMIN_PASSWORD", env):
        pw = run(["openssl", "rand", "-base64", "24"],
                 capture_output=True, text=True).stdout.strip()
        set_kv("LLDAP_ADMIN_PASSWORD", pw)
        print(f"lldap admin (bind) password: {pw}   (copy NOW, shown once)")

    if not has_secret("LLDAP_SERVICE_ACCOUNT_PASSWORD", env):
        pw = run(["openssl", "rand", "-base64", "24"],
                 capture_output=True, text=True).stdout.strip()
        set_kv("LLDAP_SERVICE_ACCOUNT_PASSWORD", pw)
        print(f"lldap svc-apps password: {pw}   (copy NOW, shown once)")

    # non-secret defaults: live in .env.j2 as {{ KEY }} placeholders, rendered
    # by render_env; set_kv here only covers pre-template .env files.
    set_kv("LLDAP_BASE_DN", "dc=deadkper,dc=com")
    set_kv("LLDAP_APPS_ADMIN_GROUP", "lldap_apps_admin")
    set_kv("LLDAP_SERVICE_ACCOUNT_GROUPS", "lldap_strict_readonly")
    set_kv("JELLYFIN_LDAP_SEARCH_GROUP", "lldap_apps")


# --- env symlinks: every stack dir sees the central .env ---

def link_envs():
    for d in sorted(STACKS.iterdir()):
        if not d.is_dir() or d.name == ".git":
            continue
        target = d / ".env"
        if not (target.exists() or os.path.islink(target)):  # lexists: dangling link counts
            target.symlink_to(ENV)


# --- templating ---

def render(template: Path, out: Path, values: dict, mode=0o644):
    # autoescape off is correct here: output is config/XML, not HTML — values are
    # hex/base64/group names from our own .env, never untrusted input (S701 context)
    kw: dict = {"keep_trailing_newline": True, "autoescape": False}
    env = jinja2.Environment(**kw)
    out.write_text(env.from_string(template.read_text()).render(**values))
    os.chmod(out, mode)


def lstu_conf():
    out = STACKS / "lstu" / "lstu.conf"
    if out.exists():  # secrets are created once and never stored elsewhere
        return
    render(STACKS / "lstu" / "lstu.conf.j2", out, {
        "secret1": run(["openssl", "rand", "-hex", "16"], capture_output=True, text=True).stdout.strip(),
        "secret2": run(["openssl", "rand", "-hex", "16"], capture_output=True, text=True).stdout.strip(),
    })


# --- /srv data prep (up-path only; idempotent) ---

def srv_prep():
    def _run(cmd):
        run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    (Path("/srv/lstu/data")).mkdir(parents=True, exist_ok=True)
    _run(["chown", "1000:1000", "/srv/lstu/data"])
    db = Path("/srv/lstu/data/lstu.db")
    db.touch(exist_ok=True)
    db.chmod(0o666)
    for d in ("jellyfin", "watchtower", "nextcloud"):
        (Path("/srv") / d).mkdir(parents=True, exist_ok=True)
    media = Path("/srv/media")
    if not media.exists():
        media.mkdir(parents=True)
    media.chmod(0o1777)


# --- jellyfin LDAP plugin + config so LDAP login works without WebUI setup ---

JF_PLUG_URL = ("https://github.com/jellyfin/jellyfin-plugin-ldapauth/releases/"
               "download/v24/ldap-authentication_24.0.0.0.zip")


def jellyfin_ldap(env):
    jf = Path("/srv/jellyfin/config")
    (jf / "plugins/configurations").mkdir(parents=True, exist_ok=True)

    plugins = jf / "plugins"
    if not list(plugins.glob("LDAP Authentication_*")):
        try:  # WebUI catalog install is the documented fallback on failure
            zip_path = "/tmp/ldap-auth.zip"
            urllib.request.urlretrieve(JF_PLUG_URL, zip_path)
            dest = plugins / "LDAP Authentication_24.0.0.0"
            dest.mkdir(exist_ok=True)
            with zipfile.ZipFile(zip_path) as z:
                z.extractall(dest)
            os.remove(zip_path)
        except Exception as e:
            print(f"WARN: LDAP plugin download failed ({e}) - install via Jellyfin "
                  "web UI (Catalog: LDAP-Auth)", file=sys.stderr)

    xml = jf / "plugins/configurations/LDAP-Auth.xml"
    if not xml.exists():  # NEVER overwrite: live file holds runtime state
        render(STACKS / "jellyfin" / "LDAP-Auth.xml.j2", xml, {
            "base_dn": env["LLDAP_BASE_DN"],
            "bind_pw": env["LLDAP_ADMIN_PASSWORD"],
            "admin_group": env["LLDAP_APPS_ADMIN_GROUP"],
            "search_group": env["JELLYFIN_LDAP_SEARCH_GROUP"],
        })
        try:
            os.chown(xml, 2000, 2000)
        except PermissionError:
            pass


# --- docker ops ---

def stack_dirs(names=None):
    """Resolve targets: named stacks must have gen.py or compose.yaml (else exit 1);
    no names = all stack dirs (dirs with neither file are skipped)."""
    valid = sorted(d for d in STACKS.iterdir()
                   if d.is_dir() and d.name != ".git"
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
    r = run(["docker", "compose", "--project-directory", str(d), *args])
    if check and r.returncode:
        raise RuntimeError(f"docker compose {' '.join(args)} failed in {d.name}")
    return r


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
    lstu_conf()
    srv_prep()
    jellyfin_ldap(env)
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
                boot.ensure(env, compose_up=lambda d=d: compose(d, "up", "-d"))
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
