# blood-analytics

[![tests](https://github.com/doxaras/blood-analytics/actions/workflows/test.yml/badge.svg)](https://github.com/doxaras/blood-analytics/actions/workflows/test.yml)

A columnar analytics database written from scratch in [Blood](https://github.com/anomalyco/blood) 0.0.28, with product
analytics built in: funnels, retention, sessions, paths, RFM and user segments. Compressed storage, crash-safe writes,
an HTTP server, a SQL subset and a terminal dashboard, measured against ClickHouse.

It is a showcase for the language, not a product: Blood is pre-alpha, and the server has no authentication and listens
on 127.0.0.1 only.

## Try it

```sh
sh setup.sh              # downloads Blood into .tools, runs the tests, builds
bash bench/demo.sh       # makes up 200,000 users' journeys and runs every analysis on them
```

Runs on Linux (x86-64 and arm64) and on Apple Silicon macOS. It needs Clang: `apt install clang curl` on Ubuntu 24.04, the Xcode
Command Line Tools on macOS. The scripts in `bench/` need Python 3.

Every push is tested on all three: the unit tests, `kill -9` under load, hostile requests, and the same answers as ClickHouse. The
files are the same on each, byte for byte. All speeds on this page were measured on a Mac; on Linux only the answers were
compared, not the times.

## What it shows about Blood

- **Parallel without locks.** Analytics decode blocks on every core, each worker scattering into its own lists, then
  group and fold user partitions independently (`db/engine/stream.blood`).
- **Effects in signatures.** `needs { std.tasks.Tasks }` or `needs { std.sys.Fs }` says what a function may touch.
  Query code can't quietly write a file.
- **Failures in signatures.** `fails { AnalyticsError }` is checked: a bad command can't escape unhandled.
- **Ownership without a garbage collector.** Rows move between the committer, sealer and query tasks of the server.
- **Crash testing in the standard library.** The real storage code runs on a simulated disk that loses power before and
  after every write, sync and rename.
- **SIMD bit-unpacking** in a few dozen lines (`db/engine/pack.blood`).

What was awkward is written down too, including a compiler bug: see the [friction log](#blood-friction-log-0028).

## Analytics

Events have a time, a user, a kind, a country, a duration and a price, plus any text [properties](#properties) you
declare, such as a platform or a campaign. The kinds 0 to 15 are named `view`, `search`, `click`, `cart`, `signup`,
`checkout`, `purchase`, `refund`, `install`, `app_open`, `screen_view`, `login`, `push_received`, `push_open`,
`app_update` and `uninstall`; others, up to 255, go by number.

```sh
out/engine story /tmp/shop 200000 90                                 # made-up journeys
out/engine analytics /tmp/shop 'funnel view>cart>purchase within=1d'
out/server serve /tmp/shop 8123 &                                    # or over HTTP
curl --data 'retention period=week first=signup' localhost:8123/analytics
```

| Command | Answers |
|---|---|
| `metrics` | The metric catalog: what each one means and whether it adds up |
| `properties` | The properties of this database and how many different texts each has |
| `report users,revenue,aov by week` | Metrics by `hour`, `day`, `week`, `month`, `weekday`, `country`, `kind` or a property; `compare` adds the previous period |
| `funnel view>cart>purchase within=7d` | Users reaching each step in order within the window, and the median time to finish |
| `retention period=week first=signup` | Cohorts and the share that came back 1, 2, ... periods later |
| `sessions gap=30m` | Sessions per user, length, bounce and purchase rates, entry events |
| `paths top=10` | Which event follows which inside a session |
| `rfm` | Buyers scored 1 to 5 on recency, frequency (purchases, up to 5) and money, grouped into champions, loyal, new, steady, at risk and lost |
| `segment did cart in 30d and not did purchase in 30d` | How many users match, and their revenue |

Every command but `metrics` and `properties` takes `from=`, `to=` (a date or epoch milliseconds; `to` is exclusive), `last=7d`,
`country=`, `PROPERTY=text` and a trailing `where <condition>`, so any analysis can be run on a segment:

```
funnel view>cart>purchase where spent >= 20000 and not did refund in 90d
```

A condition is `did EVENT [with PROPERTY=text] [>= N] [in Nd]` or `spent >= N [in Nd]`, combined with `and`, `or`, `not` and brackets.

### Properties

Declare them when creating the database, or add and rename them later.

```sh
out/engine create /tmp/app platform app_version campaign
out/engine story /tmp/mobile 200000 90 mobile                        # or made-up events with these three
out/engine analytics /tmp/mobile 'report users,revenue by platform'
```

```
report users,sessions by app_version platform=ios
funnel view>cart>purchase by platform
retention period=week first=signup by platform
funnel view>cart>purchase where did signup with campaign="summer sale"
segment did push_open with platform=ios with app_version=5.2 in 7d
```

- **Inserting:** the RowBinary row is followed by one `String` per property. `POST /insert?properties=campaign,platform` says
  which ones and in what order; the rest are left empty. Without it, a row has those that the database was created with, so
  clients that don't know about later ones keep working.
- **Not given** is the same as an empty text. Reports show it as `(none)`, and `platform=""` selects it.
- **Changing them,** while no server has the database open:
  `out/engine add-property /tmp/app device_model` and `out/engine rename-property /tmp/app campaign source`. Neither touches stored
  blocks, so both are quick on a large database; older events have `(none)` for a new property. Clients that name a renamed
  property have to use its new name. Properties can't be removed, and versions from before this feature can't open a
  database that one was added to.
- `/insert` refuses any other option in its address, since a misspelt one would change what the rows mean.
- **Splitting:** `funnel ... by` counts a user under the value of their first event of the first step, `retention ... by`
  under that of the event that put them in their cohort. `sessions`, `paths` and `rfm` can be filtered but not split.
- **Filtering:** `platform=ios` keeps the events that have it. `did EVENT with A=x with B=y` needs one event with both.
  A value that no event has is refused, as it is more likely a typing mistake, and so are two values for one property.
- **Limits:** 16 properties, 200 bytes per text, 65,535 different texts per property. They suit platforms, versions and
  campaigns, not order numbers or URLs. The text `(none)` is refused on insert. A batch that would exceed the limit is refused whole. SQL doesn't see properties.

Each row stores a small number per property, bit-packed like the other columns; the texts are kept once, in `dict.pak`. New
texts are logged in the same record as the rows that use them, so a crash can't separate the two. A database without
properties has exactly the same files as before. Once one is added, `MANIFEST` notes up to where the index has
fewer of them, and those blocks read as if they had the new one, empty.

**How the numbers are defined**

- Everything is UTC and weeks start on Monday. "Now" is the newest event, not the wall clock.
- Distinct counts are never added up: a total counts its users afresh, so it can be less than the sum of the rows.
- `from=`/`to=` choose the events analysed. A `where` condition looks at a user's whole history up to now.
- A funnel counts events inside the date range. Retention picks cohorts by their first event in it and counts returns
  whenever they happen. The newest period of a cohort table may be only partly over.
- Events of one user with the same millisecond are ordered by kind, then by the text of the property split by, so
  arrival order never changes an answer.
- The last rows of a report are its totals, even if a property has a text called `total`.
- `kind=` narrows a report to one event, so only `events`, `users`, `avg_duration` and `events_per_user` go with it.
- The server refuses rows dated more than a day ahead of its clock, which would move "now" for every query.
- There are no device or login identities to stitch together: a user is the number in the row.

**Cost.** These read raw events; there are no rollups, and no answers are kept between queries. 25.4M events from 2M
users take 8 to 47 ms each on an Apple M4 Pro (table below) and up to about 400 MB of memory.

**How.** Blocks are stored in time order, so nothing has to be sorted: rows are scattered by user into 512 partitions,
and each partition collects its users' events block by block, on all cores. Only users with late events need a sort.
Reports without sessions skip that and count users with bitmaps or hash tables. A `where` condition is settled first,
from the few kinds of event it mentions, and then only those users' rows are read.

**Checked** against a second, deliberately naive implementation on journeys spanning several blocks (funnels by trying
every possible start, distinct counts with sets, segments and retention by walking each user) and against small cases
worked out by hand. 12,480 random queries on 96 awkward datasets (late rows, tied timestamps, extreme values) gave the
same answers as the earlier, sorting version. 25 deliberate bugs were planted in the fast paths. The tests first
missed five of the initial 17; with tests added for those, all 25 are caught.

Properties were checked the same way, including power loss at every step and 40 `kill -9`s of a server under load whose
clients kept inventing texts (`bench/crash_props.py`): every batch was there once, with the right texts. About 30,000 random queries
on 459 random databases matched an independent model in Python. Of the first 19 deliberate bugs the tests missed five; now
those and six more are all caught.

Adding and renaming were checked with power loss at every step, about 1,000 random changes between 30,000 queries compared with the
Python model, and 40 kills of a server while it packed its log, each followed by a change (`bench/crash_change.py`). A review
found what the first tests had not: changing properties right after such a kill lost confirmed events. That is fixed and tested.

### Against ClickHouse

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
127.0.0.1 only and has no authentication.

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

**Limits:** blocks are never merged, so late events make time filters skip less; `ids.pak` only grows; queries run one at a
time; an insert without a key can be duplicated by a retry; only the full check verifies block checksums, not every query.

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

## Dashboard (stage 6)

`bash bench/live.sh [ROWS_PER_SECOND]` starts a server, streams made-up events into it and opens the dashboard. `q` stops all
three. `out/dash PORT` watches any running server. It needs a terminal of at least 80 x 22.

It shows rows stored, the ingest rate over the last minute, events by their own time, top countries, kinds and users, and how
long each of its queries took. Point at a chart to read a value.

| Key | |
|---|---|
| `w` | time window: 1 minute, 5 minutes, 1 hour, 1 day, all |
| `k` | one event kind, or all |
| `/` | type a SQL query; Enter runs it, Up recalls the last, Esc goes back |
| `p` | pause the queries |
| `q`, Ctrl-C | quit |

Everything comes over HTTP: `/stats` four times a second and five SQL queries once a second, on separate connections, so that a
slow query doesn't freeze the counters or the keys. On 100M rows over all time the five take about 0.2 s together. With
64 clients inserting at 7M rows/s, runs with and without the dashboard differed by no more than the runs themselves (3 short pairs).

`dash_tests.blood` paints every state at nine sizes. It was also run in tmux through server kills and restarts, resizes down to 1 x 1, failing
and million-row queries, and each way of quitting. That found two crashes, both fixed: a restarted server whose batch count
began at zero again, and an empty database. `NO_COLOR` is honoured, except that `NO_COLOR=0` keeps the colours.

## Blood friction log (0.0.28)

- The cache can't live inside the checkout, so the workspace is `db/` and the tools sit beside it.
- A function can't return a struct of views borrowed through another struct (`view_escapes`, even with
  `from { c }`). Passing each slice works.
- `std.os.Libc` (raw file writes) needs `ffi: Ffi {}` in `package.blood`.
- **Compiler bug:** calling `.len()` on a slice field as a function's result passes the type and ownership checks, then
  fails with `[lower] unsupported construct: invalid_bir (rule 33)`. Copying the field to a local first avoids it.
  Not reported upstream. Minimal case:
  ```
  pub struct T { index: view [u8] }
  pub fn n(t: T) -> u64 { t.index.len() }
  ```
- `std.sim.SimFs` lands all of a directory's name changes together, so it can't expose a missing directory sync between
  them. The `StrictNames` layer in `db_tests.blood` covers that.
- Good surprises: the disk simulator and crash sweep ship in the standard library, and the compiler caught a leaked lock
  on a test's error path.
- A package that others depend on can't also be a program, hence the separate `cli` package.
- A file mapping (`std.ReadMap`) can't be shared between threads without a mutex, so queries take turns.
- The `http` library worked first time, including draining on SIGTERM and handing requests to worker threads.
- No wrong answers or memory errors so far.

## License

Apache 2.0, see [LICENSE](LICENSE). Blood itself is MIT-licensed by its authors.
