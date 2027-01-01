"""python3 -I bench/sql.py [ROUNDS] [RUNS]: the 8 original queries, 12 new ones and 8 never tuned for, as SQL, against ClickHouse on 100M rows."""
import os, re, statistics as st, subprocess, sys
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
rounds, runs = (int(x) for x in (sys.argv[1:] + ["3", "3"][len(sys.argv) - 1:]))
old, new, hold = ([l.strip() for l in open(f"bench/{f}.sql") if l.strip()] for f in ("queries", "new", "holdout")); qs = old + new + hold
labels = [p + str(i + 1) for p, v in (("Q", old), ("N", new), ("H", hold)) for i in range(len(v))]
def run(*a):
    r = subprocess.run(a, capture_output=True, text=True)
    if r.returncode: sys.exit(r.stderr)
    return r
def ch(sql, *a): return run(".tools/clickhouse/clickhouse", "local", "--path", ".data/ch", "--use_query_cache", "0", "--use_query_condition_cache", "0", *a, "-q", sql)
os.makedirs("out", exist_ok=True); open("out/all.sql", "w").write("\n".join(qs) + "\n")
def blood(n): return [(x.split("\n", 1) + [""])[:2] for x in ("\n" + run("out/engine", "sql", ".data/t100", str(n), "out/all.sql").stdout).split("\n@ ")[1:]]
ans = [a.strip() for _, a in blood(1)]; theirs = [x.strip() for x in ch(";".join(q + "; SELECT '#end'" for q in qs)).stdout.split("#end")]
def same(a, b): return a == b or all(p == q or abs(float(p) - float(q)) <= 1e-9 * abs(float(q)) for p, q in zip(a.split(), b.split(), strict=True))
ok = [same(a, b) for a, b in zip(ans, theirs)]; print(f"answers: {sum(ok)}/{len(qs)} match")
for q, a, b, k in zip(qs, ans, theirs, ok):
    if not k: print(f"MISMATCH {q}\n  blood {a[:150]!r}\n  ch    {b[:150]!r}")
T = {e: [[] for _ in qs] for e in ("sql", "hand", "lz4", "tuned", "raw")}
for _ in range(rounds):
    for i, (t, _) in enumerate(blood(runs)): T["sql"][i] += [int(x) / 1e6 for x in t.split()]
    for i, l in enumerate(run("out/engine", "bench", ".data/t100", str(runs), "out").stdout.splitlines()): T["hand"][i] += [int(x) / 1e6 for x in l.split("\t")[1:]]
    for name, table in ("lz4", "events"), ("tuned", "events_tuned"), ("raw", "events_raw"):
        v = [float(x) * 1000 for x in re.findall(r"^\d+\.\d+$", ch(";".join(q.replace("FROM events", f"FROM {table}") + " FORMAT Null" for q in qs for _ in range(runs)), "--time").stderr, re.M)]
        assert len(v) == len(qs) * runs, len(v)
        for i in range(len(qs)): T[name][i] += v[i * runs:(i + 1) * runs]
print(f"median ms over {rounds * runs} runs\n{'':4}{'hand':>8}{'SQL':>8}{'CH LZ4':>9}{'tuned':>8}{'raw':>8}  best CH/SQL")
for i, q in enumerate(qs):
    m = {e: st.median(v[i]) if v[i] else float("nan") for e, v in T.items()}; best = min(m["lz4"], m["tuned"], m["raw"])
    print(f"{labels[i]:4}{m['hand']:8.1f}{m['sql']:8.1f}{m['lz4']:9.1f}{m['tuned']:8.1f}{m['raw']:8.1f}{best / m['sql']:7.1f}x  {q[:70]}")
sys.exit(not all(ok))
