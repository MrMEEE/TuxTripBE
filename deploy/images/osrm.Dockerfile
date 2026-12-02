ARG NATIVE_IMAGE
FROM ${NATIVE_IMAGE} AS build
RUN dnf -y --setopt=install_weak_deps=False install \
        curl-minimal zip unzip ninja-build perl bison flex autoconf automake libtool \
    && dnf clean all \
    && git clone https://github.com/microsoft/vcpkg.git /vcpkg \
    && git -C /vcpkg checkout fc552522c802fb725096eae0db11a108133b08e7 \
    && /vcpkg/bootstrap-vcpkg.sh -disableMetrics
ENV VCPKG_ROOT=/vcpkg VCPKG_MAX_CONCURRENCY=2 VCPKG_DISABLE_METRICS=1
RUN git clone --depth 1 --branch v26.11.0 https://github.com/Project-OSRM/osrm-backend.git /src \
    && test "$(git -C /src rev-parse HEAD)" = 00338a142ace7c0b92d74c630e230f074296ab30 \
    && cmake -S /src -B /src/build -DCMAKE_BUILD_TYPE=Release \
        -DENABLE_LTO=OFF -DENABLE_CCACHE=OFF \
        -DCMAKE_TOOLCHAIN_FILE=/vcpkg/scripts/buildsystems/vcpkg.cmake \
        -DVCPKG_TARGET_TRIPLET=x64-linux \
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
