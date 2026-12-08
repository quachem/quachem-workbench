#!/bin/bash
# Runs on the instance as root: installs the self-terminate timer, the third stop after the
# driver and the watchdog. It fires even if the local computer sleeps or loses its connection.
# Usage: setup.sh <instance-id> <seconds-from-now>s
set -eu
echo "$1" > /root/.qcw-instance-id
umask 077
printf 'Authorization: Bearer %s\n' "$(tr -d '\n' < /root/.lambda-key)" > /root/.lambda-auth-header
install -m 700 /home/ubuntu/selfterm.sh /root/selfterm.sh
systemd-run --unit qcw-selfterm --on-active="$2" /root/selfterm.sh
systemctl list-timers qcw-selfterm* --no-pager
