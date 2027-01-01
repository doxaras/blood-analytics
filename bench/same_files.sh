#!/bin/sh
# sh bench/same_files.sh: a database must come out byte for byte the same on every kind of machine.
# If the format or the made-up data changes on purpose, put the new checksum here.
set -eu
cd "$(dirname "$0")/.."; want=701006205e5cf7e5966ee2d9950bb14c9f1b9bbfc2c046e141eb71724d35c5b2
mkdir -p .data; d=$(mktemp -d .data/same-XXXXXX); trap 'rm -rf "$d"' EXIT
out/engine story "$d/db" 20000 60 spread mobile >/dev/null
sum() { if command -v shasum >/dev/null; then shasum -a 256; else sha256sum; fi; }
got=$(cd "$d/db" && cat MANIFEST data.pak index.pak dict.pak | sum | cut -d ' ' -f 1)
[ "$got" = "$want" ] || { echo "files differ: $got, expected $want" >&2; exit 1; }
echo "files are the same as on other machines"
