"""python3 -I docs/diagrams.py: draws the architecture and analysis diagrams, for light and dark pages."""
import os
from html import escape
os.chdir(os.path.dirname(os.path.abspath(__file__)))
THEMES = {"light": dict(bg="#ffffff", ink="#191919", soft="#666666", line="#8a8a8a", group="#f5f5f5", box="#ffffff", edge="#cfcfcf", blue="#257de0", tint="#e8f1fd", orange="#f47230", warm="#fdeee6"),
          "dark": dict(bg="#191919", ink="#efefef", soft="#a8a8a8", line="#8a8a8a", group="#222222", box="#2b2b2b", edge="#4a4a4a", blue="#338ced", tint="#1b2f47", orange="#e76624", warm="#42281b")}
def draw(name, label, w, h, f):
    for mode, t in THEMES.items():
        b = []
        def text(x, y, s, c="ink", a="middle", size=13, bold=False): b.append(f'<text x="{x}" y="{y}" text-anchor="{a}" fill="{t[c]}" font-size="{size}"{" font-weight=\"600\"" if bold else ""}>{escape(s)}</text>')
        def group(x, y, w, h, s): b.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{t["group"]}" stroke="{t["edge"]}"/>'); text(x + 14, y + 22, s, "soft", "start", 12.5, True)
        def box(x, y, w, h, title, *more, kind=None):
            fill, edge = {"blue": ("tint", "blue"), "warm": ("warm", "orange")}.get(kind, ("box", "edge"))
            b.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" fill="{t[fill]}" stroke="{t[edge]}" stroke-width="1.3"/>'); top = y + h / 2 + 5 - 8.5 * len(more)
            text(x + w / 2, top, title, bold=True, size=14)
            for i, s in enumerate(more): text(x + w / 2, top + 17 * (i + 1), s, "soft", size=12)
        def arrow(path, s="", x=0, y=0, a="middle"):
            b.append(f'<path d="{path}" fill="none" stroke="{t["line"]}" stroke-width="1.6" marker-end="url(#a)"/>')
            if s: text(x, y, s, "soft", a, 12)
        f(text, group, box, arrow)
        open(f"img/{name}-{mode}.svg", "w").write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(label)}" font-family="system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif">\n'
            f'<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{t["line"]}"/></marker></defs>\n<rect width="{w}" height="{h}" rx="8" fill="{t["bg"]}"/>\n' + "\n".join(b) + "\n</svg>\n")
def architecture(text, group, box, arrow):
    box(150, 16, 200, 46, "Apps", "send events"); box(550, 16, 200, 46, "People, dashboard", "ask questions")
    group(20, 112, 860, 268, "out/server: one process")
    box(150, 146, 600, 48, "HTTP workers", "check and decode requests", kind="blue")
    arrow("M250 62V144", "POST /insert", 260, 92, "start"); arrow("M650 62V144", "POST /analytics, /query", 660, 92, "start")
    box(150, 244, 200, 62, "Committer", "one task: joins waiting", "requests into one flush", kind="blue")
    box(400, 244, 150, 62, "New rows", "in memory")
    box(600, 244, 240, 62, "Query engine", "4 large + 8 small at once,", "sharing all cores", kind="blue")
    arrow("M250 194V242", "rows", 260, 223, "start"); arrow("M700 194V242", "two lanes", 710, 223, "start")
    arrow("M350 275H398"); arrow("M550 275H598"); text(374, 234, "after the flush", "soft", size=12)
    box(330, 328, 200, 38, "Sealer: packs into blocks", kind="blue"); arrow("M300 306V347H328", "1M rows logged", 292, 351, "end")
    group(20, 428, 860, 112, "Database directory")
    box(150, 460, 150, 62, "wal.N", "the log", kind="warm"); box(340, 460, 150, 62, "MANIFEST", "what counts", kind="warm"); box(510, 460, 190, 62, "index, ids, dict .pak", "index, key hashes, texts", kind="warm"); box(715, 460, 145, 62, "data.pak", "compressed blocks", kind="warm")
    arrow("M180 306V458", "append, flush", 170, 412, "end"); arrow("M415 366V458", "replace in one step", 405, 412, "end"); arrow("M490 366V392H740V458"); arrow("M605 392V458", "append, flush", 615, 412, "start")
    arrow("M800 460V308", "memory map", 808, 412, "start")
def analysis(text, group, box, arrow):
    text(20, 28, "funnel view>cart>purchase platform=ios last=30d", a="start", size=14, bold=True); text(880, 28, "blue steps run on all cores", "soft", "end", 12.5)
    for i, (a, *m) in enumerate([("Skip", "blocks outside the", "time range"), ("Unpack", "only the columns", "needed, with SIMD"), ("Scatter", "matching rows into", "512 parts by user"), ("Walk", "each user's events", "once, in order"), ("Add up", "the parts'", "counts")]):
        box(20 + i * 178, 48, 148, 76, a, *m, kind="blue" if 0 < i < 4 else None)
        if i: arrow(f"M{i * 178 - 10} 86H{i * 178 + 18}")
draw("architecture", "Architecture: HTTP workers pass inserts to one committer, which writes the log; a sealer packs rows into blocks; queries read blocks and new rows", 900, 556, architecture)
draw("analysis", "An analysis: skip blocks, unpack columns, scatter by user, walk each user's events, add up", 900, 140, analysis)
