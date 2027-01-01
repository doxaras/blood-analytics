"""python3 -I bench/compare.py [ROUNDS] [RUNS]: check that answers match, then time both engines in alternating rounds."""
import os, re, statistics as st, subprocess, sys
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(root)
rounds, runs = (int(x) for x in (sys.argv[1:] + ["3", "5"][len(sys.argv) - 1:]))
qs = [l.strip() for l in open("bench/queries.sql") if l.strip()]
CH = [".tools/clickhouse/clickhouse", "local", "--path", ".data/ch", "--use_query_cache", "0", "--use_query_condition_cache", "0"]
def ch(sql, *a):
    r = subprocess.run(CH + list(a) + ["-q", sql], capture_output=True, text=True)
    if r.returncode: sys.exit(r.stderr)
    return r
def blood(n): return subprocess.run(["out/engine", "bench", ".data/t100", str(n), "out"], capture_output=True, text=True, check=True).stdout
T = {e: [[] for _ in qs] for e in ("blood", "lz4", "tuned", "raw")}
def time_ch(name, table):
    sql = ";".join((q.replace("FROM events", f"FROM {table}") + " FORMAT Null") for q in qs for _ in range(runs))
    v = [float(x) * 1000 for x in re.findall(r"^\d+\.\d+$", ch(sql, "--time").stderr, re.M)]
    assert len(v) == len(qs) * runs, len(v)
    for i in range(len(qs)): T[name][i] += v[i * runs:(i + 1) * runs]
def time_blood():
    for i, l in enumerate(blood(runs).splitlines()): T["blood"][i] += [int(x) / 1e6 for x in l.split("\t")[1:]]
blood(1); bad = 0
for i, q in enumerate(qs):
    a, b = open(f"out/blood_q{i+1}.tsv").read(), ch(q).stdout
    if a != b: bad += 1; print(f"Q{i+1} MISMATCH\n blood: {a[:200]!r}\n ch:    {b[:200]!r}")
print(f"answers: {len(qs) - bad}/{len(qs)} match")
for _ in range(rounds): time_blood(); time_ch("lz4", "events"); time_ch("tuned", "events_tuned"); time_ch("raw", "events_raw")
print(f"median ms over {rounds * runs} hot runs (min in brackets)\n{'':4}{'Blood':>16}{'CH LZ4':>18}{'CH tuned':>18}{'CH raw':>18}   best CH/Blood")
for i, q in enumerate(qs):
    m = [st.median(T[e][i]) for e in T]
    print(f"Q{i+1:<3}" + "".join(f"{x:>9.1f} ({min(T[e][i]):.1f})" for x, e in zip(m, T)) + f"   {min(m[1:])/m[0]:.1f}x  {q[:45]}")
sys.exit(bool(bad))
