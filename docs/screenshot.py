"""python3 -I docs/screenshot.py CAPTURE OUT.svg TITLE: draws a terminal screen saved with `tmux capture-pane -e -p`.
Block characters become rectangles, so that bars have no gaps whatever font the viewer has."""
import re, sys
from html import escape
W, H, PAD, BAR = 8.4, 18, 14, 34
SEAM = 0.5  # blocks overlap the next ones by this much, or thin lines show between them when the picture is scaled
FG, BG = "#efefef", "#191919"
lines = open(sys.argv[1], encoding="utf-8").read().rstrip("\n").split("\n")
def cube(n):
    if n < 16: return ["#000000", "#cd3131", "#0dbc79", "#e5e510", "#2472c8", "#bc3fbc", "#11a8cd", "#e5e5e5"][n % 8]
    if n > 231: v = 8 + (n - 232) * 10; return f"#{v:02x}{v:02x}{v:02x}"
    n -= 16; return "#" + "".join(f"{(0 if c == 0 else 55 + c * 40):02x}" for c in (n // 36, n // 6 % 6, n % 6))
def style(codes, s):
    c = [int(x or 0) for x in codes.split(";")]; i = 0
    while i < len(c):
        x = c[i]
        if x == 0: s = dict(fg=FG, bg=BG, b=False, rev=False, dim=False)
        elif x == 1: s = {**s, "b": True}
        elif x == 2: s = {**s, "dim": True}
        elif x == 22: s = {**s, "b": False, "dim": False}
        elif x in (7, 27): s = {**s, "rev": x == 7}
        elif x == 39: s = {**s, "fg": FG}
        elif x == 49: s = {**s, "bg": BG}
        elif 30 <= x <= 37: s = {**s, "fg": cube(x - 30)}
        elif 40 <= x <= 47: s = {**s, "bg": cube(x - 40)}
        elif x in (38, 48):
            k = "fg" if x == 38 else "bg"
            if c[i + 1] == 2: s = {**s, k: "#%02x%02x%02x" % tuple(c[i + 2:i + 5])}; i += 4
            else: s = {**s, k: cube(c[i + 2])}; i += 2
        i += 1
    return s
rects, texts, cols = [], [], 0
def rect(x, y, w, h, f): rects.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" fill="{f}"/>')
s = style("0", {})
for row, line in enumerate(lines):
    y = BAR + PAD + row * H
    cells = []
    for part in re.split(r"(\x1b\[[0-9;]*m)", line):
        if part.startswith("\x1b["): s = style(part[2:-1], s); continue
        for ch in re.sub(r"\x1b.", "", part):
            cells.append((ch, s)); cols = max(cols, len(cells))
    i = 0
    while i < len(cells):
        st = cells[i][1]; j = i
        while j < len(cells) and cells[j][1] == st: j += 1
        fg, bg = (st["bg"], st["fg"]) if st["rev"] else (st["fg"], st["bg"])
        if bg != BG: rect(PAD + i * W, y, (j - i) * W, H, bg)
        k = i
        while k < j:
            o = ord(cells[k][0]); m = k
            while m < j and cells[m][0] == cells[k][0]: m += 1
            x, w = PAD + k * W, (m - k) * W
            if 0x2581 <= o <= 0x2588: h = H * (o - 0x2580) / 8; rect(x, y + H - h, w + SEAM * (o == 0x2588), h + SEAM, fg)
            elif 0x2589 <= o <= 0x258F:
                for q in range(k, m): rect(PAD + q * W, y, W * (0x2590 - o) / 8, H, fg)
            elif o == 0x2594: rect(x, y, w, 1, fg)
            elif cells[k][0] != " ":
                # Each word is placed on its own, so columns line up in any monospace font.
                m = k
                while m < j and cells[m][0] != " " and not 0x2580 <= ord(cells[m][0]) <= 0x259F: m += 1
                word = "".join(c for c, _ in cells[k:m])
                texts.append(f'<text x="{PAD + k * W:.2f}" y="{y + 13.5:.2f}" textLength="{len(word) * W:.2f}" lengthAdjust="spacingAndGlyphs" fill="{fg}"' + (' font-weight="700"' if st["b"] else "") + (' opacity=".6"' if st["dim"] else "") + f">{escape(word)}</text>")
            k = m
        i = j
width, height = PAD * 2 + cols * W, BAR + PAD * 2 + len(lines) * H
dots = "".join(f'<circle cx="{18 + i * 18}" cy="{BAR / 2}" r="5.5" fill="{c}"/>' for i, c in enumerate(("#ff5f57", "#febc2e", "#28c840")))
open(sys.argv[2], "w", encoding="utf-8").write(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" width="{width:.0f}" height="{height:.0f}" font-family="Menlo, Consolas, 'DejaVu Sans Mono', monospace" font-size="13.5">
<rect width="100%" height="100%" rx="10" fill="{BG}"/><path d="M0 {BAR}V10a10 10 0 0 1 10-10H{width - 10:.0f}a10 10 0 0 1 10 10V{BAR}z" fill="#2b2b2b"/>{dots}
<text x="{width / 2:.0f}" y="{BAR / 2 + 4.5}" text-anchor="middle" fill="#9c9c9c" font-family="system-ui, sans-serif" font-size="12.5">{escape(sys.argv[3])}</text>
''' + "\n".join(rects + texts) + "\n</svg>\n")
