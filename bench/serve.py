"""python3 -I bench/serve.py: many clients inserting over HTTP, Blood against a real ClickHouse server.
Both get the same bytes from the same load generator, and every answer means the rows are stored."""
import os, re, shutil, statistics as st, subprocess, sys, time, urllib.parse, urllib.request
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
R = os.getcwd(); BP, CP = 18123, 18124; D = f"{R}/.data/serve"
COLS = "(ts UInt64, user UInt32, kind UInt8, country UInt8, dur UInt32, price UInt32) ENGINE = MergeTree ORDER BY ts"
SYNC = " SETTINGS fsync_after_insert = 1, fsync_part_directory = 1"
def get(port, path="/", body=None):
    return urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=body), timeout=60).read().decode()
def wait(port, path):
    for _ in range(300):
        try: return get(port, path)
        except OSError: time.sleep(0.05)
    sys.exit(f"nothing on port {port}")
def ch(sql): return get(CP, "/", sql.encode())
def blood_up():
    shutil.rmtree(D + "/blood", ignore_errors=True)
    p = subprocess.Popen(["out/server", "serve", D + "/blood", str(BP)], stderr=open(D + "/blood.log", "w")); wait(BP, "/stats"); return p
def load(port, path, clients, batch, first, n):
    o = subprocess.run(["out/server", "load", str(port), path, str(clients), str(batch), str(first), str(n)], capture_output=True, text=True, check=True).stdout.split()
    return {k: int(v) for k, v in zip(o[::2], o[1::2])}
def ins(table, **s): return "/?" + urllib.parse.urlencode({"query": f"INSERT INTO {table} FORMAT RowBinary", **s}).replace("+", "%20")
A = dict(async_insert=1, wait_for_async_insert=1)
WAYS = [("Blood", None, {}), ("CH default, synced", SYNC, A), ("CH 5 ms wait, synced", SYNC, dict(A, async_insert_use_adaptive_busy_timeout=0, async_insert_busy_timeout_max_ms=5)),
        ("CH unbatched, synced", SYNC, dict(async_insert=0)), ("CH unbatched, no sync", "", dict(async_insert=0))]
def rates():
    print(f"{'clients x rows':<16}{'':<24}{'rows/s':>12}{'p50 ms':>9}{'p99 ms':>9}  failed")
    for clients, batch, n in ((1, 1000, 150), (64, 100, 9000), (64, 1000, 9000), (64, 10000, 1500)):
        for name, sync, s in WAYS:
            rs = []
            # Slow settings get fewer batches, so that no cell takes long.
            m = n if name == "Blood" else max(clients * 4, n // (1 if "5 ms" in name else 10)) if clients > 1 else 30
            for _ in range(3):
                if name == "Blood":
                    p = blood_up(); r = load(BP, "/insert", clients, batch, 0, m); p.terminate(); p.wait()
                    out = subprocess.run(["out/server", "check", D + "/blood", str(m * batch)], capture_output=True, text=True); assert out.returncode == 0, out.stderr
                else:
                    ch("DROP TABLE IF EXISTS ing SYNC"); ch(f"CREATE TABLE ing {COLS}{sync}"); r = load(CP, ins("ing", **s), clients, batch, 0, m)
                    assert int(ch("SELECT count() FROM ing")) == r["confirmed"] * batch
                rs.append(r)
            r = sorted(rs, key=lambda r: r["rows_per_s"])[1]
            print(f"{f'{clients} x {batch:,}':<16}{name:<24}{r['rows_per_s']:>12,}{r['p50_us']/1000:>9.1f}{r['p99_us']/1000:>9.1f}  {sum(x['refused'] for x in rs)}", flush=True)
def queries():
    """The same 5M rows in both, then each query alone and while 32 clients insert."""
    qs = [l.strip() for l in open("bench/queries.sql") if l.strip()]; N = 5000
    p = blood_up(); load(BP, "/insert", 64, 1000, 0, N)
    ch("DROP TABLE IF EXISTS events SYNC"); ch(f"CREATE TABLE events {COLS}{SYNC}"); path = ins("events", **WAYS[2][2]); load(CP, path, 64, 1000, 0, N)
    same = [get(BP, f"/q/{i+1}") == ch(q) == get(BP, "/query", q.encode()) for i, q in enumerate(qs)]
    print(f"\nanswers over HTTP on {N*1000:,} rows, {5_000_000 - int(re.search('rows (.*)', get(BP, '/stats'))[1]) or 'none'} missing: {sum(same)}/8 match")
    def times():
        T = [[[], [], []] for _ in qs]
        for _ in range(5):
            for i, q in enumerate(qs):
                for e, f in enumerate((lambda: get(BP, f"/q/{i+1}"), lambda: get(BP, "/query", q.encode()), lambda: get(CP, "/?use_query_condition_cache=0", q.encode()))):
                    t = time.perf_counter(); f(); T[i][e].append((time.perf_counter() - t) * 1e3)
        return [[st.median(x) for x in r] for r in T]
    quiet = times()
    bg = [subprocess.Popen(["out/server", "load", str(BP), "/insert", "32", "100", "1000000", "30000"], stdout=subprocess.DEVNULL),
          subprocess.Popen(["out/server", "load", str(CP), path, "32", "100", "1000000", "30000"], stdout=subprocess.DEVNULL)]
    time.sleep(1); busy = times(); still = [b.poll() is None for b in bg]
    for b in bg: b.kill(); b.wait()
    print(f"load still running at the end: {still}\nmedian ms{'Blood hand':>12}{'Blood SQL':>11}{'CH':>7}   busy:{'hand':>7}{'SQL':>7}{'CH':>7}")
    for i, (a, b) in enumerate(zip(quiet, busy)): print(f"Q{i+1:<8}{a[0]:>12.1f}{a[1]:>11.1f}{a[2]:>7.1f}{b[0]:>15.1f}{b[1]:>7.1f}{b[2]:>7.1f}")
    p.terminate(); p.wait()
os.makedirs(D, exist_ok=True); shutil.rmtree(D + "/ch", ignore_errors=True); os.makedirs(D + "/ch")
open(D + "/ch.xml", "w").write(f"""<clickhouse><logger><level>warning</level><console>1</console></logger><listen_host>127.0.0.1</listen_host><http_port>{CP}</http_port>
<path>{D}/ch/</path><mark_cache_size>536870912</mark_cache_size><profiles><default/></profiles><quotas><default/></quotas>
<users><default><password></password><networks><ip>127.0.0.1</ip></networks><profile>default</profile><quota>default</quota></default></users></clickhouse>""")
server = subprocess.Popen([R + "/.tools/clickhouse/clickhouse", "server", "-C", D + "/ch.xml"], stdout=open(D + "/ch.log", "w"), stderr=subprocess.STDOUT, cwd=D)
try:
    wait(CP, "/ping"); print("ClickHouse", ch("SELECT version()").strip())
    if "queries" not in sys.argv: rates()
    if "rates" not in sys.argv: queries()
finally: server.terminate(); server.wait()
