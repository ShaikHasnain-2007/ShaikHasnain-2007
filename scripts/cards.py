#!/usr/bin/env python3
"""
cards.py - render GitHub stat, whoami terminal, and repo cards as SVGs. Stdlib only.

Replaces github-readme-stats / github-profile-trophy / streak-stats, which are
shared public instances that go down (503), run out of quota (402) or time out.
These are files in your own repo, so they render as long as GitHub renders.

    python scripts/cards.py --user ShaikHasnain-2007 --out assets

Writes:
  - <out>/whoami-card-{dark,light}.svg
  - <out>/card-stats-{dark,light}.svg
  - <out>/card-<repo>-{dark,light}.svg for each repo in assets/projects.json

Star and fork counts come from the live API on every run. Descriptions, index
numbers, and tech stack pills come from projects.json when set.

A token in $GITHUB_TOKEN unlocks live contribution and streak numbers (they need
the GraphQL API). Without one, cards.py falls back to assets/stats-cache.json
if present, or omits those three tiles.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

UA = {"User-Agent": "cards.py"}

THEMES = {
    "dark": {
        "canvas_bg": "#0D1117",
        "card_bg": "#111111",
        "border": "#22262C",
        "title": "#F3F4F6",
        "text": "#D1D5DB",
        "muted": "#8B949E",
        "value": "#F3F4F6",
        "accent": "#F59E0B",
        "accent_bright": "#FBBF24",
        "accent_bg": "#1F1910",
        "accent_border": "#452B06",
        "pill_bg": "#181A1F",
        "pill_border": "#22262C",
        "sheen": "#FFFFFF",
        "sheen_opacity": "0.07",
    },
    "light": {
        "canvas_bg": "#FFFFFF",
        "card_bg": "#F6F8FA",
        "border": "#D0D7DE",
        "title": "#1F2328",
        "text": "#374151",
        "muted": "#57606A",
        "value": "#1F2328",
        "accent": "#D97706",
        "accent_bright": "#B45309",
        "accent_bg": "#FEF3C7",
        "accent_border": "#F59E0B",
        "pill_bg": "#FFFFFF",
        "pill_border": "#D0D7DE",
        "sheen": "#D97706",
        "sheen_opacity": "0.08",
    },
}

FONT = "ui-sans-serif,-apple-system,Segoe UI,Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

# Octicon outlines, drawn on a 16x16 grid.
ICON_STAR = (
    "M8 .25a.75.75 0 01.673.418l1.882 3.815 4.21.612a.75.75 0 01.416 1.279l-3.046 "
    "2.97.719 4.192a.75.75 0 01-1.088.791L8 12.347l-3.766 1.98a.75.75 0 "
    "01-1.088-.79l.72-4.194L.818 6.374a.75.75 0 01.416-1.28l4.21-.611L7.327.668A.75.75 0 018 .25z"
)
ICON_FORK = (
    "M5 5.372v.878c0 .414.336.75.75.75h4.5a.75.75 0 00.75-.75v-.878a2.25 2.25 0 "
    "111.5 0v.878a2.25 2.25 0 01-2.25 2.25h-1.5v2.128a2.251 2.251 0 11-1.5 "
    "0V8.5h-1.5A2.25 2.25 0 013.5 6.25v-.878a2.25 2.25 0 111.5 0zM5 3.25a.75.75 0 "
    "10-1.5 0 .75.75 0 001.5 0zm6.75.75a.75.75 0 100-1.5.75.75 0 000 1.5zm-3 "
    "8.75a.75.75 0 100-1.5.75.75 0 000 1.5z"
)


def icon(path: str, x: float, y: float, size: float, fill: str) -> str:
    s = size / 16
    return (
        f'<path transform="translate({x:.1f},{y:.1f}) scale({s:.3f})" '
        f'fill="{fill}" d="{path}"/>'
    )


# --------------------------------------------------------------------------- #
# api
# --------------------------------------------------------------------------- #


def rest(path: str, token: str | None):
    req = urllib.request.Request("https://api.github.com" + path, headers=dict(UA))
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def graphql(query: str, variables: dict, token: str):
    body = json.dumps({"query": query, "variables": variables}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={
            **UA,
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


CONTRIB_QUERY = """
query($login:String!){
  user(login:$login){
    contributionsCollection{
      contributionCalendar{
        totalContributions
        weeks{ contributionDays{ date contributionCount } }
      }
    }
  }
}
"""


def fetch_contributions(user: str, token: str | None):
    """Return (total, current_streak, longest_streak) or None without a token."""
    if not token:
        return None
    try:
        data = graphql(CONTRIB_QUERY, {"login": user}, token)
    except urllib.error.HTTPError as e:
        print(f"  contributions unavailable (HTTP {e.code})", file=sys.stderr)
        return None
    if data.get("errors"):
        print(
            f"  contributions unavailable: {data['errors'][0].get('message')}",
            file=sys.stderr,
        )
        return None

    cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = [
        (dt.date.fromisoformat(d["date"]), d["contributionCount"])
        for w in cal["weeks"]
        for d in w["contributionDays"]
    ]
    days.sort()

    longest = run = 0
    for _, c in days:
        run = run + 1 if c > 0 else 0
        longest = max(longest, run)

    current = 0
    for date, c in reversed(days):
        if c > 0:
            current += 1
        elif date != days[-1][0]:
            break
    return cal["totalContributions"], current, longest


# --------------------------------------------------------------------------- #
# svg helpers
# --------------------------------------------------------------------------- #


def esc(s: str) -> str:
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def text_width(s: str, size: float, mono: bool = False) -> float:
    return len(s) * size * (0.60 if mono else 0.54)


def wrap(text: str, size: float, max_w: float, max_lines: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if text_width(trial, size) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
            if len(lines) == max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if len(lines) == max_lines and words:
        used = len(" ".join(lines).split())
        if used < len(words):
            while lines and text_width(lines[-1] + "…", size) > max_w:
                lines[-1] = lines[-1].rsplit(" ", 1)[0]
            lines[-1] += "…"
    return lines


def frame(
    w: int,
    h: int,
    bg: str,
    border: str,
    body: str,
    label: str,
    rx: int = 12,
    extra_head: str = "",
) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
        f'width="{w}" height="{h}" role="img" aria-label="{esc(label)}" '
        f'font-family="{FONT}">'
        f"{extra_head}"
        f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="{rx}" '
        f'fill="{bg}" stroke="{border}"/>'
        f"{body}</svg>"
    )


# --------------------------------------------------------------------------- #
# cards
# --------------------------------------------------------------------------- #


def render_whoami(theme: str) -> str:
    c = THEMES[theme]
    W, H = 860, 250
    pad = 24

    rows = [
        ("edu", "B.Tech CSE (AI/ML) at SRM University-AP", False),
        ("focus", "Building AI/ML systems, full-stack apps, and Unity/WebXR experiences", False),
        ("site", "shaikhasnain0709.web.app", True),
        ("hacks", "QC² (QML)  ·  Code to Connect (SafeEcho)  ·  HackSRM Vibecraft (CampusX)", False),
        ("hoops", 'Former District-Level Basketball Player — "You need to run before you can walk"', False),
    ]

    css = (
        "<style>"
        "@keyframes blink{0%,49%{opacity:1}50%,100%{opacity:0}}"
        "@keyframes pulse{0%,100%{opacity:.8;transform:scale(1)}50%{opacity:.15;transform:scale(2.1)}}"
        "@keyframes dotglow{0%,100%{opacity:1}50%{opacity:.65}}"
        ".cur{animation:blink 1s steps(2,start) infinite}"
        ".p-ring{transform-box:fill-box;transform-origin:center;animation:pulse 2.4s ease-in-out infinite}"
        ".p-dot{animation:dotglow 2.4s ease-in-out infinite}"
        "</style>"
    )

    prompt_str = "~$ cat about.txt"
    cursor_x = pad + text_width(prompt_str, 13.5, mono=True) + 6

    out = [
        # Window chrome bar
        '<circle cx="22" cy="19" r="5" fill="#FF5F56" opacity="0.85"/>',
        '<circle cx="40" cy="19" r="5" fill="#FFBD2E" opacity="0.85"/>',
        '<circle cx="58" cy="19" r="5" fill="#27C93F" opacity="0.85"/>',
        f'<text x="{W / 2:.0f}" y="23" text-anchor="middle" font-family="{MONO}" '
        f'font-size="11.5" fill="{c["muted"]}">shaikhasnain@srm-ap: ~/whoami</text>',
        f'<line x1="0.5" y1="38" x2="{W - 0.5}" y2="38" stroke="{c["border"]}"/>',
        # Prompt line + blinking amber block cursor
        f'<text x="{pad}" y="68" font-family="{MONO}" font-size="13.5" font-weight="700" '
        f'fill="{c["accent"]}">~$ <tspan fill="{c["title"]}" font-weight="600">cat about.txt</tspan></text>',
        f'<rect class="cur" x="{cursor_x:.1f}" y="56.5" width="8" height="13.5" rx="1.5" fill="{c["accent"]}"/>',
    ]

    # Top-right status pill with breathing/pulsing amber dot
    badge_txt = "SRM-AP · AI/ML"
    bw = text_width(badge_txt, 10.5, mono=True) + 24
    bx = W - pad - bw
    out.append(
        f'<rect x="{bx:.1f}" y="52" width="{bw:.1f}" height="22" rx="6" '
        f'fill="{c["accent_bg"]}" stroke="{c["accent_border"]}"/>'
        f'<circle class="p-ring" cx="{bx + 11:.1f}" cy="63" r="3" fill="{c["accent"]}"/>'
        f'<circle class="p-dot" cx="{bx + 11:.1f}" cy="63" r="3" fill="{c["accent_bright"]}"/>'
        f'<text x="{bx + 20:.1f}" y="66.5" font-family="{MONO}" font-size="10.5" '
        f'font-weight="600" fill="{c["accent_bright"]}">{badge_txt}</text>'
    )

    out.append(
        f'<line x1="{pad}" y1="86" x2="{W - pad}" y2="86" '
        f'stroke="{c["border"]}" stroke-dasharray="3 3"/>'
    )

    y = 114
    for key, val, highlight in rows:
        val_color = c["accent_bright"] if highlight else c["text"]
        out.append(
            f'<text x="{pad}" y="{y}" font-family="{MONO}" font-size="12.5" '
            f'font-weight="600" fill="{c["accent"]}">{esc(key)}</text>'
        )
        out.append(
            f'<text x="{pad + 70}" y="{y}" font-family="{MONO}" font-size="12.5" '
            f'fill="{c["muted"]}">›</text>'
        )
        out.append(
            f'<text x="{pad + 90}" y="{y}" font-size="13.5" '
            f'font-weight="{"600" if highlight else "400"}" fill="{val_color}">{esc(val)}</text>'
        )
        y += 28

    return frame(
        W,
        H,
        c["card_bg"],
        c["border"],
        "".join(out),
        "Shaik Hasnain whoami terminal",
        extra_head=css,
    )


def render_stats(user: str, stats: list[tuple[str, str]], theme: str) -> str:
    c = THEMES[theme]
    pad = 24
    tiles = [(v, k) for k, v in stats]
    cols = 3
    rows = (len(tiles) + cols - 1) // cols
    rh, W = 68, 460
    H = pad + 62 + (rows - 1) * rh + 22 + pad
    tw = (W - 2 * pad) / cols

    out = [
        f'<circle cx="{pad + 5}" cy="{pad + 9}" r="4.5" fill="{c["accent"]}"/>',
        f'<text x="{pad + 18}" y="{pad + 14}" font-size="15" font-weight="700" '
        f'fill="{c["title"]}">{esc(user)}</text>',
        f'<text x="{W - pad}" y="{pad + 13}" font-family="{MONO}" font-size="10.5" '
        f'text-anchor="end" fill="{c["muted"]}">GITHUB TELEMETRY</text>',
        f'<line x1="{pad}" y1="{pad + 28}" x2="{W - pad}" y2="{pad + 28}" '
        f'stroke="{c["border"]}"/>',
    ]

    top = pad + 66
    for i, (value, label) in enumerate(tiles):
        cx = pad + (i % cols) * tw
        cy = top + (i // cols) * rh
        val_color = c["accent_bright"] if "Contributions" in label or "Total stars" in label else c["value"]
        out.append(
            f'<text x="{cx:.0f}" y="{cy:.0f}" font-size="25" font-weight="700" '
            f'fill="{val_color}">{esc(value)}</text>'
        )
        out.append(
            f'<text x="{cx:.0f}" y="{cy + 19:.0f}" font-size="11" '
            f'fill="{c["muted"]}">{esc(label)}</text>'
        )
    return frame(W, H, c["canvas_bg"], c["border"], "".join(out), f"{user} GitHub statistics")


def render_repo(repo: dict, theme: str) -> str:
    c = THEMES[theme]
    W, H = 430, 168
    pad = 20
    idx = repo.get("index", "01")
    try:
        delay = (int(idx) - 1) * 1.4
    except ValueError:
        delay = 0.0

    # Pure-CSS diagonal glass sheen + hairline amber border shimmer
    extra_head = (
        f"<style>"
        f"@keyframes sheen{{0%,68%{{transform:translateX(-180px) skewX(-20deg);opacity:0}}"
        f"78%{{opacity:1}}100%{{transform:translateX(560px) skewX(-20deg);opacity:0}}}}"
        f"@keyframes bglw{{0%,68%,100%{{opacity:0}}82%{{opacity:.55}}}}"
        f".sheen-{idx}{{animation:sheen 7.2s ease-in-out {delay:.1f}s infinite}}"
        f".bglw-{idx}{{animation:bglw 7.2s ease-in-out {delay:.1f}s infinite}}"
        f"</style>"
        f"<defs>"
        f'<clipPath id="clip-{idx}"><rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12"/></clipPath>'
        f'<linearGradient id="sg-{idx}" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0%" stop-color="{c["sheen"]}" stop-opacity="0"/>'
        f'<stop offset="50%" stop-color="{c["sheen"]}" stop-opacity="{c["sheen_opacity"]}"/>'
        f'<stop offset="100%" stop-color="{c["sheen"]}" stop-opacity="0"/>'
        f"</linearGradient>"
        f"</defs>"
    )

    out = []
    idx_w = 28
    # Amber index pill
    out.append(
        f'<rect x="{pad}" y="{pad}" width="{idx_w}" height="20" rx="5" '
        f'fill="{c["accent_bg"]}" stroke="{c["accent_border"]}"/>'
        f'<text x="{pad + idx_w / 2:.1f}" y="{pad + 14}" text-anchor="middle" '
        f'font-family="{MONO}" font-size="11" font-weight="700" '
        f'fill="{c["accent_bright"]}">{esc(idx)}</text>'
    )

    # Project name
    out.append(
        f'<text x="{pad + idx_w + 10}" y="{pad + 15}" font-size="15.5" font-weight="700" '
        f'fill="{c["title"]}">{esc(repo["name"])}</text>'
    )

    # Right-aligned live stars/forks + arrow
    rx_cursor = W - pad
    out.append(
        f'<text x="{rx_cursor}" y="{pad + 14}" text-anchor="end" font-family="{MONO}" '
        f'font-size="12" fill="{c["accent"]}">↗</text>'
    )
    rx_cursor -= 18

    for path, count in reversed(
        ((ICON_STAR, repo.get("stars", 0)), (ICON_FORK, repo.get("forks", 0)))
    ):
        cnt_str = str(count)
        cw = text_width(cnt_str, 11, mono=True)
        rx_cursor -= cw
        out.append(
            f'<text x="{rx_cursor:.1f}" y="{pad + 14}" font-family="{MONO}" '
            f'font-size="11" fill="{c["muted"]}">{cnt_str}</text>'
        )
        rx_cursor -= 16
        out.append(icon(path, rx_cursor, pad + 4, 12, c["muted"]))
        rx_cursor -= 10

    # Impact description
    desc = repo.get("description") or "No description yet."
    for i, line in enumerate(wrap(desc, 12.0, W - 2 * pad, 3)):
        out.append(
            f'<text x="{pad}" y="{pad + 46 + i * 17}" font-size="12" '
            f'fill="{c["text"]}">{esc(line)}</text>'
        )

    # Bottom tech stack pills
    stack = repo.get("stack") or ([repo["language"]] if repo.get("language") else [])
    py = H - pad - 22
    px = float(pad)
    for tech in stack:
        pw = text_width(tech, 10.5, mono=True) + 16
        if px + pw > W - pad:
            break
        out.append(
            f'<rect x="{px:.1f}" y="{py}" width="{pw:.1f}" height="22" rx="6" '
            f'fill="{c["pill_bg"]}" stroke="{c["pill_border"]}"/>'
            f'<text x="{px + pw / 2:.1f}" y="{py + 14.5}" text-anchor="middle" '
            f'font-family="{MONO}" font-size="10.5" fill="{c["muted"]}">{esc(tech)}</text>'
        )
        px += pw + 6

    # Diagonal glass sheen & hairline amber border shimmer overlay
    out.append(
        f'<g clip-path="url(#clip-{idx})">'
        f'<rect class="sheen-{idx}" x="0" y="-20" width="110" height="{H + 40}" fill="url(#sg-{idx})"/>'
        f"</g>"
        f'<rect class="bglw-{idx}" x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" '
        f'fill="none" stroke="{c["accent"]}" stroke-width="1"/>'
    )

    return frame(
        W,
        H,
        c["card_bg"],
        c["border"],
        "".join(out),
        f'{repo["name"]} project card',
        extra_head=extra_head,
    )


# --------------------------------------------------------------------------- #


def main(argv=None):
    p = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--user", required=True)
    p.add_argument("--out", type=Path, default=Path("assets"))
    p.add_argument(
        "--projects",
        type=Path,
        default=Path("assets/projects.json"),
        help="repos to render cards for, with description/stack overrides",
    )
    args = p.parse_args(argv)

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    args.out.mkdir(parents=True, exist_ok=True)

    # 1. Whoami terminal card (dark & light)
    for theme in ("dark", "light"):
        (args.out / f"whoami-card-{theme}.svg").write_text(
            render_whoami(theme), encoding="utf-8"
        )
    print("wrote whoami-card-dark.svg & whoami-card-light.svg")

    # 2. GitHub user & repos
    user = rest(f"/users/{args.user}", token)
    repos = []
    page = 1
    while True:
        batch = rest(f"/users/{args.user}/repos?per_page=100&page={page}&type=owner", token)
        repos += batch
        if len(batch) < 100:
            break
        page += 1
    owned = [r for r in repos if not r["fork"]]
    stars = sum(r["stargazers_count"] for r in owned)

    tiles = [
        ("Total stars", f"{stars:,}"),
        ("Public repos", f"{user['public_repos']:,}"),
        ("Followers", f"{user['followers']:,}"),
    ]

    cache_path = args.out / "stats-cache.json"
    contrib = fetch_contributions(args.user, token)
    if contrib:
        total, current, longest = contrib
        cache_path.write_text(
            json.dumps({"total": total, "current": current, "longest": longest}, indent=2) + "\n",
            encoding="utf-8",
        )
    elif cache_path.exists():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        contrib = (cached["total"], cached["current"], cached["longest"])
        print("  note: no token, using cached contribution stats from stats-cache.json", file=sys.stderr)
    else:
        print("  note: no usable token, skipping contribution tiles", file=sys.stderr)

    if contrib:
        total, current, longest = contrib
        tiles += [
            ("Contributions (1y)", f"{total:,}"),
            ("Current streak", f"{current:,}"),
            ("Longest streak", f"{longest:,}"),
        ]

    for theme in ("dark", "light"):
        dest = args.out / f"card-stats-{theme}.svg"
        dest.write_text(render_stats(args.user, tiles, theme), encoding="utf-8")
    print(f"wrote card-stats-*.svg  ({len(tiles)} tiles)")

    # 3. Project cards
    if not args.projects.exists():
        print(f"no {args.projects}, skipping repo cards")
        return
    wanted = json.loads(args.projects.read_text(encoding="utf-8"))["projects"]
    by_name = {r["name"].lower(): r for r in repos}

    for idx, entry in enumerate(wanted, start=1):
        src = by_name.get(entry["repo"].lower())
        if not src:
            print(f"  !! {entry['repo']} not found on the account, skipped")
            continue
        card = {
            "index": entry.get("index", f"{idx:02d}"),
            "name": src["name"],
            "description": entry.get("description") or src.get("description"),
            "language": entry.get("language") or src.get("language"),
            "stack": entry.get("stack"),
            "stars": src["stargazers_count"],
            "forks": src["forks_count"],
        }
        for theme in ("dark", "light"):
            dest = args.out / f"card-{src['name']}-{theme}.svg"
            dest.write_text(render_repo(card, theme), encoding="utf-8")
        print(
            f"wrote card-{src['name']}-*.svg  "
            f"({card['stars']}star {card['forks']}fork {card['language']})"
        )


if __name__ == "__main__":
    main()
