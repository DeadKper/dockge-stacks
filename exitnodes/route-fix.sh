#!/bin/sh
# Routing fix learned live 2026-12-19: tailscaled re-adds a bad rule
# (99: to 100.64.0.0/10 lookup 199) whose only route is 'via docker gw dev
# eth0' - reply packets die on the host. Table 52 holds the real
# 'dev tailscale0' peer routes; enforce it at priority 50, delete 199 each
# pass, keep the fwmark underlay rule. Patrol runs in bg so it survives
# tailscaled restarts inside the same container.
( while true; do
    ip rule show | grep -q 'to 100.64.0.0/10 lookup 52' || \
      ip rule add to 100.64.0.0/10 lookup 52 priority 50
    ip rule del to 100.64.0.0/10 lookup 199 priority 99 2>/dev/null || true
    ip rule show | grep -q 'fwmark 0x80000.*lookup main' || \
      ip rule add fwmark 0x80000/0xff0000 lookup main priority 99
    sleep 10
  done ) &
exec containerboot
