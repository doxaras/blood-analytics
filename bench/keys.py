"""python3 -I bench/keys.py: access keys and the time limit, over HTTP: every address with every kind of key, keys made and
taken away while the server runs, a big body without a key, and queries that are stopped."""
import http.client, os, random, shutil, stat, socket, struct, subprocess, sys, threading, time
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D = ".data/keys"; PORT = 18141; shutil.rmtree(D, ignore_errors=True)
def engine(*a, ok=True):
    r = subprocess.run(["out/engine", *a], capture_output=True, text=True); assert (r.returncode == 0) == ok, (a, r); return r.stdout.strip()
def ask(path, body=b"", key=None, raw=None):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=60); h = {"Authorization": raw or f"Bearer {key}"} if key or raw else {}
    c.request("GET" if path in ("/stats", "/q/1") else "POST", path, body, h); r = c.getresponse(); return r.status, r.read().decode()
def serve(*more):
    s = subprocess.Popen(["out/server", "serve", D, str(PORT), *more], stderr=subprocess.PIPE, text=True, env=dict(os.environ, BLOOD_THREADS="1")); s.first = s.stderr.readline(); return s
def stop(s): s.terminate(); s.stderr.read(); assert s.wait() == 0, s.returncode
ROW = struct.pack("<QIBBII", int(time.time() * 1000), 7, 0, 0, 0, 100)
READS = [("/stats", b""), ("/q/1", b""), ("/query", b"SELECT count() FROM events"), ("/analytics", b"report events")]
engine("story", D, "300000", "90")
s = serve()
try:
    assert "open to every program" in s.first, s.first
    for p, b in READS: assert ask(p, b)[0] == 200
    def send(head, body=b""):
        c = socket.create_connection(("127.0.0.1", PORT), timeout=10); c.sendall(head.encode("utf-8", "surrogateescape") + f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body); got = b""
        while (x := c.recv(65536)): got += x
        c.close(); return int(got[9:12])
    # Web pages can't use a database without keys, whatever they send along.
    for h in ("Host: evil.example\r\n", "Host: localhost\r\nOrigin: http://evil.example\r\n", "Host: evil.example\r\nAuthorization: Bearer x\r\n"):
        assert send("POST /insert HTTP/1.1\r\n" + h, ROW) == 421, h
    def odd(keyed):
        """Headers that are no good must be refused, not stop the server."""
        R = random.Random(5); bits = ["Bearer", "bearer ", " ", "é", "😀", "\udcff", "\udcc3", "ba_", "0" * 64, "\t", ",", "=", "Basic"]
        for v in ["Beareré", "Beareréabc", "Bearer é", "é", "Bearer"] + ["".join(R.choices(bits, k=R.randrange(1, 6))) for _ in range(400)]:
            for name in ("Authorization", "Origin", "Idempotency-Key"): assert send(f"GET /stats HTTP/1.1\r\nHost: localhost\r\n{name}: {v}\r\n") in ((401, 400) if keyed else (200, 400, 421)), (name, v)
        for path in ("/insert?properties=é", "/insert?properties=%C3", "/q/é", "/q/%FF", "/é"): assert send(f"POST {path} HTTP/1.1\r\nHost: localhost\r\n") in (400, 401, 404, 405), path
    odd(False)
    R = random.Random(6); words = ["report", "events", "funnel", "view>cart", "by", "platform", "where", "did", "é", "😀", "last=", "7d", "é=1", "\"", "'", ">", "=", "within=1é", "period=", "retention", "segment", "99999999999999999999", "country=", "top=é", "\x00"]
    for _ in range(3000): assert ask("/analytics", " ".join(R.choices(words, k=R.randrange(1, 7))).encode())[0] in (200, 400)
    # As much as an answer may have, and more.
    assert len(ask("/query", b"SELECT ts, user, price, dur FROM events LIMIT 900000")[1].split("\n")) == 900001
    wide = b"SELECT " + b", ".join([b"ts"] * 8) + b" FROM events LIMIT 900000"; assert ask("/query", wide)[0] == 400 and "fewer rows" in ask("/query", wide)[1]
    keys = {r: engine("add-key", D, r + "-key", r) for r in ("read", "write", "admin")}; time.sleep(1.1)
    for p, b in READS + [("/insert", ROW)]:
        need = "write" if p == "/insert" else "read"
        for r, k in keys.items(): assert ask(p, b, k)[0] == (200 if r in (need, "admin") else 403), (p, r)
        for bad in (None, "x", keys[need][:-1], keys[need] + "0", "ba_" + "0" * 64): assert ask(p, b, bad)[0] == 401, (p, bad)
        for raw in (keys[need], "Basic " + keys[need], "Bearer"): assert ask(p, b, raw=raw)[0] == 401, (p, raw)
    odd(True); assert stat.S_IMODE(os.stat(D + "/KEYS").st_mode) == 0o600
    # Several at once wait for each other.
    many = [subprocess.Popen(["out/engine", "add-key", D, f"k{i}", "read"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for i in range(20)]
    assert [p.wait() for p in many] == [0] * 20 and len(engine("keys", D).split("\n")) == 23
    for i in range(20): engine("remove-key", D, f"k{i}")
    os.makedirs(D + "/no", exist_ok=True); engine("add-key", D + "/no", "x", "read", ok=False)
    assert ask("/stats")[1].startswith("a valid key") and keys["read"] not in open(D + "/KEYS").read()
    # Without a key, the answer comes before the body does.
    c = socket.create_connection(("127.0.0.1", PORT), timeout=10); c.sendall(b"POST /insert HTTP/1.1\r\nHost: x\r\nContent-Length: 8000000\r\n\r\n")
    assert b" 401 " in c.recv(1000); c.close()
    # A key that goes stops working, also on a connection that is open already.
    c = http.client.HTTPConnection("127.0.0.1", PORT); c.request("GET", "/stats", headers={"Authorization": "Bearer " + keys["read"]}); r = c.getresponse(); r.read(); assert r.status == 200
    engine("remove-key", D, "read-key"); time.sleep(1.1)
    c.request("GET", "/stats", headers={"Authorization": "Bearer " + keys["read"]}); r = c.getresponse(); r.read(); assert r.status == 401
    engine("remove-key", D, "write-key"); engine("remove-key", D, "nobody", ok=False); assert engine("keys", D) == "admin-key\tadmin"
    os.rename(D + "/KEYS", D + "/gone"); time.sleep(1.1); assert ask("/stats", key=keys["admin"])[0] == 401; os.rename(D + "/gone", D + "/KEYS"); time.sleep(1.1)
    assert ask("/stats", key=keys["admin"])[0] == 200
finally: stop(s)
admin = keys["admin"]
# Other machines may only come in if they need a key.
shutil.move(D + "/KEYS", D + "/away")
for o in (["--listen", "0.0.0.0"], ["--need-keys"]):
    r = subprocess.run(["out/server", "serve", D, str(PORT), *o], capture_output=True, text=True, timeout=20); assert r.returncode == 3 and "has no keys" in r.stderr, r
shutil.move(D + "/away", D + "/KEYS")
s = serve("--listen", "0.0.0.0", "--need-keys", "--max-seconds", "1")
try:
    assert "with keys" in s.first, s.first
    # Too heavy for one core in a second, above all when several run. Whoever is done in time must be right.
    heavy = b"SELECT " + b", ".join(b"quantileExact(0.%d)(ts * %d + user)" % (i, i) for i in range(1, 8)) + b" FROM events"
    got = []
    def go():
        for _ in range(2): t = time.time(); got.append((*ask("/query", heavy, admin), time.time() - t))
    ts = [threading.Thread(target=go) for _ in range(2)]; [t.start() for t in ts]; [t.join() for t in ts]
    assert any(x[0] == 504 for x in got), got
    done = {x[1] for x in got if x[0] == 200}; late = [x for x in got if x[0] == 504]
    assert {x[0] for x in got} <= {200, 503, 504}, {x[:2] for x in got}; assert len(done) <= 1, done
    assert ask("/query", b"SELECT count() FROM events", admin) == (200, ask("/stats", key=admin)[1].split()[1] + "\n")
    print(f"keys: all right. Of {len(got)} heavy queries with 1 s each, {len(late)} were stopped" + f", the slowest after {max(x[2] for x in late):.1f} s with its wait")
finally: stop(s)
