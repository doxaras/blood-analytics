# blood-analytics

[![tests](https://github.com/doxaras/blood-analytics/actions/workflows/test.yml/badge.svg)](https://github.com/doxaras/blood-analytics/actions/workflows/test.yml)
[![license](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

A columnar analytics database written from scratch in [Blood](https://github.com/anomalyco/blood) 0.0.28, with product
analytics built in: funnels, retention, sessions, paths, RFM and user segments. It has compressed storage, crash-safe writes,
an HTTP server, a SQL subset and a live terminal dashboard.

![The dashboard while 275,000 made-up events arrive per second](docs/img/dashboard.svg)

**On 25 million events it answered all fifteen product analytics questions faster than ClickHouse,** each against the fastest
of up to 16 ClickHouse variants, on Linux with Intel and ARM processors and on a Mac: 1.1 to 6 times faster, with the same answers. On general SQL it is mixed:
of 28 queries over 100M rows, Blood was faster on 23 on the Intel server and on 19 on the ARM one.

It answers up to twelve questions at once. With 64 clients asking, it gave 2.3 times as many answers per second as ClickHouse,
measured on a Mac.

It is a showcase for the language, not a product: Blood is pre-alpha. The server has [access keys](#access) but no encryption, and
listens on 127.0.0.1 unless told otherwise.

**Contents:** [Try it](#try-it) · [Speed](#speed) · [Architecture](#architecture) · [Analytics](#analytics) · [Access](#access) · [Deleting events](#deleting-events) · [Backups](#backups) · [Dashboard](#dashboard) ·
[What it shows about Blood](#what-it-shows-about-blood) · [Tests](#tests) · [Limits](#limits) · [More](#more)

## Try it

One command starts a server, sends it made-up events and opens the live dashboard. `q` quits, and nothing is kept:

```sh
docker run -it --rm ghcr.io/doxaras/blood-analytics demo
```

Or without Docker, on Linux (x86-64 and arm64) and Apple silicon Macs:

```sh
curl -fL https://github.com/doxaras/blood-analytics/releases/latest/download/blood-analytics-$(uname -s)-$(uname -m).tar.gz | tar xz
blood-analytics-*/demo
```

The downloads need glibc 2.34 (Ubuntu 22.04, Debian 12, RHEL 9) or macOS 15, and a processor with AVX2, or for arm64 one like
Graviton2, Raspberry Pi 5 or Apple's M1, or newer. **The macOS programs are not signed or notarised by Apple.** The command above works anyway; if you
download the [archive](https://github.com/doxaras/blood-analytics/releases) with a browser, macOS refuses to run them until you allow it, and the
`README.txt` in it says how. `SHA256SUMS` beside the archives has their checksums.

<details><summary>Your own database in Docker</summary>

```sh
docker volume create events
docker run --rm -v events:/data ghcr.io/doxaras/blood-analytics engine create /data
docker run --rm -v events:/data ghcr.io/doxaras/blood-analytics engine add-key /data me admin      # shows the key once
docker run -d --name events -v events:/data -p 127.0.0.1:8123:8123 ghcr.io/doxaras/blood-analytics
```

It runs without root rights, and doesn't start without a key. Keys and data travel unencrypted, so put an HTTPS proxy in front before you open
the port to others.

</details>

**From source**, with every analysis in one go:

```sh
git clone https://github.com/doxaras/blood-analytics && cd blood-analytics
sh setup.sh              # downloads Blood into .tools, runs the tests, builds
bash bench/demo.sh       # makes up 200,000 users' journeys and runs every analysis on them
bash bench/live.sh       # the same demo with more events
```

This needs Clang: `sudo apt install clang curl git` on Ubuntu 24.04, the Xcode Command Line Tools on macOS. The scripts in `bench/` need Python 3.

## Speed

25.4M events from 2M users. Blood has one table, in time order. ClickHouse 26.12.13.5 gets every question in up to four
formulations on four table layouts, and its fastest one counts. Both are asked over HTTP, and every answer has to match.
ClickHouse's caches of query results and conditions are off, and Blood keeps no answers either. Blood is compiled for the processor it runs
on; ClickHouse is the official build.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/latency-dark.svg">
  <img src="docs/img/latency-light.svg" alt="Time per question for Blood and ClickHouse on a Linux server" width="900">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/lead-dark.svg">
  <img src="docs/img/lead-light.svg" alt="How many times faster Blood is than ClickHouse on three machines" width="900">
</picture>

<details><summary>All the numbers: median ms, Blood / best ClickHouse</summary>

| | Linux, Intel Xeon (c7i.4xlarge) | Linux, Graviton4 (c8g.4xlarge) | macOS, Apple M4 Pro |
|---|---|---|---|
| Report by month | 12 / 69 (5.8x) | 10 / 51 (5.0x) | 8 / 48 (6.0x) |
| Funnel, 3 steps | 46 / 81 (1.8x) | 28 / 58 (2.1x) | 34 / 62 (1.8x) |
| Funnel on a segment | 22 / 46 (2.0x) | 15 / 34 (2.2x) | 16 / 28 (1.8x) |
| Retention | 37 / 47 (1.3x) | 24 / 35 (1.4x) | 28 / 36 (1.3x) |
| Sessions | 58 / 200 (3.4x) | 32 / 114 (3.6x) | 48 / 88 (1.8x) |
| Paths | 48 / 85 (1.8x) | 28 / 56 (2.0x) | 42 / 46 (1.1x) |
| RFM | 19 / 62 (3.2x) | 12 / 51 (4.4x) | 17 / 44 (2.6x) |
| Segment | 20 / 40 (2.0x) | 14 / 30 (2.3x) | 18 / 26 (1.4x) |
| By platform | 32 / 54 (1.7x) | 22 / 40 (1.8x) | 13 / 35 (2.7x) |
| By app version | 47 / 63 (1.4x) | 29 / 48 (1.7x) | 28 / 41 (1.5x) |
| iOS report by month | 21 / 50 (2.4x) | 15 / 45 (3.0x) | 11 / 38 (3.4x) |
| iOS funnel | 25 / 59 (2.3x) | 16 / 48 (2.9x) | 17 / 40 (2.3x) |
| Funnel for a campaign | 23 / 38 (1.6x) | 15 / 28 (1.9x) | 14 / 25 (1.8x) |
| Retention by platform | 42 / 75 (1.8x) | 25 / 53 (2.1x) | 31 / 52 (1.7x) |
| Sessions on Android | 34 / 120 (3.5x) | 21 / 76 (3.6x) | 24 / 66 (2.7x) |

</details>

The users here are numbered 0, 1, 2 and so on, which suits both. With the same users spread over the whole 32-bit range, Blood also led on all
fifteen on every machine, by 1.1 to 5.1 times.

**Many people at once.** With 1 to 64 clients asking, Blood gave 1.7 to 2.4 times as many answers per second as the best of three
ClickHouse settings, and its slowest 1% took 30 to 54% as long:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/crowd-dark.svg">
  <img src="docs/img/crowd-light.svg" alt="Answers per second and slowest answers for Blood and ClickHouse with 1 to 64 clients" width="900">
</picture>

A small question took 5.1 ms alone and 3.0 ms beside eight clients with large ones. ClickHouse's best settings took 2.8 and
8.3 ms, and with one thread per query its slowest 1% beside the others was better: 8.8 ms, against 15.4. Blood keeps a lane free for small
questions; ClickHouse ran without priorities. This was measured on the Mac only. [Details](docs/benchmarks.md#many-clients-at-once).

**Read this with care.** These are fifteen questions on made-up data, and the ones Blood was tuned on. Its analyses are written by
hand for one kind of table; ClickHouse answers any SQL, joins tables and runs on clusters. It could also store pre-aggregated
states, and so could Blood; neither does here. An earlier version of this page was unfair to ClickHouse on two questions
because of slow SQL. There may still be faster formulations, and corrections are welcome.
[More results, and where ClickHouse wins](docs/benchmarks.md).

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/architecture-dark.svg">
  <img src="docs/img/architecture-light.svg" alt="HTTP workers pass inserts to one committer, which writes the log. A sealer packs rows into blocks. Queries read blocks and new rows." width="900">
</picture>

**An insert** is answered only once it is on disk. Requests that wait at the same moment share one flush, and a retry with the
same `Idempotency-Key` is recognised.

```mermaid
sequenceDiagram
  participant A as App 1
  participant B as App 2
  participant C as Committer
  participant D as Disk
  A->>C: rows, Idempotency-Key
  B->>C: rows
  C->>D: one log record: rows, keys, new texts
  D-->>C: flushed
  Note over C: rows become visible to queries
  C-->>A: stored
  C-->>B: stored
  A->>C: the same rows and key again
  C-->>A: duplicate
```

**Queries run side by side,** up to twelve at once: four large ones and eight small ones, in separate lanes, first come first served.
The block index tells beforehand about how many rows a query will read; above 4 million it is large. So a dashboard's short
question doesn't wait behind somebody's retention report. The running queries share the cores, and all SQL
queries together one allowance of 2 GB for their large group tables. Small tables, sorted rows and analytics commands don't count towards it. When 60 large or 24 small ones are already waiting, the next is told to come back
later (503). Inserts have their own share of the HTTP workers, so queries can't take them all, nor can inserts take those of the queries: up to 68 wait for the disk at a time, and more get a 503 to retry.

**An analysis** never sorts all events. Blocks are in time order, so handing out their rows by user keeps each user's events in
order too. Only users with late events need theirs sorted.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/analysis-dark.svg">
  <img src="docs/img/analysis-light.svg" alt="An analysis skips blocks, unpacks columns, scatters rows by user, walks each user's events and adds up" width="900">
</picture>

Workers share nothing. Reports without sessions skip the grouping and count
users with bitmaps or hash tables.

**On disk**, a block holds up to 65,536 rows, and each column stores `value - base` in as few bits as its block needs. Times store
the steps between rows instead:

```
MANIFEST    which bytes below count, and the first log that does; replaced in one step
data.pak    | block 0                                            | block 1 ...
            | ts | user | kind | country | dur | price | platform |
              ^ steps       ^ 0 to 32 bits per value, in groups of 512
index.pak   | rows, min and max of ts, dur, price, each column's place and width, checksum | ...
dict.pak    | 1:"ios" 2:"android" ...   each property's texts, stored once; 0 means empty
ids.pak     | a 16-byte hash of each idempotency key; at least the last million are checked
wal.N       | rows since the last seal, one checksummed record per flush
```

After a deletion, the data, index and dict files have a number, as in `data.1.pak`; see [Deleting events](#deleting-events).

After a crash, the log is replayed from the one `MANIFEST` names. Until that file is replaced, the old blocks and log are complete;
afterwards the new ones are. The source code:

| | |
|---|---|
| `db/engine` | storage (`pack`, `db`, `props`, `remove`), analytics (`stream`, `analytics`, `command`) and SQL (`sql_*`) |
| `db/server`, `db/dash`, `db/cli` | the HTTP server, the dashboard, and the `engine` command |
| `bench` | comparisons with ClickHouse, crash tests, random and hostile queries |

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

[How every number is defined, and how it was checked](docs/analytics.md).

## Access

A new database is open to every program on the machine, but not to web pages in a browser there, nor to other machines. Once it has
a key, every request needs one:

```sh
out/engine add-key DIR website write       # may only insert; prints the key, once
out/engine add-key DIR reports read        # may only ask
out/engine keys DIR                        # names and rights
out/engine remove-key DIR website

echo "Authorization: Bearer $KEY" > header.txt      # on the command line, other users could see it
curl -H @header.txt --data 'report events by day' localhost:8123/analytics
```

An `admin` key may do both, and is the only one that may [delete](#deleting-events). The server notices changes within about a second, without a restart. The database stores
only the SHA-256 of each key, which is 32 random bytes. A request without a valid key is refused before its body is read. The
dashboard takes its key from `ANALYTICS_KEY`.

To let other machines in, put an HTTPS proxy such as Caddy or nginx in front, because **keys and data travel unencrypted** otherwise, and start the
server with `--need-keys`. It then refuses to start if the file with the keys, `DIR/KEYS`, is missing, for example after an incomplete
restore. Without that option such a database would be open again. While the server runs, a missing or damaged file keeps everybody out.
Stopping the server lets requests finish, for up to a minute, so whatever manages it should wait that long before killing it. That would lose
no confirmed event, but waiting clients would get no answer.
`--listen 0.0.0.0` accepts other machines directly, and always needs keys.

A query may wait and run for 60 seconds together, or `--max-seconds N`. It is stopped at the next step after that, which took up to
0.2 s more in our tests, and can take longer on larger data.

What is missing: limits per key, so one reader can fill the queue for all others; and limits per address, so a stranger who can reach the
port can use up its 1,024 connections. Let only the proxy reach it, and limit connections there.

## Deleting events

For requests to be forgotten, and for data that is too old to keep:

```sh
curl -H @admin.txt --data 'user=1234,5678' localhost:8123/delete         # all events of these users, up to 10,000 at once
curl -H @admin.txt --data 'older=395d' localhost:8123/delete             # or before=2026-01-31
curl -H @admin.txt --data '' localhost:8123/merge                        # deletes nothing, only merges blocks

out/engine delete DIR user=1234                                          # the same while no server has it open
out/engine merge DIR
```

The server wants an `admin` key for this, even if the database has no keys otherwise. It answers with the number of events
deleted, once they are gone for good. **They can't be restored.**

- **Nothing stays behind in the database's files:** not the rows, not the log they came in, nor property texts that only deleted events had.
  Hashes of idempotency keys do stay, so that a late retry can't bring events back. Backups, and what the file system or the disk
  keeps of removed files, are up to you.
- **All or nothing:** the packed files are written anew without those rows, then `MANIFEST` switches to them in one step. After a
  crash, either all of the events are there or none. Every block's checksum is checked first; if one is wrong, nothing is deleted.
- **Meanwhile,** questions are answered from the old files, and inserts wait. Deleting one user from 17.8 million events
  took 0.4 s on a Mac with an M4 Pro. Every deletion costs about the same, so put many users in one request.
  It needs room on the disk for a second copy; without it, the deletion is refused, and everything stays as it was.
- **Blocks get merged** on the way: all rows are put in order of time, so events that arrived late no longer make questions about a
  few days read more blocks than needed.
- Versions from before this feature can't open a database in which something was deleted or merged.

An event that arrives after the request counts as new, also if it is from a deleted user.

**Old events can go by themselves.** That is off until you say how long to keep them:

```sh
out/engine keep DIR 395d          # 1d to 36500d, also while a server runs
out/engine keep DIR forever       # off again
out/engine keep DIR               # what it is now
```

The server then deletes what is older, **for good**: within seconds of the change, whenever it starts, and when a new day begins (UTC). It
counts whole days, so events go 395 to 396 days after they happened. Each run costs as much as any other deletion. Events that are already too old when
they arrive are stored, and go the next day.

- It goes by the machine's clock. One that is years ahead would delete too much, so keep it synchronized.
- While no server runs, nothing is deleted.
- If the disk is full, events stay and the server goes on. It says so and tries again after an hour, when it starts, or when the time changes (the same one again is no change).
  If the setting is damaged or can't be read, nothing is deleted. Run `keep` as the user that the server runs as.
- **Made a mistake?** Change it back: once that command returns, nothing goes by the old number any more. A deletion that had already begun is
  finished first, though, and can't be undone.
- A restored backup deletes what is too old by now as soon as it is served. To look at old events, run `engine keep COPY forever` first.

## Backups

```sh
out/engine backup DIR COPY        # also while a server uses DIR; COPY must be empty or not exist
```

The copy is a database like any other, as the original was at one moment: with every event confirmed before the command began, and with
each deletion there completely or not at all. **To restore,** stop the server and serve the copy. Or move the original away and `backup` the copy to
its place.

- **The server isn't paused.** Files only grow, and `MANIFEST` says how much of them counts. If it changed while the files were being
  opened, the backup starts over.
- **Everything with a checksum is checked:** each block, each log record and the other files, except `KEYS`, which has none. If anything is damaged,
  there is no backup. After a crash, the log may end in half a record, which can't be told from damage, so start the server once before
  backing up: it drops that record.
- **A copy that was cut short or failed doesn't open,** not even as an empty database, because a file named `COPYING` stays in it. Delete it and start again. (Killed or failed in its very first moments, it may leave only an empty directory, which opens as a new database.)
- The access keys' hashes are copied too, so the copy needs the same keys, and so is how long events are kept. It isn't encrypted. If `COPY` is new, only the user who made it can read
  it, so a server under another user needs `chown` first.
- **Older copies still have what was deleted since.** Delete it again after restoring, and don't keep copies for longer than you may.
- Each backup is a full copy, made on the same machine. Move it to another one, since a broken disk takes both. Scheduling and
  removing old ones is up to you.

## Dashboard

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

![A SQL query in the dashboard](docs/img/dashboard-sql.svg)

Everything comes over HTTP: `/stats` four times a second and five SQL queries once a second, on separate connections, so that a
slow query doesn't freeze the counters or the keys. On 100M rows over all time the five take about 0.2 s together. With
64 clients inserting at 7M rows/s, runs with and without the dashboard differed by no more than the runs themselves (3 short pairs).

`dash_tests.blood` paints every state at nine sizes. It was also run in tmux through server kills and restarts, resizes down to 1 x 1, failing
and million-row queries, and each way of quitting. That found two crashes, both fixed: a restarted server whose batch count
began at zero again, and an empty database. `NO_COLOR` is honoured, except that `NO_COLOR=0` keeps the colours.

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

What was awkward is written down too, including a compiler bug: see the [friction log](docs/friction-log.md).

## Tests

Every push is tested on Linux x86-64, Linux arm64 and macOS:

- **Unit tests**, with simulated power loss before and after every write, sync and rename of the storage code.
- **`kill -9` under load:** no confirmed event may be lost or stored twice, also when properties are changed right after.
- **The same answers as ClickHouse** for the fifteen questions above, 28 SQL queries and 1,000 random ones.
- **Questions during inserts:** 24 clients ask while 8 insert rows with new texts. Counts must include all rows confirmed
  before the question and none sent after the answer. In the end, every analysis must match a fresh read of the files.
- **Deleting** while 6 clients insert and delete users, 3 insert other rows and 10 ask: a user's rows must all be there or none, and none after the
  confirmation. Then the server is killed in the middle of deletions, and no file may hold a deleted text.
- **Backups** of a server while 9 clients insert, delete users and merge: each copy is checked against what was confirmed before and sent until
  then. Then backups are killed halfway, and what they leave must not open.
- **Events that are too old** go and no others, while 6 clients insert, the setting changes, and the server is killed in the middle.
- **Access keys** over HTTP: every address with every kind of key, and keys made and removed while the server runs. Odd headers must not
  stop it, nor web pages use it. Queries are cancelled at up to 40 points each, and must not crash.
- **20,000 SQL requests, most of them broken or hostile,** after which the server must still answer correctly.
- **The same files, byte for byte,** on all three.

Deliberate bugs were planted throughout to see whether the tests notice. Several times they did not at first; tests were added until all
were caught.

The downloads and the Docker image are built on every push too, and tried out: the demo in a terminal, kills under load, the same answers as a
build for the processor at hand, and on Linux also an emulated processor of the oldest kind they are for.

## Limits

- One process and one machine: no replication, clusters or joins.
- Each database has one table of events. Properties can be added and renamed while no server has it open, but not removed.
- Blocks are only merged by a deletion or `merge`, so until then events that arrive late make time filters skip less.
- Inserts wait while events are deleted.
- Backups are full copies, not incremental.
- No encryption: use an HTTPS proxy. No limits per key, and no record of who asked what.

## More

- [Analytics: definitions and checks](docs/analytics.md)
- [Benchmarks: storage, ingest, HTTP and SQL against ClickHouse](docs/benchmarks.md)
- [Blood friction log: what was awkward, including a compiler bug](docs/friction-log.md)

The screenshots are drawn from the dashboard's captured screen by `docs/screenshot.py`, the charts by `docs/charts.py` from the
benchmark output in `docs/results`, the diagrams by `docs/diagrams.py`, and the picture for links by `docs/share.py`, and [pictures for posts](docs/img/social) by `docs/social.py`.

## License

Apache 2.0, see [LICENSE](LICENSE). Blood itself is MIT-licensed by its authors.
