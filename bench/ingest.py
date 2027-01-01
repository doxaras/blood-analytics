"""python3 -I bench/ingest.py: rows per second for single-writer batches, each durable before the next."""
import os, re, shutil, subprocess
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CH = [".tools/clickhouse/clickhouse", "local", "--path", os.path.abspath(".data/ch")]
COLS = "(ts UInt64, user UInt32, kind UInt8, country UInt8, dur UInt32, price UInt32) ENGINE = MergeTree ORDER BY ts SETTINGS old_parts_lifetime = 1"
def ch(sql, *a):
    r = subprocess.run(CH + list(a) + ["-q", sql], capture_output=True, text=True); assert r.returncode == 0, r.stderr; return r
def blood(batch, n):
    shutil.rmtree(".data/ing", ignore_errors=True)
    out = subprocess.run(["out/engine", "ingest", ".data/ing", str(batch), str(batch * n), "1000000"], capture_output=True, text=True, check=True).stdout
    shutil.rmtree(".data/ing"); return int(out.split()[-1])
def click(batch, n, sync):
    extra = ", fsync_after_insert = 1, fsync_part_directory = 1" if sync else ""
    ch(f"DROP TABLE IF EXISTS ing SYNC; DROP TABLE IF EXISTS src SYNC; CREATE TABLE ing {COLS}{extra}; CREATE TABLE src ENGINE = MergeTree ORDER BY ts AS SELECT * FROM events LIMIT {batch}")
    t = [float(x) for x in re.findall(r"^\d+\.\d+$", ch(";".join(["INSERT INTO ing SELECT * FROM src"] * n), "--time").stderr, re.M)]
    ch("DROP TABLE ing SYNC; DROP TABLE src SYNC"); assert len(t) == n; return int(batch * n / max(sum(t), 1e-3))
print(f"{'batch':>8}{'Blood':>14}{'CH synced':>14}{'CH unsynced':>14}   rows/s")
for batch, n in ((1000, 200), (10000, 200), (100000, 60)):
    r = [sorted(f() for _ in range(3))[1] for f in (lambda: blood(batch, n), lambda: click(batch, n, True), lambda: click(batch, n, False))]
    print(f"{batch:>8}" + "".join(f"{x:>14,}" for x in r))
