"""python3 -I bench/backup.py [SECONDS] [KILLS]: backups of a server at work, while clients insert rows with new texts, delete
users and merge. Each copy must have every row confirmed before it was begun and none sent after it was done, a deleted
user's rows all or not at all, and every text right. Then backups are killed halfway: what they leave must not open."""
import atexit, http.client, os, random, shutil, struct, subprocess, sys, threading, time
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SECONDS = float(sys.argv[1]) if len(sys.argv) > 1 else 15; KILLS = int(sys.argv[2]) if len(sys.argv) > 2 else 15
D, TO, PORT = ".data/backup", ".data/backup_copy", 18161; NOW = int(time.time() * 1000); DAY = 86400000
for d in (D, TO): shutil.rmtree(d, ignore_errors=True)
def run(*a): return subprocess.run(["out/engine", *a], capture_output=True, text=True)
def engine(*a): r = run(*a); assert r.returncode == 0, (a, r); return r.stdout
def text(s): return bytes([len(s)]) + s.encode()
def rows(user, n, t, name): return b"".join(struct.pack("<QIBBII", t + i, user, i % 8, 1, 5, 100) + text(name) for i in range(n))
def names(d): return {l.split("\t")[0]: int(l.split("\t")[1]) for l in engine("analytics", d, "report events by name").strip().split("\n")[1:]}
def files(d): return {f: open(f"{d}/{f}", "rb").read() for f in os.listdir(d)}
engine("create", D, "name"); KEY = engine("add-key", D, "me", "admin").strip()
s = subprocess.Popen(["out/server", "serve", D, str(PORT)], stderr=subprocess.PIPE, text=True); atexit.register(s.kill); assert "listening" in s.stderr.readline()
mine = threading.local(); lock = threading.Lock(); wrong = []; sent = confirmed = 0; there, leaving, gone = set(), set(), set(); slowest = [0.0]; stop = time.time() + SECONDS
def must(path, body=b""):
    if not hasattr(mine, "c"): mine.c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=120)
    mine.c.request("POST", path, body, {"Authorization": "Bearer " + KEY}); r = mine.c.getresponse(); t = r.read().decode(); assert r.status == 200, (path, r.status, t); return t
def guard(f):
    def go(n):
        try:
            while time.time() < stop and not wrong: f(n)
        except Exception as x: wrong.append(f"{f.__name__}: {type(x).__name__} {x}")
    return go
turn = [0] * 20
@guard
def crowd(n):
    global sent, confirmed
    turn[n] += 1; b = rows(5, 10000, NOW - turn[n] * 7000, f"crowd {n}") + rows(6, 1, NOW, f"new {n}.{turn[n]}")
    with lock: sent += 10001
    t = time.time(); must("/insert", b); slowest[0] = max(slowest[0], time.time() - t)
    with lock: confirmed += 10001
@guard
def people(n):
    turn[n] += 1; u = 1000 * n + turn[n]; name = f"p{u}."
    must("/insert", rows(u, 300, NOW - random.randrange(90) * DAY, name))
    with lock: there.add(name)
    time.sleep(random.random() * .3)
    with lock: leaving.add(name)
    assert must("/delete", f"user={u}".encode()) == "deleted 300\n"
    with lock: gone.add(name)
@guard
def merge(n): must("/merge"); time.sleep(.3)
crew = [threading.Thread(target=f, args=(n,)) for f, ns in ((crowd, range(4)), (people, range(10, 14)), (merge, [19])) for n in ns]
for t in crew: t.start()
made = 0; took = []
while time.time() < stop and not wrong:
    with lock: low, had, left = confirmed, set(there), set(gone)
    t = time.time(); out = engine("backup", D, TO); took.append(time.time() - t)
    assert os.stat(TO).st_mode & 0o777 == 0o700 and all(os.stat(f"{TO}/{f}").st_mode & 0o77 == 0 for f in os.listdir(TO) if f != "LOCK")
    with lock: high, began = sent, set(leaving)
    x = names(TO); total = x.pop("total"); assert out == f"{total} events copied to {TO}\n" and sum(x.values()) == total, out
    n = sum(c for k, c in x.items() if k[0] != "p"); assert low <= n <= high, (low, n, high)
    assert all(c == 1 for k, c in x.items() if k.startswith("new")) and sum(c for k, c in x.items() if k.startswith("crowd")) == 10000 * sum(k.startswith("new") for k in x)
    p = {k: c for k, c in x.items() if k[0] == "p"}; assert all(c == 300 for c in p.values()), p
    assert not left & set(p), "a deleted user is in a later backup"; assert had - began <= set(p), "a user is missing"
    assert engine("keys", TO) == "me\tadmin\n" and os.stat(TO + "/KEYS").st_mode & 0o777 == 0o600
    shutil.rmtree(TO); made += 1
for t in crew: t.join()
assert not wrong, wrong[:3]; assert made > 2
# A copy serves as the database it is, and can be copied back.
engine("backup", D, TO); want = engine("analytics", TO, "report events,users,revenue by name"); s.terminate(); s.stderr.read(); assert s.wait() == 0
assert engine("analytics", D, "report events,users,revenue by name") == want
shutil.rmtree(D); engine("backup", TO, D); assert engine("analytics", D, "report events,users,revenue by name") == want
before = files(D); assert run("backup", TO, D).returncode and files(D) == before, "it wrote over a database"
# A confirmed event that got damaged must not go missing without a word.
s = subprocess.Popen(["out/server", "serve", D, str(PORT)], stderr=subprocess.PIPE, text=True); atexit.register(s.kill); assert "listening" in s.stderr.readline()
must("/insert", rows(7, 100, NOW, "last")); s.kill(); s.wait(); before = files(D)
w = max((f for f in before if f.startswith("wal.")), key=lambda f: int(f[4:])); assert before[w]
b = bytearray(before[w]); b[-5] ^= 1; open(f"{D}/{w}", "wb").write(b); shutil.rmtree(TO); r = run("backup", D, TO)
assert r.returncode and "damaged" in r.stderr, r
assert run("add-key", TO, "x", "read").returncode and run("gen", TO, "1000").returncode, "a failed backup was written to"
open(f"{D}/{w}", "wb").write(before[w]); shutil.rmtree(TO); engine("backup", D, TO); want = engine("analytics", TO, "report events,users,revenue by name"); assert "last" in want
other = D.replace("backup", "BACKUP")
if os.path.exists(other): assert run("backup", D, other + "/wal.9").returncode and files(D) == before, "it went inside the original"
# Killed halfway.
rnd = random.Random(3); t = time.time(); shutil.rmtree(TO); engine("backup", D, TO); one = time.time() - t; whole = part = nothing = 0
for _ in range(KILLS):
    shutil.rmtree(TO, ignore_errors=True); p = subprocess.Popen(["out/engine", "backup", D, TO], stdout=subprocess.DEVNULL); time.sleep(rnd.uniform(0, one * 1.1)); p.kill(); p.wait()
    left = set(os.listdir(TO)) - {"LOCK"} if os.path.exists(TO) else set()
    if not left: nothing += 1; continue
    if "COPYING" not in left: whole += 1; assert engine("analytics", TO, "report events,users,revenue by name") == want
    else: part += 1; assert run("analytics", TO, "report events").returncode
    if "COPYING" in left:
        q = subprocess.run(["out/server", "serve", TO, str(PORT)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
        assert q.returncode and "cut short" in q.stderr and set(os.listdir(TO)) - {"LOCK"} == left, q
assert files(D) == before, "a backup changed the original"
for d in (D, TO): shutil.rmtree(d, ignore_errors=True)
print(f"{made} backups beside {confirmed:,} rows inserted and {len(gone)} users deleted, all right; the slowest took {max(took):.2f} s, the slowest insert {slowest[0]:.2f} s")
print(f"killed {KILLS} times: {whole} copies were whole, {part} were not and did not open, {nothing} had not begun")
