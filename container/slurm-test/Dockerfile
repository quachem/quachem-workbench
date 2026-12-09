# The Slurm test cluster's node image (test infrastructure only; docs/decisions.md, "The
# containerised Slurm test cluster"). Ubuntu 24.04, pinned by its index digest, with Ubuntu's
# own Slurm 23.11, munge, MariaDB, OpenSSH and squashfs-tools packages at the versions in
# apt-packages.txt. install-debs.sh installs the exact .deb files of apt-debs-amd64.txt (written
# by scripts/apt-debs.sh from snapshot UBUNTU_SNAPSHOT of the Ubuntu snapshot service), checked
# by SHA-256, so a rebuild installs the same files and reads no package index.
FROM ubuntu:24.04@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b

ARG UBUNTU_SNAPSHOT=20261125T000000Z
ENV DEBIAN_FRONTEND=noninteractive
RUN --mount=type=bind,source=install-debs.sh,target=/tmp/os/install-debs.sh \
    --mount=type=bind,source=apt-debs-amd64.txt,target=/tmp/os/apt-debs-amd64.txt \
    sh /tmp/os/install-debs.sh /tmp/os/apt-debs-amd64.txt "${UBUNTU_SNAPSHOT}"

# One munge key in the image, so every node shares it. It protects nothing outside the test
# network. The test user has no password ("*"), so only its key logs in; useradd leaves the
# account locked ("!"), which sshd refuses.
RUN mungekey --force --keyfile /etc/munge/munge.key \
 && chown munge:munge /etc/munge/munge.key && chmod 0400 /etc/munge/munge.key \
 && useradd -u 2000 -m -s /bin/bash qcwtest && usermod -p '*' qcwtest \
 && install -d -o slurm -g slurm /var/spool/slurmctld /var/log/slurm \
 && ssh-keygen -A

COPY slurm.conf cgroup.conf /etc/slurm/
COPY --chown=slurm:slurm --chmod=0600 slurmdbd.conf /etc/slurm/slurmdbd.conf
COPY init.sql /etc/qcw-slurmtest/init.sql
COPY sshd_config /etc/ssh/sshd_config
COPY --chmod=0755 apptainer-shim /usr/local/bin/apptainer
COPY --chmod=0755 srun-shim /usr/local/bin/srun
COPY --chmod=0755 entrypoint.sh /usr/local/bin/qcw-slurmtest-entrypoint
ENTRYPOINT ["/usr/local/bin/qcw-slurmtest-entrypoint"]
