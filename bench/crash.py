"""python3 -I bench/crash.py [ROUNDS]: kill -9 the ingesting process at random moments and check what survives.
Four databases at once. Each keeps growing across its crashes, and recovery itself is killed now and then too."""
import os, random, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 400
def worker(w):
    rnd = random.Random(w); d = tempfile.mkdtemp(prefix=f"crash{w}-", dir=".data"); s = dict(kills=0, recovery_kills=0, extra=0, mid_seal=0, rows=0)
    acked = 0
    for r in range(rounds // 4):
        p = subprocess.Popen(["out/engine", "ingest", d, str(rnd.choice([50, 1000, 5000])), "1000000000", "20000"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(rnd.uniform(0.002, 0.08)); alive = p.poll() is None; p.kill(); out, err = p.communicate()
        if not alive: return s, f"{d} round {r}: ingest stopped by itself: {err.decode()}"
        s["kills"] += 1
        acks = [int(l.split()[1]) for l in out.decode().split("\n")[:-1]]
        acked = max([acked] + acks)
        s["mid_seal"] += len([f for f in os.listdir(d) if f.startswith("wal.")]) > 1 or os.path.exists(d + "/MANIFEST.next")
        if rnd.random() < 0.3:
            v = subprocess.Popen(["out/engine", "verify", d], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(rnd.uniform(0.001, 0.02)); v.kill(); v.wait(); s["recovery_kills"] += 1
        v = subprocess.run(["out/engine", "verify", d], capture_output=True, text=True)
        n = int(v.stdout.split()[1]) if v.returncode == 0 else -1
        if n < acked or n > acked + 5000: return s, f"{d} round {r}: acknowledged {acked}, recovered {n} {v.stderr}"
        s["extra"] += n > acked; acked = n; s["rows"] = n
    shutil.rmtree(d); return s, None
with ThreadPoolExecutor(4) as e: res = list(e.map(worker, range(4)))
print({k: sum(s[k] for s, _ in res) for k in res[0][0]})
bad = [b for _, b in res if b]; print("\n".join(bad) or "no acknowledged row lost, every row correct"); sys.exit(bool(bad))
