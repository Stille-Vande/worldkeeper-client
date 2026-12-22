FROM ghcr.io/nwnxee/unified:1ae87d0@sha256:e3bca6fcf0b5a16f13b39ba87da3c96ff4d78b05c6233f4a303d2ac6f40bf0e6 AS upstream
FROM mcr.microsoft.com/dotnet/runtime:10.0-noble@sha256:3060a8127b75c80630db14cd7387cab7edab7dd8f51468baf37e03f7aceda7f8 AS dotnet
FROM debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0 AS ruby-build
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl g++ pkg-config ruby-dev patch && rm -rf /var/lib/apt/lists/*
# Rebuild the official Ruby plugin against Debian's supported runtime.
# No compiler, headers, SDK or source tree is copied into the game image.
RUN curl --fail --show-error --silent --location --proto '=https' --proto-redir '=https' \
      https://codeload.github.com/nwnxee/unified/tar.gz/1ae87d0234183ab678b5ce6661456c8eca86e498 -o /tmp/nwnx.tar.gz \
 && echo 'bc00496ce829ae82e74d999b947fefaacc91c591e45cf19d979ef59f26ab2ee4  /tmp/nwnx.tar.gz' | sha256sum -c - \
 && mkdir /source && tar -xzf /tmp/nwnx.tar.gz --strip-components=1 -C /source
COPY ruby-init.patch /tmp/ruby-init.patch
RUN cd /source && patch --batch --fuzz=0 -p1 < /tmp/ruby-init.patch
COPY --from=upstream /nwn/nwnx/NWNX_Core.so /nwn/nwnx/NWNX_Core.so
RUN g++ -shared -fPIC -fno-strict-aliasing -std=c++17 -O2 \
      -DNWNX_TARGET_NWN_BUILD=8193 -DNWNX_TARGET_NWN_BUILD_REVISION=37 -DNWNX_TARGET_NWN_BUILD_POSTFIX=17 \
      '-DPLUGIN_NAME="NWNX_Ruby"' -I/source/NWNXLib -I/source/NWNXLib/API \
      $(pkg-config --cflags ruby) /source/Plugins/Ruby/Ruby.cpp /nwn/nwnx/NWNX_Core.so \
      $(pkg-config --libs ruby) -o /NWNX_Ruby.so
FROM debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0
RUN apt-get update && apt-get upgrade -y \
 && apt-get install -y --no-install-recommends ca-certificates libstdc++6 libmariadb3 libpq5 mariadb-client-core ruby libruby3.3 libicu76 libssl3t64 tzdata \
 && rm -rf /var/lib/apt/lists/*
COPY --from=upstream /nwn/data /nwn/data
COPY --from=upstream /nwn/nwnx /nwn/nwnx
COPY --from=ruby-build /NWNX_Ruby.so /nwn/nwnx/NWNX_Ruby.so
COPY --from=dotnet /usr/share/dotnet /usr/share/dotnet
RUN ln -s /usr/share/dotnet/dotnet /usr/bin/dotnet
COPY start.sh /opt/nwn-hosting/start.sh
COPY nwscript/nh_bridge.nss nwscript/nh_bridge.ncs /opt/nwn-hosting/nwscript/
RUN groupadd --gid 1000 nwnhost && useradd --uid 1000 --gid 1000 --home-dir /nwn/home --no-create-home --shell /usr/sbin/nologin nwnhost
ENV HOME=/nwn/home DOTNET_ROOT=/usr/share/dotnet DOTNET_EnableDiagnostics=0
WORKDIR /nwn/data/bin/linux-amd64
USER 1000:1000
ENTRYPOINT ["/bin/bash","/opt/nwn-hosting/start.sh"]
