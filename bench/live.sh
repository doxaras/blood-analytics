#!/bin/bash
# bash bench/live.sh [ROWS_PER_SECOND] [DIR]: server, a stream of made-up events and the dashboard, in this terminal.
# Press q to stop all three. Without DIR the data is temporary.
cd "$(dirname "$0")/.." || exit 1
rate=${1:-200000}; port=${PORT:-8123}; tmp=""
if [ -n "$2" ]; then dir=$2; else mkdir -p .data; tmp=$(mktemp -d .data/live-XXXXXX); dir=$tmp; fi
log=$(mktemp); server=""; feed=""
stop() { [ -n "$feed" ] && kill "$feed" 2>/dev/null; [ -n "$server" ] && kill "$server" 2>/dev/null; wait 2>/dev/null; [ -n "$tmp" ] && rm -rf "$tmp"; rm -f "$log"; }
trap stop EXIT; trap 'exit 130' INT TERM HUP
out/server serve "$dir" "$port" 2>"$log" & server=$!
for _ in $(seq 100); do grep -q listening "$log" && break; kill -0 $server 2>/dev/null || { cat "$log"; exit 1; }; sleep 0.1; done
out/server feed "$port" "$rate" 2>>"$log" & feed=$!
out/dash "$port"
