#!/usr/bin/env python3
"""
generate_status_bento.py - generate a 3-tile live Bento status SVG from GitHub activity.

    python scripts/generate_status_bento.py --user ShaikHasnain-2007 --out assets

Writes <out>/status-bento-dark.svg and <out>/status-bento-light.svg.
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

UA = {"User-Agent": "generate_status_bento.py"}

THEMES = {
    "dark": {
        "card_bg": "#111111",
        "border": "#22262C",
        "title": "#F3F4F6",
        "text": "#D1D5DB",
        "muted": "#8B949E",
        "accent": "#F59E0B",
        "accent_bright": "#FBBF24",
    },
    "light": {
        "card_bg": "#F6F8FA",
        "border": "#D0D7DE",
        "title": "#1F2328",
        "text": "#374151",
        "muted": "#57606A",
        "accent": "#D97706",
        "accent_bright": "#B45309",
    },
}

FONT = "ui-sans-serif,-apple-system,Segoe UI,Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"


def esc(s: str) -> str:
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def trunc(s: str, max_chars: int) -> str:
    s = " ".join(s.split())
    return s if len(s) <= max_chars else s[: max_chars - 1].rstrip() + "…"


def api_get(path: str, token: str | None):
    req = urllib.request.Request("https://api.github.com" + path, headers=dict(UA))
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def relative_time(iso_ts: str, now: dt.datetime | None = None) -> str:
    try:
        t = dt.datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
    except ValueError:
        return "recently"
    now = now or dt.datetime.now(dt.timezone.utc)
    secs = max(0, int((now - t).total_seconds()))
    if secs < 60:
        return "just now"
    mins = secs // 60
    if mins < 60:
        return f"{mins}m ago"
    hrs = mins // 60
    if hrs < 24:
        return f"{hrs}h ago"
    days = hrs // 24
    if days < 30:
        return f"{days}d ago"
    return f"{days // 30}mo ago"


def fetch_latest_building(user: str, token: str | None) -> tuple[str, str, str]:
    """Return (repo_short_name, rel_time, commit_snippet)."""
    profile_repo = f"{user}/{user}".lower()
    active_types = {"PushEvent", "CreateEvent", "PullRequestEvent", "ReleaseEvent"}

    try:
        events = api_get(f"/users/{user}/events/public?per_page=30", token)
    except Exception as exc:
        print(f"  events fetch failed ({exc}), using fallback", file=sys.stderr)
        events = []

    chosen = None
    for ev in events:
        if ev.get("type") not in active_types:
            continue
        repo_full = ev.get("repo", {}).get("name", "")
        if repo_full.lower() == profile_repo:
            continue
        chosen = ev
        break

    if not chosen:
        for ev in events:
            if ev.get("type") in active_types:
                chosen = ev
                break

    if chosen:
        repo_full = chosen["repo"]["name"]
        repo_short = repo_full.split("/")[-1]
        rel = relative_time(chosen["created_at"])
        snippet = ""

        payload = chosen.get("payload", {})
        if chosen["type"] == "PushEvent":
            commits = payload.get("commits") or []
            if commits:
                snippet = commits[-1].get("message", "").splitlines()[0]
            elif payload.get("head"):
                try:
                    c = api_get(f"/repos/{repo_full}/commits/{payload['head']}", token)
                    snippet = c.get("commit", {}).get("message", "").splitlines()[0]
                except Exception:
                    snippet = ""
        elif chosen["type"] == "PullRequestEvent":
            pr = payload.get("pull_request", {})
            snippet = pr.get("title", "Opened pull request")
        elif chosen["type"] == "CreateEvent":
            ref_type = payload.get("ref_type", "branch")
            ref = payload.get("ref") or ""
            snippet = f"Created {ref_type} {ref}".strip()

        if not snippet:
            try:
                commits = api_get(f"/repos/{repo_full}/commits?per_page=1", token)
                if commits:
                    snippet = commits[0].get("commit", {}).get("message", "").splitlines()[0]
            except Exception:
                snippet = "Active development"

        return repo_short, rel, snippet or "Active development"

    # Fallback to most recently pushed non-fork repo
    try:
        repos = api_get(f"/users/{user}/repos?sort=pushed&per_page=10&type=owner", token)
        for r in repos:
            if r.get("fork") or r["full_name"].lower() == profile_repo:
                continue
            rel = relative_time(r["pushed_at"])
            snippet = r.get("description") or "Active development"
            try:
                commits = api_get(f"/repos/{r['full_name']}/commits?per_page=1", token)
                if commits:
                    snippet = commits[0].get("commit", {}).get("message", "").splitlines()[0]
            except Exception:
                pass
            return r["name"], rel, snippet
    except Exception as exc:
        print(f"  repos fallback failed ({exc})", file=sys.stderr)

    return "Portfolio", "recently", "Building intelligent systems"


def render_bento(repo_name: str, rel: str, snippet: str, theme: str) -> str:
    c = THEMES[theme]
    W, H = 860, 108
    gap = 12
    tile_w = (W - 2 * gap) / 3  # ~278.67

    css = (
        "<style>"
        "@keyframes bpulse{0%,100%{opacity:.85;transform:scale(1)}50%{opacity:.15;transform:scale(2.1)}}"
        "@keyframes bdot{0%,100%{opacity:1}50%{opacity:.6}}"
        ".b-ring{transform-box:fill-box;transform-origin:center;animation:bpulse 2.2s ease-in-out infinite}"
        ".b-dot{animation:bdot 2.2s ease-in-out infinite}"
        "</style>"
    )

    tiles = []
    for i in range(3):
        tx = i * (tile_w + gap)
        tiles.append(
            f'<rect x="{tx + 0.5:.1f}" y="0.5" width="{tile_w - 1:.1f}" height="{H - 1}" '
            f'rx="12" fill="{c["card_bg"]}" stroke="{c["border"]}"/>'
        )

    # Tile 1: CURRENTLY BUILDING
    t1x = 18.0
    repo_disp = trunc(repo_name, 19)
    snippet_disp = trunc(snippet, 35)
    tiles.append(
        f'<circle cx="{t1x + 4}" cy="24" r="3" fill="{c["accent"]}"/>'
        f'<text x="{t1x + 13}" y="27.5" font-family="{MONO}" font-size="10" '
        f'font-weight="700" letter-spacing="0.8" fill="{c["accent"]}">CURRENTLY BUILDING</text>'
        f'<text x="{t1x}" y="57" font-size="15.5" font-weight="700" fill="{c["title"]}">'
        f'{esc(repo_disp)} <tspan font-family="{MONO}" font-size="11.5" font-weight="500" '
        f'fill="{c["muted"]}">· {esc(rel)}</tspan></text>'
        f'<text x="{t1x}" y="82" font-family="{MONO}" font-size="11" fill="{c["muted"]}">'
        f'{esc(snippet_disp)}</text>'
    )

    # Tile 2: LOCATION & STATUS
    t2x = tile_w + gap + 18.0
    tiles.append(
        f'<text x="{t2x:.1f}" y="27.5" font-family="{MONO}" font-size="10" '
        f'font-weight="700" letter-spacing="0.8" fill="{c["muted"]}">LOCATION &amp; STATUS</text>'
        f'<text x="{t2x:.1f}" y="57" font-size="15.5" font-weight="700" fill="{c["title"]}">'
        f'Guntur, IN (IST)</text>'
        f'<circle class="b-ring" cx="{t2x + 4.5:.1f}" cy="78" r="3.2" fill="{c["accent"]}"/>'
        f'<circle class="b-dot" cx="{t2x + 4.5:.1f}" cy="78" r="3.2" fill="{c["accent_bright"]}"/>'
        f'<text x="{t2x + 15:.1f}" y="82" font-size="11.5" font-weight="600" '
        f'fill="{c["accent_bright"]}">Open to AI/ML &amp; SWE Roles</text>'
    )

    # Tile 3: ACTIVE FOCUS
    t3x = 2 * (tile_w + gap) + 18.0
    tiles.append(
        f'<text x="{t3x:.1f}" y="27.5" font-family="{MONO}" font-size="10" '
        f'font-weight="700" letter-spacing="0.8" fill="{c["muted"]}">ACTIVE FOCUS</text>'
        f'<text x="{t3x:.1f}" y="56" font-size="13" font-weight="700" fill="{c["title"]}">'
        f'AI Agents · Spatial WebXR · Systems</text>'
        f'<text x="{t3x:.1f}" y="82" font-family="{MONO}" font-size="11" fill="{c["muted"]}">'
        f'PyTorch · FastAPI · Three.js</text>'
    )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
        f'width="{W}" height="{H}" role="img" aria-label="Live developer status bento" '
        f'font-family="{FONT}">{css}{"".join(tiles)}</svg>'
    )


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--user", default="ShaikHasnain-2007")
    p.add_argument("--out", type=Path, default=Path("assets"))
    args = p.parse_args(argv)

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    args.out.mkdir(parents=True, exist_ok=True)

    repo_name, rel, snippet = fetch_latest_building(args.user, token)
    for theme in ("dark", "light"):
        dest = args.out / f"status-bento-{theme}.svg"
        dest.write_text(render_bento(repo_name, rel, snippet, theme), encoding="utf-8")
    print(f"wrote status-bento-*.svg  ({repo_name} · {rel} — {snippet})")


if __name__ == "__main__":
    main()
