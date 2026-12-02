FROM registry.access.redhat.com/ubi10/ubi:latest
COPY deploy/images/el10.repo /etc/yum.repos.d/tuxtrip-el10.repo
RUN dnf -y install \
    https://download.postgresql.org/pub/repos/yum/reporpms/EL-10-x86_64/pgdg-redhat-repo-42.0-71.rhel10PGDG.noarch.rpm \
    && dnf -y --setopt=install_weak_deps=False install \
        postgresql16-server postgresql16-contrib postgis35_16 \
        glibc-langpack-en nss_wrapper-libs \
    && dnf clean all
ENV PATH=/usr/pgsql-16/bin:$PATH PGDATA=/var/lib/postgresql/data/pgdata HOME=/tmp
COPY deploy/images/postgres-run /usr/local/bin/postgres-run
RUN chmod 755 /usr/local/bin/postgres-run \
    && postgres --version \
    && test -f /usr/pgsql-16/share/extension/postgis.control \
    && test -f /usr/pgsql-16/share/extension/postgis_raster.control
USER 1001
EXPOSE 5432
ENTRYPOINT ["/usr/local/bin/postgres-run"]
