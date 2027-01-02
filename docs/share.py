"""python3 -I docs/share.py: draws docs/img/share.png, the picture shown with links to this project, from docs/results.
Needs Google Chrome or Chromium; set CHROME if it isn't found."""
import os, re, shutil, subprocess, tempfile
from html import escape
os.chdir(os.path.dirname(os.path.abspath(__file__)))
W, H, BG, INK, SOFT, GRID, BLOOD, OTHER = 1280, 640, "#191919", "#efefef", "#a6a6a6", "#333333", "#338ced", "#e76624"
def rows(kind):
    s = open(f"results/linux-intel_{kind}.txt").read(); ok = re.search(r"answers: (\d+)/(\d+) match", s); assert ok[1] == ok[2]
    return [(r[0], float(r[1]), min(map(float, r[2:]))) for r in re.findall(r"^(\S.*?) {2,}([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +[\d.]+x ", s, re.M)]
plain = rows("plain"); every = plain + rows("mobile"); assert len(plain) == 8 and len(every) == 15 and all(a < c for _, a, c in every)
def text(x, y, s, size, fill=INK, more=""): return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" {more}>{escape(s)}</text>'
def bar(x, y, w, h, c): return f'<path d="M{x} {y}h{w - 4:.1f}a4 4 0 0 1 4 4v{h - 8}a4 4 0 0 1 -4 4h-{w - 4:.1f}z" fill="{c}"/>'
b = [text(64, 104, "blood-analytics", 54, more='font-weight="700"'),
     text(64, 152, "An analytics database written", 25, SOFT), text(64, 184, "from scratch in Blood", 25, SOFT),
     text(60, 342, "15 of 15", 92, more='font-weight="700"'),
     text(64, 388, "product analytics questions answered", 23), text(64, 418, "faster than ClickHouse, same answers", 23),
     text(64, 528, "Funnels · retention · sessions · paths · RFM", 19, SOFT), text(64, 556, "Crash-safe storage · SQL · HTTP · Apache 2.0", 19, SOFT),
     text(64, 592, "github.com/doxaras/blood-analytics", 19)]
x0, x1, top, step = 730, 1150, 128, 56; X = lambda v: (x1 - x0) * v / max(c for _, _, c in plain)
b += [text(549, 66, "Time per question, ms: lower is better", 21, more='font-weight="600"'),
      f'<rect x="549" y="84" width="15" height="15" rx="3" fill="{BLOOD}"/>', text(572, 97, "Blood", 18),
      f'<rect x="649" y="84" width="15" height="15" rx="3" fill="{OTHER}"/>', text(672, 97, "ClickHouse, its fastest of four table layouts", 18), f'<path d="M{x0} {top - 6}V{top + 8 * step - 8}" stroke="{GRID}"/>']
for i, (q, a, c) in enumerate(plain):
    y = top + i * step; q = "RFM" if q == "rfm" else q[0].upper() + q[1:]
    b += [text(x0 - 14, y + 27, q, 18, more='text-anchor="end"'), bar(x0, y, X(a), 19, BLOOD), bar(x0, y + 21, X(c), 19, OTHER),
          text(x0 + X(a) + 8, y + 16, f"{a:.0f}", 17), text(x0 + X(c) + 8, y + 37, f"{c:.0f}", 17, SOFT)]
b += [text(549, 592, "Eight of the fifteen. 25.4M events over HTTP, median, Linux on Intel Xeon (c7i.4xlarge)", 16, SOFT)]
svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="system-ui, -apple-system, Helvetica, Arial, sans-serif"><rect width="{W}" height="{H}" fill="{BG}"/>{"".join(b)}</svg>'
chrome = os.environ.get("CHROME") or next(filter(None, map(shutil.which, ("google-chrome", "chromium"))), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
with tempfile.TemporaryDirectory() as d:
    open(d + "/p.html", "w").write(f'<meta charset="utf-8"><style>body{{margin:0}}svg{{display:block}}</style>{svg}')
    subprocess.run([chrome, "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={d}/profile", f"--window-size={W},{H}", f"--screenshot={os.path.abspath('img/share.png')}", f"file://{d}/p.html"], check=True, timeout=50, capture_output=True)
