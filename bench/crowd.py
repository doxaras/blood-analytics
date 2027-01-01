"""python3 -I bench/crowd.py [SECONDS] [SERVER]: many people asking while others insert rows with ever new texts, so that
logs are sealed and texts added under running queries. Each answer must include every row that was confirmed before
it was asked for, and none that wasn't sent before it came; its parts must add up, and a new text must have exactly
its rows. Funnels, sessions and retention only have to succeed meanwhile. In the end, all answers must be those of a
program that reads the files afresh."""
import http.client, os, random, shutil, struct, subprocess, sys, threading, time
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SECONDS = float(sys.argv[1]) if len(sys.argv) > 1 else 20; EXE = sys.argv[2] if len(sys.argv) > 2 else "out/server"
D = ".data/crowd"; PORT = 18131; ROWS = 2000; WRITERS, READERS = 8, 24
shutil.rmtree(D, ignore_errors=True); subprocess.run(["out/engine", "create", D, "platform", "version"], check=True, stdout=subprocess.DEVNULL)
log = open(D + ".log", "w"); server = subprocess.Popen([EXE, "serve", D, str(PORT)], stderr=log)
lock = threading.Lock(); sent = confirmed = 0; wrong = []; counts = {}; start = int(time.time() * 1000) - 3 * 86400000
def connect(): return http.client.HTTPConnection("127.0.0.1", PORT, timeout=120)
def post(c, path, body, **h):
    while True:
        c.request("POST", path, body, h); r = c.getresponse(); t = r.read().decode()
        if r.status != 503: return r.status, t
        time.sleep(.002)
def text(s): return bytes([len(s)]) + s.encode()
def write(n, stop):
    try: insert(n, stop)
    except Exception as x: wrong.append(f"insert: {type(x).__name__} {x}")
def insert(n, stop):
    global sent, confirmed
    c = connect(); r = random.Random(n); i = 0
    while time.time() < stop and not wrong:
        # A few hundred bodies per writer would repeat texts; this way each has one that nobody has seen.
        new = text(f"v{n}.{i}") if i < 6000 else text("late"); rows = []
        for j in range(ROWS): rows.append(struct.pack("<QIBBII", start + i * 1000 + j, r.randrange(50000), j % 8, j % 5, j, 100) + text(("ios", "android", "web")[j % 3]) + (new if j % 50 == 0 else text("old")))
        with lock: sent += ROWS
        code, t = post(c, "/insert", b"".join(rows), **{"Idempotency-Key": f"{n}-{i}"}); i += 1
        if code != 200: wrong.append(("insert", code, t))
        with lock: confirmed += ROWS
def table(t): return [l.split("\t") for l in t.strip().split("\n")]
def check(c, r):
    """Asks one question and says what is wrong with the answer, and how many rows it counted."""
    kind = r.choice(["platform", "version", "sql", "sql_group", "recent", "funnel", "sessions", "retention", "filter"])
    path, q = {"platform": ("/analytics", "report events,revenue by platform"), "version": ("/analytics", "report events,users by version"), "recent": ("/analytics", "report events by day last=1000d"),
               "sql": ("/query", "SELECT count(), sum(price), uniqExact(user) FROM events"), "sql_group": ("/query", "SELECT kind, count() FROM events GROUP BY kind ORDER BY kind"),
               "funnel": ("/analytics", "funnel view>cart>purchase by platform"), "sessions": ("/analytics", "sessions platform=ios"), "retention": ("/analytics", "retention period=day periods=3 by platform"),
               "filter": ("/analytics", "report events version=old")}[kind]
    with lock: low = confirmed
    code, t = post(c, path, q.encode())
    with lock: high = sent; counts[kind] = counts.get(kind, 0) + 1
    if code != 200: return f"{code} {t[:200]}"
    x = table(t); n = None
    if kind in ("platform", "version", "recent"):
        n = int(x[-1][1]); parts = sum(int(l[1]) for l in x[1:-1])
        if parts != n: return f"{kind}: parts {parts}, total {n}"
        odd = [l for l in x[1:-1] if kind == "version" and l[0][0] == "v" and int(l[1]) != ROWS // 50]
        if odd: return f"version: a batch has {ROWS // 50} rows of its text, not {odd[:3]}"
        if kind == "platform" and int(x[-1][2]) != sum(int(l[2]) for l in x[1:-1]): return "revenue does not add up"
    elif kind == "sql": n = int(x[0][0]); n = n if int(x[0][1]) == n * 100 else -1
    elif kind == "sql_group": n = sum(int(l[1]) for l in x)
    elif kind == "filter": n = int(x[-1][1]) * 50 // 49
    if n is not None and not low <= n <= high: return f"{kind}: {n} rows, but {low} were confirmed before and {high} sent by then"
def read(n, stop):
    c = connect(); r = random.Random(n)
    while not confirmed and not wrong: time.sleep(.01)
    while time.time() < stop and not wrong:
        try: e = check(c, r)
        except Exception as x: e = f"{type(x).__name__} {x}"
        if e: wrong.append(e)
try:
    for _ in range(200):
        try: c = connect(); c.request("GET", "/stats"); c.getresponse().read(); break
        except OSError: time.sleep(.05)
    stop = time.time() + SECONDS
    ts = [threading.Thread(target=f, args=(n, stop)) for f, k in ((write, WRITERS), (read, READERS)) for n in range(k)]
    for t in ts: t.start()
    for t in ts: t.join()
    if wrong: sys.exit(f"WRONG: {wrong[:3]}")
    asks = ["report events,users,revenue by version", "funnel view>cart>purchase by platform", "sessions", "retention period=day periods=3 by platform", "paths", "rfm", "segment did purchase >= 2"]
    last = [post(connect(), "/analytics", a.encode())[1] for a in asks]; assert server.poll() is None
finally:
    server.terminate(); code = server.wait()
assert code == 0, f"the server ended with {code}: {open(D + '.log').read()[-2000:]}"
for a, want in zip(asks, last):
    got = subprocess.run(["out/engine", "analytics", D, a], capture_output=True, text=True, check=True).stdout
    assert got == want, f"{a}: different once reopened\n{got[:300]}\n{want[:300]}"
print(f"{sum(counts.values())} answers right beside {confirmed:,} rows inserted in {SECONDS:.0f} s, {os.path.getsize(D + '/data.pak'):,} bytes sealed: {counts}")
