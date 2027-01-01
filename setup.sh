#!/bin/sh
# sh setup.sh [--with-clickhouse]: downloads Blood 0.0.28 into .tools, runs the tests and builds everything.
# ClickHouse (163 MB, 770 MB unpacked, Apple Silicon only here) is needed just for the scripts that compare against it.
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
  [ "$(uname -sm)" = "Darwin arm64" ] || { echo "put ClickHouse 26.12.13.5 for this machine at .tools/clickhouse/clickhouse yourself" >&2; exit 1; }
  echo "== downloading ClickHouse 26.12.13.5"; mkdir -p .tools/clickhouse
  curl -fL -o .tools/clickhouse/download https://github.com/ClickHouse/ClickHouse/releases/download/v26.12.13.5-stable/clickhouse-macos-aarch64
  check cfbb307d4f1883a91f155d2db972f3a9b99e80bb9a6b0530a3b9d49b3d26e51e .tools/clickhouse/download || { echo "ClickHouse is not the expected file" >&2; exit 1; }
  chmod +x .tools/clickhouse/download
  # It unpacks itself on first use, which fails if several copies start at once. Do it now.
  .tools/clickhouse/download local -q "SELECT 1" >/dev/null 2>&1 || true
  [ "$(.tools/clickhouse/download local -q "SELECT 1")" = 1 ] || { echo "ClickHouse does not run" >&2; exit 1; }
  mv .tools/clickhouse/download .tools/clickhouse/clickhouse
fi
cd db
echo "== tests"; ../b test engine; ../b test dash
echo "== building"; for x in cli:engine server:server dash:dash; do BLOOD_CPU=native ../b build "${x%:*}.main" -o "../out/${x#*:}"; done
echo "ready. Try: bash bench/live.sh"
