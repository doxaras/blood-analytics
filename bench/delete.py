"""python3 -I bench/delete.py [SECONDS] [KILLS]: deleting over HTTP. First who may do it. Then users are deleted while others
insert and ask: an answer has all rows of a user or none, and none once the deletion was confirmed. Then the server is
killed while it deletes: afterwards all of a user's rows are there or none, and no file holds their text any more."""
import atexit, http.client, resource, socket, os, random, shutil, struct, subprocess, sys, threading, time
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SECONDS = float(sys.argv[1]) if len(sys.argv) > 1 else 15; KILLS = int(sys.argv[2]) if len(sys.argv) > 2 else 15
D, PORT = ".data/delete", 18151; DAY = 86400000; NOW = int(time.time() * 1000); shutil.rmtree(D, ignore_errors=True)
def engine(*a, ok=True):
    r = subprocess.run(["out/engine", *a], capture_output=True, text=True); assert (r.returncode == 0) == ok, (a, r); return (r.stdout + r.stderr).strip()
def serve():
    s = subprocess.Popen(["out/server", "serve", D, str(PORT)], stderr=subprocess.PIPE, text=True); atexit.register(s.kill); assert "listening" in (x := s.stderr.readline()), x; return s
def stop(s): s.terminate(); e = s.stderr.read(); assert s.wait() == 0, e
resource.setrlimit(resource.RLIMIT_NOFILE, (min(4096, resource.getrlimit(resource.RLIMIT_NOFILE)[1]), resource.getrlimit(resource.RLIMIT_NOFILE)[1]))
key = None; mine = threading.local()   # `c`: a connection that the thread keeps
def ask(path, body=b"", k=None, **h):
    c, k = getattr(mine, "c", None) or http.client.HTTPConnection("127.0.0.1", PORT, timeout=120), k or key
    if k: h["Authorization"] = "Bearer " + k
    c.request("GET" if path == "/stats" else "POST", path, body, {a.replace("_", "-"): b for a, b in h.items()}); r = c.getresponse(); return r.status, r.read().decode()
def must(*a, **h): s, t = ask(*a, **h); assert s == 200, (a[:2], s, t); return t
def text(s): return bytes([len(s)]) + s.encode()
def rows(user, n, t, name): return b"".join(struct.pack("<QIBBII", t + i * 977, user, i % 8, 1, 5, 100) + text(name) for i in range(n))
def names(): return {l.split("\t")[0]: int(l.split("\t")[1]) for l in must("/analytics", b"report events by name").strip().split("\n")[1:]}
def traces(name): return [f for f in os.listdir(D) if os.path.isfile(f"{D}/{f}") and name.encode() in open(f"{D}/{f}", "rb").read()]
engine("create", D, "name"); s = serve()
try:
    for u in range(4): must("/insert", rows(u, 1000, NOW - u * 100 * DAY - DAY, f"user-{u}-"), Idempotency_Key=f"first {u}")
    # Without an admin key nobody can, not even if the database is open otherwise.
    for p, b in (("/delete", b"user=1"), ("/merge", b"")): assert ask(p, b)[0] == 403, p
    k = {r: engine("add-key", D, r, r).split("\n")[0] for r in ("read", "write", "admin")}; time.sleep(1.2)
    for p, b in (("/delete", b"user=1"), ("/merge", b"")):
        for r in ("read", "write"): assert ask(p, b, k[r])[0] == 403, (p, r)
        assert ask(p, b)[0] == 401
    key = k["admin"]
    for bad in (b"", b"user=", b"user=x", b"user=1 2", b"before=yesterday", b"older=0d", b"everything", b"\xff", "user=é".encode()): assert ask("/delete", bad)[0] == 400, bad
    assert must("/stats").startswith("rows 4000\n")
    assert must("/delete", b"user=1,77") == "deleted 1000\n" and must("/delete", b"user=1") == "deleted 0\n" and must("/merge") == "deleted 0\n"
    assert names() == {"user-0-": 1000, "user-2-": 1000, "user-3-": 1000, "total": 3000} and not traces("user-1-") and traces("user-2-")
    assert must("/stats").startswith("rows 3000\n")
    # A late retry doesn't bring them back, new events do count.
    assert must("/insert", rows(1, 1000, NOW, "user-1-"), Idempotency_Key="first 1") == "duplicate\n"
    must("/insert", rows(1, 10, NOW, "user-1-")); assert names()["user-1-"] == 10
    assert must("/delete", b"older=250d") == "deleted 1000\n" and names() == {"user-0-": 1000, "user-1-": 10, "user-2-": 1000, "total": 2010}
    day = time.strftime("%Y-%m-%d", time.gmtime((NOW - 50 * DAY) / 1000)); assert must("/delete", b"before=" + day.encode()) == "deleted 1000\n" and set(names()) == {"user-0-", "user-1-", "total"}
    # Texts that no question has looked at yet when rows are deleted, and a log that is being packed right then.
    must("/insert", rows(8, 5, NOW, "a") + rows(9, 5, NOW, "b")); assert must("/delete", b"user=8") == "deleted 5\n"; must("/insert", rows(8, 5, NOW, "c") + rows(8, 6, NOW, "a"))
    assert names() == {"user-0-": 1000, "user-1-": 10, "b": 5, "c": 5, "a": 6, "total": 1026}
    big = rows(7, 1, NOW, "d") * 300000
    for i in range(4): must("/insert", big)
    must("/insert", rows(8, 1, NOW, "e")); assert must("/delete", b"user=7") == "deleted 1200000\n" and must("/delete", b"user=8,9") == "deleted 17\n"
    assert names() == {"user-0-": 1000, "user-1-": 10, "total": 1010}
finally: stop(s)
assert engine("delete", D, "user=0") == "deleted 1000" and engine("merge", D) == "deleted 0"; engine("delete", D, "user=zero", ok=False); engine("delete", ".data/nothing", "user=1", ok=False)

# Users who are inserted in pieces among many others' rows, then deleted, while everybody asks.
R, PIECES = 300, 4; lock = threading.Lock(); ready, gone, wrong, done, other, longest = {}, set(), [], {"deleted": 0, "asked": 0}, [0, 0], [0.0]; stop_at = [0.0]; s = serve()
def guard(f):
    def run(n):
        mine.c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=120)
        try: f(n)
        except Exception as x: wrong.append(f"{f.__name__}: {type(x).__name__} {x}")
    return run
@guard
def fill(n):
    i = 0
    while time.time() < stop_at[0] and not wrong:
        b = rows(5, 20000, NOW - i * 5000, f"crowd {n}"); other[0] += 20000; t = time.time(); must("/insert", b); longest[0] = max(longest[0], time.time() - t); other[1] += 20000; i += 1; time.sleep(.01)
@guard
def people(n):
    i = 0
    while time.time() < stop_at[0] and not wrong:
        u = 1000 + n * 100000 + i; i += 1; name = f"p{u}."
        for j in range(PIECES): must("/insert", rows(u, R // PIECES, NOW - random.randrange(90) * DAY, name))
        with lock: ready[name] = u
        time.sleep(random.random() * .2)
        assert (t := must("/delete", f"user={u}".encode())) == f"deleted {R}\n", (name, t)
        with lock: gone.add(name); done["deleted"] += 1
@guard
def look(n):
    while time.time() < stop_at[0] and not wrong:
        with lock: before, there = set(gone), set(ready)
        low = other[1]; x = names(); high = other[0]; total = x.pop("total"); assert sum(x.values()) == total
        for name, c in x.items():
            if name[0] == "p": assert name not in before, f"{name} is back"; assert c == R or c < R and c % (R // PIECES) == 0 and name not in there, (name, c)
        crowd = sum(c for name, c in x.items() if name.startswith("crowd")); assert low <= crowd <= high, (low, crowd, high)
        q = int(must("/query", b"SELECT count() FROM events WHERE user = 5")); assert q >= crowd; done["asked"] += 2
crew = [threading.Thread(target=f, args=(n,)) for f, k in ((fill, 3), (people, 6), (look, 10)) for n in range(k)]
try:
    stop_at[0] = time.time() + SECONDS
    for t in crew: t.start()
    for t in crew: t.join()
    assert not wrong, wrong[:3]
    left = names(); assert set(left) == {"user-1-", "crowd 0", "crowd 1", "crowd 2", "total"} and left["total"] == 10 + other[1], left
    assert not [f for n in list(gone)[:50] for f in traces(n)]
finally: stop(s)
assert engine("analytics", D, "report events").split("\n")[-1] == f"total\t{10 + other[1]}"

# However many inserts wait behind a deletion, questions are answered; and stopping the server waits for both.
s = serve(); codes = []; stop_at[0] = time.time() + 5
@guard
def press(n):
    while time.time() < stop_at[0]: codes.append(ask("/insert", rows(899, 1, NOW, "k"))[0])
@guard
def merge(n):
    while time.time() < stop_at[0]: must("/merge")
@guard
def still(n):
    while time.time() < stop_at[0]: must("/query", b"SELECT count() FROM events"); must("/stats"); done["asked"] += 2; time.sleep(.01)
crew = [threading.Thread(target=f, args=(n,)) for f, k in ((press, 500), (merge, 1), (still, 4)) for n in range(k)]
for t in crew: t.start()
for t in crew: t.join()
assert not wrong, wrong[:3]
assert set(codes) <= {200, 503} and 200 in codes, set(codes); assert must("/delete", b"user=899") == f"deleted {codes.count(200)}\n"
# Many large bodies that are complete at the same moment: reading them takes all threads, but nobody else is turned away.
big = rows(899, 1, NOW, "k") * 60000 + rows(899, 1, NOW + 9 * DAY, "k"); socks = []     # the last row makes it invalid
for _ in range(400):
    c = socket.create_connection(("127.0.0.1", PORT), timeout=60); socks.append(c)
    c.sendall(f"POST /insert HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer {key}\r\nContent-Length: {len(big)}\r\n\r\n".encode() + big[:-1])
stop_at[0] = time.time() + 2; crew = [threading.Thread(target=still, args=(n,)) for n in range(8)]
for t in crew: t.start()
for c in socks: c.sendall(big[-1:])
for t in crew: t.join()
got = [int(c.recv(1000)[9:12]) for c in socks]; [c.close() for c in socks]
assert not wrong, wrong[:3]
assert set(got) <= {400, 503} and 400 in got, set(got)
late = []; t = threading.Thread(target=lambda: late.append(ask("/merge"))); t.start(); time.sleep(.02); stop(s); t.join(); assert late == [(200, "deleted 0\n")], late

# Killed at any moment: all or nothing, and once it is gone, no trace.
rnd = random.Random(4); all_there = none = half = 0; total = left["total"]; s = serve()
try:
    must("/insert", rows(899, 500, NOW, "k")); t = time.time(); must("/delete", b"user=899"); took = time.time() - t
    for r in range(KILLS):
        name = f"k{r}."; must("/insert", rows(900 + r, 500, NOW - DAY, name)); answer = []
        def go():
            try: answer.append(ask("/delete", f"user={900 + r}".encode()))
            except (OSError, http.client.HTTPException): pass
        t = threading.Thread(target=go); t.start(); time.sleep(rnd.uniform(0, took * 1.6)); s.kill(); s.wait(); s.stderr.close(); t.join()
        half += len([f for f in os.listdir(D) if f.startswith("data.")]) > 1; s = serve(); x = names()
        assert len([f for f in os.listdir(D) if f.startswith("data.")]) == 1
        if name in x: assert x[name] == 500 and not answer, (x, answer); all_there += 1; assert must("/delete", f"user={900 + r}".encode()) == "deleted 500\n"
        else: none += 1
        x = names(); assert x["total"] == total and name not in x and not traces(name), x
finally: stop(s)
shutil.rmtree(D)
print(f"{done['deleted']} users deleted beside {other[1]:,} rows inserted and {done['asked']} questions, all right; the slowest insert took {longest[0]:.2f} s")
print(f"killed {KILLS} times while deleting from {total:,} rows, {half} of them with both copies on disk: {none} times the events were gone, {all_there} times all there")
