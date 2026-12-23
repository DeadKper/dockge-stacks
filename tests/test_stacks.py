#!/usr/bin/env python3
"""Dev-only self-checks for stacks.py (run: python3 tests/test_stacks.py)."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import stacks  # noqa: E402

FAILS = []


def check(name, cond):
    if cond:
        print(f"  ok {name}")
    else:
        FAILS.append(name)
        print(f"FAIL {name}")


# --- parse_env: comments/blanks skipped, first '=' split, malformed fails ---
def test_parse_env():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "test.env"
        p.write_text("# comment\n\nENV_SETUP=true\nLLDAP_JWT_SECRET=a=b=c\nbrokenline\n")
        try:
            stacks.parse_env(p)
            check("parse_env malformed exits", False)
        except SystemExit as e:
            check("parse_env malformed exits", "malformed" in str(e))
        p.write_text("# comment\n\nENV_SETUP=true\nLLDAP_JWT_SECRET=a=b=c\n")
        env = stacks.parse_env(p)
        check("parse_env comments skipped", "ENV_SETUP" in env and "LLDAP_JWT_SECRET" in env)
        check("parse_env first-= split", env["LLDAP_JWT_SECRET"] == "a=b=c")


# --- set_kv: round-trip + idempotency + append-if-missing ---
def test_set_kv():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "test.env"
        p.write_text("A=old\nB=\n")
        stacks.set_kv("B", "new", p)
        stacks.set_kv("C", "added", p)
        stacks.set_kv("A", "must-not-overwrite", p)
        env = stacks.parse_env(p)
        check("set_kv fills empty", env["B"] == "new")
        check("set_kv appends missing", env["C"] == "added")
        check("set_kv never overwrites", env["A"] == "old")
        before = p.read_text()
        stacks.set_kv("A", "x", p)
        stacks.set_kv("B", "x", p)
        stacks.set_kv("C", "x", p)
        check("set_kv idempotent", p.read_text() == before)


# --- render: jinja values, no residue, trailing newline preserved ---
def test_render():
    repo = Path(stacks.STACKS)
    values = {"base_dn": "dc=test,dc=org", "bind_pw": "pw&|special",
              "admin_group": "g_admin", "search_group": "g_search"}
    out = Path(tempfile.mkdtemp()) / "LDAP-Auth.xml"
    stacks.render(repo / "jellyfin" / "LDAP-Auth.xml.j2", out, values)
    xml = out.read_text()
    for var, val in values.items():
        check(f"render {var}", val in xml)
    check("render no @@ residue", "@@" not in xml)
    check("render trailing newline", xml.endswith("\n"))
    check("render special chars safe", "pw&|special" in xml)  # sed corruption class


# --- stack_dirs: validation + skip rule (no docker calls) ---
def test_stack_dirs():
    # validation path without touching real stacks: fake repo
    with tempfile.TemporaryDirectory() as tmp:
        old = stacks.STACKS
        stacks.STACKS = Path(tmp)
        try:
            (Path(tmp) / "good").mkdir()
            (Path(tmp) / "good" / "compose.yaml").touch()
            (Path(tmp) / "generated").mkdir()
            (Path(tmp) / "generated" / "gen.py").touch()
            (Path(tmp) / "empty").mkdir()
            (Path(tmp) / ".git").mkdir()
            all_d = [d.name for d in stacks.stack_dirs()]
            check("stack_dirs all skips non-stacks",
                  all_d == ["generated", "good"])
            check("stack_dirs named hit", stacks.stack_dirs(["good"])[0].name == "good")
            try:
                stacks.stack_dirs(["typo"])
                check("stack_dirs typo exits", False)
            except SystemExit as e:
                check("stack_dirs typo exits", "no such stack: typo" in str(e))
        finally:
            stacks.STACKS = old


# --- template files exist and contain expected placeholders ---
def test_templates():
    repo = Path(stacks.STACKS)
    j2 = (repo / "jellyfin" / "LDAP-Auth.xml.j2").read_text()
    lstu = (repo / "lstu" / "lstu.conf.j2").read_text()
    check("j2 base_dn", "{{ base_dn }}" in j2)
    check("j2 bind_pw", "{{ bind_pw }}" in j2)
    check("j2 groups", "{{ admin_group }}" in j2 and "{{ search_group }}" in j2)
    check("lstu secrets", "{{ secret1 }}" in lstu and "{{ secret2 }}" in lstu)
    check("no .example leftovers",
          [str(p) for p in repo.glob("**/*.example") if p.name != ".env.example"] == [])
    check("env template exists", (repo / ".env.j2").exists())


if __name__ == "__main__":
    test_parse_env()
    test_set_kv()
    test_render()
    test_stack_dirs()
    test_templates()
    print(f"\n{'FAILURES: ' + ', '.join(FAILS) if FAILS else 'ALL PASS'}")
    sys.exit(1 if FAILS else 0)
