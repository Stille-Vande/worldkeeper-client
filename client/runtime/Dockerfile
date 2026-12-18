FROM ghcr.io/nwnxee/unified:1ae87d0@sha256:e3bca6fcf0b5a16f13b39ba87da3c96ff4d78b05c6233f4a303d2ac6f40bf0e6 AS upstream
FROM debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0
RUN apt-get update && apt-get upgrade -y \
 && apt-get install -y --no-install-recommends ca-certificates libstdc++6 libmariadb3 libpq5 mariadb-client-core \
 && rm -rf /var/lib/apt/lists/*
COPY --from=upstream /nwn/data /nwn/data
COPY --from=upstream /nwn/nwnx /nwn/nwnx
# Interpreter plugins are not part of the client runtime contract. Their old
# interpreter/development toolchains must not enter the game runtime image.
RUN rm -f /nwn/nwnx/NWNX_Ruby.so /nwn/nwnx/NWNX_DotNET.so /nwn/nwnx/NWNX_SWIG_DotNET.so
COPY start.sh /opt/nwn-hosting/start.sh
COPY nwscript/nh_bridge.nss nwscript/nh_bridge.ncs /opt/nwn-hosting/nwscript/
RUN groupadd --gid 1000 nwnhost && useradd --uid 1000 --gid 1000 --home-dir /nwn/home --no-create-home --shell /usr/sbin/nologin nwnhost
ENV HOME=/nwn/home
WORKDIR /nwn/data/bin/linux-amd64
USER 1000:1000
ENTRYPOINT ["/bin/bash","/opt/nwn-hosting/start.sh"]
