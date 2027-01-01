"""python3 -I bench/fuzz_sql.py [QUERIES] [SEED] [ROWS]: random SQL, Blood against ClickHouse. Every answer must match.
The table is 150,000 awkward rows, or with ROWS that many ordinary ones, which use the structures for large tables."""
import math, os, random, shutil, struct, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 4000; seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
big = sys.argv[3] if len(sys.argv) > 3 else None; ENGINE = os.environ.get("ENGINE", "out/engine")
D = f".data/fuzz/{os.getpid()}"; shutil.rmtree(D, ignore_errors=True); os.makedirs(D); R = random.Random(seed)
def rows(n):
    """Time runs forward with jitter, gaps and repeats; values mix tiny ranges, full-width ones and extremes, changing by stretch."""
    t = 1764547200000; out = bytearray()
    for i in range(n):
        era = i // 30000
        t += R.choice([0, 1, 25, 26, 1000]) if era != 1 else R.choice([0, 0, 0, 3600000 if R.random() < .01 else 1])
        u = [R.randrange(50), R.randrange(1 << 32), int(R.random() ** 3 * 1e6), 7][era % 4]
        d = [R.randrange(60000), R.choice([0, 1, 2 ** 32 - 1, R.randrange(1 << 32)]), R.randrange(1000, 1010), 0][era % 4]
        p = [R.randrange(100000), R.randrange(10), R.choice([0, 2 ** 32 - 1]), R.randrange(1 << 32)][era % 4]
        out += struct.pack("<QIBBII", max(t + R.choice([0, 0, 0, -50000]), 0), u, R.choice([0, 1, 2, 3, 3, 3, 7, 255 if era == 1 else 4]), R.randrange(64) if era else 9, d, p)
    return bytes(out)
open(D + "/rows", "wb").write(subprocess.run([ENGINE, "rowbinary", big], capture_output=True, check=True).stdout if big else rows(150000))
subprocess.run([ENGINE, "pack", D + "/db", D + "/rows"], check=True)
COLS = ["ts", "user", "kind", "country", "dur", "price"]
def lit():
    return str(R.choice([0, 1, 2, 3, 7, 9, 10, 100, 255, 256, 1000, 1005, 30000, 65536, 99999, 2 ** 32 - 1, 2 ** 32, R.randrange(100000)]))
def num(d, f=False):
    """A whole-number expression over columns (or a fraction, if f)."""
    r = R.random()
    if d <= 0 or r < .35: return R.choice(COLS) if R.random() < .8 else lit()
    a = num(d - 1, f)
    if r < .6: return f"({a} {R.choice('+-*' if R.random() < .5 else '+-')} {num(d - 1, f)})"
    if r < .78: return f"intDiv({num(d - 1)}, {R.choice(['2', '7', '1000', '3600000', '(dur + 1)', '(kind + 1)'])})"
    if r < .88: return f"({num(d - 1)} % {R.choice(['2', '7', '100', '(kind + 3)'])})"
    if r < .93: return f"(-{R.choice(COLS)})"
    if r < .97: return f"if({cond(d - 1)}, {R.choice(COLS)}, {R.choice(COLS + ['0', '5'])})"
    return f"({a} / {R.choice(['3', '1000', '(kind + 1)'])})" if f else R.choice(COLS)
RAW = open(D + "/rows", "rb").read()
def tslit():
    # Mostly times that occur, to test the exact ends of ranges.
    if R.random() < .7: return str(struct.unpack_from("<Q", RAW, R.randrange(len(RAW) // 22) * 22)[0])
    return str(1764547200000 + R.randrange(-1000, 30000000))
def cond(d):
    r = R.random()
    if d <= 0 or r < .55:
        c = R.choice(COLS); op = R.choice(["=", "!=", "<", "<=", ">", ">="]); k = tslit() if c == "ts" else lit()
        if R.random() < .2: return f"{c} BETWEEN {k} AND {tslit() if c == 'ts' else lit()}"
        if R.random() < .2 and c != "ts": return f"{c} {R.choice(['', 'NOT '])}IN ({lit()}, {lit()}, {lit()})"
        return f"{k} {op} {c}" if R.random() < .2 else f"{c} {op} {k}"
    if r < .7: return f"({cond(d - 1)} AND {cond(d - 1)})"
    if r < .85: return f"({cond(d - 1)} OR {cond(d - 1)})"
    if r < .9: return f"(NOT {cond(d - 1)})"
    return f"{num(d)} {R.choice(['=', '!=', '<', '<=', '>', '>='])} {num(d - 1)}"
def agg():
    r = R.random(); x = num(R.choice([0, 0, 1, 2]))
    if r < .2: return "count()"
    if r < .4: return f"sum({x})"
    if r < .5: return f"avg({x})"
    if r < .65: return f"{R.choice(['min', 'max'])}({num(1, True)})"
    if r < .75: return f"{R.choice(['uniqExact(', 'count(DISTINCT '])}{x})"
    if r < .85: return f"quantileExact({R.choice(['0.5', '0.99', '0', '1', '0.123'])})({x})"
    if r < .92: return f"countIf({cond(1)})"
    return f"sumIf({x}, {cond(1)})"
def key(): return R.choice(["kind", "country", "user", "kind", "country", "ts", "dur", "price", "intDiv(ts, 3600000)", "user % 10", "intDiv(dur, 1000)", "kind = 3", "(kind + country)", "(price - dur)", "if(kind > 2, 1, 0)"])
def query():
    where = [cond(2) for _ in range(R.choice([0, 1, 1, 2, 3]))]; w = (" WHERE " + " AND ".join(where)) if where else ""
    r = R.random()
    if r < .2:
        e = [num(2, True) for _ in range(R.randrange(1, 4))]; n = ", ".join(str(i + 1) + R.choice(["", " DESC"]) for i in range(len(e)))
        return f"SELECT {', '.join(e)} FROM events{w} ORDER BY {n} LIMIT {R.choice([1, 10, 1000])}" + R.choice(["", "", " OFFSET 5"])
    aggs = [agg() for _ in range(R.randrange(1, 5))]
    if R.random() < .2: x = num(R.choice([0, 1])); aggs += R.sample([f"uniqExact({x})", f"quantileExact(0.5)({x})", f"quantileExact(0.9)({x})", f"max({x})", f"avg({x})"], 3)
    if r < .45: return f"SELECT {', '.join(aggs)} FROM events{w}"
    ks = list(dict.fromkeys(key() for _ in range(R.choice([1, 1, 1, 2, 3])))); al = [f"k{i}" for i in range(len(ks))]
    extra = [R.choice(["count() * 2", "sum(price) / count()", "max(dur) - min(dur)", f"{al[0]} + 1", "intDiv(sum(dur), count())"])] if R.random() < .3 else []
    h = R.choice(["", "", "", " HAVING count() > 1", " HAVING sum(price) % 2 = 0 AND count() < 100"])
    o = ", ".join(R.choice(["", "", "-"]) + a for a in al); o = ", ".join(x[1:] + " DESC" if x[0] == "-" else x for x in o.split(", "))
    if R.random() < .5: o = f"{len(ks) + 1}{R.choice(['', ' DESC'])}, {o}"
    return f"SELECT {', '.join(f'{k} AS {a}' for k, a in zip(ks, al))}, {', '.join(aggs + extra)} FROM events{w} GROUP BY {', '.join(al)}{h} ORDER BY {o}" + R.choice(["", " LIMIT 10", " LIMIT 100 OFFSET 3"])
qs = [query() for _ in range(N)]
if big: qs = [q if " LIMIT " in q or " GROUP BY " not in q else q + " LIMIT 1000" for q in qs]
def same(a, b):
    if a == b: return True
    a, b = a.split("\n"), b.split("\n")
    if len(a) != len(b): return False
    for x, y in zip(a, b):
        if x == y: continue
        x, y = x.split("\t"), y.split("\t")
        if len(x) != len(y): return False
        for p, q in zip(x, y):
            # Sums of fractions depend on the order of addition.
            if p != q and not (("." in p + q or "e" in p + q) and math.isclose(float(p), float(q), rel_tol=1e-9)): return False
    return True
def chunk(c, part):
    f = f"{D}/q{c}"; open(f, "w").write("\n".join(part) + "\n")
    b = subprocess.run([ENGINE, "sql", D + "/db", "1", f], capture_output=True, text=True)
    mine = [(x + "\n").split("\n", 1)[1] for x in ("\n" + b.stdout).split("\n@ ")[1:]]; mine = [m if m.endswith("\n") or not m else m + "\n" for m in mine]
    mine = [m.replace("\n\n", "\n") if m != "\n" else "" for m in mine]
    script = "".join(f"{q};\nSELECT '#end';\n" for q in part)
    h = subprocess.run([".tools/clickhouse/clickhouse", "local", "--path", f"{D}/ch{c}", "--ignore-error", "--optimize_arithmetic_operations_in_aggregate_functions", "0", "--max_threads", "2", "--multiquery", "-q",
        f"CREATE TABLE events (ts UInt64, user UInt32, kind UInt8, country UInt8, dur UInt32, price UInt32) ENGINE = MergeTree ORDER BY ts; INSERT INTO events SELECT * FROM file('{os.getcwd()}/{D}/rows', RowBinary, 'ts UInt64, user UInt32, kind UInt8, country UInt8, dur UInt32, price UInt32'); " + script], capture_output=True, text=True)
    theirs = h.stdout.split("#end\n")[:-1]
    if len(mine) != len(part) or len(theirs) != len(part): return [("harness", part[min(len(mine), len(part) - 1)], f"{len(mine)} of {len(part)} answers, exit {b.returncode}: {b.stderr[-500:]}", f"{len(theirs)}: {h.stderr[-500:]}")], 0, 0
    bad = []; refused = rowsout = 0
    for q, m, t in zip(part, mine, theirs):
        if m.startswith("! "): refused += 1; bad += [("refused", q, m, t[:200])] if t or "division" not in m else []
        elif not same(m, t): bad.append(("differs", q, m, t))
        else: rowsout += t.count("\n")
    return bad, refused, rowsout
P = 4; step = -(-N // P)
with ThreadPoolExecutor(P) as e: res = list(e.map(lambda c: chunk(c, qs[c * step:(c + 1) * step]), range(P)))
bad = [b for r in res for b in r[0]]; why = {}
for kind, q, m, t in bad: why.setdefault((kind, m.strip()[:60] if kind == "refused" else ""), []).append((q, m, t))
for (kind, w), v in why.items():
    print(f"--- {len(v)} {kind} {w}")
    for q, m, t in sorted(v, key=lambda x: len(x[0]))[:4]: print(f"{q}\n   blood: {m[:160]!r}\n   ch:    {t[:160]!r}")
print(f"{N} queries, {sum(r[2] for r in res)} result rows compared: {sum(b[0] == 'differs' for b in bad)} wrong, {sum(r[1] for r in res)} refused" + "".join(f"; {n} of {P} parts DID NOT FINISH" for n in [sum(b[0] == "harness" for b in bad)] if n)); shutil.rmtree(D); sys.exit(any(b[0] != "refused" for b in bad))
