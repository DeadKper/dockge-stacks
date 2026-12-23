"""Subprocess and jinja2 rendering helpers."""
import os
import subprocess
import sys
from pathlib import Path

try:
    import jinja2
except ImportError:
    jinja2 = None  # stacks.py/render() fails loudly on first use


def run(cmd, **kw):
    return subprocess.run(cmd, **kw)


def render(template: Path, out: Path, values: dict, mode=0o644):
    if jinja2 is None:
        sys.exit("python3-jinja2 missing — run init.sh or: apt-get install python3-jinja2")
    # autoescape off is correct here: output is config/XML/JSON, not HTML —
    # values are our own .env values, never untrusted input (S701 context)
    kw: dict = {"keep_trailing_newline": True, "autoescape": False}
    env = jinja2.Environment(**kw)
    out.write_text(env.from_string(template.read_text()).render(**values))
    os.chmod(out, mode)


def clear_glob(d: Path, pattern="*.json"):
    """Remove previously rendered outputs so renamed/stale entries don't linger."""
    for f in d.glob(pattern):
        f.unlink()
