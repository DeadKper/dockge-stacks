#!/bin/bash
# General Debian VPS initialization script. Idempotent: safe to re-run on an
# already-initialized server. Assumes SSH keys added via provider panel.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

# --- packages ---
apt-get update
apt-get -y upgrade
apt-get install -y git restic rclone sqlite3 ufw fail2ban unattended-upgrades curl jq python3-yaml python3-jinja2 argon2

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
systemctl restart ssh || systemctl restart sshd

# --- docker (rootful; updates flow via Docker apt repo through unattended-upgrades) ---
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sh
fi
systemctl enable --now docker

# --- docker daemon: fixed-size default address pools incl. a ULA v6 pool, so
# every compose project gets an ipv6-capable network by default ---
DAEMON_JSON=/etc/docker/daemon.json
if [ ! -f "$DAEMON_JSON" ]; then
  cat > "$DAEMON_JSON" <<'EOF'
{
  "default-address-pools": [
    {"base": "172.17.0.0/12", "size": 16},
    {"base": "fd00:dead:beef::/48", "size": 64}
  ],
  "ipv6": true,
  "fixed-cidr-v6": "fd00:dead:beef:ffff::/64",
  "ip6tables": true
}
EOF
  systemctl restart docker
fi

# --- zram swap: Debian cloud images ship swap-less; an OOM/pressure event then
# sends kswapd into an unproductive scan loop (load 7-14, box unreachable) —
# anonymous memory is unreclaimable without swap. zram over disk swap: fast,
# no wear, effectively doubles RAM. Next step if insufficient: zswap, not disk.
if ! swapon --noheadings 2>/dev/null | grep -q .; then
  apt-get install -y systemd-zram-generator
  cat > /etc/systemd/zram-generator.conf <<'EOF'
[zram0]
zram-size = min(ram / 2, 4096)
compression-algorithm = lzo-rle
swap-priority = 10
EOF
  systemctl daemon-reload
  systemctl start systemd-zram-setup@zram0.service
fi

# --- clone stacks (skip if present) ---
mkdir -p /opt/stacks /opt/backups /srv
if [ ! -d /opt/stacks/.git ]; then
  # point this at your own fork/repo of dockge-stacks
  git clone <YOUR-STACKS-REPO-URL> /opt/stacks \
    || echo "WARN: clone failed - do it manually"
fi

# --- firewall: SSH only; HTTP rides Cloudflare Tunnel, VPN is Tailscale (no inbound port) ---
ufw default deny incoming
ufw allow 22/tcp
ufw allow 41641/udp comment 'tailscale/exitnode wireguard'
ufw allow 25,465,587,143,993/tcp comment 'stalwart mail'
ufw --force enable

# Docker published ports bypass ufw INPUT via FORWARD/DOCKER chains; gate them in
# DOCKER-USER (first user hook in the FORWARD path). Allow-list = public ports:
# NC 11000 + stalwart mail. Anything else a stack publishes must be added here
# or it stays unreachable from the internet.
cat > /usr/local/sbin/docker-user-guard.sh <<'GUARDEOF'
#!/bin/bash
set -euo pipefail
ALLOW_TCP="11000 25 143 465 587 993"
iptables -N DOCKER-USER 2>/dev/null || true
iptables -F DOCKER-USER
for port in $ALLOW_TCP; do
  iptables -A DOCKER-USER -p tcp --dport $port -j RETURN
done
iptables -A DOCKER-USER -m conntrack --ctstate RELATED,ESTABLISHED -j RETURN
iptables -A DOCKER-USER -s 172.16.0.0/12 -j RETURN
iptables -A DOCKER-USER -s 10.0.0.0/8 -j RETURN
iptables -A DOCKER-USER -s 192.168.0.0/16 -j RETURN
iptables -A DOCKER-USER -s 100.64.0.0/10 -j RETURN
iptables -A DOCKER-USER -j DROP
GUARDEOF
chmod 700 /usr/local/sbin/docker-user-guard.sh
/usr/local/sbin/docker-user-guard.sh
cat > /etc/systemd/system/docker-user-guard.service <<'SVEOF'
[Unit]
Description=Gate Docker published ports in DOCKER-USER (ufw bypass fix)
After=docker.service
Requires=docker.service
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/docker-user-guard.sh
RemainAfterExit=yes
[Install]
WantedBy=multi-user.target
SVEOF
systemctl daemon-reload
systemctl enable --now docker-user-guard.service

# --- ICMP: don't rate-limit echo replies (1/sec default broke latency testing) ---
cat > /etc/sysctl.d/99-icmp.conf <<'EOF'
net.ipv4.icmp_ratelimit = 0
EOF
# --- forwarding: exit-node routing needs v4+v6 forwarding enabled host-wide ---
cat > /etc/sysctl.d/99-forwarding.conf <<'EOF'
net.ipv4.ip_forward = 1
net.ipv6.conf.all.forwarding = 1
net.ipv6.conf.all.disable_ipv6 = 0
net.ipv6.conf.default.disable_ipv6 = 0
EOF
sysctl --system

# netplan: multi-NIC images (e.g. UpCloud) add a second default route via a private
# NIC; keep only eth0's, and pin the metadata service to its private link.
# Guard on eth3 existing: bare Debian (Anexia etc.) has single NIC and often
# no netplan at all.
if [ -d /etc/netplan ] && ls /sys/class/net/ | grep -q '^eth3$'; then
cat > /etc/netplan/60-eth3-no-default-route.yaml <<'EOF'
network:
  version: 2
  ethernets:
    eth3:
      match:
        macaddress: "REPLACE_WITH_ETH3_MAC"
      dhcp4-overrides:
        use-routes: false
      routes:
        - to: 169.254.169.254/32
          via: 10.0.0.1
EOF
MAC=$(cat /sys/class/net/eth3/address)
sed -i "s/REPLACE_WITH_ETH3_MAC/$MAC/" /etc/netplan/60-eth3-no-default-route.yaml
netplan apply
sysctl net.ipv4.icmp_ratelimit=0
fi

# --- restic nightly backup (configure creds after first boot, see README) ---
cat > /opt/backups/restic-backup.sh <<'EOF'
#!/bin/bash
set -euo pipefail
export RESTIC_REPOSITORY="rclone:b2:stacks-backups"
export RESTIC_PASSWORD_FILE="/opt/backups/.restic-pass"
restic backup /srv
restic forget --keep-daily 14 --keep-weekly 8 --keep-monthly 12 --prune
EOF
chmod 700 /opt/backups/restic-backup.sh
cat > /etc/cron.d/restic-backup <<'EOF'
0 3 * * * root /opt/backups/restic-backup.sh >> /var/log/restic-backup.log 2>&1
EOF

# --- bootstrap: secrets, lstu.conf, data dirs (idempotent, never overwrites) ---
# stacks up also brings every stack up; lstu needs a build on first run (no
# upstream image), which happens via its `up -d`.
# env update bootstraps .env (create/secrets/reconcile); up is gated on
# ENV_SETUP=true so the user can review secrets before anything goes live.
ln -sf /opt/stacks/stacks.py /usr/local/bin/stacks
if [ -f /opt/stacks/stacks.py ]; then
  stacks env update
  if grep -qE '^ENV_SETUP=true$' /opt/stacks/.env; then
    stacks up || echo "WARN: stacks up failed - run it manually"
  else
    echo "NOTE: .env ready for review at /opt/stacks/.env"
    echo "      set ENV_SETUP=true then run: stacks up"
  fi
else
  echo "WARN: stacks.py not found - bootstrap skipped"
fi

echo "init done"
