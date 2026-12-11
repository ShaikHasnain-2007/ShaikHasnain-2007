#!/usr/bin/env python3
"""
generate_arcade_contrib.py - render a NEON DEFENDER Space-Shooter contribution graph SVG.

    python scripts/generate_arcade_contrib.py --user ShaikHasnain-2007 --out assets

Writes <out>/contrib-arcade-dark.svg and <out>/contrib-arcade-light.svg.
Uses GitHub GraphQL when $GITHUB_TOKEN is available and caches to
<out>/contrib-cache.json for offline/local previews.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import sys
import urllib.error
import urllib.request
from pathlib import Path

UA = {"User-Agent": "generate_arcade_contrib.py"}

THEMES = {
    "dark": {
        "bg": "#0D1117",
        "border": "#22262C",
        "title": "#F3F4F6",
        "muted": "#8B949E",
        "accent": "#F59E0B",
        "accent_bright": "#FBBF24",
        "levels": ["#161B22", "#451A03", "#78350F", "#D97706", "#FBBF24"],
        "empty_stroke": "#22262C",
        "ship": "#F59E0B",
        "ship_core": "#FDE68A",
        "laser": "#FBBF24",
    },
    "light": {
        "bg": "#FFFFFF",
        "border": "#D0D7DE",
        "title": "#1F2328",
        "muted": "#57606A",
        "accent": "#D97706",
        "accent_bright": "#B45309",
        "levels": ["#EBEDF0", "#FEF3C7", "#FDE68A", "#F59E0B", "#B45309"],
        "empty_stroke": "#E5E7EB",
        "ship": "#D97706",
        "ship_core": "#FEF3C7",
        "laser": "#D97706",
    },
}

FONT = "ui-sans-serif,-apple-system,Segoe UI,Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

CALENDAR_QUERY = """
query($login:String!){
  user(login:$login){
    contributionsCollection{
      contributionCalendar{
        totalContributions
        weeks{
          contributionDays{
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""

LEVEL_MAP = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}


def fetch_calendar(user: str, token: str | None, cache_path: Path, stats_cache: Path):
    if token:
        body = json.dumps({"query": CALENDAR_QUERY, "variables": {"login": user}}).encode()
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=body,
            headers={
                **UA,
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read().decode("utf-8"))
            if not data.get("errors"):
                cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
                weeks = [
                    [LEVEL_MAP.get(d["contributionLevel"], 0) for d in w["contributionDays"]]
                    for w in cal["weeks"]
                ]
                days = [d["contributionCount"] for w in cal["weeks"] for d in w["contributionDays"]]
                longest = run = 0
                for c in days:
                    run = run + 1 if c > 0 else 0
                    longest = max(longest, run)
                payload = {
                    "total": cal["totalContributions"],
                    "longest": longest,
                    "weeks": weeks,
                }
                cache_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
                return payload
        except Exception as exc:
            print(f"  GraphQL calendar unavailable ({exc})", file=sys.stderr)

    if cache_path.exists():
        return json.loads(cache_path.read_text(encoding="utf-8"))

    # Deterministic preview fallback seeded from stats-cache.json if present
    total, longest = 155, 4
    if stats_cache.exists():
        sc = json.loads(stats_cache.read_text(encoding="utf-8"))
        total = sc.get("total", total)
        longest = sc.get("longest", longest)

    rng = random.Random(2007)
    weeks = []
    for w in range(53):
        col = []
        for _ in range(7):
            p = rng.random()
            bias = 0.22 if w > 30 else 0.12
            if p < bias * 0.25:
                col.append(4)
            elif p < bias * 0.55:
                col.append(3)
            elif p < bias * 0.95:
                col.append(2)
            elif p < bias * 1.45:
                col.append(1)
            else:
                col.append(0)
        weeks.append(col)
    return {"total": total, "longest": longest, "weeks": weeks}


def render_arcade(cal: dict, theme: str) -> str:
    c = THEMES[theme]
    W, H = 860, 244
    weeks = cal["weeks"][-53:]
    cols = len(weeks)
    cell, gap = 11.0, 3.5
    step = cell + gap  # 14.5
    grid_w = cols * step - gap
    gx = (W - grid_w) / 2
    gy = 58.0

    # Pure-CSS animations for ship sweep, laser beams, and active block glow
    css = [
        "@keyframes ship{0%,100%{transform:translateX(0px)}50%{transform:translateX("
        f"{grid_w - 22:.1f}px)}}",
        "@keyframes laser{0%,12%{opacity:0;transform:translateY(0)}18%{opacity:1}"
        "55%{opacity:.9;transform:translateY(-102px)}65%,100%{opacity:0;transform:translateY(-112px)}}",
        "@keyframes cellhit{0%,100%{opacity:1}50%{opacity:.45}}",
        ".ship{animation:ship 14s linear infinite}",
    ]
    for lane in range(10):
        css.append(
            f".l{lane}{{animation:laser 2.8s ease-out {lane * 0.28:.2f}s infinite}}"
        )
    for bucket in range(8):
        css.append(
            f".h{bucket}{{animation:cellhit 3.2s ease-in-out {bucket * 0.4:.2f}s infinite}}"
        )

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
        f'width="{W}" height="{H}" role="img" aria-label="NEON DEFENDER contribution matrix" '
        f'font-family="{FONT}">',
        f"<style>{''.join(css)}</style>",
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" '
        f'fill="{c["bg"]}" stroke="{c["border"]}"/>',
        # Arcade HUD header
        f'<g transform="translate(24,18)">'
        f'<rect x="4" y="0" width="6" height="2" fill="{c["accent"]}"/>'
        f'<rect x="2" y="2" width="10" height="3" fill="{c["accent"]}"/>'
        f'<rect x="0" y="5" width="14" height="3" fill="{c["accent_bright"]}"/>'
        f'<rect x="2" y="8" width="3" height="3" fill="{c["accent"]}"/>'
        f'<rect x="9" y="8" width="3" height="3" fill="{c["accent"]}"/>'
        f"</g>",
        f'<text x="48" y="27.5" font-family="{MONO}" font-size="13" font-weight="700" '
        f'fill="{c["accent"]}">NEON DEFENDER <tspan fill="{c["muted"]}" font-weight="500">'
        f"// CONTRIBUTION MATRIX</tspan></text>",
        f'<text x="{W - 24}" y="27.5" text-anchor="end" font-family="{MONO}" font-size="11.5" '
        f'fill="{c["muted"]}">SCORE <tspan fill="{c["accent_bright"]}" font-weight="700">'
        f'{cal["total"]:,}</tspan>  ·  BEST STREAK <tspan fill="{c["title"]}" font-weight="700">'
        f'{cal["longest"]}D</tspan></text>',
        f'<line x1="24" y1="42" x2="{W - 24}" y2="42" stroke="{c["border"]}"/>',
    ]

    # Contribution matrix cells
    for x_idx, week in enumerate(weeks):
        cx = gx + x_idx * step
        for y_idx, lvl in enumerate(week[:7]):
            cy = gy + y_idx * step
            fill = c["levels"][max(0, min(4, lvl))]
            stroke = f' stroke="{c["empty_stroke"]}" stroke-width="0.6"' if lvl == 0 else ""
            cls = f' class="h{x_idx % 8}"' if lvl >= 3 else ""
            out.append(
                f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cell}" height="{cell}" '
                f'rx="2.5" fill="{fill}"{stroke}{cls}/>'
            )

    # Firing lane lasers across active columns
    track_y = gy + 7 * step + 16
    for i, col_idx in enumerate((3, 9, 15, 21, 27, 33, 39, 44, 48, 51)):
        if col_idx < cols:
            lx = gx + col_idx * step + cell / 2 - 1
            out.append(
                f'<rect class="l{i}" x="{lx:.1f}" y="{track_y - 8:.1f}" '
                f'width="2.2" height="10" rx="1" fill="{c["laser"]}"/>'
            )

    # Pixel-art NEON DEFENDER starfighter patrolling along bottom track
    sx = gx
    sy = track_y
    out.append(
        f'<g class="ship">'
        f'<rect x="{sx + 9:.1f}" y="{sy - 6:.1f}" width="4" height="5" fill="{c["ship_core"]}"/>'
        f'<rect x="{sx + 5:.1f}" y="{sy - 1:.1f}" width="12" height="5" fill="{c["ship"]}"/>'
        f'<rect x="{sx:.1f}" y="{sy + 2:.1f}" width="22" height="4" rx="1" fill="{c["ship"]}"/>'
        f'<rect x="{sx + 3:.1f}" y="{sy + 6:.1f}" width="4" height="3" fill="{c["accent_bright"]}"/>'
        f'<rect x="{sx + 15:.1f}" y="{sy + 6:.1f}" width="4" height="3" fill="{c["accent_bright"]}"/>'
        f"</g>"
    )

    # Bottom status & heat legend
    ly = H - 18
    out.append(
        f'<text x="24" y="{ly}" font-family="{MONO}" font-size="10.5" fill="{c["muted"]}">'
        f"SECTOR: 53W TELEMETRY  ·  PALETTE: AMBER-GOLD</text>"
    )
    leg_x = W - 24 - (5 * 13) - 34
    out.append(
        f'<text x="{leg_x - 8:.1f}" y="{ly}" text-anchor="end" font-family="{MONO}" '
        f'font-size="10" fill="{c["muted"]}">LESS</text>'
    )
    for k, col_hex in enumerate(c["levels"]):
        out.append(
            f'<rect x="{leg_x + k * 13:.1f}" y="{ly - 9}" width="10" height="10" '
            f'rx="2" fill="{col_hex}" stroke="{c["empty_stroke"]}" stroke-width="0.5"/>'
        )
    out.append(
        f'<text x="{W - 24}" y="{ly}" text-anchor="end" font-family="{MONO}" '
        f'font-size="10" fill="{c["muted"]}">MORE</text>'
    )
    out.append("</svg>")
    return "".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--user", default="ShaikHasnain-2007")
    p.add_argument("--out", type=Path, default=Path("assets"))
    args = p.parse_args(argv)

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    args.out.mkdir(parents=True, exist_ok=True)
    cal = fetch_calendar(
        args.user,
        token,
        args.out / "contrib-cache.json",
        args.out / "stats-cache.json",
    )
    for theme in ("dark", "light"):
        dest = args.out / f"contrib-arcade-{theme}.svg"
        dest.write_text(render_arcade(cal, theme), encoding="utf-8")
    print(f"wrote contrib-arcade-*.svg  ({cal['total']} contributions, {cal['longest']}d streak)")


if __name__ == "__main__":
    main()
