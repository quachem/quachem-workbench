#!/bin/sh
# qcw-ws.sh: starts, checks and cancels one qchem-workbench job on a Linux workstation.
# The job folder is the folder that holds this file. Usage: sh qcw-ws.sh start|status|cancel
# ("run" is the helper's own first step inside the detached session; the workbench never
# sends it).
#
# A job is identified by its process ID together with the boot ID and the process start time
# from /proc, which the job records itself before it runs job.sh. A process ID that the system
# has given to another process since, or one from before a restart, is therefore never taken
# for the job, and the check needs nothing from the SSH connection that started the job.
JOB=$(cd "$(dirname "$0")" && pwd)
STATE="$JOB/qcw-state"

# The identity of process $1: "<boot id> <start time in clock ticks>", or nothing when no such
# process exists. The start time is field 22 of /proc/<pid>/stat; the fields are counted after
# the command name, which is in parentheses and may itself hold spaces.
identity() {
  case $1 in
    ''|*[!0-9]*) return 1 ;;
  esac
  stat=$(cat "/proc/$1/stat" 2>/dev/null) || return 1
  boot=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null) || return 1
  rest=${stat##*) }
  # shellcheck disable=SC2086
  set -- $rest
  [ $# -ge 20 ] || return 1
  echo "$boot ${20}"
}

alive() {
  [ -f "$STATE/pid" ] && [ -f "$STATE/identity" ] || return 1
  now=$(identity "$(cat "$STATE/pid")") || return 1
  [ "$now" = "$(cat "$STATE/identity")" ]
}

case "${1:-}" in
run)
  # Inside the new session: record who this process is, then become job.sh. exec keeps the
  # process ID and its start time, so the recorded identity stays the job's.
  identity $$ > "$STATE/identity.tmp" && mv "$STATE/identity.tmp" "$STATE/identity"
  echo $$ > "$STATE/pid.tmp" && mv "$STATE/pid.tmp" "$STATE/pid"
  exec sh "$JOB/job.sh"
  ;;
start)
  mkdir -p "$STATE" "$JOB/output"
  # The shell creates the lock file itself with noclobber (O_EXCL), so of two starts at once only
  # one creates it and a job is never launched twice. mkdir is not used as the lock: uutils
  # coreutils (Ubuntu 26.04) lets several concurrent mkdirs of one folder succeed.
  if [ -f "$STATE/pid" ] || ! (set -C; : > "$STATE/start.lock") 2>/dev/null; then
    echo "this job was started before" >&2
    exit 65
  fi
  # setsid makes the job the leader of its own session and process group, so cancel can stop
  # all of it, and nohup keeps it running after the SSH channel closes.
  setsid nohup sh "$JOB/qcw-ws.sh" run > "$STATE/job.log" 2>&1 < /dev/null &
  i=0
  while [ ! -f "$STATE/pid" ] && [ $i -lt 100 ]; do
    sleep 0.1 2>/dev/null || sleep 1
    i=$((i + 1))
  done
  if [ ! -f "$STATE/pid" ]; then
    echo "the job did not start within 10 s; see $STATE/job.log" >&2
    exit 70
  fi
  echo "started $(cat "$STATE/pid")"
  ;;
status)
  if [ -f "$STATE/exit_code" ]; then
    echo "exited $(cat "$STATE/exit_code")"
  elif [ -f "$STATE/cancelled" ]; then
    echo "cancelled"
  elif alive; then
    echo "running $(cat "$STATE/pid")"
  else
    echo "vanished"
  fi
  ;;
cancel)
  if [ -f "$STATE/exit_code" ]; then
    echo "exited $(cat "$STATE/exit_code")"
    exit 0
  fi
  mkdir -p "$STATE"
  touch "$STATE/cancelled"
  # Signal only the job's own process group, and only while the recorded identity still
  # matches, so a process that reuses the ID is never touched.
  if alive; then
    kill -TERM -- "-$(cat "$STATE/pid")" 2>/dev/null || kill -TERM "$(cat "$STATE/pid")" 2>/dev/null
  fi
  if command -v docker >/dev/null 2>&1; then
    docker rm -f "qcw-$(basename "$JOB")" >/dev/null 2>&1
  fi
  echo "cancelled"
  ;;
*)
  echo "usage: sh qcw-ws.sh start|status|cancel" >&2
  exit 64
  ;;
esac
