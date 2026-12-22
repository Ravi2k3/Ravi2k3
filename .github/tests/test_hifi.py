"""Run from the project folder: python3 -m unittest discover .github/tests"""

from __future__ import annotations

import json
import math
import re
import sys
import unittest
import xml.etree.ElementTree as ElementTree
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

HERE: Path = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "scripts"), str(HERE)]

from github import find_habits, last_days, last_months, measure_streaks, rank_languages  # noqa: E402
from hifi import ART, GAUGE_START, GAUGE_SWEEP, SEGMENTS, SIZES, draw_bar, draw_gauge, draw_hifi, draw_pointer, lamp_level, place_days, text_width  # noqa: E402
from model import Day  # noqa: E402
from motion import BLUE_AT, BLUE_TAKES, CORAL_AT, SCREEN_AT, STATS_AT, STYLE, TEST_AT, TEST_TAKES, WAKE_AT  # noqa: E402
from samples import ACCOUNTS, REAL  # noqa: E402

SVG: str = "{http://www.w3.org/2000/svg}"
FONT: str = "AA=="
PLANS: Dict[str, Any] = json.loads((ART / "placement.json").read_text(encoding="utf-8"))


def texts(
    picture: str,
) -> List[ElementTree.Element]:
    return list(ElementTree.fromstring(picture).iter(f"{SVG}text"))


def words(
    picture: str,
) -> List[str]:
    """Everything written on the hi-fi, with the digits the total's reels come to rest on read as one number."""
    nodes = texts(picture)
    reels = [node for node in nodes if node.get("class") == "reel"]
    resting = [(float(row.get("x", "0")), row.text or "") for reel in reels for row in list(reel.iter(f"{SVG}tspan"))[:1]]
    commas = [(float(node.get("x", "0")), ",") for node in nodes if node.text == ","]
    return [node.text or "" for node in nodes] + ["".join(character for _, character in sorted(resting + commas))]


def span(
    node: ElementTree.Element,
) -> Tuple[float, float]:
    """Where a piece of text starts and ends sideways."""
    x = float(node.get("x", "0"))
    width = text_width(node.text or "", float(node.get("font-size", "0")), int(node.get("font-weight", "0")), 0)
    start = {"middle": x - width / 2, "end": x - width}.get(node.get("text-anchor", "start"), x)
    return start, start + width


class PictureTest(unittest.TestCase):
    def test_every_number_is_written_in_every_version(self) -> None:
        for name, stats in ACCOUNTS.items():
            for size in SIZES:
                with self.subTest(account=name, size=size):
                    shown = words(draw_hifi(stats, size, FONT))
                    counts = (stats.total, stats.commits, stats.repositories, stats.pull_requests, stats.issues, stats.stars, stats.active_days, stats.day_streak, stats.best_streak, stats.typical_day)
                    expected = [f"{count:,}" for count in counts]
                    expected += [part for month in stats.months for part in (month.name, str(month.count))]
                    expected += [part for language in stats.languages for part in (language.name, f"{language.percent:.1f}%")]
                    if stats.busiest_day and stats.busiest_weekday:
                        expected += [f"{stats.busiest_day.count:,}", f"{stats.busiest_day.when.day} {stats.busiest_day.when:%b}", stats.busiest_weekday[:3]]
                    for part in expected:
                        self.assertIn(part, shown)

    def test_one_lamp_per_active_day(self) -> None:
        for name, stats in ACCOUNTS.items():
            for size in SIZES:
                with self.subTest(account=name, size=size):
                    lamps = [node for node in ElementTree.fromstring(draw_hifi(stats, size, FONT)).iter(f"{SVG}use")]
                    self.assertEqual(len(lamps), sum(1 for day in stats.days if day.count))
                    self.assertEqual(len({(lamp.get("x"), lamp.get("y")) for lamp in lamps}), len(lamps))

    def test_every_lamp_sits_on_a_panel(self) -> None:
        for size in SIZES:
            plan = PLANS[size]
            windows = [mark for mark in plan["marks"] if mark["slot"].startswith("window.lamps")]
            patch = PLANS["lampPatch"] * next(mark for mark in plan["marks"] if mark["slot"] == "lamps.0")["radius"] / next(mark for mark in PLANS["wide"]["marks"] if mark["slot"] == "lamps.0")["radius"]
            for lamp in ElementTree.fromstring(draw_hifi(ACCOUNTS["huge"], size, FONT)).iter(f"{SVG}use"):
                x, y = float(lamp.get("x", "0")) + patch / 2, float(lamp.get("y", "0")) + patch / 2
                self.assertTrue(any(one["x"] < x < one["x"] + one["wide"] and one["y"] < y < one["y"] + one["tall"] for one in windows))

    def test_one_of_something_is_not_plural(self) -> None:
        shown = words(draw_hifi(ACCOUNTS["one_of_each"], "phone", FONT))
        for label in ("commit", "repository", "pull request", "issue", "star", "active day", "contribution since 2021"):
            self.assertIn(label, shown)

    def test_neighbours_never_touch(self) -> None:
        rows = {
            "months": [str(month.count) for month in ACCOUNTS["huge"].months],
            "work": ["987,654", "1,204", "24,170", "10,320", "128,010", "5,210"],
            "languages": [language.name for language in ACCOUNTS["huge"].languages],
        }
        for size in SIZES:
            nodes = texts(draw_hifi(ACCOUNTS["huge"], size, FONT))
            for row, contents in rows.items():
                spans = [(float(node.get("y", "0")), *span(node)) for node in nodes if node.text in contents]
                for index, (y, start, end) in enumerate(spans):
                    for other_y, other_start, other_end in spans[index + 1 :]:
                        if abs(y - other_y) < 1:
                            with self.subTest(size=size, row=row):
                                self.assertGreater(max(start, other_start) - min(end, other_end), 3)

    def test_a_row_never_mixes_sizes(self) -> None:
        rows = (
            [str(month.count) for month in ACCOUNTS["huge"].months],
            ["987,654", "24,170", "10,320", "128,010", "5,210"],
            ["commits", "repositories", "issues", "stars", "active days"],
            [language.name for language in ACCOUNTS["huge"].languages],
        )
        for size in SIZES:
            sizes: Dict[str, Set[str]] = {}
            for node in texts(draw_hifi(ACCOUNTS["huge"], size, FONT)):
                sizes.setdefault(node.text or "", set()).add(node.get("font-size", ""))
            for row in rows:
                with self.subTest(size=size, row=row[0]):
                    self.assertEqual(len(set.union(*(sizes[text] for text in row))), 1)

    def test_every_column_shares_one_middle(self) -> None:
        for size in SIZES:
            columns: Dict[str, List[float]] = {}
            for place in PLANS[size]["texts"] + PLANS[size]["marks"]:
                found = re.match(r"(language|field|fact|knob)\.(\d)", place["slot"])
                if found:
                    columns.setdefault(found[2], []).append(place["x"])
            with self.subTest(size=size):
                self.assertEqual(len(columns), 6)
                for middles in columns.values():
                    self.assertLess(max(middles) - min(middles), 1)


class BadgeTest(unittest.TestCase):
    def badges(
        self,
        account: str,
        size: str,
    ) -> List[ElementTree.Element]:
        """Pictures as large as a badge, which leaves out the base, the glass and the lamps."""
        ring = next(mark for mark in PLANS[size]["marks"] if mark["slot"] == "language.0.ring")
        pictures = ElementTree.fromstring(draw_hifi(ACCOUNTS[account], size, FONT)).iter(f"{SVG}image")
        return [node for node in pictures if node.get("id") is None and float(node.get("width", "0")) < ring["radius"] * 2]

    def test_a_badge_fills_its_cap_and_sits_in_the_middle(self) -> None:
        for size in SIZES:
            rings = [mark for mark in PLANS[size]["marks"] if mark["slot"].endswith(".ring")]
            badges = self.badges("real", size)
            self.assertEqual(len(badges), 6)
            for badge, ring in zip(badges, rings):
                across = float(badge.get("width", "0"))
                with self.subTest(size=size, slot=ring["slot"]):
                    self.assertAlmostEqual(float(badge.get("x", "0")) + across / 2, ring["x"], 1)
                    self.assertAlmostEqual(float(badge.get("y", "0")) + across / 2, ring["y"], 1)
                    self.assertLess(abs(across - ring["cap"] * 2), 3)

    def test_a_language_without_a_badge_shows_its_first_letters(self) -> None:
        shown = words(draw_hifi(ACCOUNTS["huge"], "wide", FONT))
        self.assertEqual(len(self.badges("huge", "wide")), 1)
        for letters in ("Ju", "Ob", "Vi", "Co", "Ma"):
            self.assertIn(letters, shown)

    def test_the_longest_percentage_fits_its_slot(self) -> None:
        for size in SIZES:
            place = next(text for text in PLANS[size]["texts"] if text["slot"] == "language.0.percent")
            node = next(node for node in texts(draw_hifi(ACCOUNTS["one_of_each"], size, FONT)) if node.text == "100.0%")
            start, end = span(node)
            with self.subTest(size=size):
                self.assertLessEqual(end - start, place["within"] + 0.1)


class GaugeTest(unittest.TestCase):
    ring: Dict[str, Any] = {"x": 0, "y": 0, "radius": 100, "wide": 10, "color": "#ffffff"}
    knob: Dict[str, Any] = {"x": 0, "y": 0, "from": 1, "to": 2, "wide": 1, "color": "#000000"}

    def end_of_light(
        self,
        percent: float,
    ) -> float:
        """The direction the light stops at, in degrees, anticlockwise from the right."""
        light = float(re.findall(r'stroke-dasharray="([\d.]+) ', draw_gauge(self.ring, percent, 0))[0])
        return (GAUGE_START - GAUGE_SWEEP * light / 100) % 360

    def test_the_pointer_stands_where_the_light_ends(self) -> None:
        for percent in (1.1, 25.1, 50, 63.2, 100):
            turned = -float(re.findall(r"rotate\(([-\d.]+)\)", draw_pointer(self.knob, percent, 0))[0]) % 360
            with self.subTest(percent=percent):
                self.assertAlmostEqual(turned, self.end_of_light(percent), 0)

    def test_half_is_straight_up_and_full_is_the_mirror_of_empty(self) -> None:
        self.assertAlmostEqual(self.end_of_light(50), 90, 0)
        self.assertAlmostEqual(self.end_of_light(100), (GAUGE_START - GAUGE_SWEEP) % 360, 0)

    def test_segments_follow_the_count(self) -> None:
        place = {"x": 0, "y": 0, "wide": 1, "tall": 90, "least": 10, "color": "#000000"}
        for count, lit in ((0, 0), (1, 1), (500, 4), (1000, SEGMENTS)):
            with self.subTest(count=count):
                self.assertEqual(draw_bar(place, count, 1000, 0).count("<rect"), lit)

    def test_lamp_strengths(self) -> None:
        self.assertEqual([lamp_level(count) for count in (0, 1, 7, 8, 18, 19, 45, 46, 900)], [0, 1, 1, 2, 2, 3, 3, 4, 4])


class OdometerTest(unittest.TestCase):
    def test_digits_never_touch_as_they_roll(self) -> None:
        for account in ("real", "huge"):
            for size in SIZES:
                place = next(text for text in PLANS[size]["texts"] if text["slot"] == "total")
                reels = [node for node in texts(draw_hifi(ACCOUNTS[account], size, FONT)) if node.get("class") == "reel"]
                middles = [float(next(reel.iter(f"{SVG}tspan")).get("x", "0")) for reel in reels]
                widest = max(text_width(digit, float(reels[0].get("font-size", "0")), place["weight"], 0) for digit in "0123456789")
                with self.subTest(account=account, size=size):
                    # Letters carry a little space on both sides, which the number's tight setting may use up.
                    self.assertGreater(min(after - before for before, after in zip(middles, middles[1:])), widest * 0.93)

    def test_every_reel_starts_at_zero_and_rests_on_its_digit(self) -> None:
        reels = [node for node in texts(draw_hifi(REAL, "wide", FONT)) if node.get("class") == "reel"]
        rows = [[row.text for row in reel.iter(f"{SVG}tspan")] for reel in reels]
        self.assertEqual("".join(row[0] or "" for row in rows), str(REAL.total))
        self.assertEqual({row[-1] for row in rows}, {"0"})


class OpeningTest(unittest.TestCase):
    def ends(
        self,
        picture: str,
    ) -> List[float]:
        """When each animation on a piece of the picture is over, for those that carry their own delay."""
        return [float(delay) for delay in re.findall(r"animation-delay:([\d.]+)s", picture)]

    def test_the_acts_follow_each_other(self) -> None:
        acts = [CORAL_AT, BLUE_AT, BLUE_AT + BLUE_TAKES, WAKE_AT, SCREEN_AT, TEST_AT, TEST_AT + TEST_TAKES, STATS_AT]
        self.assertEqual(acts, sorted(acts))

    def test_it_comes_to_rest_and_stays_there(self) -> None:
        for size in SIZES:
            picture = draw_hifi(REAL, size, FONT)
            with self.subTest(size=size):
                self.assertNotIn("infinite", picture)
                self.assertNotIn("iteration", picture)
                self.assertLess(max(self.ends(picture)), STATS_AT + 2)

    def test_no_real_number_shows_before_the_third_act(self) -> None:
        for node in texts(draw_hifi(REAL, "wide", FONT)):
            start = re.search(r"animation-delay:([\d.]+)s", node.get("style", ""))
            if (node.text or "").rstrip("%").replace(",", "").replace(".", "").isdigit():
                with self.subTest(number=node.text):
                    self.assertIsNotNone(start)
                    self.assertGreaterEqual(float(start.group(1)) if start else 0, STATS_AT)

    def test_the_pale_labels_wait_until_the_machine_wakes(self) -> None:
        for node in texts(draw_hifi(REAL, "wide", FONT)):
            if node.text in ("commits", "Python", "busiest day", "active days"):
                start = re.search(r"animation-delay:([\d.]+)s", node.get("style", ""))
                with self.subTest(label=node.text):
                    self.assertGreaterEqual(float(start.group(1)) if start else 0, SCREEN_AT)

    def test_without_motion_only_the_finished_hifi_is_left(self) -> None:
        self.assertIn("prefers-reduced-motion:reduce){*{animation:none!important}", STYLE)
        for passing in (".asleep,.halo{opacity:0", ".test{opacity:0}", ".dark,.room{display:none}"):
            self.assertIn(passing, STYLE)


class NumbersTest(unittest.TestCase):
    today: date = date(2026, 12, 22)

    def run_of(
        self,
        first: date,
        length: int,
    ) -> Dict[date, int]:
        return {first + timedelta(days=offset): 1 for offset in range(length)}

    def test_a_year_always_fits_the_lamps(self) -> None:
        for offset in range(DAYS_CHECKED):
            today = self.today + timedelta(days=offset)
            placed = place_days(last_days({}, today))
            self.assertEqual(placed[-1][2].when, today)
            self.assertEqual(placed[0][0], 0)
            self.assertLessEqual(placed[-1][0], sum(PLANS["wide"]["weeks"]) - 1)
            self.assertTrue(all(day.when.isoweekday() % 7 == weekday for _, weekday, day in placed))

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


# Long enough to meet every weekday and both kinds of year.
DAYS_CHECKED: int = 800

if __name__ == "__main__":
    unittest.main()
