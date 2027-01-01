"""python3 -I bench/analytics.py [USERS] [DAYS] [RUNS]: the product analytics against the same questions
written as ClickHouse SQL, on the same made-up journeys. Both are asked over HTTP. Every number must match
before the times mean anything. Needs `sh setup.sh --with-clickhouse`."""
import datetime, os, shutil, statistics as st, subprocess, sys, time, urllib.parse, urllib.request
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
R = os.getcwd(); D = f"{R}/.data/analytics"; BP, CP = 18125, 18126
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

# ---- The questions, each as (command, SQL, SQL's rows -> the rows Blood prints, Blood's rows to compare) ----

def report(t, now):
    sql = f"""SELECT formatDateTime(toDateTime(intDiv(ts, 1000), 'UTC'), '%Y-%m') AS m, count(), uniqExact(user),
        countIf(kind = 6), uniqExactIf(user, kind = 6), sumIf(price, kind = 6) FROM {t} GROUP BY m WITH TOTALS ORDER BY m"""
    return ("report events,users,orders,buyers,revenue by month", sql,
            lambda r: r[:-1] + [["total"] + r[-1][-5:]], lambda b: b[1:])

def funnel(t, now, where=""):
    sql = f"""SELECT countIf(l >= 1), countIf(l >= 2), countIf(l >= 3) FROM
        (SELECT windowFunnel({DAY})(ts, kind = 0, kind = 3, kind = 6) AS l FROM {t} GROUP BY user {where})"""
    cmd = "funnel view>cart>purchase within=1d" + (" where spent >= 20000" if where else "")
    return (cmd, sql, lambda r: [[x] for x in r[0]], lambda b: [[x[2]] for x in b[1:4]])

def funnel_segment(t, now): return funnel(t, now, "HAVING sumIf(price, kind = 6) >= 20000")

def retention(t, now):
    back = ", ".join(f"countIf(has(ws, c + {l}))" for l in range(1, 7))
    sql = f"""SELECT c, count(), {back} FROM (SELECT intDiv(intDiv(minIf(ts, kind = 4), {DAY}) + 3, 7) AS c,
        groupUniqArray(intDiv(intDiv(ts, {DAY}) + 3, 7)) AS ws FROM {t} GROUP BY user HAVING countIf(kind = 4) > 0)
        GROUP BY c ORDER BY c"""
    newest = ((now - 1) // DAY + 3) // 7
    def shape(r):
        return [[date(int(c) * 7 - 3), n] + ["-" if int(c) + l > newest else pct(int(x), int(n)) for l, x in enumerate(back, 1)]
                for c, n, *back in r]
    return ("retention period=week periods=6 first=signup", sql, shape, lambda b: b[1:])

# Each event with the number of the session it is in, per user.
def numbered(t):
    return f"""(SELECT user, ts, kind, sum(n = 1 OR gap > 1800000) OVER (PARTITION BY user ORDER BY ts, kind ROWS UNBOUNDED PRECEDING) AS sid
        FROM (SELECT user, ts, kind, row_number() OVER w AS n, ts - lagInFrame(ts) OVER w AS gap FROM {t}
              WINDOW w AS (PARTITION BY user ORDER BY ts, kind ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)))"""

def sessions(t, now):
    per = f"""SELECT user, count() AS c, max(ts) - min(ts) AS len, countIf(kind = 6) > 0 AS bought,
        argMin(kind, (ts, kind)) AS entry FROM {numbered(t)} GROUP BY user, sid"""
    sql = f"""SELECT entry, count(), uniqExact(user), sum(c), sum(len), quantileExact(0.5)(len), countIf(c = 1), countIf(bought)
        FROM ({per}) GROUP BY entry WITH TOTALS ORDER BY entry"""
    def shape(r):
        n, u, e, length, median, bounced, bought = (int(x) for x in r[-1][1:])
        out = [["sessions", str(n)], ["users", str(u)], ["sessions_per_user", ratio(n, u)], ["events_per_session", ratio(e, n)],
               ["avg_seconds", ratio(length, n * 1000)], ["median_seconds", ratio(median, 1000)],
               ["bounce_percent", pct(bounced, n)], ["purchase_percent", pct(bought, n)]]
        return out + [[f"entry_{NAMES[int(x[0])]}", x[1]] for x in r[:-1]]
    return ("sessions", sql, shape, lambda b: b[1:])

def paths(t, now):
    sql = f"""SELECT p.1 AS a, p.2 AS b, count() AS n, sum(n) OVER (PARTITION BY a) FROM
        (SELECT arrayJoin(arrayZip(k, arrayPushBack(arrayPopFront(k), 256))) AS p FROM
            (SELECT CAST(arrayMap(x -> x.2, arraySort(groupArray((ts, kind)))), 'Array(UInt16)') AS k FROM {numbered(t)} GROUP BY user, sid))
        GROUP BY a, b ORDER BY n DESC, a, b LIMIT 8"""
    def shape(r): return [[NAMES[int(a)], "(end)" if b == "256" else NAMES[int(b)], n, pct(int(n), int(of))] for a, b, n, of in r]
    return ("paths top=8", sql, shape, lambda b: b[1:])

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
    return ("rfm", sql, shape, lambda b: b[1:])

def segment(t, now):
    since = now - 30 * DAY
    sql = f"""SELECT countIf(hit), count(), sumIf(revenue, hit) FROM (SELECT countIf(kind = 3 AND ts >= {since}) >= 2
        AND countIf(kind = 6 AND ts >= {since}) = 0 AS hit, sumIf(price, kind = 6) AS revenue FROM {t} GROUP BY user)"""
    return ("segment did cart >= 2 in 30d and not did purchase in 30d", sql,
            lambda r: [[r[0][0], r[0][1], pct(int(r[0][0]), int(r[0][1])), r[0][2]]], lambda b: b[1:])

QUESTIONS = [("report by month", report), ("funnel, 3 steps", funnel), ("funnel on a segment", funnel_segment), ("retention", retention),
             ("sessions", sessions), ("paths", paths), ("rfm", rfm), ("segment", segment)]
TABLES = [("events", "ts"), ("events_by_user", "(user, ts)")]

def wait(port, path, server):
    for _ in range(600):
        if server.poll() is not None: sys.exit(f"the server on port {port} stopped")
        try: return urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5).read()
        except OSError: time.sleep(0.05)
    sys.exit(f"nothing on port {port}")

shutil.rmtree(D, ignore_errors=True); os.makedirs(D + "/ch")
print(subprocess.run(["out/engine", "story", D + "/blood", str(users), str(days)], capture_output=True, text=True, check=True).stdout.strip())
open(D + "/ch.xml", "w").write(f"""<clickhouse><logger><level>warning</level><console>1</console></logger><listen_host>127.0.0.1</listen_host><http_port>{CP}</http_port>
<path>{D}/ch/</path><mark_cache_size>536870912</mark_cache_size><profiles><default/></profiles><quotas><default/></quotas>
<users><default><password></password><networks><ip>127.0.0.1</ip></networks><profile>default</profile><quota>default</quota></default></users></clickhouse>""")
servers = []
try:
    servers.append(subprocess.Popen([R + "/.tools/clickhouse/clickhouse", "server", "-C", D + "/ch.xml"], stdout=open(D + "/ch.log", "w"), stderr=subprocess.STDOUT, cwd=D))
    wait(CP, "/ping", servers[0])
    servers.append(subprocess.Popen(["out/server", "serve", D + "/blood", str(BP)], stderr=open(D + "/blood.log", "w")))
    wait(BP, "/stats", servers[1])
    for table, order in TABLES:
        ch(f"CREATE TABLE {table} (ts UInt64, user UInt32, kind UInt8, country UInt8, dur UInt32, price UInt32) ENGINE = MergeTree ORDER BY {order}")
    # The rows come from the generator, not from Blood's files, so a storage bug would show as a wrong answer.
    gen = subprocess.Popen(["out/engine", "story-rows", str(users), str(days)], stdout=subprocess.PIPE)
    data = gen.stdout.read(); assert gen.wait() == 0
    post(CP, "/", data, query="INSERT INTO events FORMAT RowBinary"); del data
    ch("INSERT INTO events_by_user SELECT * FROM events")
    for table, _ in TABLES: ch(f"OPTIMIZE TABLE {table} FINAL")
    now = int(ch("SELECT max(ts) + 1 FROM events"))
    print("ClickHouse", ch("SELECT version()").strip(), f"({ch('SELECT count() FROM events').strip()} rows)\n")
    times, wrong = {}, 0
    for name, q in QUESTIONS:
        for table, _ in TABLES:
            cmd, sql, shape, part = q(table, now)
            mine, theirs = part(rows(blood(cmd))), shape(rows(ch(sql)))
            if mine != theirs:
                wrong += 1
                print(f"MISMATCH {name} on {table}\n  blood {mine[:6]}\n  ch    {theirs[:6]}")
        T = [[], [], []]
        for _ in range(runs):
            for i, ask in enumerate([lambda: blood(cmd)] + [lambda t=t: ch(q(t, now)[1]) for t, _ in TABLES]):
                start = time.perf_counter(); ask(); T[i].append((time.perf_counter() - start) * 1000)
        times[name] = [st.median(x) for x in T]
    print(f"answers: {len(QUESTIONS) * len(TABLES) - wrong}/{len(QUESTIONS) * len(TABLES)} match\n")
    print(f"median ms of {runs} runs\n{'':22}{'Blood':>8}{'CH by time':>12}{'CH by user':>12}")
    for name, (b, a, c) in times.items(): print(f"{name:22}{b:8.0f}{a:12.0f}{c:12.0f}")
    sys.exit(1 if wrong else 0)
finally:
    for s in servers: s.terminate(); s.wait()
