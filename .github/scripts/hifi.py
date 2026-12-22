"""Write live numbers into the rendered hi-fi.

The hi-fi was ray traced once, straight from the front, in two layers: everything behind the glass, and only what the
glass adds on top. Numbers, gauges and lamps go between the two, so the reflections pass over them as they would in
life. `placement.json` came out of the same render and says where each piece goes.
"""

from __future__ import annotations

import base64
import html
import json
import math
import re
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from font_widths import WIDTHS
from model import Day, Language, Stats
from motion import (
    BAR_GAP,
    GAUGE_GAP,
    GAUGE_TAKES,
    LABEL_GAP,
    LAMP_GAP,
    PRINT_GAP,
    SCREEN_AT,
    SEGMENT_GAP,
    STATS_AT,
    STYLE,
    TEST_AT,
    delay,
    draw_bar_test,
    draw_halos,
    draw_lamp_test,
    draw_odometer,
    draw_room,
)

ART: Path = Path(__file__).resolve().parent / "hifi"
SIZES: Tuple[str, ...] = ("wide", "phone")

PEAK_COLOR: str = "#ffffff"
SEGMENTS: int = 9
# How dark the gaps between the screen's pixels are. Any darker and the small print starts to break up.
PIXEL_SHADE: float = 0.2
# How much of a segment's step is lit. The rest is the gap below the next one.
SEGMENT_FILL: float = 0.78
# The gauges are open at the bottom and fill clockwise from the lower left. Degrees, anticlockwise from the right.
GAUGE_START: float = 226.8
GAUGE_SWEEP: float = 273.6
# Thin digits look dimmer than the broad ring in the same colour, so they are mixed this far towards white to match by eye.
DIGIT_LIFT: float = 0.32
# How far through its climb a gauge is when its number lights up, just as the light arrives.
GAUGE_LANDS: float = 0.55
# The knobs' own colours, one per column, for the glow around them as the machine wakes.
COLUMN_COLORS: Tuple[str, ...] = ("#ff8f7a", "#ffc35c", "#8fe08f", "#7db8ff", "#a98bff", "#ff7fc0")
# A knob's pointer reaches this share of its radius, and its glow this many times its radius.
POINTER_REACH: float = 0.78
HALO_REACH: float = 2.3
TEST_COLOR: str = "#ffe2d4"
# Six colours, one per month, then the order starts again. A lamp's strength grows at each of these daily counts.
HUES: int = 6
LAMP_STEPS: Tuple[int, ...] = (1, 8, 19, 46)
MONTH_COLORS: Tuple[str, ...] = ("#ffd3c6", "#fff0bd", "#d3f4da", "#d2ebff", "#e4daff", "#ffdaea")
DAYS_IN_WEEK: int = 7
# The renderer sets small type a little wider than a browser does, so it is drawn slightly larger here to fill the same room.
SMALL_TYPE_GROWTH: float = 1.07
FULL_SIZE_SLOTS: Tuple[str, ...] = ("total", "language.#.percent")
# Neighbouring month counts keep a gap, so each may fill only this share of its column.
MONTH_FILL: float = 0.9
# Clear space kept between a month's name and the edge of its panel, in lamp spacings.
NAME_MARGIN: float = 0.8


def plural(
    count: int,
    word: str,
    many: str = "",
) -> str:
    return word if count == 1 else many or f"{word}s"


def text_width(
    content: str,
    size: float,
    weight: int,
    spacing: float,
) -> float:
    widths = WIDTHS[min((known for known in WIDTHS if known >= weight), default=max(WIDTHS))]
    return sum(widths.get(character, widths["m"]) * size + spacing for character in content)


def reel_advances(
    content: str,
    size: float,
    weight: int,
    spacing: float,
) -> List[float]:
    """Room for each character of a rolling number. Every digit gets the widest one's room, so no two ever touch as they pass."""
    widest = max(text_width(digit, size, weight, spacing) for digit in "0123456789")
    return [widest if character.isdigit() else text_width(character, size, weight, spacing) for character in content]


def write_words(
    stats: Stats,
) -> Dict[str, str]:
    """What each place on the hi-fi should say."""
    words = {"total": f"{stats.total:,}", "since": f"{plural(stats.total, 'contribution')} since {stats.since}"}
    for index, month in enumerate(stats.months):
        words[f"month.{index}.name"], words[f"month.{index}.count"] = month.name, str(month.count)
    for index, language in enumerate(stats.languages):
        words[f"language.{index}.name"], words[f"language.{index}.percent"] = language.name, f"{language.percent:.1f}%"
    work = (
        (stats.commits, plural(stats.commits, "commit")),
        (stats.repositories, plural(stats.repositories, "repository", "repositories")),
        (stats.pull_requests, plural(stats.pull_requests, "pull request")),
        (stats.issues, plural(stats.issues, "issue")),
        (stats.stars, plural(stats.stars, "star")),
        (stats.active_days, plural(stats.active_days, "active day")),
    )
    for index, (count, label) in enumerate(work):
        words[f"field.{index}.value"], words[f"field.{index}.label.0"] = f"{count:,}", label
    busiest = stats.busiest_day
    days = (
        (f"{stats.day_streak:,}", ("day streak",)),
        (f"{stats.best_streak:,}", ("best streak",)),
        (f"{busiest.count if busiest else 0:,}", ("most in a day",)),
        (f"{busiest.when.day} {busiest.when:%b}" if busiest else "None", ("busiest day",)),
        (stats.busiest_weekday[:3] if stats.busiest_weekday else "None", ("busiest", "weekday")),
        (f"{stats.typical_day:,}", ("typical", "active day")),
    )
    for index, (value, lines) in enumerate(days):
        words[f"fact.{index}.value"] = value
        words.update({f"fact.{index}.label.{line}": text for line, text in enumerate(lines)})
    return words


def lighten(
    color: str,
    share: float,
) -> str:
    channels = (int(color[index : index + 2], 16) for index in (1, 3, 5))
    return "#" + "".join(f"{round(channel + (255 - channel) * share):02x}" for channel in channels)


def kind_of(
    slot: str,
) -> str:
    return re.sub(r"\d+", "#", slot)


def fit_rows(
    places: Sequence[Dict[str, Any]],
    words: Dict[str, str],
) -> List[Dict[str, Any]]:
    """Size the text to its room. Pieces of the same kind shrink together, so a row never mixes sizes."""
    grown = [{**place, "size": place["size"] * (1 if kind_of(place["slot"]) in FULL_SIZE_SLOTS else SMALL_TYPE_GROWTH)} for place in places]
    scales: Dict[str, float] = {}
    for place in grown:
        kind = kind_of(place["slot"])
        room = (place["within"] or math.inf) * (MONTH_FILL if kind.startswith("month.") else 1)
        content, look = words.get(place["slot"], ""), (place["size"], place["weight"], place["spacing"])
        width = sum(reel_advances(content, *look)) if kind == "total" else text_width(content, *look)
        scales[kind] = min(scales.get(kind, 1), room / width if width else 1)
    return [{**place, **{part: place[part] * scales[kind_of(place["slot"])] for part in ("size", "spacing")}} for place in grown]


def draw_text(
    place: Dict[str, Any],
    content: str,
    motion: str = "",
) -> str:
    anchor = {"left": "start", "center": "middle", "right": "end"}[place["align"]]
    return (
        f'<text x="{place["x"]:g}" y="{place["y"]:g}" font-size="{place["size"]:.4g}" font-weight="{place["weight"]}" fill="{place["color"]}" '
        f'text-anchor="{anchor}" letter-spacing="{place["spacing"]:g}"{motion}>{html.escape(content)}</text>'
    )


def segment_box(
    place: Dict[str, Any],
    segment: int,
) -> Tuple[float, float, float, float]:
    """Left, top, width and height of one segment of a month's bar, counted from the bottom."""
    step = place["tall"] / SEGMENTS
    return place["x"] - place["wide"] / 2, place["y"] - (segment + SEGMENT_FILL) * step, place["wide"], step * SEGMENT_FILL


def draw_bar(
    place: Dict[str, Any],
    count: int,
    peak: int,
    order: int,
) -> str:
    """A month as a stack of lit segments. Any month with work in it lights at least one."""
    lit = max(1, round(SEGMENTS * count / peak)) if count else 0
    color = PEAK_COLOR if count == peak else place["color"]
    nodes = []
    for segment in range(lit):
        x, y, wide, tall = segment_box(place, segment)
        nodes.append(f'<rect class="seg" style="{delay(STATS_AT + order * BAR_GAP + segment * SEGMENT_GAP)}" x="{x:.2f}" y="{y:.2f}" width="{wide:g}" height="{tall:.2f}" fill="{color}"/>')
    return "".join(nodes)


def draw_gauge(
    place: Dict[str, Any],
    percent: float,
    order: int,
) -> str:
    """Light in the gauge's slot. The path is the whole slot and the light is a dash along it, so it can sweep all the way round."""
    x, y, radius = place["x"], place["y"], place["radius"]
    points = [(x + radius * math.cos(math.radians(angle)), y - radius * math.sin(math.radians(angle))) for angle in (GAUGE_START, GAUGE_START - GAUGE_SWEEP)]
    path = f"M{points[0][0]:.2f} {points[0][1]:.2f}A{radius:g} {radius:g} 0 1 1 {points[1][0]:.2f} {points[1][1]:.2f}"
    return (
        f'<path class="ring" pathLength="100" stroke-dasharray="{min(max(percent, 0.1), 100):.2f} 200" style="{delay(TEST_AT + order * GAUGE_GAP)}" d="{path}" '
        f'stroke="{place["color"]}" stroke-width="{place["wide"]:g}" stroke-linecap="round" fill="none"/>'
    )


def draw_pointer(
    place: Dict[str, Any],
    percent: float,
    order: int,
) -> str:
    """A knob's pointer, standing where its gauge's light ends."""
    turned = GAUGE_SWEEP * percent / 100
    return (
        f'<g transform="translate({place["x"]:g} {place["y"]:g}) rotate({turned - GAUGE_START:.2f})"><path class="hand" style="--rest:{-turned:.1f}deg;--full:{GAUGE_SWEEP - turned:.1f}deg;{delay(TEST_AT + order * GAUGE_GAP)}" '
        f'd="M{place["from"]:g} 0H{place["to"]:g}" stroke="{place["color"]}" stroke-width="{place["wide"]:g}" stroke-linecap="round"/></g>'
    )


def embed(
    path: Path,
) -> str:
    return f"data:image/webp;base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def draw_badge(
    language: Language,
    ring: Dict[str, Any],
    across: float,
) -> str:
    """The language's badge under its glass cap, or its first letters for one that has not been rendered yet."""
    path = ART / f"logo-{language.name.lower().replace('+', 'p')}.webp"
    x, y = ring["x"], ring["y"]
    if path.is_file():
        return f'<image x="{x - across / 2:.2f}" y="{y - across / 2:.2f}" width="{across:.2f}" height="{across:.2f}" href="{embed(path)}"/>'
    return (
        f'<text x="{x:g}" y="{y + ring["cap"] * 0.28:.1f}" font-size="{ring["cap"] * 0.8:.1f}" font-weight="800" fill="#ffffff" '
        f'text-anchor="middle">{html.escape(language.name[:2])}</text>'
    )


def lamp_level(
    count: int,
) -> int:
    return sum(1 for step in LAMP_STEPS if count >= step)


def place_days(
    days: Sequence[Day],
) -> List[Tuple[int, int, Day]]:
    """Each day's column and row: a week to a column, Sunday on top, the oldest week first."""
    first = days[0].when
    sunday = first - timedelta(days=first.isoweekday() % DAYS_IN_WEEK)
    return [(*divmod((day.when - sunday).days, DAYS_IN_WEEK), day) for day in days]


def draw_lamps(
    grid: Dict[str, Any],
    names: Dict[str, Any],
    days: Sequence[Tuple[int, int, Day]],
    first_week: int,
    weeks: int,
    patch: float,
) -> str:
    """The lit lamps of one panel and the months above them."""
    pitch, columns, nodes = grid["pitch"], {}, []  # type: float, Dict[int, List[str]], List[str]
    size = names["size"] * SMALL_TYPE_GROWTH
    end = -math.inf
    for week, weekday, day in days:
        column = week - first_week
        if not 0 <= column < weeks:
            continue
        level = lamp_level(day.count)
        if level:
            x, y = grid["x"] + column * pitch - patch / 2, grid["y"] + weekday * pitch - patch / 2
            columns.setdefault(week, []).append(f'<use href="#lamp{(day.when.month - 1) % HUES}{level}" x="{x:.1f}" y="{y:.1f}"/>')
        if day.when.day == 1:
            # Named over the first full week of the month, unless that would run off the panel or into the last name.
            width = text_width(f"{day.when:%b}", size, 700, 0)
            x = min(names["x"] + (column + (1 if weekday else 0)) * pitch, names["x"] + names["right"] - NAME_MARGIN * pitch - width)
            if x > end:
                nodes.append(f'<text x="{x:.1f}" y="{names["y"]:g}" font-size="{size:.4g}" font-weight="700" fill="{MONTH_COLORS[(day.when.month - 1) % HUES]}" class="flicker" style="{delay(SCREEN_AT)}">{day.when:%b}</text>')
                end = x + width
    nodes.extend(f'<g class="flicker" style="{delay(STATS_AT + week * LAMP_GAP)}">{"".join(lamps)}</g>' for week, lamps in sorted(columns.items()))
    test = draw_lamp_test(grid["x"], grid["y"], pitch, grid["radius"], weeks, DAYS_IN_WEEK, TEST_COLOR, f"lamps{first_week}")
    return test + "".join(nodes)


def describe(
    stats: Stats,
) -> str:
    words = write_words(stats)
    counts = ", ".join(f"{words[f'field.{index}.value']} {words[f'field.{index}.label.0']}" for index in range(6))
    months = ", ".join(f"{month.name} {month.count:,}" for month in stats.months)
    languages = ", ".join(f"{language.name} {language.percent:.1f}%" for language in stats.languages)
    return f"{words['total']} {words['since']}. {counts}, {stats.day_streak} day streak, best streak {stats.best_streak} days. {months}. {languages}."


def entrance(
    part: str,
    piece: str,
    order: int,
) -> str:
    """How a piece of text comes in. The labels on the metal light up as the machine wakes, and the numbers wait for the third act."""
    if piece == "percent":
        return f' class="flicker" style="{delay(STATS_AT + order * GAUGE_GAP + GAUGE_TAKES * GAUGE_LANDS)}"'
    if piece == "count":
        return f' class="flicker" style="{delay(STATS_AT + order * BAR_GAP + 0.3)}"'
    if piece == "value":
        return f' class="print" style="{delay(STATS_AT + 0.2 + (order + (3 if part == "fact" else 0)) * PRINT_GAP)}"'
    if part in ("language", "field", "fact"):
        return f' class="flicker" style="{delay(SCREEN_AT + order * LABEL_GAP)}"'
    return ""


def place_halos(
    plan: Dict[str, Any],
    marks: Dict[str, Dict[str, Any]],
) -> List[Tuple[float, float, float, str]]:
    """A glow for every knob and gauge. The lower knobs carry no pointer, so they are found from their numbers, which hang just as far below."""
    values = {text["slot"]: text for text in plan["texts"] if text["slot"].endswith(".value")}
    drop = values["field.0.value"]["y"] - marks["knob.0"]["y"]
    spots = []
    for index, color in enumerate(COLUMN_COLORS):
        knob, ring, lower = marks[f"knob.{index}"], marks[f"language.{index}.ring"], values[f"fact.{index}.value"]
        reach = knob["to"] / POINTER_REACH * HALO_REACH
        spots += [(knob["x"], knob["y"], reach, color), (lower["x"], lower["y"] - drop, reach, color), (ring["x"], ring["y"], ring["radius"] * 1.5, color)]
    return spots


def find_mark(
    plan: Dict[str, Any],
    slot: str,
) -> Optional[Dict[str, Any]]:
    return next((mark for mark in plan["marks"] if mark["slot"] == slot), None)


def draw_hifi(
    stats: Stats,
    size: str,
    font_data: str,
) -> str:
    plans = json.loads((ART / "placement.json").read_text(encoding="utf-8"))
    plan, words = plans[size], write_words(stats)
    marks: Dict[str, Dict[str, Any]] = {mark["slot"]: mark for mark in plan["marks"]}
    width, height = plan["width"], plan["height"]
    texts = [place for place in fit_rows(plan["texts"], words) if words.get(place["slot"])]
    behind = {"total", "since", "month"}
    screen, metal, percents = [], [], []  # type: List[str], List[str], List[str]
    for place in texts:
        kind = place["slot"].split(".")
        if kind[-1] == "percent":
            place = {**place, "color": lighten(place["color"], DIGIT_LIFT)}
        layer = percents if kind[-1] == "percent" else screen if kind[0] in behind else metal
        order = int(kind[1]) if len(kind) > 1 else 0
        if place["slot"] == "total":
            look = (place["size"], place["weight"], place["spacing"])
            advances = reel_advances(words["total"], *look)
            # The first digit sits in the middle of its room, so the number moves left until that digit lines up with the text below.
            slack = (advances[0] - text_width(words["total"][0], *look)) / 2
            layer.append(draw_odometer({**place, "x": place["x"] - slack}, words["total"], advances))
        else:
            layer.append(draw_text(place, words[place["slot"]], entrance(kind[0], kind[-1], order)))

    bars = [marks[f"month.{index}.bar"] for index in range(len(stats.months))]
    peak = max(month.count for month in stats.months)
    rows_of_segments = ["".join("M{:.1f} {:.1f}h{:.1f}v{:.1f}h-{:.1f}z".format(*box, box[2]) for box in (segment_box(bar, segment) for bar in bars)) for segment in range(SEGMENTS)]
    bar_test, bar_frames = draw_bar_test(rows_of_segments, bars[0]["color"])
    screen.append(bar_test)
    screen.extend(draw_bar(bar, month.count, peak, index) for index, (bar, month) in enumerate(zip(bars, stats.months)))
    # Badges and lamps were rendered on the wide hi-fi, so the phone one scales them by the same parts' sizes.
    badge_patch = plans["badgePatch"] * marks["language.0.ring"]["cap"] / find_mark(plans["wide"], "language.0.ring")["cap"]
    lights = "".join(draw_gauge(marks[f"language.{index}.ring"], language.percent, index) for index, language in enumerate(stats.languages))
    badges = "".join(draw_badge(language, marks[f"language.{index}.ring"], badge_patch) for index, language in enumerate(stats.languages))
    # The numbers glow with the rings, as one light.
    digits = "".join(percents)
    rows = [mark["y"] for slot, mark in marks.items() if slot.endswith(".ring")]
    reach = marks["language.0.ring"]["radius"] * 1.5
    pointers = "".join(draw_pointer(marks[f"knob.{index}"], language.percent, index) for index, language in enumerate(stats.languages))

    wide_lamps, days = find_mark(plans["wide"], "lamps.0"), place_days(stats.days)
    lamp_patch = plans["lampPatch"] * marks["lamps.0"]["radius"] / wide_lamps["radius"]
    lamps, first_week = "", 0
    for index, weeks in enumerate(plan["weeks"]):
        lamps += draw_lamps(marks[f"lamps.{index}"], marks[f"lampnames.{index}"], days, first_week, weeks, lamp_patch)
        first_week += weeks
    used = {((day.when.month - 1) % HUES, lamp_level(day.count)) for day in stats.days if day.count}
    lamp_art = "".join(f'<image id="lamp{hue}{level}" width="{lamp_patch:.2f}" height="{lamp_patch:.2f}" href="{embed(ART / f"lamp-{hue}-{level}.webp")}"/>' for hue, level in sorted(used))
    room = draw_room(width, height, {name: embed(ART / f"{size}-{name}.webp") for name in ("dark", "coral")})

    pixels = marks["pixels"]
    pitch, gap = pixels["pitch"], pixels["gap"]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" '
        f'aria-label="{html.escape(describe(stats), quote=True)}"><style>'
        f"@font-face{{font-family:'Google Sans Flex';src:url(data:font/woff2;base64,{font_data}) format('woff2');font-weight:100 900}}"
        f"text{{font-family:'Google Sans Flex',system-ui,-apple-system,sans-serif}}{STYLE}{bar_frames}</style><defs>"
        f'<filter id="glow" x="-5%" y="-10%" width="110%" height="120%"><feGaussianBlur stdDeviation="{pitch * 1.6:.1f}" result="soft"/>'
        f'<feComponentTransfer in="soft" result="dim"><feFuncA type="linear" slope=".55"/></feComponentTransfer><feMerge><feMergeNode in="dim"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
        f'<filter id="backlit" x="-2%" y="-2%" width="104%" height="104%"><feGaussianBlur stdDeviation="{pitch * 1.3:.1f}" result="soft"/>'
        f'<feComponentTransfer in="soft" result="dim"><feFuncA type="linear" slope=".16"/></feComponentTransfer><feMerge><feMergeNode in="dim"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
        f'<filter id="spill" filterUnits="userSpaceOnUse" x="0" y="{min(rows) - reach:.0f}" width="{width}" height="{max(rows) - min(rows) + reach * 2:.0f}"><feGaussianBlur stdDeviation="{marks["language.0.ring"]["wide"] * 0.9:.1f}"/></filter>'
        f'<pattern id="pixels" x="{pixels["x"]:g}" y="{pixels["y"]:g}" width="{pitch:g}" height="{pitch:g}" patternUnits="userSpaceOnUse"><path d="M0 0H{pitch:g}V{gap:g}H{gap:g}V{pitch:g}H0Z" fill-opacity="{PIXEL_SHADE}"/></pattern>'
        f"{lamp_art}</defs>"
        f'{room}<g class="main"><image width="{width}" height="{height}" href="{embed(ART / f"{size}-base.webp")}"/>'
        f'<image class="asleep" width="{width}" height="{height}" href="{embed(ART / f"{size}-asleep.webp")}"/>{draw_halos(place_halos(plan, marks))}<g class="badge">{badges}</g></g>'
        f'<g class="flicker" style="{delay(SCREEN_AT)}"><g filter="url(#glow)">{"".join(screen)}</g></g><rect x="{pixels["x"]:g}" y="{pixels["y"]:g}" width="{pixels["wide"]:g}" height="{pixels["tall"]:g}" fill="url(#pixels)"/>'
        f'<g filter="url(#spill)" opacity=".6">{lights}{digits}</g>{lights}{digits}{lamps}'
        f'<image class="main" width="{width}" height="{height}" href="{embed(ART / f"{size}-glass.webp")}"/>'
        f'<g filter="url(#backlit)">{"".join(metal)}</g>{pointers}</svg>'
    )
