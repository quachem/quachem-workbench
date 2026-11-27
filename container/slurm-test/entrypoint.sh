#!/bin/bash
# Starts one node of the Slurm test cluster: db (MariaDB), ctl (munged, slurmdbd, slurmctld
# and sshd, the login node) or c1 (munged and slurmd, the compute node).
set -euo pipefail

start_munge() {
  install -d -o munge -g munge -m 0755 /run/munge
  runuser -u munge -- /usr/sbin/munged
}

case "${1:-}" in
  db)
    install -d -o mysql -g mysql /run/mysqld
    if [ ! -d /var/lib/mysql/mysql ]; then
      mariadb-install-db --user=mysql --datadir=/var/lib/mysql --skip-test-db >/dev/null
    fi
    exec runuser -u mysql -- /usr/sbin/mariadbd --bind-address=0.0.0.0 \
      --init-file=/etc/qcw-slurmtest/init.sql
    ;;
  ctl)
    start_munge
    until mariadb -h db -u slurm -pqcw-slurmtest-only -e 'select 1' >/dev/null 2>&1; do sleep 1; done
    /usr/sbin/slurmdbd
    until sacctmgr -n show cluster >/dev/null 2>&1; do sleep 1; done
    sacctmgr -n -P show cluster format=cluster | grep -qx qcwtest || sacctmgr -i add cluster qcwtest
    sacctmgr -n -P show account format=account | grep -qx qcw || sacctmgr -i add account qcw
    sacctmgr -n -P show user format=user | grep -qx qcwtest \
      || sacctmgr -i add user qcwtest account=qcw
    /usr/sbin/slurmctld
    # The test user's key: made once per /home volume, read out by scripts/slurm-test-cluster.sh.
    if [ ! -f /home/qcwtest/.ssh/id_ed25519 ]; then
      runuser -u qcwtest -- bash -c 'mkdir -p -m 700 ~/.ssh && ssh-keygen -q -t ed25519 -N "" -C qcw-slurmtest -f ~/.ssh/id_ed25519 && cp ~/.ssh/id_ed25519.pub ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys'
    fi
    install -d -m 0755 /run/sshd
    exec /usr/sbin/sshd -D -e
    ;;
  c1)
    # slurmd writes its step daemons' cgroup (system.slice/c1_slurmstepd.scope) into this
    # container's own cgroup namespace; compose.yaml gives c1 a private namespace and
    # CAP_SYS_ADMIN, so the tree can be made writable here. Docker's init process (init: true)
    # is PID 1 and stays at the namespace root: Slurm 23.11 reads PID 1's cgroup as the root of
    # the tree, and slurmd as PID 1 would move itself into the scope and put the root there.
    if [ "$(cat /proc/self/cgroup)" != "0::/" ]; then
      echo "c1 needs a cgroup v2 host and a private cgroup namespace; /proc/self/cgroup reads $(cat /proc/self/cgroup)" >&2
      exit 1
    fi
    if ! touch /sys/fs/cgroup/.qcw-writable 2>/dev/null; then mount -o remount,rw /sys/fs/cgroup; fi
    rm -f /sys/fs/cgroup/.qcw-writable
    mkdir -p /sys/fs/cgroup/system.slice
    start_munge
    install -d /var/spool/slurmd
    exec /usr/sbin/slurmd -D -N c1
    ;;
  *)
    echo "usage: entrypoint.sh db|ctl|c1" >&2
    exit 64
    ;;
esac
