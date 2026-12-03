# The Slurm test cluster's node image (test infrastructure only; docs/decisions.md, "The
# containerised Slurm test cluster"). Ubuntu 24.04, pinned by its index digest, with Ubuntu's
# own Slurm 23.11, munge, MariaDB, OpenSSH and squashfs-tools packages at the versions in
# apt-packages.txt, read from the Ubuntu snapshot service so a rebuild installs the same versions.
FROM ubuntu:24.04@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b

ARG UBUNTU_SNAPSHOT=20261125T000000Z
ENV DEBIAN_FRONTEND=noninteractive
COPY apt-packages.txt /tmp/apt-packages.txt
# snapshot.ubuntu.com redirects to HTTPS, so ca-certificates comes first from the base image's
# own archive, then every package (ca-certificates again) comes from the snapshot at its pin.
# Acquire::Retries retries a download that fails, as the snapshot service sometimes answers 503.
RUN printf 'Acquire::Retries "5";\n' > /etc/apt/apt.conf.d/80-retries \
 && apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && rm -f /etc/apt/sources.list.d/* /etc/apt/sources.list \
 && printf 'Types: deb\nURIs: http://snapshot.ubuntu.com/ubuntu/%s\nSuites: noble noble-updates noble-security\nComponents: main universe\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n' "${UBUNTU_SNAPSHOT}" > /etc/apt/sources.list.d/ubuntu.sources \
 && apt-get update \
 && grep -v '^#' /tmp/apt-packages.txt | xargs apt-get install -y --no-install-recommends --allow-downgrades \
 && rm -rf /var/lib/apt/lists/*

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
