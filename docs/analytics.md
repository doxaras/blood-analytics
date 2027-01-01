# Analytics: definitions and checks

The commands are described in the [README](../README.md#analytics).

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
users take 8 to 48 ms each on an Apple M4 Pro ([table](../README.md#speed)) and up to about 400 MB of memory.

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
