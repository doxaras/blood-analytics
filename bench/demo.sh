#!/bin/bash
# bash bench/demo.sh [USERS] [DAYS]: makes up user journeys and runs every kind of analysis on them.
cd "$(dirname "$0")/.." || exit 1
users=${1:-200000}; days=${2:-90}
mkdir -p .data; dir=$(mktemp -d .data/demo-XXXXXX)
trap 'rm -rf "$dir"' EXIT
# Small Linux systems come without `column`.
table() { if command -v column >/dev/null; then column -t -s "$(printf '\t')"; else cat; fi; }
out/engine story "$dir" "$users" "$days" || exit 1
while IFS= read -r q; do
  printf '\n\033[1m> %s\033[0m\n' "$q"
  start=$(perl -MTime::HiRes=time -e 'printf "%.0f", time * 1000')
  out/engine analytics "$dir" "$q" | table
  end=$(perl -MTime::HiRes=time -e 'printf "%.0f", time * 1000')
  echo "($((end - start)) ms)"
done <<'QUERIES'
report users,sessions,buyers,revenue,conversion,aov by month
report users,revenue,arpu last=7d compare
funnel view>cart>checkout>purchase within=1d
retention period=week periods=6 first=signup
sessions
paths top=8
rfm
segment did cart >= 2 in 30d and not did purchase in 30d
funnel view>cart>purchase where spent >= 20000
QUERIES
