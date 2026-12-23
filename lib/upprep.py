"""Per-app up-path preparation that runs before stacks come up: data dirs,
lstu conf, jellyfin plugin + LDAP config. Idempotent, never overwrites live
runtime state (that lives in /srv, not the repo)."""
import os
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

from .env import ENV, parse_env
from .xproc import run, render

STACKS = Path(__file__).resolve().parent.parent

JF_PLUG_URL = ("https://github.com/jellyfin/jellyfin-plugin-ldapauth/releases/"
               "download/v24/ldap-authentication_24.0.0.0.zip")


def lstu_conf():
    out = STACKS / "lstu" / "lstu.conf"
    if out.exists():  # secrets are created once and never stored elsewhere
        return
    env = parse_env()
    render(STACKS / "lstu" / "lstu.conf.j2", out, {
        "secret1": run(["openssl", "rand", "-hex", "16"], capture_output=True, text=True).stdout.strip(),
        "secret2": run(["openssl", "rand", "-hex", "16"], capture_output=True, text=True).stdout.strip(),
        "TOP_LEVEL_DOMAIN": env.get("TOP_LEVEL_DOMAIN", ""),
        "ldap_base_dn": env.get("LLDAP_BASE_DN", ""),
        "svc_password": env.get("LLDAP_SERVICE_ACCOUNT_PASSWORD", ""),
        "apps_admin_group": env.get("LLDAP_APPS_ADMIN_GROUP", "lldap_apps_admin"),
    })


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


def jellyfin_ldap_disable(env):
    """Disable the LDAP auth integration only (plugin + LDAP-Auth.xml.j2 stay).
    Removes the rendered config so the plugin has no backend to use; deletion
    of the plugin/j2 is deferred to the bootstrap cleanup round."""
    xml = Path("/srv/jellyfin/config/plugins/configurations/LDAP-Auth.xml")
    if xml.exists():
        xml.unlink()
        print("jellyfin: LDAP-Auth.xml removed (plugin disabled)")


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
        })
        try:
            os.chown(xml, 2000, 2000)
        except PermissionError:
            pass
