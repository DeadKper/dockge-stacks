#!/usr/bin/env python3
"""Authelia stack bootstrap: render config.yml, seed users.yml (admin from
ADMIN_* env), verify health. Passwords follow the password-incident rule:
existing users.yml is NEVER rewritten (re-hash via `stacks up --recreate`).

Modes:
  imported by stacks.py: ensure(env), recreate(env)
  standalone:            python3 bootstrap.py
"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from lib import dockerx  # noqa: E402
from lib.env import parse_env  # noqa: E402
from lib.xproc import render, run  # noqa: E402
import stacks  # noqa: E402

STACK = "authelia"
CONFIG = Path("/srv/authelia/config")
CONFIG_YML = HERE / "config.yml"          # template render target (staging)
USERS_YML = CONFIG / "users.yml"
HEALTH_URL = "http://127.0.0.1:9091/api/health"
# Authelia's default load path is /config/configuration.yml — mount name, not
# the j2 name.


def _env(env=None):
    return env if env is not None else parse_env()


def _secrets_ready(env):
    return all(env.get(k) for k in ("AUTHELIA_SESSION_SECRET",
                                    "AUTHELIA_OIDC_HMAC_SECRET",
                                    "AUTHELIA_STORAGE_KEY",
                                    "OIDC_JELLYFIN_CLIENT_SECRET"))


def prepare(env):
    """Pre-up: render config.yml from template (re-render every run with
    checksum compare — template is source of truth), write secret files,
    seed users.yml if missing."""
    for k in ("AUTHELIA_SESSION_SECRET", "AUTHELIA_OIDC_HMAC_SECRET",
              "AUTHELIA_STORAGE_KEY", "OIDC_JELLYFIN_CLIENT_SECRET"):
        if not env.get(k):
            sys.exit(f"authelia: {k} empty in .env — run 'stacks env update' first")

    secret_dir = Path("/run/authelia-secrets")
    secret_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    for fname, key in (("session_secret", "AUTHELIA_SESSION_SECRET"),
                       ("oidc_hmac_secret", "AUTHELIA_OIDC_HMAC_SECRET"),
                       ("storage_key", "AUTHELIA_STORAGE_KEY")):
        p = secret_dir / fname
        if not p.exists() or p.read_text().strip() != env[key]:
            p.write_text(env[key])
            p.chmod(0o600)

    values = {
        "top_level_domain": env.get("TOP_LEVEL_DOMAIN", "deadkper.com"),
        "jellyfin_host": env.get("JELLYFIN_PUBLIC_HOST", "media.deadkper.com"),
        "jellyfin_client_secret": env["OIDC_JELLYFIN_CLIENT_SECRET"],
        "session_secret": env["AUTHELIA_SESSION_SECRET"],
        "oidc_hmac_secret": env["AUTHELIA_OIDC_HMAC_SECRET"],
        "storage_key": env["AUTHELIA_STORAGE_KEY"],
        "reset_password_jwt_secret": env.get("AUTHELIA_JWT_SECRET", ""),
        "rsa_key": Path(env["AUTHELIA_RSA_KEY_FILE"]).read_text().strip(),
    }
    tmp_cfg = HERE / "config.yml.new"
    render(HERE / "config.yml.j2", tmp_cfg, values)
    target = CONFIG / "configuration.yml"  # Authelia's default load path
    (CONFIG).mkdir(parents=True, exist_ok=True)
    if not target.exists() or target.read_text() != tmp_cfg.read_text():
        tmp_cfg.replace(target)  # atomic-ish swap: only touch on real change
    else:
        tmp_cfg.unlink()

    if not USERS_YML.exists() or USERS_YML.read_text().strip() == "":
        _seed_users(env)
    else:
        _verify_admin_present(env)


def _seed_users(env):
    """users.yml seed: admin from ADMIN_*. Seed-once — later password changes
    are an OPS step (authelia crypto hash generate argon2 + restart)."""
    uid = env.get("ADMIN_USER", "")
    pw = env.get("ADMIN_PASSWORD", "")
    if not uid or not pw:
        sys.exit("authelia: ADMIN_USER/ADMIN_PASSWORD empty — cannot seed users.yml")
    argon = dockerx.docker_exec(run, "authelia",
                                ["/authelia/crypto", "hash", "generate", "argon2",
                                 "--password", pw],
                                capture=True)
    if argon.returncode != 0:
        # container not up yet — fall back to host hash via authelia docker image
        r = run(["docker", "run", "--rm", "authelia/authelia:4.39",
                 "authelia", "crypto", "hash", "generate", "argon2",
                 "--password", pw], capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f"authelia: argon2 hash generation failed: {r.stderr}")
        argon = r
    # output line: "Digest: $argon2id$..." — extract the hash
    hash_line = next((l.split(":", 1)[1].strip() for l in argon.stdout.splitlines()
                      if l.strip().startswith("Digest:") or l.strip().startswith("$argon2")), "")
    if not hash_line:
        sys.exit(f"authelia: could not parse argon2 output: {argon.stdout!r}")
    domain = env.get("TOP_LEVEL_DOMAIN", "deadkper.com")
    # 4.39 file backend requires a top-level 'users:' key
    USERS_YML.write_text(
        "users:\n"
        f"  {uid}:\n"
        f"    displayname: {uid}\n"
        f"    email: {uid}@{domain}\n"
        f"    groups: []\n"
        f"    password: {hash_line}\n")
    USERS_YML.chmod(0o600)
    print(f"authelia: users.yml seeded for {uid}")


def _verify_admin_present(env):
    uid = env.get("ADMIN_USER", "")
    if uid and f"{uid}:" not in USERS_YML.read_text():
        print(f"WARN: authelia users.yml exists but admin '{uid}' absent — "
              f"add manually or delete users.yml to reseed", file=sys.stderr)


def ensure(env, compose_up):
    if compose_up:
        compose_up()
    r = run(["curl", "-sf", "--max-time", "10", HEALTH_URL], capture_output=True, text=True)
    if r.returncode == 0:
        print("authelia: healthy")
    else:
        print(f"WARN: authelia health check failed (curl rc={r.returncode}) — "
              f"check docker logs authelia", file=sys.stderr)


def recreate(env):
    stacks.compose(HERE, "down", check=False)
    stacks.compose(HERE, "up", "-d")
    ensure(env, compose_up=None)


if __name__ == "__main__":
    stacks.compose(HERE, "up", "-d")
    ensure(parse_env(), compose_up=None)
