"""Draws the live tea kadai (assets/kadai.svg) and stats strip (assets/stats.svg).

Data comes from GitHub's own API. Run by .github/workflows/kadai.yml.
  menu board = latest commits     jars  = public repos
  tea glasses = active days in the last 7     plant = current streak
"""
import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape

USER = os.environ.get("GH_USER", "Susenther")
IST = timezone(timedelta(hours=5, minutes=30))
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'DejaVu Sans Mono',monospace"
QUERY = """query($u:String!){user(login:$u){
  all:repositories(ownerAffiliations:OWNER,privacy:PUBLIC){totalCount}
  repositories(first:12,ownerAffiliations:OWNER,privacy:PUBLIC,isFork:false,
    orderBy:{field:PUSHED_AT,direction:DESC}){nodes{name defaultBranchRef{target{
      ... on Commit{history(first:4){nodes{messageHeadline committedDate}}}}}}}
  contributionsCollection{contributionCalendar{totalContributions
    weeks{contributionDays{contributionCount}}}}}}"""

# ---------------------------------------------------------------- data


def fetch():
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"u": USER}}).encode(),
        headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        body = json.load(res)
    if body.get("errors"):
        raise SystemExit(body["errors"])
    return body["data"]["user"]


def summarise(user):
    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [d["contributionCount"] for w in cal["weeks"] for d in w["contributionDays"]]
    best = run = 0
    for count in days:
        run = run + 1 if count else 0
        best = max(best, run)
    # today may still be empty, so a streak is only broken by yesterday
    past = days[:-1] if days and not days[-1] else days
    streak = 0
    for count in reversed(past):
        if not count:
            break
        streak += 1
    commits = []
    for repo in user["repositories"]["nodes"]:
        ref = repo["defaultBranchRef"]
        if repo["name"].lower() == USER.lower() or not ref:
            continue  # skip this profile repo: its commits are the bot's
        for c in ref["target"]["history"]["nodes"]:
            commits.append((c["committedDate"], repo["name"], c["messageHeadline"]))
    commits.sort(key=lambda c: datetime.fromisoformat(c[0].replace("Z", "+00:00")), reverse=True)
    return {
        "commits": [(name, msg) for _, name, msg in commits[:4]],
        "repos": user["all"]["totalCount"],
        "week": sum(1 for c in days[-7:] if c),
        "streak": streak,
        "stats": [
            (cal["totalContributions"], "CONTRIBUTIONS"),
            (sum(1 for c in days if c), "ACTIVE DAYS"),
            (f"{best}d", "BEST STREAK"),
            (user["all"]["totalCount"], "PUBLIC REPOS"),
        ],
    }


# ---------------------------------------------------------------- drawing helpers

FONT = {  # 5x7 pixel glyphs, one number per row
    "0": (14, 17, 19, 21, 25, 17, 14), "1": (4, 12, 4, 4, 4, 4, 14), "2": (14, 17, 1, 6, 8, 16, 31),
    "3": (14, 17, 1, 6, 1, 17, 14), "4": (2, 6, 10, 18, 31, 2, 2), "5": (31, 16, 30, 1, 1, 17, 14),
    "6": (14, 16, 16, 30, 17, 17, 14), "7": (31, 1, 2, 4, 8, 8, 8), "8": (14, 17, 17, 14, 17, 17, 14),
    "9": (14, 17, 17, 15, 1, 1, 14), "d": (30, 17, 17, 17, 17, 17, 30), "-": (0, 0, 0, 31, 0, 0, 0),
    "S": (15, 16, 16, 14, 1, 1, 30), "U": (17, 17, 17, 17, 17, 17, 14), "E": (31, 16, 16, 30, 16, 16, 31),
    "N": (17, 25, 25, 21, 19, 19, 17), "T": (31, 4, 4, 4, 4, 4, 4), "H": (17, 17, 17, 31, 17, 17, 17),
    "R": (30, 17, 17, 30, 20, 18, 17), "A": (14, 17, 17, 31, 17, 17, 17), "K": (17, 18, 20, 24, 20, 18, 17),
    "D": (30, 17, 17, 17, 17, 17, 30), "I": (14, 4, 4, 4, 4, 4, 14), " ": (0,) * 7,
    "L": (16, 16, 16, 16, 16, 16, 31), "C": (14, 17, 16, 16, 16, 17, 14), "O": (14, 17, 17, 17, 17, 17, 14),
    "M": (17, 27, 21, 21, 17, 17, 17),
}


def box(x, y, w, h, fill, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" {extra}/>'


def pixels(text, cx, y, size, fill):
    x0 = cx - (len(text) * 6 - 1) * size / 2
    return "".join(
        box(x0 + (i * 6 + col) * size, y + row * size, size, size, fill)
        for i, ch in enumerate(text)
        for row, bits in enumerate(FONT[ch])
        for col in range(5)
        if bits >> (4 - col) & 1
    )


def sprite(rows, x, y, size, palette):
    return "".join(
        box(x + c * size, y + r * size, size, size, palette[ch])
        for r, row in enumerate(rows)
        for c, ch in enumerate(row)
        if ch != "."
    )


def clean(text, limit):
    text = "".join(ch for ch in text if ch.isprintable()).strip()
    return escape(text if len(text) <= limit else text[: limit - 1].rstrip() + "…")


# ---------------------------------------------------------------- scene

SKIES = {  # sky bands top to bottom, far hills, near hills, lamps on?
    "dawn": (("#5b6fa8", "#8f8fbd", "#d9a3a8", "#f6c79a"), "#6d6f9c", "#4a5a6e", False),
    "day": (("#5fb3e6", "#7cc3ec", "#9bd2f0", "#bfe3f5"), "#6fa38c", "#4b8464", False),
    "dusk": (("#3a2f63", "#7a3f73", "#c85f62", "#f2995a"), "#54406b", "#3a2f4d", True),
    "night": (("#0b1230", "#111a3d", "#18234b", "#202c58"), "#1b2f4c", "#12233a", True),
}


def phase(hour):
    if 5 <= hour < 8:
        return "dawn"
    if 8 <= hour < 17:
        return "day"
    return "dusk" if 17 <= hour < 19 else "night"


def backdrop(name):
    bands, far, near, _ = SKIES[name]
    out = [box(0, i * 68, 840, 69, c) for i, c in enumerate(bands)] + [box(0, 272, 840, 70, bands[3])]
    if name == "night":
        for i in range(34):
            out.append(box((i * 97) % 836, (i * 41) % 150 + 6, 3, 3, "#dfe7ff", f'class="star" style="animation-delay:{i % 7 * .5}s"'))
        out += [box(74, 40, 32, 24, "#f4e7b0"), box(78, 36, 24, 32, "#f4e7b0"), box(84, 46, 6, 6, "#d8c98c")]
    else:
        x, y, c = {"dawn": (70, 180, "#ffe3a3"), "day": (76, 38, "#ffe27a"), "dusk": (72, 170, "#ffd06b")}[name]
        out += [box(x + 4, y, 32, 40, c), box(x, y + 4, 40, 32, c)]
        for cx, cy, d in ((150, 46, 0), (20, 96, 4)):
            out.append(f'<g class="cloud" style="animation-delay:-{d}s" opacity=".75">{box(cx, cy, 64, 12, "#fff")}{box(cx + 14, cy - 8, 30, 8, "#fff")}</g>')
    for color, base, amp, step in ((far, 200, 44, 1.0), (near, 246, 26, 1.7)):
        for i in range(0, 840, 10):
            k = i / 10 * step
            rise = abs((k * 1.0) % 28 - 14) / 14 * amp + abs((k * .6) % 17 - 8.5) / 8.5 * amp * .4
            top = round((base - rise) / 5) * 5
            out.append(box(i, top, 10, 330 - top, color))
    return "".join(out)


def palm(x):
    trunk = "".join(box(x + (i // 4) * 3, 316 - i * 12, 12, 12, "#7a5236" if i % 2 else "#8b6042") for i in range(15))
    leaves = ""
    tx, ty = x + 14, 140
    for dx, dy in ((1, 0), (-1, 0), (1, -1), (-1, -1)):
        for i in range(9):
            drop = i * i * .75 - (22 if dy else 4) * min(i, 4) / 4
            leaves += box(tx + dx * i * 8 - 4, round((ty + drop) / 4) * 4, 12, 8, "#2f8f55" if i % 2 else "#3aa565")
    nuts = box(tx - 6, 144, 9, 9, "#c98a3d") + box(tx + 6, 147, 9, 9, "#a8683f")
    return trunk + f'<g class="sway" style="transform-origin:{tx}px 150px">{leaves}{nuts}</g>'


def plant(streak):
    """Grows with the streak. With no streak it is small, never dead."""
    level = 0 if streak < 1 else 1 if streak < 3 else 2 if streak < 7 else 3
    height = (18, 34, 54, 76)[level]
    out = box(184, 304, 36, 28, "#c26a43") + box(180, 296, 44, 10, "#d9805a") + box(199, 296 - height, 6, height, "#2f8f55")
    for i in range(1 + level * 2):
        y = 296 - height + i * 11
        side = -1 if i % 2 else 1
        wide = 10 + min(i, 3) * 3
        out += box(205 if side > 0 else 199 - wide, y, wide, 7, "#4fc77d" if i % 2 else "#3fb56c")
    out += box(196, 290 - height, 12, 10, "#4fc77d")
    if level == 3:
        for x, y in ((197, 210), (184, 232), (216, 222)):
            out += box(x, y, 10, 10, "#ff7aa8") + box(x + 3, y + 3, 4, 4, "#ffe27a")
    return out


def stall(data, lit):
    wall = "#2f6f6a" if not lit else "#27595a"
    o = [box(236, 112, 572, 220, wall)]
    o += [box(x, 112, 3, 220, "#000", 'opacity=".12"') for x in range(260, 806, 26)]
    # jars: one per public repo
    o.append(box(248, 172, 208, 7, "#8a5a42"))
    snacks = ("#e5a13d", "#c9553d", "#f0d28a", "#8fbf5a", "#b5764a")
    for i in range(min(data["repos"], 10)):
        x = 252 + i * 20
        o += [box(x, 148, 16, 24, "#dff1f5", 'opacity=".55"'), box(x + 2, 156, 12, 15, snacks[i % 5]), box(x + 1, 143, 14, 5, "#c0392f")]
    # tea master pouring
    skin, shirt = "#8f5a3a", "#f3efe2"
    o += [box(392, 190, 24, 8, "#1d1a26"), box(392, 198, 24, 18, skin), box(397, 203, 4, 4, "#1d1a26"), box(408, 203, 4, 4, "#1d1a26"),
          box(398, 210, 13, 3, "#1d1a26"), box(384, 218, 40, 54, shirt), box(384, 218, 40, 8, "#d9443a"),
          box(424, 220, 12, 9, shirt), box(434, 190, 9, 36, skin), box(430, 184, 18, 11, "#cfd5da"),
          box(374, 222, 10, 26, shirt), box(374, 246, 58, 8, skin), box(430, 246, 18, 13, "#cfd5da"),
          box(444, 195, 4, 52, "#c98544", 'class="pour"')]
    # counter, boiler, glasses (active days this week)
    o += [box(240, 270, 222, 62, "#a8683f"), box(236, 264, 230, 9, "#c98a5a")]
    o += [box(x, 278, 3, 50, "#7c4a2c") for x in range(262, 460, 28)]
    o += [box(286, 286, 130, 28, "#f2dfb6"), pixels("TEA KADAI", 351, 293, 2, "#7a1f1f")]
    o += [box(250, 218, 42, 46, "#d9a441"), box(250, 226, 42, 5, "#b27f2a"), box(258, 208, 26, 10, "#b27f2a"), box(292, 246, 9, 5, "#8f6420")]
    o += [box(262 + i * 8, 190 - i * 4, 4, 12, "#fff", f'class="steam" style="animation-delay:{i * .6}s"') for i in range(3)]
    for i in range(7):
        x = 306 + i * 10
        o.append(box(x, 252, 8, 12, "#e8f3f5", 'opacity=".45"'))
        if i < data["week"]:
            o.append(box(x + 1, 255, 6, 8, "#c98544"))
    # menu board: latest commits
    o += [box(478, 122, 320, 128, "#6b4433"), box(485, 129, 306, 114, "#16261f")]
    o.append(pixels("LATEST COMMITS", 638, 136, 2, "#f2c14e"))
    rows = data["commits"] or [("board", "fresh commits soon")]
    text = "".join(
        f'<text x="496" y="{170 + i * 20}" font-size="13.5" fill="#eaf3ea"><tspan fill="#f2c14e">&gt;</tspan> {clean(msg, 32)}</text>'
        for i, (_, msg) in enumerate(rows)
    )
    # coder on the bench
    coder = ("....1111......", "...111111.....", "...122222.....", "...122422.....", "...22222......", "....222.......",
             "..33333.......", ".3333333......", ".33333322....6", ".333333222266.", ".3333337777777", ".55555555.....", ".555555555....", ".......555....", ".......555....", ".......888....")
    o += [box(530, 312, 150, 7, "#a8683f"), box(540, 319, 8, 14, "#7c4a2c"), box(662, 319, 8, 14, "#7c4a2c")]
    o.append(sprite(coder, 560, 253, 5, {"1": "#1d1a26", "2": "#b0764c", "3": "#3f7fd6", "4": "#1d1a26", "5": "#39415f", "6": "#cfd8e6", "7": "#8b98a9", "8": "#7c4a2c"}))
    o += [box(660, 300, 8, 12, "#e8f3f5", 'opacity=".6"'), box(661, 303, 6, 8, "#c98544")]
    # street dog, asleep
    o += [box(716, 316, 48, 14, "#c98f54"), box(756, 308, 20, 16, "#c98f54"), box(758, 303, 6, 7, "#8f5f34"), box(768, 314, 4, 2, "#1d1a26"), box(706, 322, 12, 6, "#b27c45")]
    o.append(f'<g class="zzz" fill="#fff">{box(782, 294, 8, 2, "#fff")}{box(786, 297, 4, 2, "#fff")}{box(783, 300, 4, 2, "#fff")}{box(782, 303, 8, 2, "#fff")}</g>')
    # posts, tin roof, name board
    o += [box(230, 108, 10, 226, "#5a3a28"), box(466, 108, 8, 226, "#5a3a28"), box(804, 108, 10, 226, "#5a3a28")]
    for i, x in enumerate(range(216, 828, 18)):
        o += [box(x, 88, 18, 24, "#c94f3d" if i % 2 else "#e8dcc0"), box(x + 2, 112, 14, 5, "#a53d2f" if i % 2 else "#cbbd9c")]
    o += [box(356, 22, 334, 62, "#3a2418"), box(362, 28, 322, 50, "#f2c14e"), pixels("SUSENTHER", 523, 36, 5, "#7a1f1f")]
    # bulbs
    glow = ".32" if lit else ".0"
    for x in (330, 520, 756):
        o += [f'<circle cx="{x}" cy="130" r="64" fill="url(#glow)" opacity="{glow}" shape-rendering="auto"/>', box(x - 1, 112, 2, 10, "#1d1a26"), box(x - 5, 122, 10, 11, "#ffe9a8" if lit else "#d8dee3")]
    return "".join(o), text


def bus(lit):
    o = [box(0, 0, 190, 50, "#1f7a4d"), box(0, 0, 190, 6, "#e8dcc0"), box(0, 34, 190, 5, "#f2c14e")]
    o += [box(10 + i * 26, 11, 20, 16, "#ffe9a8" if lit else "#bfe3f5") for i in range(6)]
    o += [box(168, 11, 20, 20, "#dff1f5"), box(184, 38, 8, 6, "#ffe27a")]
    for x in (28, 140):
        o += [box(x, 42, 22, 18, "#14161f"), box(x + 7, 48, 8, 6, "#8b98a9")]
    return f'<g class="bus">{"".join(o)}</g>'


def draw_scene(data, now):
    name = phase(now.hour)
    lit = SKIES[name][3]
    shop, text = stall(data, lit)
    road = box(0, 330, 840, 22, "#8a6a4d") + box(0, 352, 840, 68, "#333744") + box(0, 352, 840, 4, "#23262f")
    road += "".join(box(x, 384, 44, 5, "#d8d2b8") for x in range(14, 840, 84))
    alt = f"Pixel art tea stall at {name} with a sign reading SUSENTHER. The menu board lists latest commits: " + "; ".join(
        f"{r}: {m}" for r, m in data["commits"])
    alt = clean(alt, 400).replace('"', "&quot;")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 420" width="840" height="420" role="img" aria-label="{alt}" font-family="{MONO}">
<style>
.star{{animation:star 3.5s steps(1) infinite}}@keyframes star{{50%{{opacity:.25}}}}
.cloud{{animation:cloud 16s ease-in-out infinite alternate}}@keyframes cloud{{to{{transform:translateX(46px)}}}}
.sway{{animation:sway 5s ease-in-out infinite alternate}}@keyframes sway{{from{{transform:rotate(-2deg)}}to{{transform:rotate(3deg)}}}}
.steam{{opacity:.15;animation:steam 2.6s ease-in-out infinite}}@keyframes steam{{50%{{opacity:.7;transform:translateY(-7px)}}}}
.pour{{animation:pour .5s steps(2) infinite}}@keyframes pour{{50%{{opacity:.7}}}}
.zzz{{animation:zzz 3s ease-in-out infinite}}@keyframes zzz{{0%{{opacity:0}}50%{{opacity:.9}}100%{{opacity:0;transform:translateY(-14px)}}}}
.bus{{transform:translate(-220px,352px);animation:bus 22s linear infinite}}@keyframes bus{{0%,25%{{transform:translate(-220px,352px)}}75%,100%{{transform:translate(860px,352px)}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>
<defs><clipPath id="frame"><rect width="840" height="420" rx="16"/></clipPath><radialGradient id="glow"><stop stop-color="#ffe9a8"/><stop offset="1" stop-color="#ffe9a8" stop-opacity="0"/></radialGradient></defs>
<g clip-path="url(#frame)"><g shape-rendering="crispEdges">{backdrop(name)}{road}{palm(84)}{shop}{plant(data["streak"])}{bus(lit)}</g>{text}</g>
</svg>'''


def draw_stats(stats):
    cells = "".join(
        f'<g shape-rendering="crispEdges">{pixels(str(v), 105 + i * 210, 24, 5, "#f2c14e")}</g>'
        f'<text x="{105 + i * 210}" y="88" fill="#a9b3bf" font-size="14">{label}</text>'
        for i, (v, label) in enumerate(stats)
    )
    alt = ", ".join(f"{label.lower()}: {v}" for v, label in stats)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 108" width="840" height="108" '
        f'role="img" aria-label="Last 12 months. {alt}" text-anchor="middle" font-family="{MONO}">'
        '<rect x="1" y="1" width="838" height="106" rx="14" fill="#0d1420" stroke="#26344a" stroke-width="2"/>'
        f"{cells}</svg>"
    )


def save(path, svg):
    with open(path, "w", encoding="utf-8") as f:
        f.write(svg)


if __name__ == "__main__":
    info = summarise(fetch())
    save("assets/kadai.svg", draw_scene(info, datetime.now(IST)))
    save("assets/stats.svg", draw_stats(info["stats"]))
