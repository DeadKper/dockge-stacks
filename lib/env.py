"""Central .env handling: create/render/read/update.

Invariant (the password-incident rule): an existing non-empty value ALWAYS
wins; generation only fills missing/empty keys. A key that was non-empty in a
previous backup but empty now is a data-loss signal — refuse loudly instead of
silently regenerating.
"""
import os
import sys
from pathlib import Path

STACKS = Path(__file__).resolve().parent.parent  # repo root via lib/
ENV = STACKS / ".env"
ENV_TEMPLATE = STACKS / ".env.j2"


def parse_env(path=None):
    """Split on FIRST '=' (argon2 hash has embedded '='). Skip blanks and # comments;
    a non-comment line without '=' is malformed -> fail loudly. path=None resolves
    the CURRENT module ENV at call time (tests rebind lenv.ENV)."""
    if path is None:
        path = globals()["ENV"]
    out = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            sys.exit(f"malformed .env line (no '='): {line!r}")
        k, v = line.split("=", 1)
        # tolerate both quoted and bare values
        if len(v) > 1 and v.startswith("'") and v.endswith("'"):
            v = v[1:-1]
        out[k] = v
    return out


def set_kv(key, value, path=None):
    """Idempotent: only writes if key missing or empty. path=None resolves the
    CURRENT module ENV at call time (tests rebind lenv.ENV).
    Values are written single-quoted (no interpolation; safe for $, =, /, +).
    parse_env strips quotes on read."""
    if path is None:
        path = globals()["ENV"]
    value = f"'{value}'" if not (value.startswith("'") and value.endswith("'") and len(value) > 1) else value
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
    env = env if env is not None else parse_env()
    return bool(env.get(key))


def render_env():
    """Render .env from .env.j2: existing values win, missing keys get '' (or a
    generated value when the caller pre-seeded one into `values`).
    Every rendered value is written single-quoted (see set_kv)."""
    if not ENV_TEMPLATE.exists():
        sys.exit(f"missing {ENV_TEMPLATE} - broken checkout")
    values = {k: f"'{v}'" for k, v in parse_env().items()} if ENV.exists() else {}
    from .xproc import render
    render(ENV_TEMPLATE, ENV, values, mode=0o600)


def ensure_env_file():
    if not (STACKS / ".git").exists():
        sys.exit("run on the server with /opt/stacks checked out")
    if not ENV.exists():
        render_env()


def guard_lost_values(prev: dict):
    """A key that had a value in the pre-render env but is empty/missing in the
    rendered one means render lost data — refuse to proceed (the .env is left
    as rendered; the caller's backup is the recovery path)."""
    after = parse_env()
    lost = [k for k, v in prev.items() if v and not after.get(k)]
    if lost:
        sys.exit(f".env render LOST previously-set keys: {', '.join(lost)} — "
                 f"restore from the .env.bkp-* backup, fix, re-run")


def link_envs():
    """Every stack dir sees the central .env via symlink (missing links only)."""
    for d in sorted(STACKS.iterdir()):
        if not d.is_dir() or d.name == ".git":
            continue
        target = d / ".env"
        if not (target.exists() or os.path.islink(target)):
            target.symlink_to(ENV)
