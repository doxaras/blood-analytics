"""python3 -I release/test_image.py IMAGE: refuses to start without a key, then keeps what it stored when it is replaced by a new
container, runs without root rights and stops in time. Everything it makes has its own name and goes again."""
import http.client, struct, subprocess, sys, time, uuid
I, N = sys.argv[1], "blood-test-" + uuid.uuid4().hex[:8]
def sh(*a, ok=True): r = subprocess.run(["docker", *a], capture_output=True, text=True); assert not ok or r.returncode == 0, (a, r); return r
def run(*a, **k): return sh("run", "--rm", "-v", N + ":/data", I, *a, **k)
def start():
    sh("run", "-d", "--name", N, "-v", N + ":/data", "-p", "127.0.0.1::8123", I); port = int(sh("port", N, "8123").stdout.split(":")[-1])
    for _ in range(100):
        if "listening" in sh("logs", N).stderr: return port
        time.sleep(.1)
    raise AssertionError(sh("logs", N))
def ask(path, body, key=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20); c.request("POST", path, body, {"Authorization": "Bearer " + key} if key else {}); r = c.getresponse(); return r.status, r.read().decode()
try:
    sh("volume", "create", N); r = run(ok=False); assert r.returncode == 3 and "has no keys" in r.stderr, r
    run("engine", "create", "/data"); key = run("engine", "add-key", "/data", "me", "admin").stdout.strip(); port = start()
    assert ask("/query", b"SELECT count() FROM events")[0] == 401
    now = int(time.time() * 1000); assert ask("/insert", b"".join(struct.pack("<QIBBII", now, i, 1, 1, 5, 100) for i in range(1000)), key) == (200, "stored 1000\n")
    uid = sh("exec", N, "id", "-u").stdout.strip(); assert uid == "10001", uid
    t = time.time(); sh("stop", N); assert time.time() - t < 8 and sh("inspect", "-f", "{{.State.ExitCode}}", N).stdout.strip() == "0"; sh("rm", N)
    port = start(); s, text = ask("/query", b"SELECT count() FROM events", key); assert s == 200 and "1000" in text, (s, text)
finally: sh("rm", "-f", N, ok=False); sh("volume", "rm", N, ok=False)
print("the image refuses to start open to all, keeps its data and runs without root rights")
