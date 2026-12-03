#!/usr/bin/env python3
"""Generate the contribution snake SVGs (light and dark) for the profile README.

The snake starts short and grows by one segment for every contribution square
it eats, up to a cap of 28 segments (past the cap the tail sheds as usual, so
the solver always has room). It eats the colored squares in chronological
order, pathfinding with BFS around its own body, then swims back to its
starting square so the loop can begin again. Pathfinding may use a one-square
margin outside the grid when it needs the room. The loop is 12 seconds;
movement finishes at 93% and eaten squares restore at 96%, so the graph is
whole at the start of every cycle.

Data comes from the public contributions endpoint, the same data GitHub
renders on the profile graph. No dependencies beyond the standard library.
"""
import datetime
import os
import re
import sys
import time
import urllib.request
from collections import deque

USER = "Anshuman-Singhal"
CELL = 12
STEP = 16
DURATION_MS = 12000
MOVE_END = 93.0      # movement finishes at this percent of the loop
RESTORE = 96.0       # eaten squares are back by this percent
START_LEN = 3
MAX_LEN = 28

PALETTES = {
    "github-contribution-grid-snake.svg": {
        "empty": "#ebedf0",
        "levels": ["#9be9a8", "#40c463", "#30a14e", "#216e39"],
        "head": "#8250df",
        "body": "#a371f7",
    },
    "github-contribution-grid-snake-dark.svg": {
        "empty": "#161b22",
        "levels": ["#0e4429", "#006d32", "#26a641", "#39d353"],
        "head": "#bc8cff",
        "body": "#8957e5",
    },
}


def fetch_calendar():
    url = f"https://github.com/users/{USER}/contributions"
    last_err = None
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "snake-generator"})
            html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
            cells = {}
            for m in re.finditer(r'<td[^>]*data-date="(\d{4}-\d{2}-\d{2})"[^>]*>', html):
                lvl = re.search(r'data-level="(\d)"', m.group(0))
                cells[m.group(1)] = int(lvl.group(1)) if lvl else 0
            if len(cells) > 300:
                return cells
            last_err = RuntimeError(f"only {len(cells)} cells parsed")
        except Exception as e:  # retry transient failures
            last_err = e
        time.sleep(2)
    raise SystemExit(f"could not fetch contribution calendar: {last_err}")


def bfs(start, goal, blocked, width, height):
    if start == goal:
        return []
    q = deque([start])
    prev = {start: None}
    while q:
        cur = q.popleft()
        for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            n = (cur[0] + dx, cur[1] + dy)
            if -1 <= n[0] <= width and -1 <= n[1] <= height and n not in blocked and n not in prev:
                prev[n] = cur
                if n == goal:
                    path = []
                    while n != start:
                        path.append(n)
                        n = prev[n]
                    return path[::-1]
                q.append(n)
    return None


def solve(grid, width, height):
    """Simulate the snake. Returns (heads, lengths, eat_step) where heads[t] is
    the head cell at step t, lengths[t] the visible length at step t, and
    eat_step maps each colored cell to the step it gets eaten."""
    targets = sorted((c, r) for (c, r), lvl in grid.items() if lvl > 0)
    first_row = targets[0][1] if targets else 3
    start = (-1, first_row)
    body = [start, (-2, first_row), (-3, first_row)]  # head first, off-grid
    heads = [body[0]]
    lengths = [len(body)]
    eat_step = {}
    remaining = set(targets)
    t = 0

    def plan(goal):
        blocked = set(body[1:])
        blocked.discard(body[-1])  # tail cell frees up as the snake moves
        if body[0][0] < 0 and body[0] != goal:
            entry = (0, body[0][1])
            rest = bfs(entry, goal, blocked, width, height)
            return None if rest is None else [entry] + rest
        return bfs(body[0], goal, blocked, width, height)

    def take_step(goal):
        nonlocal t
        path = plan(goal)
        if not path:
            # survival move: step toward the tail to free space, then retry
            chase = bfs(body[0], body[-1], set(body[1:-1]), width, height)
            if not chase:
                raise SystemExit("solver trapped with no survival move")
            path = chase[:1]
        nxt = path[0]
        eating = nxt in remaining
        body.insert(0, nxt)
        if eating:
            remaining.discard(nxt)
            eat_step[nxt] = t + 1
            if len(body) > MAX_LEN:
                body.pop()
        else:
            body.pop()
        t += 1
        heads.append(body[0])
        lengths.append(len(body))

    while remaining:
        if t > 3000:
            raise SystemExit("solver failed to clear the graph")
        take_step(min(remaining))  # chronological: targets sorted by (col, row)
    # swim home: back to the starting square so the loop wraps cleanly
    while body[0] != start:
        if t > 3000:
            raise SystemExit("solver failed to return to the start")
        take_step(start)
    return heads, lengths, eat_step


def fmt(pct):
    s = f"{pct:.2f}".rstrip("0").rstrip(".")
    return s


def build_svg(grid, width, height, palette):
    heads, lengths, eat_step = solve(grid, width, height)
    total = len(heads) - 1
    max_len = max(lengths)
    step_pct = MOVE_END / total

    def px(cell):
        return cell[0] * STEP, cell[1] * STEP

    css = []
    css.append(
        f":root{{--ce:{palette['empty']};--c1:{palette['levels'][0]};--c2:{palette['levels'][1]};"
        f"--c3:{palette['levels'][2]};--c4:{palette['levels'][3]}}}"
    )
    css.append(f".c{{width:{CELL}px;height:{CELL}px;fill:var(--ce)}}")
    # cells
    rects = []
    for r in range(height):
        for c in range(width):
            lvl = grid.get((c, r), 0)
            x, y = c * STEP, r * STEP
            if lvl == 0:
                rects.append(f'<rect class="c" x="{x}" y="{y}" rx="2"/>')
            else:
                eat = eat_step[(c, r)] * step_pct
                css.append(
                    "@keyframes e%d_%d{0%%,%s%%{fill:var(--c%d)}%s%%,%s%%{fill:var(--ce)}%s%%,100%%{fill:var(--c%d)}}"
                    % (c, r, fmt(eat), lvl, fmt(eat + 0.06), fmt(MOVE_END), fmt(RESTORE), lvl)
                )
                css.append(f".c.e{c}_{r}{{fill:var(--c{lvl});animation:e{c}_{r} {DURATION_MS}ms linear infinite}}")
                rects.append(f'<rect class="c e{c}_{r}" x="{x}" y="{y}" rx="2"/>')
    # snake group fade at the wrap
    css.append(
        f"@keyframes fade{{0%,{fmt(MOVE_END)}%{{opacity:1}}{fmt(RESTORE)}%,100%{{opacity:0}}}}"
    )
    css.append(f".snake{{animation:fade {DURATION_MS}ms linear infinite}}")
    css.append(f".s{{width:{CELL}px;height:{CELL}px}}")
    # segments: segment k follows the head path delayed by k steps and fades in
    # at the step the snake grows long enough to include it
    segs = []
    for k in range(max_len):
        spawn = next(t for t in range(len(lengths)) if lengths[t] > k)
        stops = []
        for t in range(total + 1):
            idx = t - k
            if idx >= 0:
                pos = heads[idx]
            else:
                pos = (heads[0][0] + idx, heads[0][1])
            x, y = px(pos)
            op = 1 if t >= spawn else 0
            stops.append((t * step_pct, x, y, op))
        stops.append((RESTORE, stops[-1][1], stops[-1][2], 1))
        stops.append((100.0, stops[-1][1], stops[-1][2], 1))
        body_css = "".join(
            f"{fmt(p)}%{{transform:translate({x}px,{y}px);opacity:{op}}}" for p, x, y, op in stops
        )
        fill = palette["head"] if k == 0 else palette["body"]
        css.append(f"@keyframes s{k}{{{body_css}}}")
        css.append(f".s.s{k}{{fill:{fill};animation:s{k} {DURATION_MS}ms linear infinite}}")
        segs.append(f'<rect class="s s{k}" x="0" y="0" rx="3"/>')

    w = width * STEP - (STEP - CELL)
    h = height * STEP - (STEP - CELL)
    return (
        f'<svg viewBox="{-STEP - 2} {-STEP - 2} {w + 2 * STEP + 4} {h + 2 * STEP + 4}" '
        f'width="{w + 2 * STEP + 4}" height="{h + 2 * STEP + 4}" '
        f'xmlns="http://www.w3.org/2000/svg"><desc>Generated with generate_snake.py: '
        f"the snake grows as it eats</desc><style>{''.join(css)}</style>"
        f"{''.join(rects)}<g class=\"snake\">{''.join(segs)}</g></svg>"
    )


def main():
    outdir = sys.argv[1] if len(sys.argv) > 1 else "dist"
    cells = fetch_calendar()
    start = datetime.date.fromisoformat(min(cells))
    grid = {}
    width = 0
    for d, lvl in cells.items():
        days = (datetime.date.fromisoformat(d) - start).days
        col, row = days // 7, days % 7
        grid[(col, row)] = lvl
        width = max(width, col + 1)
    os.makedirs(outdir, exist_ok=True)
    for name, palette in PALETTES.items():
        svg = build_svg(grid, width, 7, palette)
        path = os.path.join(outdir, name)
        open(path, "w").write(svg)
        colored = sum(1 for v in grid.values() if v > 0)
        print(f"{path}: {len(svg)} bytes, {colored} colored cells, grid {width}x7")


if __name__ == "__main__":
    main()
