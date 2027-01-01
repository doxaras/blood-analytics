#!/bin/sh
# sh setup.sh [--with-clickhouse]: downloads Blood 0.0.28 into .tools, runs the tests and builds everything.
# Needs Clang: Xcode Command Line Tools on macOS, `apt install clang curl` on Ubuntu 24.04.
# ClickHouse (about 200 MB, 770 MB unpacked) is needed just for the scripts that compare against it.
# Everything stays in this folder. Needs internet access.
set -eu
cd "$(dirname "$0")"; P=$(pwd)
check() { if command -v shasum >/dev/null; then echo "$1  $2" | shasum -a 256 -c - >/dev/null; else echo "$1  $2" | sha256sum -c - >/dev/null; fi; }
mkdir -p .tools/home/tmp .data out
if [ ! -x .tools/home/.blood/bin/blood ]; then
  echo "== downloading Blood 0.0.28"
  curl -fsSL -o .tools/install.sh https://raw.githubusercontent.com/anomalyco/blood/be1099c525594a7a03c80aa3583bc0d6c79628ba/tools/install/install.sh
  check aa370ee4ec5204e7c76273840e27af55ca55a72f8171f29de323aae0ad6a2a6e .tools/install.sh || { echo "the Blood installer is not the expected file" >&2; exit 1; }
  env -i HOME="$P/.tools/home" TMPDIR="$P/.tools/home/tmp" PATH=/usr/bin:/bin:/usr/sbin:/sbin sh .tools/install.sh --version 0.0.28
fi
if [ "${1:-}" = --with-clickhouse ] && [ ! -x .tools/clickhouse/clickhouse ]; then
  U=https://github.com/ClickHouse/ClickHouse/releases/download/v26.12.13.5-stable; T=clickhouse-common-static-26.12.13.5
  case "$(uname -sm)" in
    "Darwin arm64") F=clickhouse-macos-aarch64; H=cfbb307d4f1883a91f155d2db972f3a9b99e80bb9a6b0530a3b9d49b3d26e51e ;;
    "Linux aarch64") F=$T-arm64.tgz; H=6784b9344c5478add9edf405367323dc56ae3f982fff74987d6dd83b9feb6f45 ;;
    "Linux x86_64") F=$T-amd64.tgz; H=53ebeb759bbcc8d94ffe6bb3e61acc38168600bfff43e645ec90b7a4fe480773 ;;
    *) echo "put ClickHouse 26.12.13.5 for this machine at .tools/clickhouse/clickhouse yourself" >&2; exit 1 ;;
  esac
  echo "== downloading ClickHouse 26.12.13.5"; mkdir -p .tools/clickhouse
  curl -fL -o .tools/clickhouse/download "$U/$F"
  check $H .tools/clickhouse/download || { echo "ClickHouse is not the expected file" >&2; exit 1; }
  case $F in *.tgz) tar xzf .tools/clickhouse/download -C .tools/clickhouse "$T/usr/bin/clickhouse"; mv ".tools/clickhouse/$T/usr/bin/clickhouse" .tools/clickhouse/download; rm -r ".tools/clickhouse/$T" ;; esac
  chmod +x .tools/clickhouse/download
  # It may unpack itself on first use, which fails if several copies start at once. Do it now.
  .tools/clickhouse/download local -q "SELECT 1" >/dev/null 2>&1 || true
  [ "$(.tools/clickhouse/download local -q "SELECT 1")" = 1 ] || { echo "ClickHouse does not run" >&2; exit 1; }
  mv .tools/clickhouse/download .tools/clickhouse/clickhouse
fi
cd db
echo "== tests"; ../b test engine; ../b test server; ../b test dash
echo "== building"; for x in cli:engine server:server dash:dash; do BLOOD_CPU=native ../b build "${x%:*}.main" -o "../out/${x#*:}"; done
echo "ready. Try: bash bench/live.sh"
