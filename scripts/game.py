#!/usr/bin/env python3
"""
game.py - Tic-Tac-Toe engine & SVG board renderer for GitHub Issues + Actions.

    python scripts/game.py --render
    python scripts/game.py --issue-title "game:move:4" --player visitor --comment-out /tmp/comment.md
    python scripts/game.py --issue-title "game:reset" --player visitor --comment-out /tmp/comment.md
"""

from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path

THEMES = {
    "dark": {
        "bg": "#111111",
        "cell_bg": "#181A1F",
        "win_bg": "#1F1910",
        "border": "#22262C",
        "title": "#F3F4F6",
        "muted": "#8B949E",
        "coord": "#4B5563",
        "accent": "#F59E0B",
        "accent_bright": "#FBBF24",
        "o_color": "#F3F4F6",
    },
    "light": {
        "bg": "#F6F8FA",
        "cell_bg": "#FFFFFF",
        "win_bg": "#FEF3C7",
        "border": "#D0D7DE",
        "title": "#1F2328",
        "muted": "#57606A",
        "coord": "#9CA3AF",
        "accent": "#D97706",
        "accent_bright": "#B45309",
        "o_color": "#1F2328",
    },
}

FONT = "ui-sans-serif,-apple-system,Segoe UI,Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

WIN_LINES = [
    (0, 1, 2),
    (3, 4, 5),
    (6, 7, 8),
    (0, 3, 6),
    (1, 4, 7),
    (2, 5, 8),
    (0, 4, 8),
    (2, 4, 6),
]

REPO_URL = "https://github.com/ShaikHasnain-2007/ShaikHasnain-2007"


def esc(s: str) -> str:
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def check_winner(board: list[str]) -> tuple[str | None, list[int] | None]:
    for a, b, c in WIN_LINES:
        if board[a] and board[a] == board[b] == board[c]:
            return board[a], [a, b, c]
    return None, None


def choose_ai_move(board: list[str]) -> int | None:
    open_cells = [i for i, v in enumerate(board) if not v]
    if not open_cells:
        return None

    # 1. Take immediate win
    for idx in open_cells:
        trial = list(board)
        trial[idx] = "O"
        if check_winner(trial)[0] == "O":
            return idx

    # 2. Block player's immediate win
    for idx in open_cells:
        trial = list(board)
        trial[idx] = "X"
        if check_winner(trial)[0] == "X":
            return idx

    # 3. Prefer center (70% chance) or open corner/random so humans can outplay with forks
    if 4 in open_cells and random.random() < 0.7:
        return 4
    corners = [i for i in (0, 2, 6, 8) if i in open_cells]
    if corners and random.random() < 0.75:
        return random.choice(corners)
    return random.choice(open_cells)


def default_state(stats: dict | None = None) -> dict:
    return {
        "board": ["", "", "", "", "", "", "", "", ""],
        "turn": "X",
        "status": "playing",
        "winner": None,
        "win_line": None,
        "moves": 0,
        "last_move": "Ready for first move",
        "stats": stats or {"player_wins": 0, "ai_wins": 0, "draws": 0},
    }


def apply_issue(state: dict, issue_title: str, player: str) -> tuple[dict, bool, str]:
    title = issue_title.strip()
    lower = title.lower()
    reset_link = (
        f"[↻ Reset Game]({REPO_URL}/issues/new?title=game%3Areset&body=Reset+the+board)"
    )

    if lower.startswith("game:reset"):
        new_state = default_state(state.get("stats"))
        new_state["last_move"] = f"Board reset by @{player}"
        return (
            new_state,
            True,
            f"Board reset by **@{player}**! A fresh match is live on the profile README.",
        )

    m = re.match(r"^game:move:(\d+)$", lower)
    if not m:
        return (
            state,
            False,
            f"Unrecognized move format `{title}`. Expected `game:move:<0-8>` or `game:reset`.",
        )

    pos = int(m.group(1))
    if pos < 0 or pos > 8:
        return state, False, f"Cell `{pos}` is out of bounds. Choose a cell from `0` to `8`."

    if state.get("status") != "playing":
        return (
            state,
            False,
            f"This match has already finished (`{state.get('last_move')}`). {reset_link} to start a new game!",
        )

    board = list(state["board"])
    if board[pos]:
        return (
            state,
            False,
            f"Cell `{pos}` is already occupied by `{board[pos]}`. Pick an empty cell on the board!",
        )

    # Player move (X)
    board[pos] = "X"
    state["moves"] = state.get("moves", 0) + 1
    winner, win_line = check_winner(board)

    if winner == "X":
        state["board"] = board
        state["status"] = "win"
        state["winner"] = "X"
        state["win_line"] = win_line
        state["last_move"] = f"@{player} won at cell [{pos}]"
        state["stats"]["player_wins"] += 1
        return (
            state,
            True,
            f"GG **@{player}**! You placed `X` at cell `{pos}` and **won the match**! 🎉\n\n{reset_link}",
        )

    if all(board):
        state["board"] = board
        state["status"] = "draw"
        state["winner"] = None
        state["win_line"] = None
        state["last_move"] = f"Draw after @{player} → [{pos}]"
        state["stats"]["draws"] += 1
        return (
            state,
            True,
            f"**@{player}** placed `X` at cell `{pos}` — **it's a draw!**\n\n{reset_link}",
        )

    # AI counter-move (O)
    ai_pos = choose_ai_move(board)
    assert ai_pos is not None
    board[ai_pos] = "O"
    state["moves"] += 1
    winner, win_line = check_winner(board)
    state["board"] = board

    if winner == "O":
        state["status"] = "win"
        state["winner"] = "O"
        state["win_line"] = win_line
        state["last_move"] = f"AI won at [{ai_pos}] after @{player} → [{pos}]"
        state["stats"]["ai_wins"] += 1
        return (
            state,
            True,
            f"**@{player}** played `X` at `{pos}`. AI countered with `O` at `{ai_pos}` and **won**!\n\n{reset_link}",
        )

    if all(board):
        state["status"] = "draw"
        state["winner"] = None
        state["win_line"] = None
        state["last_move"] = f"Draw after AI → [{ai_pos}]"
        state["stats"]["draws"] += 1
        return (
            state,
            True,
            f"**@{player}** played `X` at `{pos}`, AI played `O` at `{ai_pos}` — **draw!**\n\n{reset_link}",
        )

    state["status"] = "playing"
    state["last_move"] = f"@{player} → [{pos}] · AI → [{ai_pos}]"
    return (
        state,
        True,
        f"**@{player}** placed `X` at `{pos}` · AI countered with `O` at `{ai_pos}`. Your move!",
    )


def render_board(state: dict, theme: str) -> str:
    c = THEMES[theme]
    W, H = 460, 264
    board = state["board"]
    win_line = set(state.get("win_line") or [])
    status = state.get("status", "playing")
    winner = state.get("winner")
    stats = state.get("stats", {"player_wins": 0, "ai_wins": 0, "draws": 0})

    css = (
        "<style>"
        "@keyframes gp{0%,100%{opacity:1}50%{opacity:.4}}"
        ".g-pulse{animation:gp 2s ease-in-out infinite}"
        "</style>"
    )

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
        f'width="{W}" height="{H}" role="img" aria-label="Tic-Tac-Toe arcade board" '
        f'font-family="{FONT}">',
        css,
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" '
        f'fill="{c["bg"]}" stroke="{c["border"]}"/>',
        # Header
        f'<circle cx="25" cy="24" r="4" fill="{c["accent"]}"/>',
        f'<text x="37" y="28.5" font-family="{MONO}" font-size="12.5" font-weight="700" '
        f'fill="{c["title"]}">TIC-TAC-TOE <tspan fill="{c["muted"]}" font-weight="500">'
        f"// VS AI</tspan></text>",
        f'<text x="{W - 20}" y="28" text-anchor="end" font-family="{MONO}" font-size="10.5" '
        f'fill="{c["muted"]}">MOVES: {state.get("moves", 0)}</text>',
        f'<line x1="20" y1="42" x2="{W - 20}" y2="42" stroke="{c["border"]}"/>',
    ]

    # 3x3 Grid on the left
    gx, gy = 22.0, 56.0
    cell, gap = 58.0, 6.0
    for idx in range(9):
        row, col = divmod(idx, 3)
        cx = gx + col * (cell + gap)
        cy = gy + row * (cell + gap)
        is_win = idx in win_line
        c_bg = c["win_bg"] if is_win else c["cell_bg"]
        c_stroke = c["accent"] if is_win else c["border"]
        out.append(
            f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cell}" height="{cell}" '
            f'rx="8" fill="{c_bg}" stroke="{c_stroke}" stroke-width="{"1.5" if is_win else "1"}"/>'
        )
        val = board[idx]
        mx, my = cx + cell / 2, cy + cell / 2
        if val == "X":
            r = 14
            out.append(
                f'<line x1="{mx - r:.1f}" y1="{my - r:.1f}" x2="{mx + r:.1f}" y2="{my + r:.1f}" '
                f'stroke="{c["accent_bright"]}" stroke-width="4" stroke-linecap="round"/>'
                f'<line x1="{mx + r:.1f}" y1="{my - r:.1f}" x2="{mx - r:.1f}" y2="{my + r:.1f}" '
                f'stroke="{c["accent_bright"]}" stroke-width="4" stroke-linecap="round"/>'
            )
        elif val == "O":
            out.append(
                f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="15" fill="none" '
                f'stroke="{c["o_color"]}" stroke-width="4"/>'
            )
        else:
            out.append(
                f'<text x="{mx:.1f}" y="{my + 4:.1f}" text-anchor="middle" '
                f'font-family="{MONO}" font-size="11.5" fill="{c["coord"]}">{idx}</text>'
            )

    # Right side HUD
    rx = 232.0
    if status == "playing":
        status_lbl = "YOUR TURN (X)"
        status_col = c["accent_bright"]
        dot_cls = ' class="g-pulse"'
    elif status == "win" and winner == "X":
        status_lbl = "VISITOR WINS (X)"
        status_col = c["accent_bright"]
        dot_cls = ""
    elif status == "win" and winner == "O":
        status_lbl = "AI WINS (O)"
        status_col = c["title"]
        dot_cls = ""
    else:
        status_lbl = "MATCH DRAW"
        status_col = c["muted"]
        dot_cls = ""

    out.append(
        f'<text x="{rx}" y="70" font-family="{MONO}" font-size="10" font-weight="700" '
        f'letter-spacing="0.8" fill="{c["muted"]}">MATCH STATUS</text>'
        f'<circle{dot_cls} cx="{rx + 4}" cy="88" r="3.5" fill="{status_col}"/>'
        f'<text x="{rx + 14}" y="92" font-family="{MONO}" font-size="13.5" font-weight="700" '
        f'fill="{status_col}">{esc(status_lbl)}</text>'
    )

    # Scoreboard
    out.append(
        f'<line x1="{rx}" y1="112" x2="{W - 22}" y2="112" stroke="{c["border"]}"/>'
        f'<text x="{rx}" y="132" font-family="{MONO}" font-size="10" font-weight="700" '
        f'letter-spacing="0.8" fill="{c["muted"]}">SCOREBOARD</text>'
    )
    scores = [
        ("PLAYER X", stats.get("player_wins", 0), c["accent_bright"]),
        ("AI O", stats.get("ai_wins", 0), c["title"]),
        ("DRAWS", stats.get("draws", 0), c["muted"]),
    ]
    for i, (lbl, val, col) in enumerate(scores):
        sx = rx + i * 70
        out.append(
            f'<text x="{sx}" y="160" font-size="22" font-weight="700" fill="{col}">{val}</text>'
            f'<text x="{sx}" y="176" font-family="{MONO}" font-size="9.5" fill="{c["muted"]}">{lbl}</text>'
        )

    # Last move log
    last = state.get("last_move") or "Ready"
    if len(last) > 30:
        last = last[:29] + "…"
    out.append(
        f'<line x1="{rx}" y1="196" x2="{W - 22}" y2="196" stroke="{c["border"]}"/>'
        f'<text x="{rx}" y="216" font-family="{MONO}" font-size="10" fill="{c["muted"]}">LAST EVENT</text>'
        f'<text x="{rx}" y="234" font-family="{MONO}" font-size="11" fill="{c["title"]}">{esc(last)}</text>'
    )

    out.append("</svg>")
    return "".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state", type=Path, default=Path("assets/game-state.json"))
    p.add_argument("--out", type=Path, default=Path("assets"))
    p.add_argument("--render", action="store_true")
    p.add_argument("--issue-title", default="")
    p.add_argument("--player", default="visitor")
    p.add_argument("--comment-out", type=Path)
    args = p.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    if args.state.exists():
        state = json.loads(args.state.read_text(encoding="utf-8"))
    else:
        state = default_state()

    if args.issue_title:
        state, changed, comment = apply_issue(state, args.issue_title, args.player)
        if changed:
            args.state.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        if args.comment_out:
            args.comment_out.write_text(comment + "\n", encoding="utf-8")
        print(comment)

    for theme in ("dark", "light"):
        dest = args.out / f"game-board-{theme}.svg"
        dest.write_text(render_board(state, theme), encoding="utf-8")
    print("wrote game-board-dark.svg & game-board-light.svg")


if __name__ == "__main__":
    main()
