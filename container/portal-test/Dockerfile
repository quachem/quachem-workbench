# A real Open OnDemand portal on the login node of the Slurm test cluster (test infrastructure
# only). It adds the portal's packages, with Dex as the sign-in page, to the image of
# container/slurm-test. OOD_RELEASE names the portal's apt package (4.2.0, 4.1.0, 4.0.0 or 3.1.2),
# so one file tests several series.
FROM qcw-slurmtest-node:23.11.4
ARG OOD_RELEASE=4.2.0
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends wget ca-certificates curl gnupg \
 && wget -qO /tmp/ood.deb "https://apt.osc.edu/ondemand/${OOD_RELEASE%.*}/ondemand-release-web_${OOD_RELEASE}-noble_all.deb" \
 && apt-get install -y /tmp/ood.deb && apt-get update \
 && (apt-get install -y ondemand ondemand-dex || (apt-cache policy ondemand nodejs; exit 1)) \
 && rm -rf /var/lib/apt/lists/* /tmp/ood.deb
COPY ood_portal.yml /etc/ood/config/ood_portal.yml
COPY cluster.yml /etc/ood/config/clusters.d/qcwtest.yml
COPY --chmod=0755 user-map /usr/local/bin/qcw-user-map
COPY --chmod=0755 entrypoint.sh /usr/local/bin/qcw-portaltest-entrypoint
ENTRYPOINT ["/usr/local/bin/qcw-portaltest-entrypoint"]
