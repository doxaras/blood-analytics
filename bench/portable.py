"""python3 -I bench/portable.py [USERS] [DAYS] [RUNS] NAME=DIR NAME=DIR...: compares builds of the programs, such as
native=out download=out/release/blood-analytics-0.1.0. All servers have the same made-up events and take turns with each question. Every
answer must be the same. Prints median ms, and how long each takes compared with the first."""
import atexit, http.client, os, random, shutil, statistics as st, subprocess, sys, tempfile, time
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
builds = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a); users, days, runs = ([a for a in sys.argv[1:] if "=" not in a] + ["2000000", "90", "9"][len(sys.argv) - 1 - len(builds):])[:3]
Q = [("/analytics", q) for q in ("report users,sessions,buyers,revenue,conversion,aov by month", "funnel view>cart>checkout>purchase within=1d", "funnel view>cart>purchase where spent >= 20000",
     "retention period=week periods=6 first=signup", "sessions", "paths top=8", "rfm", "segment did cart >= 2 in 30d and not did purchase in 30d", "report users,revenue by platform")] + [
     ("/query", "SELECT count(), sum(price), avg(dur) FROM events"), ("/query", "SELECT country, count() AS n, sum(price) FROM events WHERE dur > 100 GROUP BY country ORDER BY n DESC LIMIT 10"),
     ("/query", "SELECT user, count() AS n FROM events GROUP BY user ORDER BY n DESC, user LIMIT 10")]
os.makedirs(".data", exist_ok=True); top = tempfile.mkdtemp(prefix="portable-", dir=".data"); atexit.register(shutil.rmtree, top, True); ports = {}
for name, d in builds.items():
    subprocess.run([d + "/engine", "story", f"{top}/{name}", users, days, "mobile"], check=True, stdout=subprocess.DEVNULL)
    files = {f: open(f"{top}/{name}/{f}", "rb").read() for f in ("MANIFEST", "data.pak", "index.pak", "dict.pak")}
    if ports: assert files == first, f"{name} writes other files"
    else: first = files
    log = open(f"{top}/{name}.log", "w"); s = subprocess.Popen([d + "/server", "serve", f"{top}/{name}", "0"], stderr=log); atexit.register(s.wait); atexit.register(s.kill)
    while "listening" not in (t := open(log.name).read()): assert s.poll() is None, t; time.sleep(.05)
    ports[name] = http.client.HTTPConnection("127.0.0.1", int(t.split("listening on ")[1].split(",")[0].split(":")[1]), timeout=300); print(t.split(",")[0]) if len(ports) == 1 else 0
del files, first
def ask(name, q): c = ports[name]; t = time.perf_counter(); c.request("POST", q[0], q[1]); r = c.getresponse(); b = r.read(); assert r.status == 200, b; return (time.perf_counter() - t) * 1000, b
names = list(builds); sums = {n: [] for n in names}; print(f"{'median ms':64}" + "".join(f"{n:>12}" for n in names))
for q in Q:
    want = ask(names[0], q)[1]; ms = {n: [] for n in names}
    for n in names: assert ask(n, q)[1] == want, (n, q)
    for _ in range(int(runs)):
        for n in random.sample(names, len(names)): t, b = ask(n, q); assert b == want, (n, q); ms[n].append(t)
    m = {n: st.median(ms[n]) for n in names}; [sums[n].append(m[n] / m[names[0]]) for n in names]; print(f"{q[1][:62]:64}" + "".join(f"{m[n]:12.1f}" for n in names))
print(f"{'time compared with ' + names[0] + ', geometric mean (worst)':64}" + "".join(f"{f'{st.geometric_mean(sums[n]):.2f} ({max(sums[n]):.2f})':>12}" for n in names))
