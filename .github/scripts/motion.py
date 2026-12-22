"""The hi-fi's opening: the lights turn on, the machine wakes and tests itself, it shows its numbers, and then it rests.

Everything here is plain CSS inside the picture, because GitHub shows it as an image and runs no scripts. Each piece
rests in its final state and only its entrance is animated, so a viewer who turns motion off sees the finished hi-fi.
"""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

# All times are in seconds from the moment the picture appears.
# Act 1: the room's lights fall on a machine that is still switched off.
CORAL_AT: float = 0.2
BLUE_AT: float = 0.65
MAIN_AT: float = 1.1
MAIN_TAKES: float = 0.75
# Act 2: it breathes twice and stays lit, then everything on it runs to full and back to zero.
WAKE_AT: float = 2.0
WAKE_TAKES: float = 2.0
SCREEN_AT: float = 3.0
TEST_AT: float = 3.6
TEST_TAKES: float = 1.3
# Act 3: the real numbers.
STATS_AT: float = 5.1
ROLL_TAKES: float = 1.1
ROLL_GAP: float = 0.16
BAR_GAP: float = 0.05
SEGMENT_GAP: float = 0.05
GAUGE_GAP: float = 0.05
GAUGE_TAKES: float = 1.2
LAMP_GAP: float = 0.026
PRINT_GAP: float = 0.07

GAUGE_LOOP: float = STATS_AT + GAUGE_TAKES - TEST_AT


def share(
    seconds: float,
    whole: float,
) -> str:
    return f"{seconds / whole * 100:.1f}%"


def gauge_frames(
    name: str,
    empty: str,
    full: str,
) -> str:
    """Up to full and back to empty for the test, a short wait, then on to the real value, which is the resting state."""
    eased = "animation-timing-function:cubic-bezier(.45,0,.25,1)"
    top, back, go = share(TEST_TAKES * 0.45, GAUGE_LOOP), share(TEST_TAKES, GAUGE_LOOP), share(STATS_AT - TEST_AT, GAUGE_LOOP)
    return f"@keyframes {name}{{0%{{{empty};{eased}}}{top}{{{full};{eased}}}{back}{{{empty}}}{go}{{{empty};animation-timing-function:cubic-bezier(.3,.8,.2,1)}}}}"


STYLE: str = (
    "@keyframes flicker{0%{opacity:0}16%{opacity:.75}28%{opacity:.12}44%{opacity:.95}58%{opacity:.4}}"
    "@keyframes fade{from{opacity:0}}@keyframes hide{to{visibility:hidden}}"
    ".flicker{animation:flicker .45s both}"
    f".room{{animation:flicker .5s both,hide 0s {MAIN_AT + MAIN_TAKES:.2f}s forwards}}.dark{{animation:hide 0s {MAIN_AT + MAIN_TAKES:.2f}s forwards}}"
    f".main{{animation:fade {MAIN_TAKES}s {MAIN_AT}s ease-out both}}"
    # Two breaths, the second deeper, and it stays awake. The glow around each light swells with them.
    "@keyframes wake{0%{opacity:1}30%{opacity:.3}52%{opacity:.85}82%{opacity:0;visibility:visible}100%{opacity:0;visibility:hidden}}"
    "@keyframes swell{0%{opacity:0}30%{opacity:.6}52%{opacity:.08}82%{opacity:1;visibility:visible}100%{opacity:0;visibility:hidden}}"
    "@keyframes kindle{0%{opacity:.35}30%{opacity:.8}52%{opacity:.42}82%{opacity:1}}"
    f".asleep,.halo{{opacity:0;animation:{WAKE_TAKES}s {WAKE_AT}s ease-in-out both}}.asleep{{animation-name:wake}}.halo{{animation-name:swell}}"
    f".badge{{animation:kindle {WAKE_TAKES}s {WAKE_AT}s ease-in-out both}}"
    "@keyframes roll{from{transform:translateY(var(--roll))}}.reel{animation:roll 1s cubic-bezier(.2,.75,.2,1) both}"
    "@keyframes light{from{opacity:0}}.seg{animation:light .12s both}"
    "@keyframes rise{from{opacity:0;transform:translateY(10px)}}.print{animation:rise .5s cubic-bezier(.2,.8,.2,1) both}"
    + gauge_frames("sweep", "stroke-dasharray:0 200", "stroke-dasharray:100 200")
    + gauge_frames("turn", "transform:rotate(var(--rest))", "transform:rotate(var(--full))")
    + f".ring{{animation:light .2s both,sweep {GAUGE_LOOP:.2f}s both}}.hand{{animation:turn {GAUGE_LOOP:.2f}s both}}"
    "@keyframes pulse{0%,100%{opacity:0}45%{opacity:.62}}"
    f".test{{opacity:0}}.lamps{{animation:pulse {TEST_TAKES}s {TEST_AT}s ease-in-out both}}"
    "@media (prefers-reduced-motion:reduce){*{animation:none!important}.dark,.room{display:none}}"
)


def delay(
    seconds: float,
) -> str:
    return f"animation-delay:{seconds:.2f}s"


def draw_room(
    width: float,
    height: float,
    pictures: Dict[str, str],
) -> str:
    """Act 1, before the main light: a black shape, then the coral light on it, then the blue one."""
    frame, covered = f'width="{width}" height="{height}"', MAIN_AT + MAIN_TAKES
    return f'<image class="dark" {frame} href="{pictures["dark"]}"/>' + "".join(
        f'<image class="room" style="animation-delay:{start:.2f}s,{covered:.2f}s" {frame} href="{pictures[name]}"/>' for name, start in (("coral", CORAL_AT), ("blue", BLUE_AT))
    )


def draw_halos(
    spots: Sequence[Tuple[float, float, float, str]],
) -> str:
    """The glow that swells around every light as the machine breathes: x, y, radius and colour of each."""
    colors = sorted({color for *_, color in spots})
    fades = "".join(
        f'<radialGradient id="halo{index}"><stop offset=".3" stop-color="{color}" stop-opacity=".85"/><stop offset=".6" stop-color="{color}" stop-opacity=".28"/>'
        f'<stop offset="1" stop-color="{color}" stop-opacity="0"/></radialGradient>'
        for index, color in enumerate(colors)
    )
    glows = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="url(#halo{colors.index(color)})"/>' for x, y, radius, color in spots)
    return f'<defs>{fades}</defs><g class="halo">{glows}</g>'


def draw_odometer(
    place: Dict[str, Any],
    content: str,
    advances: Sequence[float],
) -> str:
    """A number whose digits stand at zero and then roll up, each reel a little longer than the one before."""
    size, x, y = place["size"], place["x"], place["y"]
    style = f'font-size="{size:.4g}" font-weight="{place["weight"]}" fill="{place["color"]}"'
    reels: List[str] = []
    fixed: List[str] = []
    for character, advance in zip(content, advances):
        if character.isdigit():
            turns = int(character) + 10 * min(len(reels), 3)
            rows = "".join(f'<tspan x="{x + advance / 2:.2f}" y="{y - row * size:.2f}">{(int(character) - row) % 10}</tspan>' for row in range(turns + 1))
            takes = ROLL_TAKES + len(reels) * ROLL_GAP
            reels.append(f'<text class="reel" text-anchor="middle" style="--roll:{turns * size:.1f}px;{delay(STATS_AT)};animation-duration:{takes:.2f}s" {style}>{rows}</text>')
        else:
            fixed.append(f'<text x="{x:.2f}" y="{y:g}" {style}>{character}</text>')
        x += advance
    # Only one row of each reel shows at a time. Commas hang below the row, so they stay outside its window.
    window = f'<clipPath id="reels"><rect x="{place["x"] - size:.1f}" y="{y - size * 0.8:.1f}" width="{x - place["x"] + size * 2:.1f}" height="{size * 0.84:.1f}"/></clipPath>'
    return f'{window}<g clip-path="url(#reels)">{"".join(reels)}</g>{"".join(fixed)}'


def draw_bar_test(
    rows: Sequence[str],
    color: str,
) -> Tuple[str, str]:
    """Every bar runs to full and back, one row at a time. Each row is a path across all twelve months."""
    nodes, frames = [], []
    for index, path in enumerate(rows):
        on, off = 45 * index / len(rows), 100 - 45 * (index + 1) / len(rows)
        frames.append(f"@keyframes row{index}{{0%{{opacity:0}}{on + 1:.0f}%{{opacity:1}}{off:.0f}%{{opacity:0}}}}")
        nodes.append(f'<path class="test" style="animation:row{index} {TEST_TAKES}s {TEST_AT}s steps(1,end) both" d="{path}" fill="{color}"/>')
    return "".join(nodes), "".join(frames)


def draw_lamp_test(
    x: float,
    y: float,
    pitch: float,
    radius: float,
    weeks: int,
    days: int,
    color: str,
    name: str,
) -> str:
    """Every lamp on a panel swells once, whether or not its day has anything to show."""
    left, top = x - pitch / 2, y - pitch / 2
    return (
        f'<pattern id="{name}" x="{left:.2f}" y="{top:.2f}" width="{pitch:g}" height="{pitch:g}" patternUnits="userSpaceOnUse"><circle cx="{pitch / 2:g}" cy="{pitch / 2:g}" r="{radius * 0.94:.1f}" fill="{color}"/></pattern>'
        f'<rect class="test lamps" x="{left:.1f}" y="{top:.1f}" width="{weeks * pitch:.1f}" height="{days * pitch:.1f}" fill="url(#{name})"/>'
    )
