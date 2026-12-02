FROM registry.access.redhat.com/ubi10/ubi:latest
COPY deploy/images/el10.repo /etc/yum.repos.d/tuxtrip-el10.repo
RUN dnf -y --setopt=install_weak_deps=False install \
    gcc gcc-c++ cmake make git tar gzip pkgconf-pkg-config \
    boost-devel lua-devel tbb-devel expat-devel bzip2-devel zlib-devel \
    libicu-devel libpq-devel proj-devel python3.12-devel python3-pip \
    nlohmann-json-devel && dnf clean all
