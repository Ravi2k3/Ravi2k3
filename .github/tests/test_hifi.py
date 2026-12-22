"""Run from the project folder: python3 -m unittest discover .github/tests"""

from __future__ import annotations

import json
import re
import sys
import unittest
import xml.etree.ElementTree as ElementTree
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List

HERE: Path = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "scripts"), str(HERE)]

from github import find_habits, last_days, last_months, measure_streaks, rank_languages  # noqa: E402
from hifi import ART, PAGES, SIZES, draw_hifi, draw_needle, text_width, year_turn  # noqa: E402
from model import Day  # noqa: E402
from samples import ACCOUNTS, REAL  # noqa: E402

SVG: str = "{http://www.w3.org/2000/svg}"
FONT: str = "AA=="


def words(
    picture: str,
) -> List[str]:
    return [node.text or "" for node in ElementTree.fromstring(picture).iter(f"{SVG}text")]


class PictureTest(unittest.TestCase):
    def test_every_number_is_written_in_every_version(self) -> None:
        for name, stats in ACCOUNTS.items():
            for size in SIZES:
                for page in PAGES:
                    with self.subTest(account=name, size=size, page=page):
                        shown = words(draw_hifi(stats, size, page, FONT))
                        counts = (stats.total, stats.commits, stats.repositories, stats.pull_requests, stats.issues, stats.stars, stats.active_days, stats.day_streak, stats.best_streak, stats.typical_day)
                        expected = [f"{count:,}" for count in counts]
                        expected += [part for month in stats.months for part in (month.name, str(month.count))]
                        expected += [part for language in stats.languages for part in (language.name, f"{language.percent:.1f}%")]
                        for part in expected:
                            self.assertIn(part, shown)

    def test_month_counts_never_touch(self) -> None:
        for size in SIZES:
            with self.subTest(size=size):
                nodes = ElementTree.fromstring(draw_hifi(ACCOUNTS["huge"], size, "dark", FONT)).iter(f"{SVG}text")
                counts = {str(month.count) for month in ACCOUNTS["huge"].months}
                spans = []
                for node in nodes:
                    if node.text in counts:
                        half = text_width(node.text, float(node.get("font-size", "0")), int(node.get("font-weight", "0")), 0) / 2
                        spans.append((float(node.get("x", "0")) - half, float(node.get("x", "0")) + half))
                self.assertEqual(len(spans), 12)
                for (_, end), (start, _) in zip(spans, spans[1:]):
                    self.assertGreater(start - end, 3)

    def test_the_longest_date_stays_in_line_with_the_panels_below(self) -> None:
        plan = json.loads((ART / "placement.json").read_text(encoding="utf-8"))["wide-dark"]
        meters = [place["x"] for place in plan["texts"] if re.fullmatch(r"language\.\d\.name", place["slot"])]
        # Meters are evenly spaced, so half a step past the last one is the panels' right edge.
        edge = meters[5] + (meters[5] - meters[4]) / 2
        for node in ElementTree.fromstring(draw_hifi(ACCOUNTS["longest_words"], "wide", "dark", FONT)).iter(f"{SVG}text"):
            if node.text == "busiest day, 30 September":
                end = float(node.get("x", "0")) + text_width(node.text, float(node.get("font-size", "0")), int(node.get("font-weight", "0")), 0)
                self.assertLess(end, edge)
                return
        self.fail("The date is missing.")

    def test_a_row_never_mixes_sizes(self) -> None:
        rows = (
            [str(month.count) for month in ACCOUNTS["huge"].months],
            ["987,654", "1,204", "24,170", "10,320", "128,010", "5,210", "1,024", "2,048"],
            ["commits", "repositories", "issues", "stars", "active days", "day streak"],
            [language.name for language in ACCOUNTS["huge"].languages],
        )
        for size in SIZES:
            sizes: Dict[str, set] = {}
            for node in ElementTree.fromstring(draw_hifi(ACCOUNTS["huge"], size, "dark", FONT)).iter(f"{SVG}text"):
                sizes.setdefault(node.text or "", set()).add(node.get("font-size"))
            # The busiest day is also 1,204 and is set in its own, larger type.
            sizes["1,204"] &= sizes["2,048"]
            for row in rows:
                with self.subTest(size=size, row=row[0]):
                    self.assertEqual(len(set.union(*(sizes[text] for text in row))), 1)

    def test_one_ray_per_active_day(self) -> None:
        for name, stats in ACCOUNTS.items():
            with self.subTest(account=name):
                record = draw_hifi(stats, "wide", "dark", FONT).split('class="spin"')[1]
                rays = sum(len(re.findall(r"M[-\d. ]+L", path)) for path in re.findall(r'd="([^"]+)"', record))
                self.assertEqual(rays, sum(1 for day in stats.days if day.count))

    def test_one_of_something_is_not_plural(self) -> None:
        shown = words(draw_hifi(ACCOUNTS["one_of_each"], "phone", "light", FONT))
        for label in ("commit", "repository", "pull request", "issue", "star", "active day", "contribution since 2021"):
            self.assertIn(label, shown)

    def test_needles_run_from_left_to_right(self) -> None:
        place = {"x": 0, "y": 0, "from": 1, "to": 2, "wide": 1, "color": "#000000"}
        turns = [float(re.search(r"rotate\(([-\d.]+)\)", draw_needle(place, percent, 0)).group(1)) for percent in (0, 50, 100)]
        self.assertAlmostEqual(turns[0], -57.3, 1)
        self.assertAlmostEqual(turns[1], 0)
        self.assertAlmostEqual(turns[2], 57.3, 1)

    def test_every_panel_is_exactly_level(self) -> None:
        plans: Dict[str, Dict] = json.loads((ART / "placement.json").read_text(encoding="utf-8"))
        for name, plan in plans.items():
            rows: Dict[str, set] = {}
            for place in plan["texts"]:
                group = re.sub(r"\d+", "#", place["slot"]) if place["slot"].startswith("month") else None
                if group:
                    rows.setdefault(group, set()).add(place["y"])
            with self.subTest(version=name):
                self.assertEqual({group: len(heights) for group, heights in rows.items()}, {"month.#.name": 1, "month.#.count": 1})

    def test_january_is_at_the_top_of_the_record(self) -> None:
        self.assertEqual(year_turn(Day(date(2026, 1, 1), 1)), 0)
        self.assertLess(year_turn(Day(date(2028, 12, 31), 1)), 360)


class NumbersTest(unittest.TestCase):
    today: date = date(2026, 12, 22)

    def run_of(
        self,
        first: date,
        length: int,
    ) -> Dict[date, int]:
        return {first + timedelta(days=offset): 1 for offset in range(length)}

    def test_a_quiet_today_does_not_end_the_streak(self) -> None:
        self.assertEqual(measure_streaks({**self.run_of(date(2026, 12, 20), 2), self.today: 0}, self.today), (2, 2))

    def test_a_quiet_yesterday_ends_the_streak(self) -> None:
        self.assertEqual(measure_streaks({**self.run_of(date(2026, 12, 1), 5), self.today: 0}, self.today), (0, 5))

    def test_a_streak_runs_across_new_year(self) -> None:
        self.assertEqual(measure_streaks(self.run_of(date(2026, 12, 28), 10), date(2027, 1, 6)), (10, 10))

    def test_months_roll_over_in_january(self) -> None:
        months = last_months({date(2026, 1, 9): 99, date(2026, 2, 3): 4, date(2027, 1, 2): 6}, date(2027, 1, 2))
        self.assertEqual([month.name for month in months][::11], ["Feb", "Jan"])
        self.assertEqual([month.count for month in months if month.count], [4, 6])

    def test_the_year_is_always_365_days_ending_today(self) -> None:
        days = last_days({self.today: 5}, self.today)
        self.assertEqual((len(days), days[0].when, days[-1]), (365, date(2025, 12, 23), Day(self.today, 5)))

    def test_habits(self) -> None:
        week = [Day(date(2026, 12, 14) + timedelta(days=offset), count) for offset, count in enumerate((3, 1, 9, 0, 2))]
        self.assertEqual(find_habits(week), (Day(date(2026, 12, 16), 9), "Wednesday", 2))
        self.assertEqual(find_habits([Day(self.today, 0)]), (None, None, 0))

    def test_hidden_language_is_left_out_of_the_share(self) -> None:
        edges = [{"size": size, "node": {"name": name}} for name, size in (("Dart", 900), ("Python", 75), ("Rust", 25))]
        ranked = rank_languages([{"languages": {"edges": edges}}])
        self.assertEqual([(language.name, language.percent) for language in ranked], [("Python", 75.0), ("Rust", 25.0)])


if __name__ == "__main__":
    unittest.main()
