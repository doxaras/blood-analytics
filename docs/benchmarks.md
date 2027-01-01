# Benchmarks

The charts on the front page are in the [README](../README.md#speed). The [Linux results](#on-linux-servers) have their own section; everything else here was measured on a Mac.

## Analytics against ClickHouse, on an Apple M4 Pro

**Blood is faster on all eight: clearly on seven, and by only 6 to 11% on paths.** Blood has one table, in time order.
ClickHouse 26.12.13.5 gets every question in up to four formulations on four table layouts, and its fastest one counts.
Same 25.4M events from 2M users, both asked over HTTP, median ms of 9 runs, Apple M4 Pro, 1 Jan 2027. All 104 answers match.

| | Blood | ClickHouse, by time | by user | partitioned by user | by kind | Best ClickHouse / Blood |
|---|---|---|---|---|---|---|
| Report by month | 7.5 | 90 | 50 | 60 | 46 | 6.2x |
| Funnel, 3 steps | 34 | 95 | 62 | 62 | 76 | 1.9x |
| Funnel on a segment | 14 | 63 | 42 | 28 | 30 | 2.0x |
| Retention | 28 | 74 | 48 | 38 | 64 | 1.3x |
| Sessions | 47 | 136 | 108 | 86 | 124 | 1.8x |
| Paths, top 8 | 40 | 95 | 61 | 44 | 85 | 1.1x |
| RFM | 15 | 66 | 62 | 52 | 43 | 2.9x |
| Segment count | 13 | 63 | 44 | 26 | 31 | 1.9x |

Those users are numbered 0, 1, 2, ..., which suits Blood's bitmaps. With user numbers spread over the whole u32 range:

| | Report | Funnel | On a segment | Retention | Sessions | Paths | RFM | Segment |
|---|---|---|---|---|---|---|---|---|
| Blood | 24 | 34 | 18 | 27 | 47 | 40 | 16 | 20 |
| Best ClickHouse | 67 | 60 | 27 | 36 | 88 | 43 | 43 | 26 |
| Best ClickHouse / Blood | 2.8x | 1.7x | 1.5x | 1.3x | 1.9x | 1.1x | 2.7x | 1.3x |

**With properties.** The same events with a platform, an app version and a campaign, which are `LowCardinality(String)`
columns in ClickHouse. Median ms of 7 runs; all 76 answers match, for both kinds of user numbers. Blood is ahead on all
seven questions, by 1.3x to 3.3x.

| | Blood | ClickHouse, by time | by user | partitioned by user | by kind | Best ClickHouse / Blood | Same, spread user numbers |
|---|---|---|---|---|---|---|---|
| By platform | 16 | 103 | 49 | 68 | 46 | 2.8x | 2.4x |
| By app version | 32 | 127 | 56 | 73 | 58 | 1.7x | 2.7x |
| iOS report by month | 15 | 78 | 53 | 46 | 48 | 3.1x | 3.3x |
| iOS funnel | 19 | 72 | 54 | 47 | 53 | 2.4x | 2.2x |
| Funnel for a campaign | 19 | 75 | 54 | 38 | 34 | 1.8x | 1.3x |
| Retention by platform | 32 | 155 | 81 | 61 | 138 | 1.9x | 1.7x |
| Sessions on Android | 26 | 90 | 72 | 69 | 78 | 2.6x | 2.7x |

**Read this with care.**

- These are fifteen questions on one machine and made-up data. Blood's analyses are hand-written for one kind
  of table; ClickHouse answers any SQL. The questions were also the ones Blood was tuned on.
- **An earlier version of this page was unfair to ClickHouse** on sessions and paths: it listed 577 and 408 ms, from slow
  SQL. Written well, the same questions take about 86 and 44 ms. There may be faster formulations still; corrections are welcome.
- ClickHouse could store pre-aggregated states, and so could Blood; neither does here.
- The funnel's median time to finish is not compared, as `windowFunnel` does not give it.

Run it with `sh setup.sh --with-clickhouse && python3 -I bench/analytics.py`, and add `2000000 90 9 spread` for the second table
or `2000000 90 7 mobile` for the third.

## Many clients at once

The same Mac, data and eight questions. Each client asks one question after another, at random, for six seconds, and checks every
answer. ClickHouse uses its fastest formulation of each, with its default threads per query, with 4 and with 1; the table shows
the best of the three in each cell.

| Clients | Answers/s, Blood | ClickHouse | Slowest 1%, ms, Blood | ClickHouse |
|---|---|---|---|---|
| 1 | 39 | 23 | 51 | 94 |
| 8 | 63 | 26 | 216 | 569 |
| 32 | 61 | 27 | 644 | 2,118 |
| 64 | 59 | 25 | 1,215 | 3,973 |

From 8 clients on, more of them only wait longer. Each figure comes from one run of six seconds, so the slowest 1% is only a
few answers: about four of 360 for Blood with 64 clients. A small question, events and users of the last day, in ms:

| | Alone, median | Slowest 1% | Beside 8 clients, median | Slowest 1% |
|---|---|---|---|---|
| Blood | 5.1 | 7.1 | 3.0 | 15.4 |
| ClickHouse | 2.8 | 3.2 | 9.0 | 33.4 |
| ClickHouse, 1 thread per query | 7.0 | 8.2 | 8.3 | 8.8 |

ClickHouse is faster on it alone, and with one thread per query its slowest answers beside others are faster too. Blood takes longer alone
than beside others; perhaps its worker threads fall asleep in between, but that wasn't examined.

Two things favour Blood here. It keeps places free for small questions, while ClickHouse ran without query priorities or a limit on
running queries, which it also has. And ClickHouse's formulations were chosen for speed on an idle machine; others might do better in a crowd.

Peak memory was 448 MB for Blood and 8,367 MB for ClickHouse, which ran all three settings and had little reason to save.
Blood's figure leaves out the pages of its data file that the system keeps in memory.

Run it with `python3 -I bench/analytics.py 2000000 90 7 together`. The [output](results/mac-m4pro_together.txt) has every setting.

## On Linux servers

Measured on 1 January 2027 on two AWS machines with 16 virtual CPUs and 32 GB, Ubuntu 24.04 and Clang 18. One was a c7i.4xlarge (Intel Xeon
Platinum 8488C, 8 cores with two threads each), the other a c8g.4xlarge (Graviton4, 16 cores). The benchmarks ran one after another with nothing else beside them.
Analytics are in the [README](../README.md#speed); the full output is in [`results`](results).

### SQL

28 queries on 100M rows, each against the fastest of three ClickHouse tables: compressed by default, tuned, and uncompressed.
All answers matched. Both ran in their command-line programs, not over HTTP, ClickHouse with its query condition cache off. Blood was compiled for
the processor; ClickHouse is the official build.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="img/sql-dark.svg">
  <img src="img/sql-light.svg" alt="How many times faster Blood is than ClickHouse on 28 SQL queries" width="900">
</picture>

ClickHouse was faster on 5 of them on Intel and on 9 on ARM. Two stand out: on N1, totals of whole
columns, it took 1 ms and Blood 10; on H8, arithmetic and conditions inside sums, it was 2.5 to 3 times faster. On the others its lead was at most 1.4 times.
ClickHouse's timer has 1 ms resolution, so several results on both sides are ties.

### Hand-written queries

Eight queries written directly in Blood, without SQL. ClickHouse was faster on Q6 on both.

<details><summary>Intel</summary>

```
median ms over 15 hot runs (min in brackets)
               Blood            CH LZ4          CH tuned            CH raw   best CH/Blood
Q1        2.6 (2.4)     25.0 (24.0)     13.0 (12.0)     13.0 (12.0)   4.9x  SELECT count() FROM events WHERE dur > 30000
Q2        4.4 (4.3)     19.0 (18.0)     19.0 (18.0)     19.0 (18.0)   4.4x  SELECT sum(price) FROM events WHERE kind = 3
Q3       15.2 (15.1)     61.0 (61.0)     46.0 (45.0)     44.0 (43.0)   2.9x  SELECT country, count(), sum(price), max(dur)
Q4        0.6 (0.3)      5.0 (4.0)      6.0 (5.0)      5.0 (4.0)   8.9x  SELECT count(), sum(price) FROM events WHERE 
Q5      129.5 (127.0)    208.0 (206.0)    195.0 (194.0)    195.0 (193.0)   1.5x  SELECT user, count() AS c, sum(price) FROM ev
Q6       30.5 (29.7)     44.0 (43.0)     26.0 (26.0)     25.0 (24.0)   0.8x  SELECT uniqExact(user) FROM events WHERE kind
Q7       31.4 (31.2)    211.0 (187.0)    196.0 (181.0)    196.0 (175.0)   6.2x  SELECT kind, quantileExact(0.99)(dur) FROM ev
Q8        7.2 (7.1)     49.0 (48.0)     73.0 (73.0)     49.0 (48.0)   6.8x  SELECT intDiv(ts, 3600000) AS h, count(), sum
```

</details>
<details><summary>ARM</summary>

```
median ms over 15 hot runs (min in brackets)
               Blood            CH LZ4          CH tuned            CH raw   best CH/Blood
Q1        2.1 (2.0)     21.0 (21.0)     12.0 (11.0)     10.0 (9.0)   4.9x  SELECT count() FROM events WHERE dur > 30000
Q2        5.8 (5.7)     17.0 (16.0)     16.0 (15.0)     13.0 (12.0)   2.3x  SELECT sum(price) FROM events WHERE kind = 3
Q3       12.1 (12.0)     48.0 (47.0)     36.0 (35.0)     30.0 (29.0)   2.5x  SELECT country, count(), sum(price), max(dur)
Q4        0.4 (0.3)      5.0 (4.0)      6.0 (5.0)      4.0 (4.0)   9.5x  SELECT count(), sum(price) FROM events WHERE 
Q5       79.0 (77.8)    133.0 (131.0)    123.0 (119.0)    116.0 (112.0)   1.5x  SELECT user, count() AS c, sum(price) FROM ev
Q6       18.4 (18.1)     34.0 (34.0)     20.0 (20.0)     16.0 (15.0)   0.9x  SELECT uniqExact(user) FROM events WHERE kind
Q7       19.0 (17.9)    130.0 (119.0)    114.0 (107.0)    117.0 (104.0)   6.0x  SELECT kind, quantileExact(0.99)(dur) FROM ev
Q8        6.2 (6.1)     38.0 (37.0)     66.0 (65.0)     32.0 (31.0)   5.2x  SELECT intDiv(ts, 3600000) AS h, count(), sum
```

</details>

## Engine benchmarks

On a new machine, `sh setup.sh --with-clickhouse` also fetches ClickHouse, then `bash bench/load.sh 100000000`
generates the data again.

```sh
cd db && ../b check engine && ../b test engine                              # types, ownership, tests
bash bench/live.sh                                                          # demo: server, made-up events, dashboard
out/dash 8123                                                               # dashboard for a running server
python3 -I bench/compare.py 3 5                                             # check answers, then time both
python3 -I bench/crash.py 400                                               # kill -9 the writer, check recovery
python3 -I bench/ingest.py                                                  # durable ingest speed, one writer
python3 -I bench/crash_serve.py 200                                         # kill -9 the server under load
python3 -I bench/crash_props.py 40                                          # the same for events with properties
python3 -I bench/crowd.py 60                                                # ask while others insert; checks every answer
python3 -I bench/crash_change.py 40                                         # kill while packing, then change properties
python3 -I bench/serve.py                                                   # HTTP, against a ClickHouse server
python3 -I bench/sql.py 2 3                                                 # 28 SQL queries: check answers, then time
python3 -I bench/fuzz_sql.py 4000 SEED [ROWS]                               # random SQL, compared with ClickHouse
python3 -I bench/garbage.py                                                 # broken and hostile SQL to a live server
```

`b` runs the project-local Blood. `.tools/` holds Blood and ClickHouse, `.data/` the tables.

## Results: stage 2, compressed

100M rows, Apple M4 (10 cores, 16 GB), 31 Dec 2026. Median ms of 15 hot runs, all 8 answers identical.

| | Blood | ClickHouse LZ4 (default) | ClickHouse tuned codecs | ClickHouse uncompressed |
|---|---|---|---|---|
| Size | 751 MiB | 755 MiB | 745 MiB | 2.05 GiB |
| Q1 count, `dur > x` | 2.6 | 34 | 15 | 14 |
| Q2 sum, one kind | 7.1 | 28 | 28 | 22 |
| Q3 group by country | 18.6 | 92 | 72 | 68 |
| Q4 one day, one kind | 0.4 | 4 | 5 | 5 |
| Q5 top 10 of 1M users | 184 | 252 | 250 | 230 |
| Q6 exact distinct users | 35 | 59 | 34 | 32 |
| Q7 exact p99 per kind | 30 | 168 | 155 | 164 |
| Q8 sum per hour | 8.6 | 69 | 111 | 83 |

Tuned codecs are `DoubleDelta, LZ4` for ts and `T64, LZ4` for the rest. Stage 1 (uncompressed Blood, 2.1 GB) took
3.9, 9.4, 15.3, 0.3, 167, 30, 36 and 6.7 ms.

**Not a like-for-like win.** These are eight hand-written queries on a fixed schema; ClickHouse parses and plans
arbitrary SQL. ClickHouse's timer has 1 ms resolution, so Q4 is mostly its fixed overhead. Q7 uses block stats to
count values directly (dur < 65,536) and Q8 uses the sort order. The data is synthetic: evenly spaced timestamps pack
to about 1 bit, and random values give LZ4 few repeats to find, so real data could favour ClickHouse on size.
Cold-disk reads are not measured.

## Format

`data.pak` holds bit-packed blocks of 65,536 rows; `index.pak` has one 256-byte entry per block with min/max stats and
each column's offset, base and bit width. See the top of `db/engine/pack.blood`.

## Crash safety (stage 3)

A batch is acknowledged once its log record is flushed to the drive. Sealing packs logged rows into blocks, then swaps
`MANIFEST` atomically. The top of `db/engine/db.blood` describes the files and the protocol.

- **Simulated power loss:** `db_tests.blood` runs the real storage code on Blood's `SimFs`, which drops or tears whatever
  was not synced. It cuts power before and after every write, sync and rename, also after a kill and during recovery,
  and fails writes and syncs one by one.
- **Real kills:** 400 `kill -9`s of a writing process, plus 125 during recovery: no acknowledged row lost, all rows correct.
- **Do the tests notice bugs?** Twenty deliberate bugs (missing syncs, wrong order, ignored checksums, lost IDs) were
  tried, and all are caught.

Durable ingest, one writer, rows/s (median of 3):

| Batch | Blood, full flush | Blood, barrier sync | ClickHouse, `fsync_after_insert` | ClickHouse default, no sync |
|---|---|---|---|---|
| 1,000 | 272,000 | 2,100,000 | 469,000 | 667,000 |
| 10,000 | 2,120,000 | 20,800,000 | 4,350,000 | 4,880,000 |
| 100,000 | 10,700,000 | 29,000,000 | 13,400,000 | 13,700,000 |

On this Mac a plain `fsync` takes 0.03 ms, a barrier 0.4 ms, and a full flush (`F_FULLFSYNC`) 3.9 ms. ClickHouse's whole
synced insert takes about 2 ms, so it is not doing a full flush. Blood's default does, because only that survives power
loss. The barrier column is a test build, not an option. Blood logs rows first and packs them later; ClickHouse
writes a finished part per insert.

## Live server (stage 4)

`POST /insert` takes rows in ClickHouse's RowBinary layout (ts, user, kind, country, dur, price, then any properties; 8 MiB at most) and
answers once they are flushed to the drive. `GET /q/1` to `/q/8` run the queries, `GET /stats` counts. It listens on
127.0.0.1 unless told otherwise, and can ask for [access keys](../README.md#access).

- **Shared flushes:** one task logs everything that is waiting as one record, so 64 clients cost one or two flushes.
- **Safe retries:** send an `Idempotency-Key` header. The key is stored in the same log record as the rows, and at least
  the last million are remembered, so a retry is answered `duplicate` instead of being stored again.
- **Fresh rows:** a query sees every row confirmed before it started, packed or not.
- **Background sealing:** rows go on arriving in the next log while the last one is packed.
- **Failure:** after a failed write the server refuses everything, stops with exit code 3, and recovers on restart.
- **One process:** `LOCK` keeps a second one out.

Same load generator and bytes for both servers, median of 3 runs, rows/s (p99 latency in ms):

| Clients x rows | Blood, full flush | ClickHouse default | ClickHouse, 5 ms wait | ClickHouse unbatched | Same, no sync |
|---|---|---|---|---|---|
| 1 x 1,000 | 240,000 (6) | 15,000 (71) | 86,000 (13) | 669,000 (2) | 861,000 (1) |
| 64 x 100 | 736,000 (15) | 32,000 (230) | 559,000 (14) | 167,000 (73) | 201,000 (87) |
| 64 x 1,000 | 6,510,000 (22) | 258,000 (241) | 3,680,000 (20) | 1,600,000 (95) | 1,950,000 (71) |
| 64 x 10,000 | 25,500,000 (42) | 4,190,000 (232) | 13,500,000 (55) | 14,200,000 (94) | 17,800,000 (76) |

All ClickHouse columns but the last use `fsync_after_insert`, which is weaker than Blood's full flush (see stage 3). This
version batches inserts by default (`async_insert`) and waits up to about 200 ms to do so; "5 ms wait" shortens that and
"unbatched" is `async_insert=0`. ClickHouse writes sorted, compressed parts straight away, Blood a plain log first.
The load generator shares the machine with the server.

Queries over HTTP, 5M rows that had just been inserted, median ms, alone and while 32 clients insert into both:

| | Q1 | Q2 | Q3 | Q4 | Q5 | Q6 | Q7 | Q8 |
|---|---|---|---|---|---|---|---|---|
| Blood | 2.1 | 2.3 | 2.8 | 2.3 | 19.5 | 6.9 | 6.6 | 2.5 |
| ClickHouse | 2.4 | 2.6 | 5.6 | 1.8 | 18.6 | 5.1 | 8.8 | 5.2 |
| Blood, busy | 3.3 | 2.3 | 3.6 | 2.1 | 24.8 | 7.0 | 8.5 | 3.3 |
| ClickHouse, busy | 4.2 | 3.7 | 5.3 | 1.7 | 22.6 | 6.1 | 9.6 | 5.1 |

**Checked:** the server was killed 669 times under load with retrying clients, and every batch was stored exactly once.
The same test fails on a build that ignores the keys. A real disk was filled up: the server stopped, and after a restart
with more room the clients finished with exactly the right rows.

**Limits:** blocks are never merged, so late events make time filters skip less; `ids.pak` only grows; an insert without a key can be duplicated by a retry; only the full check verifies block checksums, not every query.

## SQL (stage 5)

`curl --data 'SELECT kind, count() FROM events GROUP BY kind' localhost:8123/query` answers in tab-separated lines,
or 400 and a message. There is one table, `events`.

- **Supported:** expressions, `WHERE`, `GROUP BY`, `HAVING`, `ORDER BY`, `LIMIT`, `OFFSET`; `count`, `sum`, `avg`, `min`, `max`,
  `uniqExact`, `count(DISTINCT)`, `quantileExact`, `countIf`, `sumIf`, `avgIf`; `intDiv`, `if`, `IN`, `BETWEEN`.
- **Not supported:** joins, subqueries, window functions, strings, dates, grouping by fractions, results over 1M rows.
- **Refused with a message:** group keys, or a group and a distinct/quantile value, whose ranges multiply to more than
  4e18. About 8% of random queries on the deliberately extreme test table hit this; on ordinary data about 1%.

How it runs: `sql_parse` -> `sql_plan` (types, constant folding, value ranges) -> `sql_exec`, in chunks of 4,096 rows.
Block statistics go through the same range analysis as the query's expressions, to skip blocks, drop conditions that
always hold and size the aggregation tables (`sql_table`: arrays, bitmaps or hash tables).

### Speed

100M rows, 1 Jan 2027, median ms of 6 hot runs, all 28 answers match. "Best CH" is the fastest of LZ4, tuned codecs and
uncompressed. Q are the original eight, N were used for tuning, H were written afterwards and run once, untuned.

| | By hand | SQL | Best CH | | | SQL | Best CH | | | SQL | Best CH |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Q1 | 2.2 | 3.2 | 14 | | N1 | 11.5 | **1** | | H1 | 38.9 | 51 |
| Q2 | 7.0 | 8.1 | 21 | | N2 | 33.6 | 50.5 | | H2 | 27.6 | 37 |
| Q3 | 18.5 | 41.5 | 61.5 | | N3 | 34.6 | 71 | | H3 | 18.9 | 85.5 |
| Q4 | 0.4 | 0.6 | 3.5 | | N4 | 55.9 | 259.5 | | H4 | 57.2 | 65 |
| Q5 | 156.7 | 101.2 | 212 | | N5 | 21.1 | 21 | | H5 | 94.2 | 108.5 |
| Q6 | 30.4 | 11.3 | 27 | | N6 | 51.8 | 55.5 | | H6 | 23.5 | 28 |
| Q7 | 26.9 | 75.8 | 138 | | N7 | 29.2 | 37 | | H7 | 16.8 | 49 |
| Q8 | 8.4 | 12.2 | 62 | | N8 | 7.0 | 18 | | H8 | 73.5 | **30.5** |
| | | | | | N9 | 250.2 | 389.5 | | | | |
| | | | | | N10 | 176.9 | 201.5 | | | | |
| | | | | | N11 | 25.4 | 202 | | | | |
| | | | | | N12 | 15.7 | **14** | | | | |

**Where ClickHouse wins.** N1 sums whole columns, which it answers from per-part statistics without reading rows. H8 is
arithmetic on every row: Blood computes in 64 bits, ClickHouse in the narrowest type. Before tuning, Blood also lost N3, N5,
N6, N9 and N10. ClickHouse supports far more SQL, and Blood's fixed 6-column schema still helps it.

Over HTTP on 5M freshly inserted rows it is mixed: Blood's SQL is faster on Q5, Q6 and Q8 (10.6, 3.7, 3.5 ms against 16.8,
4.6, 4.2), ClickHouse on Q1, Q2, Q3, Q4 and Q7 (2.1, 2.4, 4.4, 1.3, 8.1 against 3.1, 3.3, 4.7, 3.0, 14.8).

### Checks

- **Random queries:** 66,600 after the last bug fix, all matching ClickHouse. Fractions may differ by 1 part in 10^9, since sums of
  them depend on the order of addition. The fuzzer found two bugs on the way: a distinct count sharing a column with a
  quantile returned the row count, and quantiles of very wide signed values were sorted as unsigned.
- **Do the tests notice bugs?** 16 deliberate bugs: 13 caught at first. Tests were added for the other three.
- **Hostile input:** 60,000 broken, deeply nested or random requests: the server answered all of them and stayed up.
- **Kills:** 90 more `kill -9`s under load with this version, every batch stored exactly once.
