#!/bin/sh
# sh release/image.sh PLATFORMS DIR OPTION...: the Docker image for linux/amd64, linux/arm64 or both, from the archives in DIR.
# The options go to `docker buildx build`, such as `--load -t NAME`.
set -eu
p=$1; from=$(cd "$2" && pwd); shift 2; cd "$(dirname "$0")/.."
c=$(mktemp -d); trap 'rm -rf "$c"' EXIT
for x in amd64:x86_64 arm64:aarch64; do case $p in *${x%:*}*) mkdir "$c/${x%:*}"; tar -xzf "$from/blood-analytics-Linux-${x#*:}.tar.gz" -C "$c/${x%:*}" --strip-components 1 ;; esac; done
v=$(sed -n 's/^ *version: "\(.*\)"/\1/p' db/server/package.blood)
docker buildx build --platform "$p" -f release/Dockerfile --label org.opencontainers.image.source=https://github.com/doxaras/blood-analytics \
  --label org.opencontainers.image.licenses=Apache-2.0 --label "org.opencontainers.image.version=$v" "$@" "$c"
