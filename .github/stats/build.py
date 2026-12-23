"""Draws the contribution graph, stats and languages panels of the profile README."""
import datetime as dt, io, re, sys, urllib.request
from html.parser import HTMLParser
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

USER = "AtoMick00"
HERE = Path(__file__).resolve().parent
ASSETS = HERE.parents[1] / "assets"

# Main language of each repo. Fixed on purpose: private repos are not readable from the Action.
LANGS = [("TypeScript", 15, "#58bdf0"), ("JavaScript", 4, "#f1d65a"), ("C#", 1, "#9a8cff"), ("Shell", 1, "#45e3b4")]
REPOS, LANGS_DATE = 22, "Dec 2026"

INK, LINE, TXT, SOFT, DIM, MINT = "#0d1117", "#30363d", "#e6edf3", "#9da7b3", "#7d8793", "#45e3b4"
HEAT = ["#1c2433", "#1f5f52", "#2a9d7c", "#45e3b4", "#b6ffe4"]
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class Calendar(HTMLParser):
    """Reads the public contribution calendar: one cell per day plus a tooltip with the count."""
    def __init__(self):
        super().__init__()
        self.cells, self.tips, self.text, self._tip, self._h2, self.heading = {}, {}, "", None, False, ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "td" and "data-date" in a:
            self.cells[a["id"]] = dt.date.fromisoformat(a["data-date"])
        elif tag == "tool-tip":
            self._tip = a.get("for")
        elif tag == "h2":
            self._h2 = True

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self._tip = None
        elif tag == "h2":
            self._h2 = False

    def handle_data(self, data):
        if self._tip:
            self.tips[self._tip] = self.tips.get(self._tip, "") + data
        elif self._h2:
            self.heading += data


def read_calendar(html):
    p = Calendar()
    p.feed(html)
    days = {}
    for key, date in p.cells.items():
        m = re.match(r"\s*([\d,]+) contribution", p.tips.get(key, ""))
        days[date] = int(m.group(1).replace(",", "")) if m else 0
    total = re.search(r"([\d,]+)\s+contribution", p.heading)
    # If GitHub changes the page, fail and keep the old images instead of drawing zeros.
    if len(days) < 300 or not total or int(total.group(1).replace(",", "")) != sum(days.values()):
        sys.exit(f"Calendar not understood: {len(days)} days, heading {p.heading.strip()!r}, sum {sum(days.values())}")
    return days


class Face:
    """Text as vector paths, so it looks the same on every device."""
    def __init__(self, weight):
        font = instantiateVariableFont(TTFont(HERE / "jetbrains-mono.woff2"), {"wght": weight})
        font.flavor = None
        data = io.BytesIO()
        font.save(data)
        self.glyphs, self.upm, self.names = font.getGlyphSet(), font["head"].unitsPerEm, font.getGlyphOrder()
        self.hb = hb.Font(hb.Face(data.getvalue()))

    def draw(self, text, x, y, size, color, anchor="start", extra=""):
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.hb, buf, {"calt": False, "liga": False})
        k = size / self.upm
        width = sum(p.x_advance for p in buf.glyph_positions) * k
        x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
        pen = SVGPathPen(self.glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            self.glyphs[self.names[info.codepoint]].draw(TransformPen(pen, (k, 0, 0, -k, x, y)))
            x += pos.x_advance * k
        return f'<path {extra} fill="{color}" d="{pen.getCommands()}"/>'


R, B, XB = Face(430), Face(700), Face(800)


def command(text, x, y, size):
    return B.draw("$", x, y, size, MINT) + R.draw(text, x + size * 1.2, y, size, TXT)


def level(n):
    return 0 if not n else 1 if n < 3 else 2 if n < 7 else 3 if n < 12 else 4


def heatmap(weeks, x, y, cell, width, label):
    """weeks: list of 7-slot columns of (date, count) or None."""
    out, month, last_x = "", None, -99
    for col, week in enumerate(weeks):
        cx = x + col * cell
        first = next(d for d in week if d)[0]
        if month is not None and first.month != month and cx - last_x > 40 and cx < x + width - 30:
            out += R.draw(MONTHS[first.month - 1], cx, y - 8, label, SOFT)
            last_x = cx
        month = first.month
        for row, day in enumerate(week):
            if day:
                out += (f'<rect class="o" style="animation-delay:{.3 + col * .03:.2f}s" x="{cx:.1f}" y="{y + row * cell:.1f}" '
                        f'width="{cell - 3:.1f}" height="{cell - 3:.1f}" rx="2" fill="{HEAT[level(day[1])]}"/>')
    return out


def panel(days, name, width, x, size, mobile):
    start, end = min(days), max(days)
    total, active = sum(days.values()), sum(1 for n in days.values() if n)
    run = longest = 0
    for date in sorted(days):
        run = run + 1 if days[date] else 0
        longest = max(longest, run)
    best = max(days, key=days.get)

    weeks = []
    sunday = start - dt.timedelta((start.weekday() + 1) % 7)
    while sunday <= end:
        week = [sunday + dt.timedelta(i) for i in range(7)]
        weeks.append([(d, days[d]) if d in days else None for d in week])
        sunday += dt.timedelta(7)

    inner = width - 2 * x
    body = command("git log --graph --since=1.year", x, size * 2.5, size)
    y = size * 2.5 + size * 2.6
    rows = [weeks[:len(weeks) // 2], weeks[len(weeks) // 2:]] if mobile else [weeks]
    cell = inner / max(map(len, rows))
    for i, part in enumerate(rows):
        body += heatmap(part, x, y, cell, inner, size * .75)
        y += 7 * cell + (size * 2 if i < len(rows) - 1 else size * 1.9)

    body += command("./stats.sh", x, y, size)
    y += size * 1.9
    stats = [(str(total), "contributions"), (str(active), "active days"), (f"{longest} days", "longest streak"),
             (str(days[best]), f"best day, {MONTHS[best.month - 1]} {best.day}")]
    per_row = 2 if mobile else 4
    for i, (value, caption) in enumerate(stats):
        cx, cy = x + i % per_row * inner / per_row, y + i // per_row * size * 3.6
        body += XB.draw(value, cx, cy + size * .6, size * 1.7, MINT) + R.draw(caption, cx, cy + size * 2.1, size * .85, SOFT)
    y += (len(stats) // per_row) * size * 3.6 + size * 1.0

    body += command("tokei --repos", x, y, size)
    y += size * 1.9
    bar_x, bar_w = (x + 108, inner - 108 - 34) if mobile else (x + 150, inner - 250)
    for lang, count, color in LANGS:
        body += B.draw(lang, x, y, size, TXT)
        body += f'<rect x="{bar_x}" y="{y - size * .75:.1f}" width="{bar_w}" height="{size * .7:.1f}" rx="3" fill="{HEAT[0]}"/>'
        body += f'<rect x="{bar_x}" y="{y - size * .75:.1f}" width="{bar_w * count / REPOS:.1f}" height="{size * .7:.1f}" rx="3" fill="{color}"/>'
        label = str(count) if mobile else f"{count} repo" + ("s" if count > 1 else "")
        body += R.draw(label, width - x, y, size * .94, SOFT, "end")
        y += size * 1.7
    y += size * .3
    note = [f"# main language of {REPOS} repos,", f"# private included, {LANGS_DATE}"] if mobile else \
           [f"# main language of each of {REPOS} repos, private ones included, {LANGS_DATE}"]
    for line in note:
        body += R.draw(line, x, y, size * .85, DIM)
        y += size * 1.3
    height = round(y + size * .2)

    css = (".o{animation:k .25s ease-out both}@keyframes k{from{opacity:0}}"
           "@media(prefers-reduced-motion:reduce){*{animation:none!important}}")
    (ASSETS / f"{name}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img">'
        f'<title>{total} contributions in the last year</title><style>{css}</style>'
        f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="11" fill="{INK}" stroke="{LINE}" stroke-width="1.5"/>{body}</svg>\n',
        encoding="utf-8")
    print(f"{name}: {total} contributions, {active} active days, streak {longest}, best {days[best]}")


if __name__ == "__main__":
    if len(sys.argv) > 1:  # local test with a saved page
        page = Path(sys.argv[1]).read_text(encoding="utf-8")
    else:
        request = urllib.request.Request(f"https://github.com/users/{USER}/contributions",
                                         headers={"X-Requested-With": "XMLHttpRequest", "User-Agent": f"{USER}-profile"})
        page = urllib.request.urlopen(request, timeout=30).read().decode()
    calendar = read_calendar(page)
    panel(calendar, "shell-stats", 840, 30, 17, False)
    panel(calendar, "shell-stats-mobile", 400, 22, 14.5, True)
