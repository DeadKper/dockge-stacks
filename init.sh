#!/bin/bash
# UpCloud initialization script (bash). Paste into Server → Advanced → Initialization.
# Assumes Ubuntu latest image, SSH keys added via panel.
set -euo pipefail

# --- packages ---
apt-get update && apt-get -y upgrade
export DEBIAN_FRONTEND=noninteractive
apt-get install -y git restic rclone sqlite3 ufw unattended-upgrades curl jq

# --- unattended security upgrades ---
cat > /etc/apt/apt.conf.d/50unattended-upgrades <<'EOF'
Unattended-Upgrade::Allowed-Origins {
  "${distro_id}:${distro_codename}-security";
};
Unattended-Upgrade::Remove-Unused-Kernel-Packages true;
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "04:00";
EOF
systemctl restart unattended-upgrades || true

# --- ssh hardening ---
cat > /etc/ssh/sshd_config.d/99-hardening.conf <<'EOF'
PasswordAuthentication no
PermitRootLogin prohibit-password
EOF
systemctl restart ssh

# --- docker (rootful; updates flow via Docker apt repo through unattended-upgrades) ---
curl -fsSL https://get.docker.com | sh
systemctl enable --now docker

# --- clone stacks ---
mkdir -p /opt/stacks /opt/backups /srv
# NOTE: needs a deploy key already installed for the private repo.
# If clone fails, the rest of the script still completed; clone manually.
git clone git@github.com:DeadKper/deadkper-homelab-stacks.git /opt/stacks || echo "WARN: clone failed - do it manually"

# --- firewall: SSH + WireGuard only; HTTP rides Cloudflare Tunnel (outbound) ---
ufw default deny incoming
ufw allow 22/tcp
ufw allow 51820/udp
ufw --force enable

# --- restic nightly backup (configure creds after first boot, see README) ---
cat > /opt/backups/restic-backup.sh <<'EOF'
#!/bin/bash
set -euo pipefail
export RESTIC_REPOSITORY="rclone:upcloud-obs:deadkper-backups"
export RESTIC_PASSWORD_FILE="/opt/backups/.restic-pass"
restic backup /srv
restic forget --keep-daily 14 --keep-weekly 8 --keep-monthly 12 --prune
EOF
chmod 700 /opt/backups/restic-backup.sh
cat > /etc/cron.d/restic-backup <<'EOF'
0 3 * * * root /opt/backups/restic-backup.sh >> /var/log/restic-backup.log 2>&1
EOF

# --- try to start stacks (compose files without .env get an empty one) ---
for d in /opt/stacks/*/; do
  [ -f "$d/compose.yaml" ] || continue
  [ -f "$d/.env" ] || touch "$d/.env"
  docker compose --project-directory "$d" up -d || true
done

echo "init done"
