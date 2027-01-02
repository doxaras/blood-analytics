"""python3 -I docs/social.py: draws docs/img/social/*.png, pictures for posts: the dashboard and one number, which comes from
docs/results. Needs Google Chrome or Chromium; set CHROME if it isn't found."""
import glob, os, re, shutil, subprocess, tempfile
os.chdir(os.path.dirname(os.path.abspath(__file__)))
# The largest lead over the fastest of ClickHouse's four table layouts, of any product analytics question on any machine.
best = max((min(map(float, r[2:])) / float(r[1]), r[0], f) for f in glob.glob("results/*_plain.txt") + glob.glob("results/*_mobile.txt") if "spread" not in f
           for r in re.findall(r"^(\S.*?) {2,}([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +[\d.]+x ", open(f).read(), re.M))
assert best[1] == "report by month" and "mac-m4pro" in best[2] and round(best[0]) == 6 and best[0] > 5.9, best
NOTE = "Best of 15 product analytics questions: a monthly report on 25.4M made-up events, against ClickHouse’s fastest of four table layouts, on an Apple M4 Pro."
DASH = open("img/dashboard.svg").read()
CSS = """*{box-sizing:border-box;margin:0}body{width:var(--w);height:var(--h);overflow:hidden;position:relative;font-family:system-ui,-apple-system,Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased}
.dark{background:#0e0e0e;color:#efefef;--soft:#a6a6a6}.blue{background:#1f6fc4;color:#fff;--soft:#dcebfb}.light{background:#f3f3f0;color:#191919;--soft:#5c5c5c}
.name{font-weight:650;letter-spacing:-.01em}.up{font-weight:600;color:var(--soft)}.six{font-weight:750;letter-spacing:-.05em;line-height:.86}.than{font-weight:650;letter-spacing:-.02em;line-height:1.12}
.what{color:var(--soft);line-height:1.35}.note{color:var(--soft);line-height:1.4}.a{position:absolute}.d svg{display:block;width:100%;height:auto}.d rect{shape-rendering:crispEdges}.d{border-radius:10px;box-shadow:0 20px 60px #0006}.light .d{box-shadow:0 14px 40px #0003}"""
def at(c, x, y, size, s, w=None, extra=""): return f'<div class="a {c}" style="left:{x}px;top:{y}px;font-size:{size}px;{f"width:{w}px;" if w else ""}{extra}">{s}</div>'
def dash(x, y, w): return f'<div class="a d" style="left:{x}px;top:{y}px;width:{w}px">{DASH}</div>'
WHAT = "An open-source analytics database written from scratch in Blood"
PAGES = {
 "wide-dark": (1200, 675, "dark", dash(540, 50, 830) + at("name", 56, 46, 27, "blood-analytics") + at("up", 56, 136, 38, "Up to") + at("six", 48, 186, 210, "6×") + at("than", 56, 382, 42, "faster than<br>ClickHouse") + at("what", 56, 492, 20, WHAT, 400) + at("note", 56, 626, 15, NOTE, 1110)),
 "github-blue": (1280, 640, "blue", dash(570, 62, 790) + at("name", 60, 54, 30, "blood-analytics") + at("up", 60, 132, 42, "Up to") + at("six", 51, 184, 220, "6×") + at("than", 60, 388, 50, "faster than<br>ClickHouse") + at("note", 60, 530, 14, NOTE, 430)),
 "square-blue": (1080, 1080, "blue", at("name", 64, 44, 32, "blood-analytics") + at("up", 64, 112, 42, "Up to") + at("six", 55, 168, 212, "6×") + at("than", 370, 190, 66, "faster than<br>ClickHouse") + dash(64, 384, 952) + at("note", 64, 1026, 14.5, NOTE, 952)),
 "portrait-light": (1080, 1350, "light", at("name", 64, 52, 34, "blood-analytics") + at("up", 64, 124, 46, "Up to") + at("six", 52, 184, 280, "6×") + at("than", 64, 444, 68, "faster than ClickHouse") + at("what", 64, 534, 29, WHAT, 950) + dash(64, 606, 952) + at("note", 64, 1262, 17, NOTE, 952)),
 "story-dark": (1080, 1920, "dark", at("name", 72, 250, 38, "blood-analytics") + at("up", 72, 390, 58, "Up to") + at("six", 54, 470, 420, "6×") + at("than", 72, 866, 84, "faster than<br>ClickHouse") + dash(72, 1100, 936) + at("note", 72, 1740 - 10, 18, NOTE, 936)),
}
chrome = os.environ.get("CHROME") or next(filter(None, map(shutil.which, ("google-chrome", "chromium"))), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
os.makedirs("img/social", exist_ok=True)
with tempfile.TemporaryDirectory() as d:
    for name, (w, h, theme, body) in PAGES.items():
        open(d + "/p.html", "w").write(f'<!doctype html><meta charset="utf-8"><style>:root{{--w:{w}px;--h:{h}px}}{CSS}</style><body class="{theme}">{body}')
        subprocess.run([chrome, "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={d}/profile", f"--window-size={w},{h}", f"--screenshot={os.path.abspath(f'img/social/{name}.png')}", f"file://{d}/p.html"], check=True, timeout=50, capture_output=True)
