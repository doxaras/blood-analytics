"""python3 -I bench/crash_props.py [KILLS]: kill -9 a server under load whose events have properties, with clients that
retry and keep inventing new texts. Afterwards every batch must be there exactly once, each event with its own texts."""
import http.client, json, os, random, shutil, struct, subprocess, sys, threading, time
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KILLS = int(sys.argv[1]) if len(sys.argv) > 1 else 40
D, PORT, CLIENTS, ROWS = ".data/crash_props", 18210, 8, 400
shutil.rmtree(D, ignore_errors=True)
subprocess.run(["out/engine", "create", D, "platform", "version", "batch"], check=True)
def start(): return subprocess.Popen(["out/server", "serve", D, str(PORT)], stderr=subprocess.DEVNULL)
def text(s): b = s.encode(); return bytes([len(b)]) + b
def body(client, k):
    """Each batch names itself in a text that nobody else uses. Users are the client, so they can be checked too."""
    r = random.Random(client * 1000003 + k); name = f"{client}/{k}"
    return b"".join(struct.pack("<QIBBII", 1764547200000 + k * 1000 + i, client, i % 8, client, i, k) + text(r.choice(["ios", "android", "web", ""]))
                    + text(f"{r.randrange(6)}.{k // 20}") + text(name) for i in range(ROWS))
done = [0] * CLIENTS; stop = threading.Event(); retries = [0] * CLIENTS; errors = []
def client(c):
    k = 0
    while not stop.is_set():
        b = body(c, k)
        while True:
            try:
                h = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10); h.request("POST", "/insert", b, {"Idempotency-Key": f"{c}-{k}"})
                r = h.getresponse(); answer = r.read(); h.close()
                if r.status == 200: break
                if r.status == 400: errors.append(answer); return
            except (OSError, http.client.HTTPException): pass
            retries[c] += 1; time.sleep(0.01)
        k += 1; done[c] = k
srv = start(); threads = [threading.Thread(target=client, args=(c,)) for c in range(CLIENTS)]
for t in threads: t.start()
rnd = random.Random(5)
for _ in range(KILLS):
    time.sleep(rnd.uniform(0.05, 0.5)); srv.kill(); srv.wait(); srv = start()
time.sleep(0.5); stop.set()
for t in threads: t.join()
def ask(q):
    h = http.client.HTTPConnection("127.0.0.1", PORT, timeout=60); h.request("POST", "/analytics", q.encode()); r = h.getresponse(); t = r.read().decode()
    if r.status != 200: sys.exit(f"{q}: {t}")
    return [l.split("\t") for l in t.strip("\n").split("\n")]
assert not errors, errors[:3]
total = sum(done) * ROWS
names = {n: (int(e), int(u)) for n, e, u in ask("report events,users by batch")[1:]}
assert names.pop("total")[0] == total, "rows lost or stored twice"
assert names == {f"{c}/{k}": (ROWS, 1) for c in range(CLIENTS) for k in range(done[c])}, "a batch is incomplete, doubled or misnamed"
# The other texts, counted again from what was sent.
want = {}
for c in range(CLIENTS):
    for k in range(done[c]):
        r = random.Random(c * 1000003 + k)
        for _ in range(ROWS):
            p, v = r.choice(["ios", "android", "web", ""]), f"{r.randrange(6)}.{k // 20}"
            for key in (("platform", p), ("version", v)): want[key] = want.get(key, 0) + 1
for prop in ("platform", "version"):
    got = {("" if n == "(none)" else n): int(e) for n, e in ask(f"report events by {prop}")[1:-1]}
    assert got == {t: n for (p, t), n in want.items() if p == prop}, f"{prop} differs"
srv.terminate(); srv.wait()
print(f"kills {KILLS}, batches {sum(done)}, retries {sum(retries)}, texts {len(names) + len(want)}: every batch there once, every text right")
