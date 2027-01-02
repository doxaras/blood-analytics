#!/bin/bash
# bash bench/live.sh [ROWS_PER_SECOND] [DIR]: server, a stream of made-up events and the dashboard, in this terminal.
# Press q to stop all three. Without DIR the data is temporary.
cd "$(dirname "$0")/.." && mkdir -p .data && PORT=${PORT:-8123} TMPDIR=$PWD/.data BIN=$PWD/out exec sh release/demo "${1:-200000}" "${@:2:1}"
