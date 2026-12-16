# Anytype headless (anytype-cli) als Home-Assistant-Add-on.
# Die anytype-cli bringt den Anytype-Kern samt HTTP-API und MCP-Server mit.
# Es wird kein weiterer Fremdcode installiert.
FROM alpine:3.23

ARG ANYTYPE_CLI_VERSION=v0.5.4
# Prüfsummen der Release-Archive (bei Versionswechsel mit aktualisieren!)
ARG SHA256_AMD64=511b89f04a71c71ca0721d14eb6eabf96d389f101f1da69365201aa030580458
ARG SHA256_ARM64=130e76a9cd3f001ca9db77eb84971f74da2168613a85f6282e36b0d77b9bea51

RUN apk add --no-cache ca-certificates curl jq netcat-openbsd tzdata

RUN set -eu; \
    case "$(uname -m)" in \
      x86_64)  ARCH=amd64; SUM="${SHA256_AMD64}" ;; \
      aarch64) ARCH=arm64; SUM="${SHA256_ARM64}" ;; \
      *) echo "Nicht unterstützte Architektur: $(uname -m)" >&2; exit 1 ;; \
    esac; \
    FILE="anytype-cli-${ANYTYPE_CLI_VERSION}-linux-${ARCH}.tar.gz"; \
    curl -fsSL -o /tmp/anytype.tgz \
      "https://github.com/anyproto/anytype-cli/releases/download/${ANYTYPE_CLI_VERSION}/${FILE}"; \
    echo "${SUM}  /tmp/anytype.tgz" | sha256sum -c -; \
    tar -xzf /tmp/anytype.tgz -C /usr/local/bin anytype; \
    chmod 0755 /usr/local/bin/anytype; \
    rm -f /tmp/anytype.tgz

COPY run.sh /run.sh
RUN chmod 0755 /run.sh

CMD ["/run.sh"]
