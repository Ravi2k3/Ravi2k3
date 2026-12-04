#!/usr/bin/env python3
"""Generate the profile README SVG panels."""

from __future__ import annotations

import argparse
import html
import json
import math
import os
import sys
import textwrap
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple

GRAPHQL_ENDPOINT: str = "https://api.github.com/graphql"
LOGIN: str = "Ravi2k3"
LANGUAGES_QUERY: str = (
    "query($login:String!){ user(login:$login){ repositories(first:100, "
    "ownerAffiliations:OWNER, isFork:false){ nodes{ languages(first:10, "
    "orderBy:{field:SIZE, direction:DESC}){ edges{ size node{ name } } } } } } }"
)
STARS_QUERY: str = (
    "query($login:String!){ user(login:$login){ repositories(first:100, "
    "ownerAffiliations:OWNER, isFork:false){ nodes{ stargazerCount } } } }"
)
ACTIVITY_QUERY: str = (
    "query($login:String!){ user(login:$login){ contributionsCollection{ "
    "contributionCalendar{ totalContributions "
    "weeks{ contributionDays{ contributionCount } } } } } }"
)

# Left out of the language panel by choice, so percentages cover what remains.
HIDDEN_LANGUAGES: Tuple[str, ...] = ("Dart",)
MAX_LANGUAGES: int = 6

DESKTOP_WIDTH: int = 1200
MOBILE_WIDTH: int = 720
MOBILE_GRAPH_WEEKS: int = 27

RUN_START_SECONDS: float = 0.8
RUN_SECONDS: float = 4.2
INTENSITY_THRESHOLDS: Tuple[int, ...] = (5, 15, 30)


@dataclass(frozen=True)
class Theme:
    name: str
    ink: str
    mute: str
    accent: str
    empty: str
    heat: Tuple[str, ...]
    language_colors: Tuple[str, ...]


@dataclass(frozen=True)
class LanguageStat:
    name: str
    percent: float


@dataclass(frozen=True)
class Activity:
    total: int
    weeks: List[List[int]]
    stars: int

    @property
    def days(self) -> List[int]:
        return [count for week in self.weeks for count in week]

    @property
    def active_days(self) -> int:
        return sum(1 for count in self.days if count)

    @property
    def longest_streak(self) -> int:
        longest = current = 0
        for count in self.days:
            current = current + 1 if count else 0
            longest = max(longest, current)
        return longest


THEMES: Tuple[Theme, ...] = (
    Theme(
        name="dark",
        ink="#e6edf3",
        mute="#9198a1",
        accent="#ff5a1f",
        empty="#161b22",
        heat=("#5a1f0a", "#a3330c", "#e5470f", "#ff5a1f"),
        language_colors=("#ff5a1f", "#ff8a4c", "#ffb38a", "#ffe3d6", "#8f2f0c", "#d9420f"),
    ),
    Theme(
        name="light",
        ink="#1f2328",
        mute="#59636e",
        accent="#d63900",
        empty="#f0f2f4",
        heat=("#ffd4c2", "#ff9a6b", "#f2601f", "#d63900"),
        language_colors=("#d63900", "#f2601f", "#ff9a6b", "#a32b00", "#ffc4a8", "#6e1e00"),
    ),
)

# Every moving part uses CSS animation so they share one clock, including when a tab loads in the background.
GRAPH_MOTION_CSS: str = (
    ".lit{animation:ignite .22s linear both;}"
    "@keyframes ignite{from{fill:var(--e);}}"
    f".trace{{animation:walk {RUN_SECONDS}s linear both,settle .8s linear forwards;}}"
    "@keyframes walk{from{stroke-dashoffset:1;}to{stroke-dashoffset:0;}}"
    "@keyframes settle{to{opacity:.16;}}"
    f".head{{opacity:0;offset-rotate:0deg;animation:run {RUN_SECONDS}s linear both,show .01s linear forwards;}}"
    "@keyframes run{from{offset-distance:0%;}to{offset-distance:100%;}}"
    "@keyframes show{to{opacity:1;}}"
    ".alive{opacity:0;transform-box:fill-box;transform-origin:center;animation:ping 1.8s ease-out infinite;}"
    "@keyframes ping{from{opacity:.9;transform:scale(1);}to{opacity:0;transform:scale(3);}}"
    "@media (prefers-reduced-motion:reduce){.lit{animation:none;}.trace{animation:none;opacity:.16;}.head,.alive{display:none;}}"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate profile SVG panels.")
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Output directory for SVG panels.",
    )
    return parser.parse_args()


def read_font_data(
    font_path: Path,
) -> str:
    font_data = "".join(font_path.read_text(encoding="utf-8").split())
    if not font_data:
        raise ValueError(f"Font base64 file is empty: {font_path}")
    return font_data


def graphql_user(
    token: str,
    query: str,
) -> Dict[str, Any]:
    payload = json.dumps({"query": query, "variables": {"login": LOGIN}}).encode("utf-8")
    request = urllib.request.Request(
        GRAPHQL_ENDPOINT,
        data=payload,
        method="POST",
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "profile-generator",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            decoded = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"GitHub GraphQL HTTP {error.code}: {detail}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"GitHub GraphQL request failed: {error.reason}") from error

    if decoded.get("errors"):
        raise RuntimeError(f"GitHub GraphQL returned errors: {json.dumps(decoded['errors'])[:500]}")
    return decoded["data"]["user"]


def fetch_languages(
    token: str,
) -> List[LanguageStat]:
    repositories = graphql_user(token, LANGUAGES_QUERY)["repositories"]["nodes"]
    sizes_by_name: Dict[str, int] = {}
    for repository in repositories:
        for edge in repository["languages"]["edges"]:
            name = edge["node"]["name"]
            sizes_by_name[name] = sizes_by_name.get(name, 0) + int(edge["size"])
    visible = sorted(
        (item for item in sizes_by_name.items() if item[0] not in HIDDEN_LANGUAGES),
        key=lambda item: item[1],
        reverse=True,
    )[:MAX_LANGUAGES]
    total_size = sum(size for _, size in visible)
    if total_size <= 0:
        raise RuntimeError("GitHub returned no language byte counts for owner repositories.")
    return [LanguageStat(name=name, percent=(size / total_size) * 100) for name, size in visible]


def fetch_activity(
    token: str,
) -> Activity:
    calendar = graphql_user(token, ACTIVITY_QUERY)["contributionsCollection"]["contributionCalendar"]
    weeks = [[day["contributionCount"] for day in week["contributionDays"]] for week in calendar["weeks"]]
    if not any(any(week) for week in weeks):
        raise RuntimeError("GitHub returned an empty contribution calendar.")
    repositories = graphql_user(token, STARS_QUERY)["repositories"]["nodes"]
    stars = sum(int(repository["stargazerCount"]) for repository in repositories)
    return Activity(total=calendar["totalContributions"], weeks=weeks, stars=stars)


def svg_document(
    width: int,
    height: int,
    label: str,
    font_data: str,
    body: List[str],
    extra_css: str = "",
) -> str:
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'width="{width}" height="{height}" role="img" aria-label="{html.escape(label, quote=True)}">',
            "<style>",
            f"@font-face{{font-family:'Google Sans Flex';src:url(data:font/woff2;base64,{font_data}) format('woff2');"
            "font-weight:100 900;}",
            "text{font-family:'Google Sans Flex',system-ui,-apple-system,sans-serif;}",
            extra_css,
            "</style>",
            *body,
            "</svg>",
        ]
    )


def text_node(
    x: float,
    y: float,
    content: str,
    size: int,
    fill: str,
    weight: int = 400,
    tracking: float = 0.0,
) -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
        f'letter-spacing="{tracking}">{html.escape(content)}</text>'
    )


def heat_color(
    count: int,
    theme: Theme,
) -> str:
    return theme.heat[sum(count >= threshold for threshold in INTENSITY_THRESHOLDS)]


def run_graph(
    weeks: List[List[int]],
    theme: Theme,
    y: int,
    width: int,
    radius: int,
) -> Tuple[List[str], int]:
    """Draw active days lighting up as one path walks through them in date order."""
    x = 3
    pitch = width / len(weeks)
    cell = pitch * 0.84
    active: List[Tuple[float, float, int]] = []
    nodes: List[str] = []
    for column, week in enumerate(weeks):
        for row, count in enumerate(week):
            cell_x = x + column * pitch
            cell_y = y + row * pitch
            if count:
                active.append((cell_x, cell_y, count))
            else:
                nodes.append(
                    f'<rect x="{cell_x:.1f}" y="{cell_y:.1f}" width="{cell:.1f}" height="{cell:.1f}" '
                    f'rx="{radius}" fill="{theme.empty}"/>'
                )

    centers = [(cell_x + cell / 2, cell_y + cell / 2) for cell_x, cell_y, _ in active]
    distances = [0.0]
    for previous, current in zip(centers, centers[1:]):
        distances.append(distances[-1] + math.dist(previous, current))
    route_length = distances[-1] or 1.0

    for (cell_x, cell_y, count), distance in zip(active, distances):
        delay = RUN_START_SECONDS + RUN_SECONDS * distance / route_length
        nodes.append(
            f'<rect class="lit" x="{cell_x:.1f}" y="{cell_y:.1f}" width="{cell:.1f}" height="{cell:.1f}" '
            f'rx="{radius}" fill="{heat_color(count, theme)}" style="--e:{theme.empty};animation-delay:{delay:.2f}s"/>'
        )

    route = "M" + " L".join(f"{center_x:.1f} {center_y:.1f}" for center_x, center_y in centers)
    last_x, last_y = centers[-1]
    end_time = RUN_START_SECONDS + RUN_SECONDS
    nodes.extend(
        [
            f'<path class="trace" d="{route}" fill="none" stroke="{theme.ink}" stroke-width="1.6" '
            f'stroke-linejoin="round" pathLength="1" stroke-dasharray="1" '
            f'style="animation-delay:{RUN_START_SECONDS}s,{end_time}s"/>',
            f'<circle class="head" r="{cell * 0.42:.1f}" fill="{theme.ink}" '
            f"style=\"offset-path:path('{route}');animation-delay:{RUN_START_SECONDS}s,{RUN_START_SECONDS}s\"/>",
            f'<circle class="alive" cx="{last_x:.1f}" cy="{last_y:.1f}" r="{cell * 0.5:.1f}" fill="none" '
            f'stroke="{theme.accent}" stroke-width="2.5" style="animation-delay:{end_time}s"/>',
        ]
    )
    return nodes, int(pitch * 7)


def activity_stats(
    activity: Activity,
) -> List[Tuple[str, str]]:
    return [
        (f"{activity.total:,}", "contributions in the last year"),
        (f"{activity.active_days}", "active days"),
        (f"{activity.longest_streak} days", "longest streak"),
        (f"{activity.stars:,}", "stars" if activity.stars != 1 else "star"),
    ]


def activity_label(
    activity: Activity,
) -> str:
    return ". ".join(f"{value} {label}" for value, label in activity_stats(activity)) + ". Contribution graph for the last year."


def build_activity(
    activity: Activity,
    theme: Theme,
    font_data: str,
    width: int,
    weeks: List[List[int]],
    number_size: int,
    label_size: int,
    label_chars: int,
    columns: int,
) -> str:
    column_width = width / columns
    label_line_height = label_size + 8
    stats = [(value, textwrap.wrap(label, label_chars)) for value, label in activity_stats(activity)]
    label_rows = max(len(label_lines) for _, label_lines in stats)
    stat_height = number_size + 18 + label_rows * label_line_height + 28
    body: List[str] = []
    for index, (value, label_lines) in enumerate(stats):
        column_x = (index % columns) * column_width
        number_y = number_size + (index // columns) * stat_height
        body.append(text_node(column_x, number_y, value, number_size, theme.accent, 650, -number_size * 0.02))
        for line_index, line in enumerate(label_lines):
            label_y = number_y + label_size + 18 + line_index * label_line_height
            body.append(text_node(column_x, label_y, line, label_size, theme.mute))
    stat_rows = math.ceil(len(stats) / columns)
    graph_y = stat_rows * stat_height + 12
    graph, graph_height = run_graph(weeks, theme, graph_y, width - 6, 3 if width == DESKTOP_WIDTH else 4)
    body.extend(graph)
    return svg_document(width, graph_y + graph_height + 6, activity_label(activity), font_data, body, GRAPH_MOTION_CSS)


def build_languages(
    languages: List[LanguageStat],
    theme: Theme,
    font_data: str,
    width: int,
    columns: int,
    size: int,
) -> str:
    bar_y = 0
    bar_height = 10
    gap = 3
    legend_y = 46 + size
    row_height = size + 16
    usable_width = width - gap * (len(languages) - 1)
    body: List[str] = []
    cursor = 0.0
    for index, language in enumerate(languages):
        color = theme.language_colors[index]
        segment_width = usable_width * language.percent / 100
        body.append(f'<rect x="{cursor:.2f}" y="{bar_y}" width="{segment_width:.2f}" height="{bar_height}" fill="{color}"/>')
        cursor += segment_width + gap
        cell_x = (index % columns) * (width // columns)
        cell_y = legend_y + (index // columns) * row_height
        body.append(f'<circle cx="{cell_x + 7}" cy="{cell_y - size / 3:.1f}" r="7" fill="{color}"/>')
        body.append(
            f'<text x="{cell_x + 24}" y="{cell_y}" font-size="{size}" fill="{theme.ink}">{html.escape(language.name)} '
            f'<tspan fill="{theme.mute}">{language.percent:.1f}%</tspan></text>'
        )
    summary = ", ".join(f"{item.name} {item.percent:.1f}%" for item in languages)
    rows = math.ceil(len(languages) / columns)
    return svg_document(width, legend_y + (rows - 1) * row_height + 14, f"Languages: {summary}", font_data, body)


def build_panels(
    activity: Activity,
    languages: List[LanguageStat],
    theme: Theme,
    font_data: str,
) -> Dict[str, str]:
    recent_weeks = activity.weeks[-MOBILE_GRAPH_WEEKS:]
    return {
        f"activity-{theme.name}": build_activity(activity, theme, font_data, DESKTOP_WIDTH, activity.weeks, 76, 25, 22, 4),
        f"activity-{theme.name}-mobile": build_activity(activity, theme, font_data, MOBILE_WIDTH, recent_weeks, 72, 30, 18, 2),
        f"languages-{theme.name}": build_languages(languages, theme, font_data, DESKTOP_WIDTH, 3, 25),
        f"languages-{theme.name}-mobile": build_languages(languages, theme, font_data, MOBILE_WIDTH, 2, 30),
    }


def main() -> int:
    args = parse_args()
    token = os.environ.get("GH_TOKEN", "").strip()
    if not token:
        raise RuntimeError("GH_TOKEN is empty. Set the STATS_TOKEN secret so private repositories are counted.")
    font_data = read_font_data(Path(__file__).resolve().parent / "google-sans-flex.b64")
    activity = fetch_activity(token)
    languages = fetch_languages(token)
    out_dir: Path = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    for theme in THEMES:
        for panel_name, svg in build_panels(activity, languages, theme, font_data).items():
            (out_dir / f"{panel_name}.svg").write_text(f"{svg}\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1) from error
