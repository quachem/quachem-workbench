#!/bin/bash
# Independent cap: terminates the instance at launch + cap seconds, whatever the driver does.
# Start it in the background before the driver. Usage: watchdog.sh <instance-id> <launch-iso> <cap-seconds>
HERE=$(cd "$(dirname "$0")" && pwd); ID=$1; L0=$(date -u -d "$2" +%s); CAP=$3
lam() { python "$HERE/lam.py" "$@"; }
while [ "$(date +%s)" -lt $((L0 + CAP)) ]; do
  st=$(lam status "$ID" 2>/dev/null | head -1 | awk '{print $2}')
  case "$st" in terminating|terminated|None) echo "$(date -u +%T) watchdog: already $st"; exit 0;; esac
  sleep 20; done
echo "$(date -u +%T) watchdog: cap reached, terminating"; lam terminate "$ID" | head -1
