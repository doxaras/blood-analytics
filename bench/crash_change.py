"""python3 -I bench/crash_change.py [ROUNDS]: kill -9 a server around the moment it packs its log, then add or rename a
property at once. Every confirmed event must still be there, under the right properties."""
import http.client, os, random, shutil, struct, subprocess, sys, time
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 40
D, PORT, N = ".data/crash_change", 18211, 300000
def engine(*a):
    r = subprocess.run(["out/engine", a[0], D, *a[1:]], capture_output=True, text=True)
    if r.returncode: sys.exit(f"{a}: {r.stderr}")
    return r.stdout
def start():
    p = subprocess.Popen(["out/server", "serve", D, str(PORT)], stderr=subprocess.PIPE)
    if b"listening" not in (line := p.stderr.readline()): sys.exit(f"server: {line}")
    return p
big = b"".join(struct.pack("<QIBBII", 1764547200000 + i, i, 0, 1, 1, 1) + b"\x03ios" for i in range(N)); row = len(big) // N
rnd = random.Random(8); two = one = 0
for r in range(ROUNDS):
    shutil.rmtree(D, ignore_errors=True); engine("create", "platform"); srv = start(); acked = 0
    def post(b, n):
        global acked
        h = http.client.HTTPConnection("127.0.0.1", PORT, timeout=30); h.request("POST", "/insert", b)
        if (x := h.getresponse()).status != 200: sys.exit(f"insert: {x.status} {x.read()}")
        acked += n
        h.close()
    for _ in range(4): post(big, N)          # the last one starts a seal
    for _ in range(r % 3): post(big[:row * 100], 100)
    time.sleep(rnd.choice([0, 0, 0.005, 0.02])); srv.kill(); srv.wait(); srv.stderr.close()
    logs = [f for f in os.listdir(D) if f.startswith("wal.")]; two += len(logs) > 1; one += logs == ["wal.1"]
    if r % 2: engine("rename-property", "platform", "os"); name = "os"
    else: engine("add-property", "model"); name = "platform"
    for _ in range(2):
        srv = start(); srv.terminate(); srv.wait(); srv.stderr.close()
    got = [l.split("\t") for l in engine("analytics", f"report events by {name}").strip().split("\n")]
    if got[1:] != [["ios", str(acked)], ["total", str(acked)]]: sys.exit(f"round {r}, logs {logs}: confirmed {acked}, found {got}")
shutil.rmtree(D)
print(f"rounds {ROUNDS}, killed with two logs {two}, with the log being packed alone {one}: every confirmed event there")
