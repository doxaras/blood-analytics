"""python3 -I bench/crash_serve.py [ROUNDS]: kill -9 the server under load, over and over, with clients that retry.
Afterwards the database must hold every batch exactly once: nothing lost, nothing stored twice."""
import os, random, re, shutil, subprocess, sys, tempfile, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 200; W = 3; BIN = os.environ.get("SERVER", "out/server")
def worker(w):
    rnd = random.Random(w); d = tempfile.mkdtemp(prefix=f"crashs{w}-", dir=".data"); port = 18200 + w; size = 500; batches = 1000000; kills = dup = mid = 0
    # Clients keep going across restarts. Each stage has a fixed number of batches, so that it ends.
    first = 0; retries = 0
    def up(): return subprocess.Popen([BIN, "serve", d, str(port)], stderr=subprocess.DEVNULL)
    def stats():
        try: return dict((k, int(v)) for k, v in (l.split() for l in urllib.request.urlopen(f"http://127.0.0.1:{port}/stats", timeout=5).read().decode().splitlines()))
        except OSError: return {}
    s = up()
    while kills < rounds // W:
        n = 6000; c = subprocess.Popen(["out/server", "load", str(port), "/insert", "32", str(size), str(first), str(n)], stdout=subprocess.PIPE, text=True)
        while c.poll() is None:
            time.sleep(rnd.uniform(0.01, 0.25))
            if s.poll() is not None: return kills, retries, dup, first * size, mid, f"{d}: server stopped by itself: {s.returncode}"
            if c.poll() is None and kills < rounds // W: dup += stats().get("duplicates", 0); s.kill(); s.wait(); kills += 1; mid += len([f for f in os.listdir(d) if f.startswith("wal.")]) > 1; s = up()
        m = dict(zip(*[iter(c.stdout.read().split())] * 2)); first += n; retries += int(m["retries"])
        if int(m["confirmed"]) != n: return kills, retries, dup, first * size, mid, f"{d}: {m}"
    s.terminate(); s.wait()
    v = subprocess.run(["out/server", "check", d, str(first * size)], capture_output=True, text=True)
    if v.returncode: return kills, retries, dup, first * size, mid, f"{d}: {v.stderr.strip()}"
    shutil.rmtree(d); return kills, retries, dup, first * size, mid, None
with ThreadPoolExecutor(W) as e: res = list(e.map(worker, range(W)))
print("kills %d, client retries %d, retried batches recognised (at least) %d, rows %d, kills with a seal unfinished %d" % tuple(sum(r[i] for r in res) for i in range(5)))
bad = [r[5] for r in res if r[5]]; print("\n".join(bad) or "every batch stored exactly once"); sys.exit(bool(bad))
