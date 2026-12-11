#!/usr/bin/env python3
"""Builds README.md and the cards in assets/ from live GitHub data.

Run by .github/workflows/profile.yml every hour. Locally: python generate.py sample.json
"""
import hashlib
import json
import math
import os
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from xml.sax.saxutils import escape

LOGIN = os.environ.get("GH_LOGIN", "yashwanth270405-creator")
IST = timezone(timedelta(hours=5, minutes=30))
MONO = "'Courier New',Courier,monospace"
BG, LINE, DIM, TEXT, GREEN = "#161b22", "#30363d", "#8b949e", "#e6edf3", "#7ee787"

QUERY = """
query($login: String!) {
  user(login: $login) {
    name login bio
    followers { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        name description stargazerCount
        primaryLanguage { name color }
        languages(first: 10) { nodes { name color } }
        defaultBranchRef { target { ... on Commit {
          history(first: 6) { nodes { messageHeadline committedDate } } } } }
      }
    }
    contributionsCollection {
      totalCommitContributions totalPullRequestContributions
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}"""


def fetch():
    if len(sys.argv) > 1:
        with open(sys.argv[1]) as f:
            return json.load(f)
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "User-Agent": LOGIN},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body.get("errors") or not body.get("data", {}).get("user"):
        sys.exit(f"GitHub API error: {body.get('errors')}")
    return body["data"]["user"]


def streaks(days):
    best = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] else 0
        best = max(best, run)
    cur = 0
    for i, d in enumerate(reversed(days)):
        if d["contributionCount"]:
            cur += 1
        elif i:  # an empty today doesn't break the streak yet
            break
    return cur, best


def model(u, now):
    repos = [r for r in u["repositories"]["nodes"] if r["name"].lower() != LOGIN.lower()]
    cc = u["contributionsCollection"]
    days = [d for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    cur, best = streaks(days)
    commits = []
    for r in repos:
        target = (r.get("defaultBranchRef") or {}).get("target") or {}
        for c in (target.get("history") or {}).get("nodes", []):
            commits.append((c["committedDate"], f"{r['name']}: {c['messageHeadline']}"))
    langs = {}
    for r in repos:
        for lang in r["languages"]["nodes"]:
            langs.setdefault(lang["name"], [lang["color"] or DIM, 0])[1] += 1
    top_lang = max(langs, key=lambda k: langs[k][1]) if langs else None
    bio = u.get("bio") or " ".join(filter(None, [
        f"{top_lang} developer." if top_lang else "",
        f"Working on {repos[0]['name']} right now." if repos else "",
    ]))
    return {
        "name": u.get("name") or u["login"],
        "login": u["login"],
        "bio": bio,
        "followers": u["followers"]["totalCount"],
        "repo_count": u["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in repos),
        "commits_year": cc["totalCommitContributions"],
        "prs": cc["totalPullRequestContributions"],
        "days": days,
        "streak": cur,
        "best": best,
        "this_year": sum(d["contributionCount"] for d in days if d["date"].startswith(str(now.year))),
        "commits": [m for _, m in sorted(commits, reverse=True)][:8],
        "langs": sorted(langs.items(), key=lambda kv: -kv[1][1]),
        "repos": repos[:4],
    }


# ---------- drawing helpers ----------

def svg(w, h, body, extra=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'shape-rendering="crispEdges" {extra}>{body}</svg>\n')


def rect(x, y, w, h, fill, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" {extra}/>'


def text(x, y, s, size=12, fill=TEXT, extra=""):
    return f'<text x="{x}" y="{y}" font-family="{MONO}" font-size="{size}" fill="{fill}" {extra}>{escape(s)}</text>'


def cut(s, n):
    return s if len(s) <= n else s[: n - 1] + "…"


def wrap(s, n, lines):
    out, line = [], ""
    for word in (s or "").split():
        if len(line) + len(word) + 1 > n:
            out.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    out.append(line)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = cut(out[-1] + " …", n)
    return [l for l in out if l]


def card(w, h, body):
    return svg(w, h, rect(1, 1, w - 2, h - 2, BG, f'rx="8" stroke="{LINE}" stroke-width="1.5"') + body)


def identicon(seed, x, y, size, bg="#ffffff"):
    """GitHub-style 5x5 mirrored pixel avatar."""
    h = hashlib.md5(seed.encode()).hexdigest()
    color = f"hsl({int(h[:3], 16) % 360},55%,55%)"
    cell = size / 6
    parts = [rect(x, y, size, size, bg, 'rx="4"')]
    for row in range(5):
        for col in range(3):
            if int(h[3 + row * 3 + col], 16) % 2 == 0:
                for c in {col, 4 - col}:
                    parts.append(rect(round(x + cell / 2 + c * cell, 1), round(y + cell / 2 + row * cell, 1),
                                      round(cell, 1) + 0.5, round(cell, 1) + 0.5, color))
    return "".join(parts)


# ---------- cards ----------

def room(m, now):
    night = now.hour < 6 or now.hour >= 19
    p = [rect(0, 0, 840, 300, "#1e2338")]
    p += [rect(x, 0, 2, 230, "#252c47") for x in range(20, 840, 40)]
    # floor
    p.append(rect(0, 230, 840, 70, "#5a3a28"))
    p += [rect(0, y, 840, 3, "#43291c") for y in (247, 265, 283)]
    p += [rect(x + (y % 2) * 60, y - 15, 3, 15, "#43291c") for y in (247, 265, 283) for x in range(40, 840, 120)]
    # window: sun by day, moon and stars by night (IST)
    p.append(rect(36, 26, 158, 118, "#3b2a20"))
    p.append(rect(44, 34, 142, 102, "#14214a" if night else "#6ec6ff"))
    if night:
        p.append(rect(140, 48, 20, 20, "#f4f1c9"))
        p.append(rect(150, 44, 14, 18, "#14214a"))
        p += [rect(x, y, 3, 3, "#ffffff") for x, y in ((62, 52), (96, 70), (120, 100), (70, 112), (168, 104))]
    else:
        p.append(rect(126, 50, 26, 22, "#ffd84a"))
        p.append(rect(122, 54, 34, 14, "#ffd84a"))
    p.append(rect(112, 34, 6, 102, "#3b2a20"))
    p.append(rect(44, 82, 142, 6, "#3b2a20"))
    p.append(rect(28, 144, 174, 8, "#6b4a35"))
    # name plate
    p.append(rect(290, 18, 260, 40, "#f3e6c4", 'stroke="#2b2b2b" stroke-width="3"'))
    p.append(text(420, 45, cut(m["name"].upper(), 18), 20, "#222", 'text-anchor="middle" font-weight="bold" letter-spacing="2"'))
    # clock shows the IST time of this update
    cx, cy = 770, 52
    p.append(f'<circle cx="{cx}" cy="{cy}" r="24" fill="#f3e6c4" stroke="#2b2b2b" stroke-width="3" shape-rendering="auto"/>')
    for length, angle, w in ((12, (now.hour % 12 + now.minute / 60) * 30, 3), (18, now.minute * 6, 2)):
        a = math.radians(angle - 90)
        p.append(f'<line x1="{cx}" y1="{cy}" x2="{cx + length * math.cos(a):.1f}" y2="{cy + length * math.sin(a):.1f}" '
                 f'stroke="#2b2b2b" stroke-width="{w}" stroke-linecap="round" shape-rendering="auto"/>')
    # shelves: one book per language, coloured with GitHub's language colour
    for sy in (128, 186):
        p.append(rect(640, sy, 170, 6, "#6b4a35"))
    for i, (lang, (color, _)) in enumerate(m["langs"][:20]):
        shelf_y = 128 if i < 10 else 186
        bh = 24 + int(hashlib.md5(lang.encode()).hexdigest()[:2], 16) % 10
        p.append(rect(648 + (i % 10) * 16, shelf_y - bh, 12, bh, color, f'stroke="#0d1117" stroke-width="1"'))
    # chair (drawn first so the desk sits in front of it)
    p.append(rect(398, 150, 46, 40, "#2d3340"))
    p.append(rect(392, 198, 58, 7, "#2d3340"))
    p.append(rect(418, 205, 6, 20, "#2d3340"))
    p.append(rect(400, 225, 42, 5, "#2d3340"))
    # lamp
    p.append(rect(272, 112, 5, 70, "#2b2f3a"))
    p.append(f'<polygon points="256,98 294,98 300,116 250,116" fill="#f2c94c"/>')
    p.append(f'<polygon points="250,116 300,116 330,182 222,182" fill="#f2c94c" opacity="{0.18 if night else 0}"/>')
    # desk, monitor, mug
    p.append(rect(240, 182, 350, 10, "#7a5236"))
    p += [rect(x, 192, 10, 38, "#5e3e29") for x in (252, 568)]
    p.append(rect(298, 70, 238, 108, "#2b2f3a"))
    p.append(rect(306, 78, 222, 92, "#0b1020"))
    p.append(rect(408, 178, 18, 4, "#2b2f3a"))
    p.append(rect(548, 164, 14, 18, "#e8e8e8"))
    p.append(rect(562, 168, 5, 9, "none", 'stroke="#e8e8e8" stroke-width="2"'))
    # monitor: scrolling git log of the latest commits
    lines = ["$ git log --oneline"] + ([cut(c, 38) for c in m["commits"]] or ["(no commits yet)"])
    step = 12
    rows = "".join(text(312, 92 + i * step, l, 9, "#7CFC9A" if i == 0 else "#a5f3c4") for i, l in enumerate(lines))
    loop = len(lines) * step
    p.append('<clipPath id="screen"><rect x="306" y="78" width="222" height="92"/></clipPath>')
    p.append(f'<g clip-path="url(#screen)"><g>{rows}<g transform="translate(0 {loop})">{rows}</g>'
             f'<animateTransform attributeName="transform" type="translate" from="0 0" to="0 -{loop}" '
             f'dur="{len(lines) * 2}s" repeatCount="indefinite"/></g></g>')
    # plant
    p.append(rect(96, 196, 34, 34, "#b5653a"))
    p.append(rect(92, 192, 42, 6, "#9b5330"))
    p.append(rect(111, 150, 4, 42, "#3f9a4a"))
    p += [rect(x, y, 14, 6, "#4caf50") for x, y in ((97, 160), (115, 168), (97, 176), (115, 152))]
    # sleeping cat with floating z
    p.append(rect(680, 212, 44, 16, "#e0943a"))
    p.append(rect(720, 206, 18, 16, "#e0943a"))
    p += [rect(x, 202, 5, 5, "#e0943a") for x in (721, 732)]
    p.append(rect(664, 220, 20, 5, "#e0943a"))
    p.append(rect(728, 213, 6, 2, "#5a3a28"))
    p.append(f'<text x="744" y="196" font-family="{MONO}" font-size="14" fill="#c9d1d9">z'
             '<animate attributeName="opacity" values="0;1;0" dur="3s" repeatCount="indefinite"/></text>')
    return svg(840, 300, "".join(p), 'role="img"')


def about(m):
    p = [text(28, 34, "> ABOUT", 12, GREEN, 'letter-spacing="2"'),
         text(28, 68, m["name"], 24, TEXT, 'font-weight="bold"')]
    p += [text(28, 94 + i * 17, l, 13, "#c9d1d9") for i, l in enumerate(wrap(m["bio"], 62, 2))]
    p.append(text(28, 146, f"{m['followers']} followers · {m['repo_count']} repositories · ★ {m['stars']} stars", 11, DIM))
    p.append(identicon(m["login"], 716, 26, 100))
    return card(840, 166, "".join(p))


def stats(m):
    items = [(m["commits_year"], "COMMITS"), (m["prs"], "PULL REQS"), (m["stars"], "STARS"), (f"{m['best']}D", "BEST STREAK")]
    p = []
    for i, (v, label) in enumerate(items):
        x = 28 + i * 205
        p.append(text(x, 44, str(v), 28, TEXT, 'font-weight="bold"'))
        p.append(text(x, 66, label, 11, DIM, 'letter-spacing="1"'))
    return card(840, 84, "".join(p))


def project(r):
    p = [identicon(r["name"], 18, 24, 64, "#21262d"),
         text(96, 38, cut(r["name"], 26), 13, TEXT, 'font-weight="bold"')]
    p += [text(96, 58 + i * 15, l, 11, DIM) for i, l in enumerate(wrap(r["description"] or "No description yet.", 36, 3))]
    p.append(text(96, 124, f"★ {r['stargazerCount']}", 12, GREEN))
    lang = r.get("primaryLanguage")
    if lang:
        p.append(f'<circle cx="{392 - len(lang["name"]) * 6.6 - 10}" cy="120" r="5" fill="{lang["color"] or DIM}" shape-rendering="auto"/>')
        p.append(text(392, 124, lang["name"], 11, DIM, 'text-anchor="end"'))
    return card(410, 142, "".join(p))


def activity(m, now):
    days = m["days"][-7 * 22:]
    top = max([d["contributionCount"] for d in days] + [1])
    shades = ["#21262d", "#0e4429", "#006d32", "#26a641", "#39d353"]
    p = [text(28, 34, "> ACTIVITY", 12, GREEN, 'letter-spacing="2"')]
    first = date.fromisoformat(days[0]["date"]).weekday() + 1 if days else 0  # GitHub weeks start on Sunday
    for i, d in enumerate(days):
        slot = i + first % 7
        c = d["contributionCount"]
        level = 0 if not c else min(4, 1 + int(3 * c / top))
        p.append(rect(28 + (slot // 7) * 16, 50 + (slot % 7) * 16, 12, 12, shades[level], 'rx="2"'))
    rows = [("CURRENT STREAK", f"{m['streak']} day{'s' * (m['streak'] != 1)}"),
            ("BEST STREAK", f"{m['best']} day{'s' * (m['best'] != 1)}"),
            ("THIS YEAR", str(m["this_year"]))]
    for i, (label, value) in enumerate(rows):
        p.append(text(600, 58 + i * 46, label, 10, DIM, 'letter-spacing="1"'))
        p.append(text(600, 78 + i * 46, value, 17, TEXT, 'font-weight="bold"'))
    p.append(text(812, 196, f"updated {now:%d %b %Y, %H:%M} IST", 10, "#484f58", 'text-anchor="end"'))
    return card(840, 208, "".join(p))


def readme(m):
    url = f"https://github.com/{m['login']}"
    cards = [f'<a href="{url}/{r["name"]}"><img src="assets/project-{i}.svg" width="49%" alt="{escape(r["name"])}"></a>'
             for i, r in enumerate(m["repos"])]
    return f"""<!-- Generated by generate.py every hour. Edit the template in generate.py, not this file. -->
<p align="center">
  <img src="assets/room.svg" width="100%" alt="Pixel art room. The monitor scrolls my latest commits.">
</p>

<p align="center"><sub>The monitor scrolls my latest commits; the shelf holds a book for each language I write.</sub></p>

<img src="assets/about.svg" width="100%" alt="About {escape(m['name'])}">

<img src="assets/stats.svg" width="100%" alt="GitHub stats">

### `> PROJECTS`

<p>
  {chr(10).join("  " + c for c in cards).strip()}
</p>

<img src="assets/activity.svg" width="100%" alt="Contribution activity and streaks">

<!-- Replace with your real links -->
<p align="center">
  <a href="https://www.linkedin.com/in/YOUR-LINKEDIN">LinkedIn</a> ·
  <a href="mailto:YOUR-EMAIL">Email</a>
</p>
"""


def main():
    now = datetime.now(IST)
    m = model(fetch(), now)
    os.makedirs("assets", exist_ok=True)
    files = {"room": room(m, now), "about": about(m), "stats": stats(m), "activity": activity(m, now)}
    files.update({f"project-{i}": project(r) for i, r in enumerate(m["repos"])})
    for name, body in files.items():
        with open(f"assets/{name}.svg", "w") as f:
            f.write(body)
    with open("README.md", "w") as f:
        f.write(readme(m))


if __name__ == "__main__":
    main()
