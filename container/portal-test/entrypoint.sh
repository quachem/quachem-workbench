#!/bin/bash
# Starts munged, Dex and Apache. The Slurm test cluster runs beside it and shares /home.
set -euo pipefail
# A stopped container leaves its users' web server sockets behind, and nothing answers on them.
rm -rf /var/run/ondemand-nginx/*
install -d -o munge -g munge -m 0755 /run/munge
runuser -u munge -- /usr/sbin/munged
# The terminal page logs in to the test cluster's login node with the test user's key in /home.
until ssh-keyscan -t ed25519 ctl > /etc/ssh/ssh_known_hosts 2>/dev/null; do sleep 1; done
# --insecure turns on Dex's built-in test account (ood_portal.yml).
/opt/ood/ood-portal-generator/sbin/update_ood_portal --force --insecure
runuser -u ondemand-dex -- /usr/sbin/ondemand-dex serve /etc/ood/dex/config.yaml &
exec apachectl -D FOREGROUND
