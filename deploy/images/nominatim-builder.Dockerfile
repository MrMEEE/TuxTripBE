ARG NATIVE_IMAGE
FROM ${NATIVE_IMAGE} AS build
RUN git clone --depth 1 --branch 1.11.0 https://github.com/osm2pgsql-dev/osm2pgsql.git /src \
    && test "$(git -C /src rev-parse HEAD)" = cf66989fa2a47aa406f25c0be79e3b4e146284ee \
    && cmake -S /src -B /src/build -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTS=OFF \
    && cmake --build /src/build --parallel 2 --target osm2pgsql \
    && cmake --install /src/build
COPY deploy/nominatim/requirements.txt /tmp/requirements.txt
RUN python3.12 -m venv /tmp/wheelenv \
    && /tmp/wheelenv/bin/pip wheel --wheel-dir /wheels -r /tmp/requirements.txt

FROM registry.access.redhat.com/ubi10/python-312-minimal:latest
USER 0
COPY deploy/images/el10.repo /etc/yum.repos.d/tuxtrip-el10.repo
RUN microdnf install -y boost-system boost-filesystem lua-libs libpq libicu \
    expat bzip2-libs zlib proj postgresql libstdc++ && microdnf clean all
COPY --from=build /usr/local/bin/osm2pgsql /usr/local/bin/osm2pgsql
COPY --from=build /usr/local/share/osm2pgsql/ /usr/local/share/osm2pgsql/
COPY --from=build /wheels/ /tmp/wheels/
COPY deploy/nominatim/requirements.txt /tmp/requirements.txt
RUN pip install --no-index --find-links=/tmp/wheels -r /tmp/requirements.txt \
    && rm -r /tmp/wheels \
    && osm2pgsql --version && nominatim --version
USER 1001
