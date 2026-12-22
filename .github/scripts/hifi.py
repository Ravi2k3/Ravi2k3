"""Write live numbers onto the rendered hi-fi.

The empty hi-fi was rendered once in 3D, straight from the front, so everything that changes can be laid on top as
plain text and shapes. `placement.json` came out of that render and says where each piece goes.
"""

from __future__ import annotations

import base64
import html
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

from font_widths import WIDTHS
from model import Day, Stats

ART: Path = Path(__file__).resolve().parent / "hifi"
SIZES: Tuple[str, ...] = ("wide", "phone")
PAGES: Tuple[str, ...] = ("dark", "light")

# One pastel per month, in the order of the meters and knobs, then the order starts again.
MONTH_COLORS: Tuple[str, ...] = ("#ffb6a6", "#ffe093", "#ace6bd", "#a8d5f6", "#cbb9f7", "#ffb8d4")
MONTH_NAMES: Tuple[str, ...] = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
PEAK_COLOR: str = "#ffffff"
# A day this strong reaches the edge of the record. Weaker days are lifted a little so they stay visible.
STRONG_DAY: int = 170
RAY_CURVE: float = 0.62
# The needle swings one radian either side of upright, from 0 to 100 percent.
NEEDLE_SWING: float = 1.0
DAYS_IN_YEAR: int = 365
# The 3D render drew small type a little wider than a browser does, so it is set slightly larger here to fill the same room.
SMALL_TYPE_GROWTH: float = 1.07
# Neighbouring month counts keep a gap, so each may fill only this share of its column.
MONTH_FILL: float = 0.9
# Space between a fact and its label where they share a line, as a share of the fact's size.
FACT_GAP: float = 0.34

STYLE: str = (
    ".spin{animation:spin 3.4s cubic-bezier(.13,.72,.16,1) both}@keyframes spin{from{transform:rotate(-540deg)}}"
    ".bar{transform-box:fill-box;transform-origin:bottom;animation:rise .9s cubic-bezier(.2,.9,.3,1.15) both}@keyframes rise{from{transform:scaleY(0)}}"
    ".needle{animation:swing 1.5s cubic-bezier(.3,1.7,.5,1) both}@keyframes swing{from{transform:rotate(var(--rest))}}"
    "@media (prefers-reduced-motion:reduce){.spin,.bar,.needle{animation:none}}"
)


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


def write_words(
    stats: Stats,
) -> Dict[str, str]:
    """What each place on the hi-fi should say. Long labels exist both whole and split over two lines."""
    busiest = stats.busiest_day
    words = {
        "total": f"{stats.total:,}",
        "since": f"{plural(stats.total, 'contribution')} since {stats.since}",
        "fact.0.value": f"{busiest.count:,}" if busiest else "0",
        "fact.0.label": f"busiest day, {busiest.when.day} {busiest.when:%B}" if busiest else "busiest day",
        "fact.1.value": stats.busiest_weekday or "None yet",
        "fact.1.label": "busiest weekday",
        "fact.2.value": f"{stats.typical_day:,}",
        "fact.2.label": "on a typical active day",
    }
    for index, month in enumerate(stats.months):
        words[f"month.{index}.name"], words[f"month.{index}.count"] = month.name, str(month.count)
    for index, language in enumerate(stats.languages):
        words[f"language.{index}.name"], words[f"language.{index}.percent"] = language.name, f"{language.percent:.1f}%"
    fields = (
        (stats.commits, plural(stats.commits, "commit")),
        (stats.repositories, plural(stats.repositories, "repository", "repositories")),
        (stats.pull_requests, plural(stats.pull_requests, "pull request")),
        (stats.issues, plural(stats.issues, "issue")),
        (stats.stars, plural(stats.stars, "star")),
        (stats.active_days, plural(stats.active_days, "active day")),
        (stats.day_streak, "day streak"),
        (stats.best_streak, "day best streak"),
    )
    for index, (count, label) in enumerate(fields):
        words[f"field.{index}.value"], words[f"field.{index}.label.0"] = f"{count:,}", label
    return words


def split_labels(
    words: Dict[str, str],
    slots: Sequence[str],
) -> Dict[str, str]:
    """Where the hi-fi has room for a second line, move the label's last word onto it."""
    split = dict(words)
    for slot in slots:
        if slot.endswith(".label.1"):
            first = f"{slot[:-1]}0"
            split[first], split[slot] = words[first].rsplit(" ", 1)
    return split


def fit_rows(
    places: Sequence[Dict[str, Any]],
    words: Dict[str, str],
) -> List[Dict[str, Any]]:
    """Size the text to its room. Pieces of the same kind shrink together, so a row never mixes sizes."""
    grown = [{**place, "size": place["size"] * (1 if place["slot"] == "total" else SMALL_TYPE_GROWTH)} for place in places]
    scales: Dict[str, float] = {}
    for place in grown:
        kind = re.sub(r"\d+", "#", place["slot"])
        room = (place["within"] or math.inf) * (MONTH_FILL if kind.startswith("month.") else 1)
        width = text_width(words.get(place["slot"], ""), place["size"], place["weight"], place["spacing"])
        scales[kind] = min(scales.get(kind, 1), room / width if width else 1)
    return [{**place, "size": place["size"] * scales[re.sub(r"\d+", "#", place["slot"])]} for place in grown]


def draw_text(
    place: Dict[str, Any],
    content: str,
) -> str:
    anchor = {"left": "start", "center": "middle", "right": "end"}[place["align"]]
    return (
        f'<text x="{place["x"]:g}" y="{place["y"]:g}" font-size="{place["size"]:.4g}" font-weight="{place["weight"]}" fill="{place["color"]}" '
        f'text-anchor="{anchor}" letter-spacing="{place["spacing"]:g}">{html.escape(content)}</text>'
    )


def follow_facts(
    places: Sequence[Dict[str, Any]],
    words: Dict[str, str],
) -> List[Dict[str, Any]]:
    """Where a fact and its label share a line, start the label after the fact, however long it is today."""
    by_slot = {place["slot"]: place for place in places}
    moved: List[Dict[str, Any]] = []
    for place in places:
        value = by_slot.get(place["slot"].replace(".label", ".value")) if place["slot"].startswith("fact.") else None
        if value and value is not place and value["y"] == place["y"]:
            width = text_width(words[value["slot"]], value["size"], value["weight"], value["spacing"])
            place = {**place, "x": round(value["x"] + width + value["size"] * FACT_GAP, 1)}
        moved.append(place)
    return moved


def draw_bar(
    place: Dict[str, Any],
    count: int,
    peak: int,
    order: int,
) -> str:
    tall = max(place["least"], place["tall"] * count / peak if peak else 0)
    color = PEAK_COLOR if count and count == peak else place["color"]
    return (
        f'<rect class="bar" style="animation-delay:{0.5 + order * 0.06:.2f}s" x="{place["x"] - place["wide"] / 2:.2f}" y="{place["y"] - tall:.2f}" '
        f'width="{place["wide"]:g}" height="{tall:.2f}" fill="{color}"/>'
    )


def draw_needle(
    place: Dict[str, Any],
    percent: float,
    order: int,
) -> str:
    turn = math.degrees(-NEEDLE_SWING + 2 * NEEDLE_SWING * percent / 100)
    rest = -math.degrees(NEEDLE_SWING) - turn
    return (
        f'<g transform="translate({place["x"]:g} {place["y"]:g}) rotate({turn:.2f})"><path class="needle" style="--rest:{rest:.1f}deg;animation-delay:{0.7 + order * 0.09:.2f}s" '
        f'd="M0 {-place["from"]:g}V{-place["to"]:g}" stroke="{place["color"]}" stroke-width="{place["wide"]:g}" stroke-linecap="round"/></g>'
    )


def year_turn(
    day: Day,
) -> float:
    """How far round the record a day sits, in degrees, with 1 January at the top."""
    return min(day.when.timetuple().tm_yday - 1, DAYS_IN_YEAR - 1) / DAYS_IN_YEAR * 360


def tint(
    color: str,
    light: Sequence[float],
) -> str:
    """Colour as it looks printed on the record, under the scene's own light."""
    parts = (min(255, round(int(color[index : index + 2], 16) * light[index // 2])) for index in (1, 3, 5))
    return "#" + "".join(f"{part:02x}" for part in parts)


def draw_record(
    place: Dict[str, Any],
    days: Sequence[Day],
    light: Sequence[float],
) -> str:
    rays: Dict[int, List[str]] = {}
    for day in days:
        if day.count:
            reach = place["from"] + place["least"] + place["reach"] * (min(day.count, STRONG_DAY) / STRONG_DAY) ** RAY_CURVE
            turn = math.radians(year_turn(day))
            across, up = math.sin(turn), -math.cos(turn)
            rays.setdefault(day.when.month - 1, []).append(f"M{across * place['from']:.1f} {up * place['from']:.1f}L{across * reach:.1f} {up * reach:.1f}")
    nodes = [
        f'<path d="{"".join(lines)}" stroke="{tint(MONTH_COLORS[month % len(MONTH_COLORS)], light)}" stroke-width="{place["wide"]:g}" stroke-linecap="round"/>'
        for month, lines in sorted(rays.items())
    ]
    for month, name in enumerate(MONTH_NAMES):
        turn = (month + 0.5) * 30
        flip = 180 if math.cos(math.radians(turn)) < 0 else 0
        nodes.append(
            f'<text transform="rotate({turn:g}) translate(0 {-place["names"]:g}) rotate({flip})" y="{place["size"] * 0.34:.1f}" font-size="{place["size"]:g}" '
            f'font-weight="700" text-anchor="middle" fill="{tint(MONTH_COLORS[month % len(MONTH_COLORS)], light)}">{name}</text>'
        )
    return f'<g transform="translate({place["x"]:g} {place["y"]:g})"><g class="spin">{"".join(nodes)}</g></g>'


def describe(
    stats: Stats,
) -> str:
    words = write_words(stats)
    fields = ", ".join(f"{words[f'field.{index}.value']} {words[f'field.{index}.label.0']}" for index in range(8))
    months = ", ".join(f"{month.name} {month.count:,}" for month in stats.months)
    languages = ", ".join(f"{language.name} {language.percent:.1f}%" for language in stats.languages)
    return f"{words['total']} {words['since']}. {fields}. {months}. {languages}."


def draw_hifi(
    stats: Stats,
    size: str,
    page: str,
    font_data: str,
) -> str:
    plan = json.loads((ART / "placement.json").read_text(encoding="utf-8"))[f"{size}-{page}"]
    light = json.loads((ART / "record-light.json").read_text(encoding="utf-8"))[page]
    picture = base64.b64encode((ART / f"hifi-{size}-{page}.webp").read_bytes()).decode("ascii")
    words = split_labels(write_words(stats), [place["slot"] for place in plan["texts"]])
    peak = max(month.count for month in stats.months)
    nodes = [draw_text(place, words[place["slot"]]) for place in follow_facts(fit_rows(plan["texts"], words), words) if words.get(place["slot"])]
    for place in plan["marks"]:
        kind, _, rest = place["slot"].partition(".")
        order = int(rest.split(".")[0]) if rest else 0
        if kind == "month":
            nodes.append(draw_bar(place, stats.months[order].count, peak, order))
        elif kind == "language" and order < len(stats.languages):
            nodes.append(draw_needle(place, stats.languages[order].percent, order))
        elif kind == "record":
            nodes.append(draw_record(place, stats.days, light))
    width, height = plan["width"], plan["height"]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" '
        f'aria-label="{html.escape(describe(stats), quote=True)}"><style>'
        f"@font-face{{font-family:'Google Sans Flex';src:url(data:font/woff2;base64,{font_data}) format('woff2');font-weight:100 900}}"
        f"text{{font-family:'Google Sans Flex',system-ui,-apple-system,sans-serif}}{STYLE}</style>"
        f'<image width="{width}" height="{height}" href="data:image/webp;base64,{picture}"/>{"".join(nodes)}</svg>'
    )
