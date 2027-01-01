"""python3 -I bench/garbage.py [REQUESTS]: sends broken, hostile and valid SQL to a live server. It must answer all of it and stay up."""
import os, random, shutil, socket, subprocess, sys, time, http.client, collections
from concurrent.futures import ThreadPoolExecutor
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
D = ".data/garbage"; shutil.rmtree(D, ignore_errors=True); os.makedirs(D)
open(D + "/rows", "wb").write(subprocess.run(["out/engine", "rowbinary", "200000"], capture_output=True, check=True).stdout)
subprocess.run(["out/engine", "pack", D + "/db", D + "/rows"], check=True)
with socket.socket() as s: s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
srv = subprocess.Popen(["out/server", "serve", D + "/db", str(port)], stderr=open(D + "/log", "w"))
def ask(c, q):
    c.request("POST", "/query", q if isinstance(q, bytes) else q.encode("utf-8", "surrogatepass")); r = c.getresponse(); return r.status, r.read()
for _ in range(100):
    try: ask(http.client.HTTPConnection("127.0.0.1", port, timeout=5), "SELECT 1"); break
    except OSError: time.sleep(.05)
good = [l.strip() for f in ("queries", "new") for l in open(f"bench/{f}.sql") if l.strip()]
toks = sorted({t for q in good for t in q.replace("(", " ( ").replace(")", " ) ").replace(",", " , ").split()}) + ["-", "/", "%", "0", "18446744073709551615", "9223372036854775808", "99999999999999999999999", "1e400", "1.5", ".", "'", '"', ";", "--", "NOT", "BETWEEN", "if", "é", "\0", "HAVING", "OFFSET", "DISTINCT", "NULL", "*"]
def deep(n): return ["SELECT " + "(" * n + "1" + ")" * n + " FROM events", "SELECT " + "-" * n + "user FROM events LIMIT 1", "SELECT count() FROM events WHERE " + "NOT " * n + "kind = 1",
    "SELECT " + "+".join(["user"] * n) + " FROM events LIMIT 1", "SELECT " + "intDiv(" * n + "user" + ",2)" * n + " FROM events LIMIT 1", "SELECT count() FROM events WHERE " + " OR ".join(["kind = 1"] * n), "SELECT count() FROM events WHERE kind IN (" + ",".join(map(str, range(n))) + ")"]
edge = ["", ";", "SELECT", b"\xff\xfe\x00", b"SELECT \xc3 FROM events", "x" * 65536, "SELECT count() FROM events LIMIT 18446744073709551615 OFFSET 18446744073709551615", "SELECT user FROM events LIMIT 0", "SELECT user FROM events ORDER BY user LIMIT 0",
    "SELECT user FROM events LIMIT 10 OFFSET 18446744073709551615", "SELECT user FROM events ORDER BY user OFFSET 18446744073709551615", "SELECT count() FROM events GROUP BY kind LIMIT 0", "SELECT intDiv(9223372036854775808 * 1, 0 - 1) FROM events LIMIT 1", "SELECT intDiv(ts, kind) FROM events", "SELECT quantileExact(2)(dur) FROM events", "SELECT quantileExact(-1)(dur) FROM events",
    "SELECT user * ts * ts FROM events ORDER BY 1 LIMIT 3", "SELECT uniqExact(user * ts) FROM events", "SELECT ts, count() FROM events GROUP BY ts ORDER BY ts", "SELECT ts, user, price FROM events", "SELECT user + 1, kind FROM events ORDER BY 2, 1 LIMIT 1000000"]
for n in (10, 100, 1000, 6000): edge += deep(n)
def one(seed):
    R = random.Random(seed); c = http.client.HTTPConnection("127.0.0.1", port, timeout=60); out = collections.Counter()
    for i in range(N // 8):
        if i < len(edge) and seed == 0: q = edge[i]
        elif R.random() < .1: q = R.choice(good)
        elif R.random() < .5:
            t = R.choice(good).split(" ")
            for _ in range(R.randrange(1, 4)):
                j = R.randrange(len(t)); t[j:j + R.randrange(0, 3)] = R.choices(toks, k=R.randrange(0, 3)) or [""]
                t = t or ["SELECT"]
            q = " ".join(t)
        elif R.random() < .5: b = bytearray(R.choice(good).encode()); b[R.randrange(len(b))] = R.randrange(256); q = bytes(b)
        else: q = "SELECT " + " ".join(R.choices(toks, k=R.randrange(1, 15)))
        try: st, body = ask(c, q)
        except Exception as e: return out, (q[:300], repr(e))
        out[st] += 1
        if st not in (200, 400, 413, 503): return out, (q[:300], f"status {st} {body[:200]}")
    return out, None
try:
    t0 = time.time()
    with ThreadPoolExecutor(8) as ex: res = list(ex.map(one, range(8)))
    total = sum((r[0] for r in res), collections.Counter()); bad = [r[1] for r in res if r[1]]
    for b in bad[:5]: print("FAILED", b)
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    alive = srv.poll() is None and ask(c, "SELECT count() FROM events") == (200, b"200000\n")
    print(f"{sum(total.values())} requests in {time.time() - t0:.0f}s: {dict(total)}; server {'still answers correctly' if alive else 'DOWN, exit ' + str(srv.poll()) + ' ' + open(D + '/log').read()[-600:]}")
finally:
    srv.terminate(); srv.wait(20)
sys.exit(bool(bad) or not alive)
