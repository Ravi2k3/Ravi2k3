"""A real reading from 22 December 2026, and accounts that would break a fragile layout."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from typing import Dict, Sequence, Tuple

from github import MONTH_NAMES, find_habits
from model import Day, Language, Month, Stats

TODAY: date = date(2026, 12, 22)


def months(
    counts: Sequence[int],
) -> Tuple[Month, ...]:
    return tuple(Month(name, count) for name, count in zip(MONTH_NAMES, counts))


def days(
    pattern: Sequence[int],
) -> Tuple[Day, ...]:
    return tuple(Day(TODAY - timedelta(days=364 - index), pattern[index % len(pattern)]) for index in range(365))


def account(
    base: Stats,
    pattern: Sequence[int],
    **changes: object,
) -> Stats:
    shown = days(pattern)
    busiest_day, busiest_weekday, typical_day = find_habits(shown)
    return replace(base, days=shown, busiest_day=busiest_day, busiest_weekday=busiest_weekday, typical_day=typical_day, **changes)


REAL: Stats = Stats(
    total=7252, since=2021, commits=8535, repositories=19, pull_requests=0, issues=3, stars=1, active_days=216, day_streak=3, best_streak=17,
    months=months((31, 182, 169, 364, 271, 487, 623, 887, 529, 991, 2073, 613)),
    languages=(Language("Python", 63.2), Language("Rust", 25.1), Language("HTML", 6.5), Language("TypeScript", 2.9), Language("CSS", 1.2), Language("JavaScript", 1.1)),
    days=days((0, 4, 18, 45, 7, 0, 0, 90)),
    busiest_day=Day(date(2026, 10, 29), 263),
    busiest_weekday="Wednesday",
    typical_day=18,
)

ACCOUNTS: Dict[str, Stats] = {
    "real": REAL,
    "brand_new": account(REAL, (0,), total=0, since=2026, commits=0, repositories=0, issues=0, stars=0, active_days=0, day_streak=0, best_streak=0, months=months((0,) * 12), languages=()),
    "one_of_each": account(
        REAL, (0,) * 300 + (1,), total=1, commits=1, repositories=1, pull_requests=1, issues=1, active_days=1, day_streak=1, best_streak=1, months=months((0,) * 11 + (1,)), languages=(Language("Go", 100.0),)
    ),
    "longest_words": replace(REAL, busiest_day=Day(date(2026, 9, 30), 8888), busiest_weekday="Wednesday", typical_day=8888),
    "huge": account(
        REAL, (900, 1204, 640), total=1234567, since=2008, commits=987654, repositories=1204, pull_requests=24170, issues=10320, stars=128010, active_days=5210, day_streak=1024, best_streak=2048,
        months=months((9870, 12345, 9990, 9875, 11940, 9999, 9950, 12930, 9965, 9900, 12980, 9995)),
        languages=(Language("Jupyter Notebook", 34.0), Language("Objective-C++", 28.0), Language("Visual Basic .NET", 14.1), Language("Common Lisp", 13.9), Language("C", 9.0), Language("Mathematica", 1.0)),
    ),
}
