ARG NATIVE_IMAGE
FROM ${NATIVE_IMAGE} AS build
RUN git clone --depth 1 --branch v6.0.0 https://github.com/Project-OSRM/osrm-backend.git /src \
    && test "$(git -C /src rev-parse HEAD)" = 054b0a6395f689a47a908b26b12e32ed7704c533 \
    && cmake -S /src -B /src/build -DCMAKE_BUILD_TYPE=Release \
        -DENABLE_LTO=OFF -DENABLE_CCACHE=OFF \
        -DCMAKE_CXX_FLAGS="-Wno-error=array-bounds" \
    && cmake --build /src/build --parallel 2 \
        --target osrm-routed osrm-extract osrm-partition osrm-customize \
    && mkdir -p /out/bin /out/profiles \
    && install /src/build/osrm-routed /src/build/osrm-extract \
        /src/build/osrm-partition /src/build/osrm-customize /out/bin/ \
    && cp -a /src/profiles/. /out/profiles/

FROM registry.access.redhat.com/ubi10/ubi:latest
COPY deploy/images/el10.repo /etc/yum.repos.d/tuxtrip-el10.repo
RUN dnf -y --setopt=install_weak_deps=False install \
    boost-date-time boost-iostreams boost-program-options boost-thread \
    tbb lua-libs expat bzip2-libs zlib curl-minimal && dnf clean all
COPY --from=build /out/bin/ /usr/local/bin/
COPY --from=build /out/profiles/ /opt/
RUN osrm-routed --version && osrm-extract --version
USER 1001
WORKDIR /opt
EXPOSE 5000
CMD ["osrm-routed", "--algorithm", "MLD", "/data/denmark.osrm"]
