#!/bin/bash
# Runs on the instance: starts extras.sh when the suite has finished, if there is still time.
until [ -f ~/logs/SUITE_DONE ]; do sleep 15; done
if [ $(date -u +%s) -lt $(date -u -d 2026-11-27T04:02:00Z +%s) ]; then bash ~/extras.sh; else echo "extras skipped for time $(date -u +%FT%TZ)" >> ~/logs/times.txt; fi
