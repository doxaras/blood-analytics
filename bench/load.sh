#!/bin/bash
# bench/load.sh ROWS: generate the data with Blood, then load the same rows into ClickHouse,
# three ways: default LZ4 (events), codecs picked for this data (events_tuned), uncompressed (events_raw).
set -euo pipefail
cd "$(dirname "$0")/.."; rows=${1:-100000000}; d=.data/t100
rm -rf .data/ch; mkdir -p "$d" .data/ch out
out/engine gen "$d" "$rows"
ch() { .tools/clickhouse/clickhouse local --path .data/ch "$@"; }
S="ENGINE = MergeTree ORDER BY ts SETTINGS old_parts_lifetime = 1, cleanup_delay_period = 1, cleanup_delay_period_random_add = 0"
N="CODEC(NONE)"
ch -q "CREATE TABLE events (ts UInt64, user UInt32, kind UInt8, country UInt8, dur UInt32, price UInt32) $S;
CREATE TABLE events_raw (ts UInt64 $N, user UInt32 $N, kind UInt8 $N, country UInt8 $N, dur UInt32 $N, price UInt32 $N) $S;
CREATE TABLE events_tuned (ts UInt64 CODEC(DoubleDelta, LZ4), user UInt32 CODEC(T64, LZ4), kind UInt8 CODEC(T64, LZ4), country UInt8 CODEC(T64, LZ4), dur UInt32 CODEC(T64, LZ4), price UInt32 CODEC(T64, LZ4)) $S"
out/engine rowbinary "$rows" | ch -q "INSERT INTO events FORMAT RowBinary"
ch -q "OPTIMIZE TABLE events FINAL; INSERT INTO events_raw SELECT * FROM events; OPTIMIZE TABLE events_raw FINAL; INSERT INTO events_tuned SELECT * FROM events; OPTIMIZE TABLE events_tuned FINAL"
# clickhouse local only deletes merged-away parts while it is running, so keep it open until they are gone.
for _ in 1 2 3 4 5 6; do
  [ "$(ch -q "SELECT count() FROM system.parts WHERE NOT active AND database = currentDatabase()")" = 0 ] && break
  ch -q "SELECT count() FROM events; SELECT count() FROM events_raw; SELECT count() FROM events_tuned; SELECT sleepEachRow(1) FROM numbers(8) SETTINGS max_block_size = 1 FORMAT Null" >/dev/null
done
ch -q "SELECT table, active, count() AS parts, sum(rows), formatReadableSize(sum(bytes_on_disk)) FROM system.parts WHERE database = currentDatabase() GROUP BY ALL ORDER BY ALL"
ls -l "$d"
