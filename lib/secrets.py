"""Generated secrets + non-secret defaults (print-once policy)."""
import shutil
import os
import subprocess
from pathlib import Path
import sys

from .env import ENV, has_secret, parse_env, set_kv
from .xproc import run

# non-secret defaults: live in .env.j2 as {{ KEY }} placeholders, rendered by
# render_env; set_kv here only covers pre-template .env files.
DEFAULTS = {
    "LLDAP_APPS_ADMIN_GROUP": "lldap_apps_admin",
    "LLDAP_SERVICE_ACCOUNT_GROUPS": "lldap_strict_readonly",
}


def _rand(args, **kw):
    return run(args, capture_output=True, text=True, **kw).stdout.strip()


def gen_secrets():
    """Fill generateable keys that are missing/empty. NEVER overwrites an
    existing non-empty value (the password-incident rule)."""
    env = parse_env()

    if not has_secret("VAULTWARDEN_ADMIN_TOKEN", env):
        argon2 = shutil.which("argon2")
        if not argon2:
            run(["apt-get", "install", "-y", "-qq", "argon2"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            argon2 = shutil.which("argon2")
        vw_pw = _rand(["openssl", "rand", "-base64", "24"])
        salt = _rand(["openssl", "rand", "-base64", "16"])
        h = run([argon2, salt, "-e", "-id", "-k", "65540", "-t", "3", "-p", "4"],
                input=vw_pw, capture_output=True, text=True).stdout.strip()
        set_kv("VAULTWARDEN_ADMIN_TOKEN", h)
        print(f"vaultwarden admin password: {vw_pw}   (copy NOW, shown once)")

    if not has_secret("LLDAP_JWT_SECRET", env):
        set_kv("LLDAP_JWT_SECRET", _rand(["openssl", "rand", "-hex", "32"]))

    if not has_secret("LLDAP_ADMIN_PASSWORD", env):
        pw = _rand(["openssl", "rand", "-base64", "24"])
        set_kv("LLDAP_ADMIN_PASSWORD", pw)
        print(f"lldap admin (bind) password: {pw}   (copy NOW, shown once)")

    if not has_secret("LLDAP_SERVICE_ACCOUNT_PASSWORD", env):
        pw = _rand(["openssl", "rand", "-base64", "24"])
        set_kv("LLDAP_SERVICE_ACCOUNT_PASSWORD", pw)
        print(f"lldap svc-apps password: {pw}   (copy NOW, shown once)")

    if not has_secret("BESZEL_AGENT_KEY", env):
        # agent needs the hub's PUBLIC ed25519 key; generate the pair, keep
        # private half at /srv/beszel/id_ed25519 (hub's own data dir layout),
        # store the pubkey string in .env (matches the hub add-system flow)
        keyp = Path("/srv/beszel/id_ed25519")
        keyp.parent.mkdir(parents=True, exist_ok=True)
        if not keyp.exists():
            run(["ssh-keygen", "-t", "ed25519", "-N", "", "-q", "-f", str(keyp)],
                stdout=subprocess.DEVNULL)
        pub = run(["ssh-keygen", "-y", "-f", str(keyp)],
                  capture_output=True, text=True).stdout.strip()
        if not pub:
            sys.exit("beszel: could not derive public key from /srv/beszel/id_ed25519")
        set_kv("BESZEL_AGENT_KEY", pub)
        print(f"beszel agent key (public): {pub}")

    if not has_secret("JELLYFIN_PUBLIC_HOST", env):
        tld = parse_env().get("TOP_LEVEL_DOMAIN", "")
        if tld:
            set_kv("JELLYFIN_PUBLIC_HOST", f"media.{tld}")

    for k, v in DEFAULTS.items():
        set_kv(k, v)
    # LLDAP_BASE_DN derives from the public domain: tld -> dc=tld,dc=tld
    tld = parse_env().get("TOP_LEVEL_DOMAIN", "")
    if tld and not has_secret("LLDAP_BASE_DN", parse_env()):
        set_kv("LLDAP_BASE_DN", "dc=" + tld.replace(".", ",dc="))
    if not ENV.exists():
        sys.exit("gen_secrets before .env exists - call ensure_env_file first")
