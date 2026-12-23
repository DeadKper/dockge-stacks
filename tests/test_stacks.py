#!/usr/bin/env python3
"""Dev-only self-checks for stacks.py (run: python3 tests/test_stacks.py)."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import stacks  # noqa: E402
from lib import env as lenv  # noqa: E402
from lib.xproc import render  # noqa: E402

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
        lenv.set_kv("B", "new", p)
        lenv.set_kv("C", "added", p)
        lenv.set_kv("A", "must-not-overwrite", p)
        env = stacks.parse_env(p)
        check("set_kv fills empty", env["B"] == "new")
        check("set_kv appends missing", env["C"] == "added")
        check("set_kv never overwrites", env["A"] == "old")
        before = p.read_text()
        lenv.set_kv("A", "x", p)
        lenv.set_kv("B", "x", p)
        lenv.set_kv("C", "x", p)
        check("set_kv idempotent", p.read_text() == before)


# --- render: jinja values, no residue, trailing newline preserved ---
def test_render():
    repo = Path(stacks.STACKS)
    values = {"base_dn": "dc=test,dc=org", "bind_pw": "pw&|special",
              "admin_group": "g_admin"}
    out = Path(tempfile.mkdtemp()) / "LDAP-Auth.xml"
    render(repo / "jellyfin" / "LDAP-Auth.xml.j2", out, values)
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
    # lldap contract: plain LDAP 3890, uid attrs, memberof admin filter,
    # no SSL (loopback only), objectClass=person search
    check("j2 groups", "{{ bind_user }}" in j2 and "(objectClass=person)" in j2
          and "<UseSsl>false</UseSsl>" in j2 and "<LdapPort>3890</LdapPort>" in j2)
    check("j2 bind_pw", "{{ bind_pw }}" in j2)
    check("lstu secrets", "{{ secret1 }}" in lstu and "{{ secret2 }}" in lstu)
    check("lstu ldap gate", "ldap =>" in lstu and "{{ svc_password }}" in lstu
          and "{{ apps_admin_group }}" in lstu)
    envt = (repo / ".env.j2").read_text()
    check("TOP_LEVEL_DOMAIN in env template", "TOP_LEVEL_DOMAIN={{ TOP_LEVEL_DOMAIN }}" in envt)
    check("no .example leftovers",
          [str(p) for p in repo.glob("**/*.example") if p.name != ".env.example"] == [])
    check("env template exists", (repo / ".env.j2").exists())


if __name__ == "__main__":
    test_parse_env()
    test_set_kv()
    test_render()
    test_stack_dirs()
    test_templates()


# --- lldap bootstrap: contract tests (mocked LDAP seam) ---

def test_lldap_bootstrap():
    spec_ok = True
    here = Path(__file__).resolve().parent.parent / "lldap"
    sys.path.insert(0, str(here))
    lboot = __import__("bootstrap")  # dynamic: static analysis can't resolve dir-relative
    mod = lboot

    env = {"ADMIN_USER": "admin", "ADMIN_PASSWORD": "x",
           "LLDAP_ADMIN_PASSWORD": "bindpw", "LLDAP_BASE_DN": "dc=d,dc=com",
           "LLDAP_APPS_ADMIN_GROUP": "lldap_apps_admin",
           "LLDAP_SERVICE_ACCOUNT_GROUPS": "lldap_strict_readonly",
           "LLDAP_SERVICE_ACCOUNT_PASSWORD": "svc"}

    # is_bootstrapped False when port closed (net.port_open monkeypatched)
    import lib.net as lnet
    lnet.port_open = lambda *a, **k: False
    mod.port_open = lnet.port_open
    check("lldap boot: port closed -> False", mod.is_bootstrapped(env) is False)

    # mock: svc-apps + all groups exist, human admin exists -> True
    existing = {"(uid=svc-apps)": "uid=svc-apps,ou=people", "(uid=admin)": "uid=admin,ou=people",
                "(cn=lldap_apps_admin)": "cn=lldap_apps_admin,ou=groups",
                "(cn=lldap_strict_readonly)": "cn=lldap_strict_readonly,ou=groups",
                "(cn=lldap_apps)": "cn=lldap_apps,ou=groups"}
    mod.ldap_search = lambda q, env=None: existing.get(q.strip("()") and q, "")
    lnet.port_open = lambda *a, **k: True
    mod.port_open = lnet.port_open
    check("lldap boot: all present -> True", mod.is_bootstrapped(env) is True)

    # partial: group missing -> False (self-heal signal)
    del existing["(cn=lldap_apps)"]
    check("lldap boot: group missing -> False", mod.is_bootstrapped(env) is False)
    existing["(cn=lldap_apps)"] = "cn=lldap_apps,ou=groups"  # restore for later asserts

    # render: templates produce valid JSON with env data
    import tempfile, json as _json
    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp)
        gt, ut = tdir / "g.j2", tdir / "u.j2"
        gt.write_text("{{ groups | tojson(indent=2) }}\n")
        ut.write_text("{{ users | tojson(indent=2) }}\n")
        go, uo = tdir / "g.json", tdir / "u.json"
        render(gt, go, {"groups": [{"name": g} for g in
                       (env["LLDAP_APPS_ADMIN_GROUP"], env["LLDAP_SERVICE_ACCOUNT_GROUPS"], "lldap_apps")]})
        render(ut, uo, {"users": [{"id": "svc-apps", "email": "s@x", "displayName": "S",
                       "password": env["LLDAP_SERVICE_ACCOUNT_PASSWORD"], "groups": [env["LLDAP_SERVICE_ACCOUNT_GROUPS"]]}]})
        gj, uj = _json.loads(go.read_text()), _json.loads(uo.read_text())
        check("lldap boot: groups.json valid + env-derived",
              [g["name"] for g in gj] == ["lldap_apps_admin", "lldap_strict_readonly", "lldap_apps"])
        check("lldap boot: users.json svc-apps + group",
              uj[0]["id"] == "svc-apps" and uj[0]["groups"] == ["lldap_strict_readonly"])

    # empty ADMIN_USER -> human admin not required
    env2 = dict(env, ADMIN_USER="")
    check("lldap boot: empty ADMIN_USER -> still True (admin not required)",
          mod.is_bootstrapped(env2) is True)


def test_password_incident_guards(mod=None):
    """The 2026-12-23 regression class: rendered configs must never carry a
    password for an EXISTING user, and render_env must refuse to lose values."""
    import tempfile, json as _json
    if mod is None:
        mod = __import__("bootstrap")

    # 1. lldap _render_configs strips password for existing users, keeps for new
    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp)
        groups_dir = tdir / "group-configs"
        users_dir = tdir / "user-configs"
        groups_dir.mkdir(); users_dir.mkdir()
        (groups_dir / "group.json.j2").write_text("{{ g | tojson }}")
        (users_dir / "user.json.j2").write_text("{{ u | tojson }}")

        env = {"ADMIN_USER": "admin", "ADMIN_PASSWORD": "human-pw",
               "LLDAP_ADMIN_PASSWORD": "bindpw",
               "LLDAP_APPS_ADMIN_GROUP": "lldap_apps_admin",
               "LLDAP_SERVICE_ACCOUNT_GROUPS": "lldap_strict_readonly",
               "LLDAP_SERVICE_ACCOUNT_PASSWORD": "svc-pw"}

        mod.GROUPS_DIR = groups_dir
        mod.USERS_DIR = users_dir
        mod.GROUP_TEMPLATE = groups_dir / "group.json.j2"
        mod.USER_TEMPLATE = users_dir / "user.json.j2"
        import lib.net as lnet
        lnet.port_open = lambda *a, **k: True  # simulate live lldap
        existing = {"(uid=admin)": "uid=admin,", "(uid=svc-apps)": "uid=svc-apps,"}
        mod.ldap_search = lambda q, env=None: existing.get(q.strip("()") and q, "")
        mod._render_configs(env)
        mj = _json.loads((users_dir / "user-admin.json").read_text())
        sj = _json.loads((users_dir / "user-svc-apps.json").read_text())
        check("password guard: existing user has NO password field",
              "password" not in mj and "password" not in sj)

        # new user (not in LDAP): password present
        existing.clear()
        mod._render_configs(env)
        mj = _json.loads((users_dir / "user-admin.json").read_text())
        sj = _json.loads((users_dir / "user-svc-apps.json").read_text())
        check("password guard: new user KEEPS password",
              mj.get("password") == "human-pw" and sj.get("password") == "svc-pw")

        # stale rendered entries are cleaned
        (users_dir / "user-gone.json").write_text("{}")
        mod._render_configs(env)
        check("password guard: stale configs cleared",
              not (users_dir / "user-gone.json").exists())

    # 2. env guard: lost values are fatal
    import lib.env as lenv
    with tempfile.TemporaryDirectory() as tmp:
        old_env, old_tpl = lenv.ENV, lenv.ENV_TEMPLATE
        lenv.ENV = Path(tmp) / ".env"
        lenv.ENV_TEMPLATE = Path(tmp) / ".env.j2"
        try:
            lenv.ENV.write_text("KEEP=oldvalue\n")
            lenv.ENV_TEMPLATE.write_text("KEEP={{ KEEP }}\nOTHER={{ OTHER }}\n")
            prev = {"KEEP": "oldvalue"}
            lenv.render_env()
            lenv.guard_lost_values(prev)  # intact render -> no exit
            check("env guard: intact render passes", True)
            lenv.ENV.write_text("KEEP=\n")
            try:
                lenv.guard_lost_values(prev)
                check("env guard: lost value exits", False)
            except SystemExit as e:
                check("env guard: lost value exits", "LOST" in str(e) and "KEEP" in str(e))
        finally:
            lenv.ENV, lenv.ENV_TEMPLATE = old_env, old_tpl


def test_env_quoting():
    """set_kv writes single-quoted; parse_env reads both quoted and bare."""
    old_env, old_tpl = lenv.ENV, lenv.ENV_TEMPLATE
    try:
        with tempfile.TemporaryDirectory() as tmp:
            lenv.ENV = Path(tmp) / ".env"
            lenv.ENV.write_text("EMPTY=\nKEEP=bare\n")
            nasty = "$argon2id$v=19=m=65536=abc+/="
            lenv.set_kv("EMPTY", nasty)
            env = lenv.parse_env()
            check("set_kv quotes value", "EMPTY='$" in lenv.ENV.read_text())
            check("roundtrip $,=,+,/", env["EMPTY"] == nasty)
            check("bare value still parses", env["KEEP"] == "bare")
            lenv.set_kv("EMPTY", "second")  # idempotent: non-empty not overwritten
            check("set_kv idempotent", lenv.parse_env()["EMPTY"] == nasty)
    finally:
        lenv.ENV, lenv.ENV_TEMPLATE = old_env, old_tpl


test_lldap_bootstrap()
test_password_incident_guards()
test_env_quoting()
print(f"\n{'FAILURES: ' + ', '.join(FAILS) if FAILS else 'ALL PASS'}")
sys.exit(1 if FAILS else 0)
