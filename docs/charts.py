"""python3 -I docs/charts.py: draws the README's charts and prints its tables from docs/results, which holds the output of
bench/analytics.py on each machine. Nothing is typed in by hand."""
import math, os, re
from html import escape
os.chdir(os.path.dirname(os.path.abspath(__file__)))
MACHINES = [("linux-intel", "Linux, Intel Xeon (c7i.4xlarge)"), ("linux-arm", "Linux, Graviton4 (c8g.4xlarge)"), ("mac-m4pro", "macOS, Apple M4 Pro")]
THEMES = {"light": dict(bg="#ffffff", ink="#191919", soft="#666666", grid="#e6e6e6", s=["#257de0", "#f47230", "#00b894"]),
          "dark": dict(bg="#191919", ink="#efefef", soft="#9c9c9c", grid="#333333", s=["#338ced", "#e76624", "#00a888"])}
def read(machine, kind):
    """(question, Blood ms, best ClickHouse ms) for each line. All answers must have matched."""
    text = open(f"results/{machine}_{kind}.txt").read(); ok = re.search(r"answers: (\d+)/(\d+) match", text)
    assert ok and ok[1] == ok[2], (machine, kind)
    rows = re.findall(r"^(\S.*?) {2,}([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +[\d.]+x ", text, re.M)
    assert len(rows) == (7 if "mobile" in kind else 8), (machine, kind, len(rows))
    return [(r[0], float(r[1]), min(map(float, r[2:]))) for r in rows]
def sql(machine):
    """(name, query, times faster) for each SQL query, against the fastest of three ClickHouse tables."""
    text = open(f"results/{machine}_sql.txt").read(); assert "answers: 28/28 match" in text
    rows = re.findall(r"^([QNH]\d+) +\S+ +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +[\d.]+x  (.*)", text, re.M); assert len(rows) == 28
    return [(r[0], r[5], min(map(float, r[2:5])) / float(r[1])) for r in rows]
def crowd():
    """{clients: (Blood, the best of ClickHouse's settings)} for answers per second and for the slowest 1%."""
    text = open("results/mac-m4pro_together.txt").read(); assert "answers: 104/104 match" in text
    rate, slow = {}, {}
    for n, who, a, _, c in re.findall(r"^ +(\d+)  (Blood|ClickHouse)[^\d\n]*(?:\d threads?)? +([\d.]+) +([\d.]+) +([\d.]+)$", text, re.M):
        n, a, c = int(n), float(a), float(c)
        if who == "Blood": rate[n], slow[n] = (a, 0), (c, 1e9)
        else: rate[n], slow[n] = (rate[n][0], max(rate[n][1], a)), (slow[n][0], min(slow[n][1], c))
    assert list(rate) == [1, 8, 32, 64]; return rate, slow
def name(q): return q if q.startswith("iOS") else ("RFM" if q == "rfm" else q[0].upper() + q[1:])
def svg(file, w, h, t, body, label):
    open(f"img/{file}", "w").write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(label)}" '
        f'font-family="system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif" font-size="13">\n<rect width="{w}" height="{h}" rx="8" fill="{t["bg"]}"/>\n' + "\n".join(body) + "\n</svg>\n")
def text(x, y, s, fill, anchor="start", extra=""): return f'<text x="{x:.1f}" y="{y:.1f}" fill="{fill}" text-anchor="{anchor}"{extra}>{escape(s)}</text>'
def bar(x, y, w, h, fill): r = min(4, w / 2); return f'<path d="M{x} {y}h{w - r:.1f}a{r} {r} 0 0 1 {r} {r}v{h - 2 * r}a{r} {r} 0 0 1 -{r} {r}h-{w - r:.1f}z" fill="{fill}"/>'
data = {m: read(m, "plain") + read(m, "mobile") for m, _ in MACHINES}
spread = {m: read(m, "spread") + read(m, "spread-mobile") for m, _ in MACHINES}
for mode, t in THEMES.items():
    # Time per question on the Intel server.
    m, title = MACHINES[0]; rows = data[m]; x0, x1, top, step = 190, 850, 92, 38
    top_ms = max(c for _, _, c in rows); tick = 50 if top_ms > 120 else 20; end = -(-top_ms // tick) * tick; X = lambda v: x0 + (x1 - x0) * v / end
    h = top + step * len(rows) + 34; b = [text(20, 30, "Time per question: lower is better", t["ink"], extra=' font-size="17" font-weight="600"'),
        text(20, 50, f"25.4M events, median ms over HTTP. {title}", t["soft"]),
        f'<rect x="20" y="62" width="12" height="12" rx="3" fill="{t["s"][0]}"/>', text(38, 72.5, "Blood", t["ink"]),
        f'<rect x="92" y="62" width="12" height="12" rx="3" fill="{t["s"][1]}"/>', text(110, 72.5, "ClickHouse, its fastest of four table layouts", t["ink"])]
    for v in range(0, int(end) + 1, tick): b += [f'<path d="M{X(v):.1f} {top - 4}V{h - 30}" stroke="{t["grid"]}"/>', text(X(v), h - 13, f"{v}", t["soft"], "middle", ' font-size="12"')]
    for i, (q, a, c) in enumerate(rows):
        y = top + i * step
        b += [text(x0 - 12, y + 18, name(q), t["ink"], "end"), bar(x0, y, X(a) - x0, 13, t["s"][0]), bar(x0, y + 15, X(c) - x0, 13, t["s"][1]),
              text(X(a) + 6, y + 11, f"{a:.0f}", t["ink"], extra=' font-size="12"'), text(X(c) + 6, y + 26, f"{c:.0f}", t["soft"], extra=' font-size="12"')]
    svg(f"latency-{mode}.svg", 900, h, t, b, "Time per question for Blood and ClickHouse")
    # How many times faster, on each machine.
    lead = {m: [c / a for _, a, c in data[m]] for m, _ in MACHINES}; end = int(max(max(v) for v in lead.values())) + 1; step = 30; X = lambda v: x0 + (x1 - x0) * v / end
    h = top + step * len(rows) + 34; b = [text(20, 30, "How many times faster Blood is than the best ClickHouse", t["ink"], extra=' font-size="17" font-weight="600"'),
        text(20, 50, "Same events and questions on three machines. Left of the dashed line, ClickHouse would be faster.", t["soft"])]
    at = 20
    for (m, label), c in zip(MACHINES, t["s"]): b += [f'<circle cx="{at + 6}" cy="68" r="5" fill="{c}"/>', text(at + 18, 72.5, label, t["ink"])]; at += 30 + len(label) * 7.0
    for v in range(end + 1): b += [f'<path d="M{X(v):.1f} {top - 4}V{h - 30}" stroke="{t["grid"]}"/>', text(X(v), h - 13, f"{v}x", t["soft"], "middle", ' font-size="12"')]
    b.append(f'<path d="M{X(1):.1f} {top - 4}V{h - 30}" stroke="{t["soft"]}" stroke-width="1.5" stroke-dasharray="6 4"/>')
    for i, (q, _, _) in enumerate(rows):
        y = top + i * step + 12; v = [lead[m][i] for m, _ in MACHINES]
        b += [text(x0 - 12, y + 4.5, name(q), t["ink"], "end"), f'<path d="M{X(min(v)):.1f} {y}H{X(max(v)):.1f}" stroke="{t["grid"]}" stroke-width="3"/>']
        b += [f'<circle cx="{X(x):.1f}" cy="{y}" r="5.5" fill="{c}" stroke="{t["bg"]}" stroke-width="2"/>' for x, c in zip(v, t["s"])]
    svg(f"lead-{mode}.svg", 900, h, t, b, "How many times faster Blood is than ClickHouse on three machines")
    # SQL: doublings, because ClickHouse is up to ten times faster on one of them.
    both = [sql("linux-intel"), sql("linux-arm")]; x0, step = 470, 22; X = lambda v: x0 + (x1 - x0) * (math.log2(v) + 4) / 7
    h = top + step * 28 + 34; b = [text(20, 30, "28 SQL queries on 100M rows: how many times faster Blood is", t["ink"], extra=' font-size="17" font-weight="600"'),
        text(20, 50, "Left of the dashed line ClickHouse is faster. Each step to the right is twice as fast.", t["soft"])]
    at = 20
    for (m, label), c in zip(MACHINES, t["s"][:2]): b += [f'<circle cx="{at + 6}" cy="68" r="5" fill="{c}"/>', text(at + 18, 72.5, label, t["ink"])]; at += 30 + len(label) * 7.0
    for v in (1 / 16, 1 / 8, 1 / 4, 1 / 2, 1, 2, 4, 8): b += [f'<path d="M{X(v):.1f} {top - 4}V{h - 30}" stroke="{t["soft"] if v == 1 else t["grid"]}"' + (' stroke-width="1.5" stroke-dasharray="6 4"' if v == 1 else "") + "/>", text(X(v), h - 13, f"{v:g}x" if v >= 1 else f"1/{1 / v:g}", t["soft"], "middle", ' font-size="12"')]
    for i, (n, q, _) in enumerate(both[0]):
        y = top + i * step + 9; v = [r[i][2] for r in both]; q = q.strip()
        b += [text(20, y + 4, n, t["soft"], extra=' font-size="11.5"'), text(48, y + 4, q if len(q) < 62 else q[:61] + "…", t["ink"], extra=' font-size="11.5"'), f'<path d="M{X(min(v)):.1f} {y}H{X(max(v)):.1f}" stroke="{t["grid"]}" stroke-width="3"/>']
        b += [f'<circle cx="{X(x):.1f}" cy="{y}" r="5" fill="{c}" stroke="{t["bg"]}" stroke-width="2"/>' for x, c in zip(v, t["s"])]
    svg(f"sql-{mode}.svg", 900, h, t, b, "How many times faster Blood is than ClickHouse on 28 SQL queries")
    # Many clients at once: two measures, so two panels.
    h = 300; b = [text(20, 30, "Many clients asking at the same time", t["ink"], extra=' font-size="17" font-weight="600"'), text(20, 50, "Eight questions at random on 25.4M events, over HTTP. macOS, Apple M4 Pro", t["soft"]),
        f'<rect x="20" y="62" width="12" height="12" rx="3" fill="{t["s"][0]}"/>', text(38, 72.5, "Blood", t["ink"]),
        f'<rect x="92" y="62" width="12" height="12" rx="3" fill="{t["s"][1]}"/>', text(110, 72.5, "ClickHouse, the best of three settings", t["ink"])]
    for d, left, title in zip(crowd(), (95, 530), ("Answers per second: higher is better", "Slowest 1%, ms or longer: lower is better")):
        end = max(max(v) for v in d.values()) * 1.15; b.append(text(left - 75, 106, title, t["ink"], extra=' font-weight="600"'))
        for i, (n, v) in enumerate(d.items()):
            y = 120 + i * 42; b.append(text(left - 10, y + 18, f"{n} client" + "s" * (n > 1), t["ink"], "end"))
            for j, x in enumerate(v): b += [bar(left, y + j * 15, max(8, 300 * x / end), 13, t["s"][j]), text(left + max(8, 300 * x / end) + 6, y + j * 15 + 11, f"{x:,.0f}", t["soft" if j else "ink"], extra=' font-size="12"')]
    svg(f"crowd-{mode}.svg", 900, h, t, b, "Answers per second and slowest answers for Blood and ClickHouse with 1 to 64 clients")
print("| | " + " | ".join(l for _, l in MACHINES) + " |\n|---|" + "---|" * len(MACHINES))
for i, (q, _, _) in enumerate(data[MACHINES[0][0]]):
    print(f"| {name(q)} | " + " | ".join(f"{data[m][i][1]:.0f} / {data[m][i][2]:.0f} ({data[m][i][2] / data[m][i][1]:.1f}x)" for m, _ in MACHINES) + " |")
for label, d in (("users 0, 1, 2, ...", data), ("users spread over the u32 range", spread)):
    for m, _ in MACHINES: v = [(c / a, q) for q, a, c in d[m]]; print(f"{label:32} {m:12} lead {min(v)[0]:.2f}x ({min(v)[1]}) to {max(v)[0]:.2f}x ({max(v)[1]}); behind on {[q for x, q in v if x < 1]}")
for m in ("linux-intel", "linux-arm"): v = sql(m); print(m, "SQL: Blood faster on", sum(x > 1 for *_, x in v), "of 28; slower on", [(n, round(x, 2)) for n, _, x in v if x < 1])
