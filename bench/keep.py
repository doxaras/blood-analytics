"""python3 -I bench/keep.py: events that are older than the database keeps them, over HTTP. They go within seconds once the
time is set or changed and when the server starts, others insert and ask meanwhile, and the server is killed while it
deletes. No other event may go, and no file may hold the text of one that did."""
import atexit, fcntl, http.client, os, random, shutil, struct, subprocess, threading, time
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D, TO, PORT, DAY = ".data/keep", ".data/keep_copy", 18171, 86400000
left = 86400 - time.time() % 86400
if left < 90: time.sleep(left + 1)   # a new day (UTC) in between would change what goes
NOW = int(time.time() * 1000); TODAY = NOW // DAY * DAY
for d in (D, TO): shutil.rmtree(d, ignore_errors=True)
def run(*a): return subprocess.run(["out/engine", *a], capture_output=True, text=True)
def engine(*a): r = run(*a); assert r.returncode == 0, (a, r); return r.stdout.strip()
def serve(d=D):
    s = subprocess.Popen(["out/server", "serve", d, str(PORT)], stderr=open(".data/keep.log", "w"), text=True); atexit.register(s.kill)
    for _ in range(200):
        if "listening" in open(".data/keep.log").read(): return s
        assert s.poll() is None, open(".data/keep.log").read(); time.sleep(.05)
    raise AssertionError("no start")
def stop(s): s.terminate(); assert s.wait(90) == 0, open(".data/keep.log").read()
def ask(path, body): c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=60); c.request("POST", path, body); r = c.getresponse(); t = r.read().decode(); assert r.status == 200, (r.status, t); return t
def rows(n, t, name): return b"".join(struct.pack("<QIBBII", t, 7, i % 8, 1, 5, 100) + bytes([len(name)]) + name.encode() for i in range(n))
def names(): return {l.split("\t")[0]: int(l.split("\t")[1]) for l in ask("/analytics", b"report events by name").strip().split("\n")[1:-1]}
def becomes(want, seconds=10):
    end = time.time() + seconds
    while (x := names()) != want: assert time.time() < end, (x, want); time.sleep(.1)
def traces(name, d=D): return [f for f in os.listdir(d) if name.encode() in open(f"{d}/{f}", "rb").read()]
engine("create", D, "name"); assert engine("keep", D) == "forever"; s = serve()
ages = {"today.": NOW, "edge.": TODAY - 10 * DAY, "past.": TODAY - 10 * DAY - 1, "old.": TODAY - 400 * DAY}
ask("/insert", b"".join(rows(100, t, n) for n, t in ages.items())); time.sleep(1.5); assert len(names()) == 4
for bad in ("0d", "x", "10", "-1d"): assert run("keep", D, bad).returncode
t = time.time(); engine("keep", D, "395d"); becomes({"today.": 100, "edge.": 100, "past.": 100}); took = time.time() - t; assert engine("keep", D) == "395d" and not traces("old.") and traces("past.")
engine("keep", D, "10d"); becomes({"today.": 100, "edge.": 100}); assert not traces("past.")
# Late ones wait for the next day or start.
ask("/insert", rows(5, TODAY - 50 * DAY, "late.")); time.sleep(1.5); assert names()["late."] == 5
stop(s); s = serve(); becomes({"today.": 100, "edge.": 100}); assert not traces("late.")
# A damaged setting deletes nothing, and one may set it again.
good = open(D + "/KEEP", "rb").read(); open(D + "/KEEP", "wb").write(good.replace(b"10", b"01")); time.sleep(1.5); assert len(names()) == 2 and "damaged" in open(".data/keep.log").read(), open(".data/keep.log").read()
assert run("backup", D, TO).returncode; shutil.rmtree(TO, ignore_errors=True)
engine("keep", D, "forever"); ask("/insert", rows(5, TODAY - 50 * DAY, "late.")); time.sleep(1.5); assert names()["late."] == 5
# A copy keeps them no longer than the original.
engine("keep", D, "30d"); becomes({"today.": 100, "edge.": 100}); ask("/insert", rows(5, TODAY - 50 * DAY, "late.")); engine("backup", D, TO); stop(s); assert traces("late.", TO)
s = serve(TO); becomes({"today.": 100, "edge.": 100}); stop(s); assert not traces("late.", TO)
# Once `keep` returns, nothing goes by the old number any more, however many deletions wait before this one.
shutil.rmtree(D); engine("create", D, "name"); key = engine("add-key", D, "me", "admin"); s = serve(); undone = 0
def must(path, b=b""): c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=60); c.request("POST", path, b, {"Authorization": "Bearer " + key}); r = c.getresponse(); t = r.read().decode(); assert r.status == 200, (r.status, t); return t
def old(): return sum(int(l.split("\t")[1]) for l in must("/analytics", b"report events by name").split("\n")[1:] if l.startswith("old."))
for i in range(12): must("/insert", rows(200000, NOW, "new."))
for turn in range(6):
    if not old(): must("/insert", rows(10, TODAY - 50 * DAY, "old."))
    waiting = [threading.Thread(target=must, args=("/merge",)) for _ in range(6)]
    for t in waiting: t.start()
    engine("keep", D, "10d"); time.sleep(.2 + turn * .2); engine("keep", D, "forever"); had = old()
    for t in waiting: t.join()
    time.sleep(1.3); assert old() == had, "deleted by a setting that was gone"; undone += had > 0
assert undone, "no deletion was ever waiting"; engine("keep", D, "10d"); end = time.time() + 10
while old(): assert time.time() < end; time.sleep(.1)
# A program that is paused while it changes a setting holds up neither inserts nor the end, only the deleting.
must("/insert", rows(10, TODAY - 8 * DAY, "old.")); shutil.rmtree(TO, ignore_errors=True); engine("backup", D, TO); engine("keep", TO, "7d")
held = open(D + "/KEYS.LOCK", "a"); fcntl.flock(held, fcntl.LOCK_EX)
shutil.copy(TO + "/KEEP", D + "/KEEP"); time.sleep(2.5); t = time.time(); must("/insert", rows(10, NOW, "new.")); assert time.time() - t < 2 and old() == 10
assert os.stat(D + "/KEYS.LOCK").st_mode & 0o777 == os.stat(D + "/LOCK").st_mode & 0o777 == 0o600
time.sleep(11); assert open(".data/keep.log").read().count("another program holds") == 1
t = time.time(); stop(s); assert time.time() - t < 5; s = serve(); must("/insert", rows(10, NOW, "new.")); time.sleep(1.5); assert old() == 10
held.close(); end = time.time() + 10
while old(): assert time.time() < end; time.sleep(.1)
stop(s)
# Beside clients, while the setting changes, and the server is killed in the middle of it.
shutil.rmtree(D); engine("create", D, "name"); rnd = random.Random(1); confirmed = 0; kills = 0
for turn in range(12):
    s = serve(); stop_at = time.time() + rnd.uniform(.8, 2.2); lock = threading.Lock(); sent = [0]; ok = [0]; wrong = []
    def crowd(n):
        try:
            while time.time() < stop_at:
                b = rows(2000, NOW, "new.") + rows(2000, TODAY - rnd.randrange(50, 90) * DAY, f"gone{turn}.{n}.")
                with lock: sent[0] += 2000
                ask("/insert", b)
                with lock: ok[0] += 2000
        except (OSError, http.client.HTTPException): pass
        except Exception as x: wrong.append(x)
    crew = [threading.Thread(target=crowd, args=(n,)) for n in range(6)]
    for t in crew: t.start()
    while time.time() < stop_at: engine("keep", D, f"{rnd.randrange(3, 45)}d"); time.sleep(rnd.random() * .3)
    if turn % 3: s.kill(); s.wait(); kills += 1
    for t in crew: t.join()
    if not turn % 3: stop(s)
    assert not wrong, wrong[:2]
    s = serve(); engine("keep", D, "46d"); engine("keep", D, "45d"); end = time.time() + 15
    while set(x := names()) != {"new."}: assert time.time() < end, x; time.sleep(.1)
    assert confirmed + ok[0] <= x["new."] <= confirmed + sent[0], (confirmed, ok, x, sent); confirmed = x["new."]
    assert not traces("gone"); stop(s)
for d in (D, TO): shutil.rmtree(d)
print(f"a change stopped {undone} of 6 deletions that waited")
print(f"old events went {took:.1f} s after the time was set; {confirmed:,} newer ones stayed through {kills} kills and {12 - kills} stops")
