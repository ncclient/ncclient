# netopeer2/sysrepo NETCONF server (with NMDA, RFC 8342/8526) for ncclient's
# integration tests. Builds natively on amd64 and arm64 from a matching set
# of CESNET releases; Debian and Ubuntu package the libraries but not the
# netopeer2 server.
#
#   docker build -t ncclient-netopeer2 test/integration/netopeer2
#   docker run -d --name ncclient-netopeer2 -p 127.0.0.1:8830:830 ncclient-netopeer2
#   NCCLIENT_NETOPEER2=127.0.0.1:8830 pytest test/integration
#
# Login: netconf / netconf. Not for anything but testing.
FROM debian:trixie-slim

ARG LIBYANG=v6.5.2
ARG LIBNETCONF2=v4.8.2
ARG SYSREPO=v5.5.2
ARG NETOPEER2=v2.8.31

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential cmake git ca-certificates pkg-config \
        libpcre2-dev libssh-dev libssl-dev libcurl4-openssl-dev \
        libpam0g-dev libcrypt-dev \
    && rm -rf /var/lib/apt/lists/*

RUN set -eux; \
    build() { \
        git clone --depth 1 --branch "$2" "https://github.com/$1.git" "/src/${1#*/}"; \
        cmake -S "/src/${1#*/}" -B "/src/${1#*/}/build" \
              -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr; \
        make -C "/src/${1#*/}/build" -j"$(nproc)" install; \
        ldconfig; \
    }; \
    build CESNET/libyang "$LIBYANG"; \
    build CESNET/libnetconf2 "$LIBNETCONF2"; \
    build sysrepo/sysrepo "$SYSREPO"; \
    build CESNET/netopeer2 "$NETOPEER2"; \
    rm -rf /src

# - netconf user: netopeer2's default config only lets root log in. Allow
#   this user by password. Configure one method only: libnetconf2 requires
#   every configured method to succeed, not just one.
# - NACM: permit the netconf user everything; the default denies writes.
# - ncclient-test.yang: scratch configuration for edit-config tests.
COPY netconf-user.xml nacm.xml ncclient-test.yang /tmp/setup/
RUN sysrepocfg --edit=/tmp/setup/netconf-user.xml -d startup -m ietf-netconf-server \
    && sysrepocfg --edit=/tmp/setup/nacm.xml -d startup -m ietf-netconf-acm \
    && sysrepoctl -i /tmp/setup/ncclient-test.yang \
    && rm -rf /tmp/setup

EXPOSE 830
CMD ["netopeer2-server", "-d", "-v1"]
