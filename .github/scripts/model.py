"""The numbers shown on the hi-fi."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional, Tuple


@dataclass(frozen=True)
class Month:
    name: str
    count: int


@dataclass(frozen=True)
class Language:
    name: str
    percent: float


@dataclass(frozen=True)
class Day:
    when: date
    count: int


@dataclass(frozen=True)
class Stats:
    total: int
    since: int
    commits: int
    repositories: int
    pull_requests: int
    issues: int
    stars: int
    active_days: int
    day_streak: int
    best_streak: int
    months: Tuple[Month, ...]
    languages: Tuple[Language, ...]
    days: Tuple[Day, ...]
    busiest_day: Optional[Day]
    busiest_weekday: Optional[str]
    typical_day: int
