FROM debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends ca-certificates curl unzip libzstd1 zlib1g libssl3t64 libstdc++6 \
 && curl --fail --location --proto '=https' --tlsv1.2 -o /tmp/tools.zip https://github.com/niv/neverwinter.nim/releases/download/2.4.2/neverwinter-x86_64-linux-gnu.zip \
 && echo 'ae089549213e594f7b26dad4110c5b5249b54eb847772bb78887c4883296ba6b  /tmp/tools.zip' | sha256sum -c - \
 && unzip -j /tmp/tools.zip '*nwn_nwsync_write' '*nwn_nwsync_print' -d /usr/local/bin \
 && chmod 755 /usr/local/bin/nwn_nwsync_* \
 && apt-get purge -y curl unzip && apt-get autoremove -y && rm -rf /var/lib/apt/lists/* /tmp/tools.zip
USER 1000:1000
ENTRYPOINT ["/usr/local/bin/nwn_nwsync_write"]
COPY LICENSE-neverwinter.txt /usr/share/licenses/neverwinter.nim/LICENSE
