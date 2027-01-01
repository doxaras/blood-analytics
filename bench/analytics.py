"""python3 -I bench/analytics.py [USERS] [DAYS] [RUNS] [spread] [mobile] [together]: the product analytics against ClickHouse, on the
same made-up journeys, both asked over HTTP. ClickHouse gets every question in several formulations on four table
layouts, and its fastest one counts. Every number must match before the times mean anything. With `spread`, user
numbers are all over the u32 range instead of 0, 1, 2, ... With `mobile`, events have a platform, an app version and
a campaign, and the questions are about those. With `together`, many clients ask them at the same time. Needs `sh setup.sh --with-clickhouse`."""
import concurrent.futures, datetime, http.client, os, random, re, shutil, statistics as st, subprocess, sys, threading, time, urllib.parse, urllib.request
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
R = os.getcwd(); D = f"{R}/.data/analytics"; BP, CP = 18125, 18126
TOGETHER = "together" in sys.argv; sys.argv = [x for x in sys.argv if x != "together"]
HOW = [x for x in ("spread", "mobile") if x in sys.argv]; sys.argv = [x for x in sys.argv if x not in HOW]; MOBILE = "mobile" in HOW
users, days, runs = (int(x) for x in (sys.argv[1:] + ["2000000", "90", "5"][len(sys.argv) - 1:]))
DAY = 86400000; NAMES = ["view", "search", "click", "cart", "signup", "checkout", "purchase", "refund"]

def post(port, path, body, **params):
    url = f"http://127.0.0.1:{port}{path}" + ("?" + urllib.parse.urlencode(params) if params else "")
    try: return urllib.request.urlopen(urllib.request.Request(url, data=body), timeout=600).read().decode()
    except urllib.error.HTTPError as e: sys.exit(f"{e.code}: {e.read().decode()[:600]}")
def ch(sql): return post(CP, "/", sql.encode(), use_query_cache=0, use_query_condition_cache=0)
def blood(cmd): return post(BP, "/analytics", cmd.encode())
def rows(text): return [l.split("\t") for l in text.strip("\n").split("\n") if l]
def ratio(a, b):
    """Two decimals, rounded half up, as Blood prints them."""
    if b == 0: return "-"
    q, r = divmod(a, b); part = (r * 100 + b // 2) // b
    if part == 100: q, part = q + 1, 0
    return f"{q}.{part:02d}"
def pct(a, b): return ratio(a * 100, b)
def date(d): return str(datetime.date(1970, 1, 1) + datetime.timedelta(days=d))

# ---- The questions: (command, {formulation: SQL}, SQL's rows -> the rows Blood prints, Blood's rows to compare) ----

WEEK = f"intDiv(intDiv(ts, {DAY}) + 3, 7)"
IN_ORDER = " SETTINGS optimize_aggregation_in_order = 1"
def both(qs): return {**qs, **{k + ", in order": q + IN_ORDER for k, q in qs.items()}}

def report(t, now):
    def sql(month, distinct, distinct_if):
        return f"""SELECT {month} AS m, count(), {distinct}(user), countIf(kind = 6), {distinct_if}(user, kind = 6),
            sumIf(price, kind = 6) FROM {t} GROUP BY m WITH TOTALS ORDER BY m"""
    month = "toYYYYMM(toDateTime(intDiv(ts, 1000), 'UTC'))"
    return ("report events,users,orders,buyers,revenue by month",
            {"uniqExact": sql(month, "uniqExact", "uniqExactIf"), "groupBitmap": sql(month, "groupBitmap", "groupBitmapIf")},
            lambda r: [[f"{x[0][:4]}-{x[0][4:]}"] + x[1:] for x in r[:-1]] + [["total"] + r[-1][-5:]], lambda b: b[1:])

def funnel_sql(source, having=""):
    return f"""SELECT countIf(l >= 1), countIf(l >= 2), countIf(l >= 3) FROM
        (SELECT windowFunnel({DAY})(ts, kind = 0, kind = 3, kind = 6) AS l FROM {source} GROUP BY user {having})"""
def funnel_out(r): return [[x] for x in r[0]]
def funnel_in(b): return [[x[2]] for x in b[1:4]]
def funnel(t, now):
    return ("funnel view>cart>purchase within=1d", both({"all kinds": funnel_sql(t), "three kinds": funnel_sql(f"{t} WHERE kind IN (0, 3, 6)")}), funnel_out, funnel_in)
def funnel_segment(t, now):
    rich = f"(SELECT user FROM {t} WHERE kind = 6 GROUP BY user HAVING sum(price) >= 20000)"
    return ("funnel view>cart>purchase within=1d where spent >= 20000",
            both({"having": funnel_sql(f"{t} WHERE kind IN (0, 3, 6)", "HAVING sumIf(price, kind = 6) >= 20000"),
                  "semi-join": funnel_sql(f"{t} WHERE kind IN (0, 3, 6) AND user IN {rich}")}), funnel_out, funnel_in)

def retention(t, now):
    start = int(ch(f"SELECT min({WEEK}) FROM {t}")); newest = ((now - 1) // DAY + 3) // 7
    has = ", ".join(f"countIf(has(ws, c + {l}))" for l in range(1, 7)); bit = ", ".join(f"countIf(bitTest(ws, c + {l}))" for l in range(1, 7))
    first = f"intDiv(intDiv(minIf(ts, kind = 4), {DAY}) + 3, 7)"
    def sql(back, c, ws): return f"SELECT c, count(), {back} FROM (SELECT {c} AS c, {ws} AS ws FROM {t} GROUP BY user HAVING countIf(kind = 4) > 0) GROUP BY c ORDER BY c"
    def shape(r):
        out = []
        for c, n, *back in r:
            c = int(c) + (start if int(c) < start else 0)
            out.append([date(c * 7 - 3), n] + ["-" if c + l > newest else pct(int(x), int(n)) for l, x in enumerate(back, 1)])
        return out
    return ("retention period=week periods=6 first=signup",
            both({"arrays": sql(has, first, f"groupUniqArray({WEEK})"),
                  "bit masks": sql(bit, f"{first} - {start}", f"groupBitOr(bitShiftLeft(toUInt64(1), {WEEK} - {start}))")}), shape, lambda b: b[1:])

# Each event with the number of the session it is in, by window functions.
def numbered(t):
    return f"""(SELECT user, ts, kind, sum(n = 1 OR gap > 1800000) OVER (PARTITION BY user ORDER BY ts, kind ROWS UNBOUNDED PRECEDING) AS sid
        FROM (SELECT user, ts, kind, row_number() OVER w AS n, ts - lagInFrame(ts) OVER w AS gap FROM {t}
              WINDOW w AS (PARTITION BY user ORDER BY ts, kind ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)))"""
# Each user's events in order, as one array of ts * 256 + kind.
def packed(t): return f"(SELECT arraySort(groupArray(bitOr(bitShiftLeft(ts, 8), kind))) AS e FROM {t} GROUP BY user)"

def sessions(t, now):
    def total(source, users): return f"""SELECT entry, count(), {users}, sum(c), sum(len), quantileExact(0.5)(len), countIf(c = 1), countIf(bought)
        FROM ({source}) GROUP BY entry WITH TOTALS ORDER BY entry"""
    windows = f"""SELECT user, count() AS c, max(ts) - min(ts) AS len, countIf(kind = 6) > 0 AS bought,
        argMin(kind, (ts, kind)) AS entry FROM {numbered(t)} GROUP BY user, sid"""
    split = "arraySplit((x, d) -> d > 1800000, e, arrayDifference(arrayMap(x -> toInt64(bitShiftRight(x, 8)), e)))"
    arrays = f"""SELECT x.1 AS s, x.2 = 1 AS first, length(s) AS c, bitShiftRight(s[-1], 8) - bitShiftRight(s[1], 8) AS len,
        arrayExists(y -> bitAnd(y, 255) = 6, s) AS bought, bitAnd(s[1], 255) AS entry
        FROM (SELECT arrayJoin(arrayZip({split} AS p, arrayEnumerate(p))) AS x FROM {packed(t)})"""
    def shape(r):
        n, u, e, length, median, bounced, bought = (int(x) for x in r[-1][1:])
        out = [["sessions", str(n)], ["users", str(u)], ["sessions_per_user", ratio(n, u)], ["events_per_session", ratio(e, n)],
               ["avg_seconds", ratio(length, n * 1000)], ["median_seconds", ratio(median, 1000)],
               ["bounce_percent", pct(bounced, n)], ["purchase_percent", pct(bought, n)]]
        return out + [[f"entry_{NAMES[int(x[0])]}", x[1]] for x in r[:-1]]
    return ("sessions", {"windows": total(windows, "uniqExact(user)"), **both({"arrays": total(arrays, "countIf(first)")})}, shape, lambda b: b[1:])

def paths(t, now):
    windows = f"""SELECT p.1 AS a, p.2 AS b, count() AS n, sum(n) OVER (PARTITION BY a) FROM
        (SELECT arrayJoin(arrayZip(k, arrayPushBack(arrayPopFront(k), 256))) AS p FROM
            (SELECT CAST(arrayMap(x -> x.2, arraySort(groupArray((ts, kind)))), 'Array(UInt16)') AS k FROM {numbered(t)} GROUP BY user, sid))
        GROUP BY a, b ORDER BY n DESC, a, b LIMIT 8"""
    arrays = f"""SELECT intDiv(p, 257) AS a, p % 257 AS b, count() AS n, sum(n) OVER (PARTITION BY a) FROM
        (SELECT arrayJoin(arrayMap((x, y) -> bitAnd(x, 255) * 257 + if(y = 0 OR bitShiftRight(y, 8) - bitShiftRight(x, 8) > 1800000, 256, bitAnd(y, 255)),
            e, arrayPushBack(arrayPopFront(e), 0))) AS p FROM {packed(t)}) GROUP BY p ORDER BY n DESC, a, b LIMIT 8"""
    def shape(r): return [[NAMES[int(a)], "(end)" if b == "256" else NAMES[int(b)], n, pct(int(n), int(of))] for a, b, n, of in r]
    return ("paths top=8", {"windows": windows, **both({"arrays": arrays})}, shape, lambda b: b[1:])

def rfm(t, now):
    sql = f"""SELECT multiIf(r >= 4 AND f >= 4 AND m >= 4, 'champions', r >= 3 AND f >= 4, 'loyal', r >= 4 AND f <= 2, 'new',
            r <= 2 AND f >= 3, 'at_risk', r <= 2, 'lost', 'steady') AS name, count(), sum(orders), sum(money), sum(away) FROM
        (SELECT orders, money, away, 1 + intDiv(5 * (staler - 1), total) AS r, least(orders, 5) AS f,
                1 + intDiv(5 * (2 * (place - 1) + ties), 2 * total) AS m FROM
            (SELECT orders, money, away, count() OVER () AS total,
                    count() OVER (ORDER BY away DESC RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS staler,
                    rank() OVER (ORDER BY money) AS place, count() OVER (PARTITION BY money) AS ties FROM
                (SELECT count() AS orders, sum(price) AS money, intDiv({now} - max(ts), {DAY}) AS away FROM {t} WHERE kind = 6 GROUP BY user)))
        GROUP BY name"""
    def shape(r):
        got = {x[0]: x[1:] for x in r}
        out = []
        for g in ["champions", "loyal", "new", "steady", "at_risk", "lost"]:
            n, orders, money, away = (int(x) for x in got.get(g, [0, 0, 0, 0]))
            out.append([g, str(n), str(orders), str(money), ratio(away, n)])
        return out
    return ("rfm", both({"windows": sql}), shape, lambda b: b[1:])

def segment(t, now):
    since = now - 30 * DAY
    hit = f"countIf(kind = 3 AND ts >= {since}) >= 2 AND countIf(kind = 6 AND ts >= {since}) = 0 AS hit, sumIf(price, kind = 6) AS revenue"
    return ("segment did cart >= 2 in 30d and not did purchase in 30d",
            both({"all kinds": f"SELECT countIf(hit), count(), sumIf(revenue, hit) FROM (SELECT {hit} FROM {t} GROUP BY user)",
                  "two kinds": f"SELECT countIf(hit), (SELECT groupBitmap(user) FROM {t}), sumIf(revenue, hit) FROM (SELECT {hit} FROM {t} WHERE kind IN (3, 6) GROUP BY user)"}),
            lambda r: [[r[0][0], r[0][1], pct(int(r[0][0]), int(r[0][1])), r[0][2]]], lambda b: b[1:])

QUESTIONS = [("report by month", report), ("funnel, 3 steps", funnel), ("funnel on a segment", funnel_segment), ("retention", retention),
             ("sessions", sessions), ("paths", paths), ("rfm", rfm), ("segment", segment)]

# ---- The same about properties ----

def rows_where(t, cond): return f"(SELECT * FROM {t} WHERE {cond})"
def split_report(prop):
    def q(t, now):
        def sql(d, di): return f"""SELECT {prop} AS p, count(), {d}(user), {di}(user, kind = 6), sumIf(price, kind = 6)
            FROM {t} GROUP BY p WITH TOTALS ORDER BY p"""
        return (f"report events,users,buyers,revenue by {prop}", {"uniqExact": sql("uniqExact", "uniqExactIf"), "groupBitmap": sql("groupBitmap", "groupBitmapIf")},
                # Blood sorts "(none)" before digits and letters, as "" does.
                lambda r: [[x[0] or "(none)"] + x[1:] for x in r[:-1]] + [["total"] + r[-1][-4:]], lambda b: b[1:])
    return q
def filtered(question, prop, text, *more):
    def q(t, now):
        cmd, sqls, shape, part = question(rows_where(t, f"{prop} = '{text}'"), now)
        return (f'{cmd} {prop}="{text}"', sqls, shape, part)
    return q
def funnel_campaign(t, now):
    came = f"(SELECT user FROM {t} WHERE kind = 4 AND campaign = 'summer sale')"
    return ('funnel view>cart>purchase within=1d where did signup with campaign="summer sale"',
            both({"semi-join": funnel_sql(f"{t} WHERE kind IN (0, 3, 6) AND user IN {came}"),
                  "having": funnel_sql(f"{t} WHERE kind IN (0, 3, 4, 6)", "HAVING countIf(kind = 4 AND campaign = 'summer sale') > 0")}), funnel_out, funnel_in)
def retention_platform(t, now):
    start = int(ch(f"SELECT min({WEEK}) FROM {t}")); newest = ((now - 1) // DAY + 3) // 7
    bit = ", ".join(f"countIf(bitTest(ws, c + {l}))" for l in range(1, 7))
    sql = f"""SELECT p, c, count(), {bit} FROM (SELECT argMinIf(platform, ts, kind = 4) AS p, intDiv(intDiv(minIf(ts, kind = 4), {DAY}) + 3, 7) - {start} AS c,
        groupBitOr(bitShiftLeft(toUInt64(1), {WEEK} - {start})) AS ws FROM {t} GROUP BY user HAVING countIf(kind = 4) > 0) GROUP BY p, c ORDER BY p, c"""
    def shape(r): return [[p, date((int(c) + start) * 7 - 3), n] + ["-" if int(c) + start + l > newest else pct(int(x), int(n)) for l, x in enumerate(back, 1)] for p, c, n, *back in r]
    return ("retention period=week periods=6 first=signup by platform", both({"bit masks": sql}), shape, lambda b: b[1:])
if MOBILE:
    QUESTIONS = [("by platform", split_report("platform")), ("by app version", split_report("app_version")),
                 ("iOS report by month", filtered(report, "platform", "ios")), ("iOS funnel", filtered(funnel, "platform", "ios")),
                 ("funnel for a campaign", funnel_campaign), ("retention by platform", retention_platform),
                 ("sessions on Android", filtered(sessions, "platform", "android"))]
PROPS = ", platform LowCardinality(String), app_version LowCardinality(String), campaign LowCardinality(String)" if MOBILE else ""
TABLES = [("events", "ORDER BY ts"), ("events_by_user", "ORDER BY (user, ts)"),
          # ClickHouse aggregates such partitions independently, as Blood does its own.
          ("events_partitioned", "PARTITION BY intHash32(user) % 16 ORDER BY (user, ts)"),
          ("events_by_kind", "ORDER BY (kind, user, ts)")]

def wait(port, path, server):
    for _ in range(600):
        if server.poll() is not None: sys.exit(f"the server on port {port} stopped")
        try: return urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5).read()
        except OSError: time.sleep(0.05)
    sys.exit(f"nothing on port {port}")

# ---- Many clients at once ----

def crowd(port, path, asks, clients, seconds, seed=1):
    """Each client asks one question after another, at random, and checks every answer. A client that is told to come
    back later does so, and its wait counts. Returns the milliseconds each answer took."""
    took, bad, stop = [], [], time.perf_counter() + seconds
    def client(n):
        try: ask(n)
        except Exception as x: bad.append(f"{type(x).__name__} {x}")
    def ask(n):
        r = random.Random(seed * 1000 + n); c = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
        while time.perf_counter() < stop and not bad:
            body, want = r.choice(asks); start = time.perf_counter()
            while True:
                c.request("POST", path, body); a = c.getresponse(); text = a.read().decode()
                if a.status != 503: break
                time.sleep(0.005)
            took.append((time.perf_counter() - start) * 1000)
            if a.status != 200 or text != want: bad.append((a.status, body, text[:300]))
    ts = [threading.Thread(target=client, args=(n,)) for n in range(clients)]; start = time.perf_counter()
    for t in ts: t.start()
    for t in ts: t.join()
    if bad: raise RuntimeError(f"WRONG under load: {bad[0]}")
    return sorted(took), len(took) / (time.perf_counter() - start)
def at(took, p): return took[min(len(took) - 1, int(len(took) * p))]

def together(best, now, seconds=6):
    """`best`: for each question, Blood's command and ClickHouse's fastest SQL."""
    off = "use_query_cache=0&use_query_condition_cache=0"; day = now - DAY
    def speed(sql): return st.median(timed(lambda: ch(sql)) for _ in range(9))
    small = ("report events,users last=1d", min((f"SELECT count(), {f}(user) FROM {t} WHERE ts >= {day}" for f in ("uniqExact", "groupBitmap") for t, _ in TABLES), key=speed))
    # Afresh, so that peak memory is that of this part. Then ClickHouse gets to compile its queries again.
    stop(); start()
    for _ in range(4):
        for q in best + [small]: blood(q[0]); ch(q[1])
    def side(i, ask): return [(q[i].encode(), ask(q[i])) for q in best], [(small[i].encode(), ask(small[i]))]
    # ClickHouse also gets fewer threads per query, which can suit a crowd better.
    ways = [("Blood", BP, "/analytics", *side(0, blood))] + [(f"ClickHouse{n}", CP, f"/?{off}{s}", *side(1, ch)) for n, s in
            (("", ""), (", 4 threads", "&max_threads=4"), (", 1 thread", "&max_threads=1"))]
    print(f"\n{len(best)} questions at random\n{'clients':>7}  {'':24}{'answers/s':>10}{'p50 ms':>9}{'p99 ms':>9}")
    for clients in (1, 8, 32, 64):
        for name, port, path, mix, _ in ways:
            took, rate = crowd(port, path, mix, clients, seconds)
            print(f"{clients:>7}  {name:24}{rate:>10.1f}{at(took, .5):>9.1f}{at(took, .99):>9.1f}", flush=True)
    print(f"\na small question, over the last day, alone and while 8 clients ask the others\n{'':33}{'alone p50':>10}{'p99':>8}{'beside p50':>12}{'p99':>8}")
    pool = concurrent.futures.ThreadPoolExecutor(1)
    for name, port, path, mix, light in ways:
        alone, _ = crowd(port, path, light, 1, 2); rest = pool.submit(crowd, port, path, mix, 8, seconds + 1, 2); time.sleep(.5)
        beside, _ = crowd(port, path, light, 1, seconds - .5); rest.result()
        print(f"{'':9}{name:24}{at(alone, .5):>10.1f}{at(alone, .99):>8.1f}{at(beside, .5):>12.1f}{at(beside, .99):>8.1f}", flush=True)

    print("\npeak memory: " + ", ".join(f"{n} {peak(x.pid):,} MB" for n, x in zip(("ClickHouse", "Blood"), servers)))

def peak(pid):
    """Linux counts the file pages that Blood has mapped too. On macOS, resident size would count memory given back long ago."""
    # ClickHouse's own process only watches over the real server, its child.
    pid = int((subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split() or [pid])[0])
    if sys.platform == "linux": return int(re.search(r"VmHWM:\s+(\d+)", open(f"/proc/{pid}/status").read())[1]) // 1024
    n, unit = re.search(r"phys_footprint_peak: ([\d.]+) (\w+)", subprocess.run(["footprint", "-p", str(pid)], capture_output=True, text=True).stdout).groups()
    return int(float(n) * {"KB": 1 / 1024, "MB": 1, "GB": 1024}[unit])

shutil.rmtree(D, ignore_errors=True); os.makedirs(D + "/ch")
print(subprocess.run(["out/engine", "story", D + "/blood", str(users), str(days), *HOW], capture_output=True, text=True, check=True).stdout.strip())
open(D + "/ch.xml", "w").write(f"""<clickhouse><logger><level>warning</level><console>1</console></logger><listen_host>127.0.0.1</listen_host><http_port>{CP}</http_port>
<path>{D}/ch/</path><mark_cache_size>536870912</mark_cache_size><profiles><default/></profiles><quotas><default/></quotas>
<users><default><password></password><networks><ip>127.0.0.1</ip></networks><profile>default</profile><quota>default</quota></default></users></clickhouse>""")
servers = []
def start():
    servers.append(subprocess.Popen([R + "/.tools/clickhouse/clickhouse", "server", "-C", D + "/ch.xml"], stdout=open(D + "/ch.log", "a"), stderr=subprocess.STDOUT, cwd=D))
    wait(CP, "/ping", servers[0])
    servers.append(subprocess.Popen(["out/server", "serve", D + "/blood", str(BP)], stderr=open(D + "/blood.log", "a")))
    wait(BP, "/stats", servers[1])
def stop():
    while servers: s = servers.pop(); s.terminate(); s.wait()
def timed(ask):
    begin = time.perf_counter(); ask(); return (time.perf_counter() - begin) * 1000
try:
    start()
    for table, order in TABLES:
        ch(f"CREATE TABLE {table} (ts UInt64, user UInt32, kind UInt8, country UInt8, dur UInt32, price UInt32{PROPS}) ENGINE = MergeTree {order}")
    # The rows come from the generator, not from Blood's files, so a storage bug would show as a wrong answer.
    gen = subprocess.Popen(["out/engine", "story-rows", str(users), str(days), *HOW], stdout=subprocess.PIPE)
    data = gen.stdout.read(); assert gen.wait() == 0
    post(CP, "/", data, query="INSERT INTO events FORMAT RowBinary"); del data
    for table, _ in TABLES[1:]: ch(f"INSERT INTO {table} SELECT * FROM events")
    for table, _ in TABLES: ch(f"OPTIMIZE TABLE {table} FINAL")
    now = int(ch("SELECT max(ts) + 1 FROM events"))
    print("ClickHouse", ch("SELECT version()").strip(), f"({ch('SELECT count() FROM events').strip()} rows)\n")
    checks = wrong = 0; lines = []; winners = []
    for name, q in QUESTIONS:
        T, kept = {"Blood": []}, {}
        for table, _ in TABLES:
            cmd, sqls, shape, part = q(table, now); mine = part(rows(blood(cmd)))
            for how, sql in sqls.items():
                theirs = shape(rows(ch(sql))); checks += 1
                if mine != theirs: wrong += 1; print(f"MISMATCH {name} on {table}, {how}\n  blood {mine[:6]}\n  ch    {theirs[:6]}")
                kept[table, how] = sql; T[table, how] = []
        # ClickHouse compiles a query's aggregation once it has run three times. The check was the first.
        for _ in range(3):
            for sql in kept.values(): ch(sql)
        # Only the two fastest formulations on each table go on to the real timing.
        for k, sql in kept.items(): T[k] = [min(timed(lambda: ch(sql)) for _ in range(2))]
        for table, _ in TABLES:
            for k in sorted((k for k in kept if k[0] == table), key=lambda k: T[k])[2:]: del kept[k]
        for k in kept: T[k] = []
        # One of each in turn, so that whatever else the machine does hits all of them.
        for _ in range(runs):
            T["Blood"].append(timed(lambda: blood(cmd)))
            for k, sql in kept.items(): T[k].append(timed(lambda: ch(sql)))
        m = {k: st.median(T[k]) for k in ["Blood", *kept]}
        best = [min((m[k], k[1]) for k in kept if k[0] == table) for table, _ in TABLES]
        winners.append((cmd, kept[min((m[k], k) for k in kept)[1]]))
        fastest, how = min(best); where = [t for t, _ in TABLES][best.index((fastest, how))]
        lines.append(f"{name:22}{m['Blood']:7.1f}" + "".join(f"{x:10.1f}" for x, _ in best) + f"{fastest / m['Blood']:8.2f}x  {where}, {how}")
    print(f"answers: {checks - wrong}/{checks} match\n\nmedian ms of {runs} runs, ClickHouse's fastest formulation on each table\n"
          f"{'':22}{'Blood':>7}{'by time':>10}{'by user':>10}{'by part.':>10}{'by kind':>10}{'lead':>9}  ClickHouse's best")
    print("\n".join(lines), flush=True)
    if TOGETHER and not wrong: together(winners, now)
    sys.exit(1 if wrong else 0)
finally: stop()
