"""Read every number on the hi-fi from GitHub."""

from __future__ import annotations

import json
import statistics
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Sequence, Tuple

from model import Day, Language, Month, Stats

GRAPHQL_ENDPOINT: str = "https://api.github.com/graphql"
LOGIN: str = "Ravi2k3"
REQUEST_TIMEOUT_SECONDS: int = 60
MONTHS_SHOWN: int = 12
DAYS_SHOWN: int = 365
MOST_LANGUAGES: int = 6
MONTH_NAMES: Tuple[str, ...] = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
WEEKDAY_NAMES: Tuple[str, ...] = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

# Left out by choice, so percentages cover what remains.
HIDDEN_LANGUAGES: Tuple[str, ...] = ("Dart",)

PROFILE_QUERY: str = (
    "query($login:String!){ user(login:$login){ id pullRequests{ totalCount } issues{ totalCount } "
    "owned: repositories(ownerAffiliations:OWNER){ totalCount } contributionsCollection{ contributionYears } } }"
)
YEAR_QUERY: str = (
    "query($login:String!, $from:DateTime!, $to:DateTime!){ user(login:$login){ contributionsCollection(from:$from, to:$to){ "
    "contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } } } } }"
)
OWNED_QUERY: str = (
    "query($login:String!, $after:String){ user(login:$login){ repositories(first:50, after:$after, ownerAffiliations:OWNER, isFork:false){ "
    "pageInfo{ hasNextPage endCursor } nodes{ stargazerCount languages(first:20, orderBy:{field:SIZE, direction:DESC}){ edges{ size node{ name } } } } } } }"
)
COMMITS_QUERY: str = (
    "query($login:String!, $author:ID!, $after:String){ user(login:$login){ repositories(first:50, after:$after, isFork:false, "
    "affiliations:[OWNER, COLLABORATOR, ORGANIZATION_MEMBER], ownerAffiliations:[OWNER, COLLABORATOR, ORGANIZATION_MEMBER]){ "
    "pageInfo{ hasNextPage endCursor } nodes{ defaultBranchRef{ target{ ... on Commit{ history(author:{id:$author}){ totalCount } } } } } } } }"
)


def ask_github(
    token: str,
    query: str,
    **variables: Optional[str],
) -> Dict[str, Any]:
    payload = json.dumps({"query": query, "variables": {"login": LOGIN, **variables}}).encode("utf-8")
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
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            decoded = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"GitHub GraphQL HTTP {error.code}: {detail}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"GitHub GraphQL request failed: {error.reason}") from error
    if decoded.get("errors"):
        raise RuntimeError(f"GitHub GraphQL returned errors: {json.dumps(decoded['errors'])[:500]}")
    user = decoded["data"]["user"]
    if user is None:
        raise RuntimeError(f"GitHub has no user called {LOGIN}.")
    return user


def fetch_repositories(
    token: str,
    query: str,
    **variables: str,
) -> List[Dict[str, Any]]:
    nodes: List[Dict[str, Any]] = []
    after: Optional[str] = None
    while True:
        page = ask_github(token, query, after=after, **variables)["repositories"]
        nodes.extend(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            return nodes
        after = page["pageInfo"]["endCursor"]


def measure_streaks(
    counts: Dict[date, int],
    today: date,
) -> Tuple[int, int]:
    """Current and best run of active days. A quiet today does not end the run until the day is over."""
    best = run = 0
    for day in sorted(day for day in counts if day <= today):
        run = run + 1 if counts[day] else 0
        best = max(best, run)
    current = 0
    day = today if counts.get(today) else today - timedelta(days=1)
    while counts.get(day):
        current += 1
        day -= timedelta(days=1)
    return current, best


def last_months(
    counts: Dict[date, int],
    today: date,
) -> Tuple[Month, ...]:
    """The last twelve calendar months, this one included, so the picture never empties in January."""
    totals: Dict[Tuple[int, int], int] = defaultdict(int)
    for day, count in counts.items():
        totals[(day.year, day.month)] += count
    latest = today.year * 12 + today.month - 1
    keys = [divmod(index, 12) for index in range(latest - MONTHS_SHOWN + 1, latest + 1)]
    return tuple(Month(MONTH_NAMES[month], totals[(year, month + 1)]) for year, month in keys)


def last_days(
    counts: Dict[date, int],
    today: date,
) -> Tuple[Day, ...]:
    days = [today - timedelta(days=ago) for ago in range(DAYS_SHOWN - 1, -1, -1)]
    return tuple(Day(day, counts.get(day, 0)) for day in days)


def find_habits(
    days: Sequence[Day],
) -> Tuple[Optional[Day], Optional[str], int]:
    """The busiest day, the busiest weekday and the count on a middling active day."""
    active = [day for day in days if day.count]
    if not active:
        return None, None, 0
    by_weekday = [sum(day.count for day in active if day.when.weekday() == weekday) for weekday in range(7)]
    weekday = WEEKDAY_NAMES[by_weekday.index(max(by_weekday))]
    return max(active, key=lambda day: day.count), weekday, round(statistics.median(day.count for day in active))


def rank_languages(
    repositories: Sequence[Dict[str, Any]],
) -> Tuple[Language, ...]:
    sizes: Dict[str, int] = defaultdict(int)
    for repository in repositories:
        for edge in repository["languages"]["edges"]:
            sizes[edge["node"]["name"]] += int(edge["size"])
    visible = sorted((item for item in sizes.items() if item[0] not in HIDDEN_LANGUAGES), key=lambda item: -item[1])[:MOST_LANGUAGES]
    whole = sum(size for _, size in visible)
    if whole <= 0:
        raise RuntimeError("GitHub returned no language sizes for the owned repositories.")
    return tuple(Language(name, size / whole * 100) for name, size in visible)


def fetch_stats(
    token: str,
    today: date,
) -> Stats:
    profile = ask_github(token, PROFILE_QUERY)
    years = sorted(profile["contributionsCollection"]["contributionYears"])
    if not years:
        raise RuntimeError("GitHub returned no years with contributions.")
    counts: Dict[date, int] = {}
    total = 0
    for year in years:
        window = {"from": f"{year}-01-01T00:00:00Z", "to": f"{year}-12-31T23:59:59Z"}
        calendar = ask_github(token, YEAR_QUERY, **window)["contributionsCollection"]["contributionCalendar"]
        total += calendar["totalContributions"]
        for week in calendar["weeks"]:
            for day in week["contributionDays"]:
                counts[date.fromisoformat(day["date"])] = int(day["contributionCount"])
    owned = fetch_repositories(token, OWNED_QUERY)
    branches = [repository["defaultBranchRef"] for repository in fetch_repositories(token, COMMITS_QUERY, author=profile["id"])]
    day_streak, best_streak = measure_streaks(counts, today)
    days = last_days(counts, today)
    busiest_day, busiest_weekday, typical_day = find_habits(days)
    return Stats(
        total=total,
        since=years[0],
        commits=sum(branch["target"]["history"]["totalCount"] for branch in branches if branch),
        repositories=profile["owned"]["totalCount"],
        pull_requests=profile["pullRequests"]["totalCount"],
        issues=profile["issues"]["totalCount"],
        stars=sum(repository["stargazerCount"] for repository in owned),
        active_days=sum(1 for day, count in counts.items() if count and day <= today),
        day_streak=day_streak,
        best_streak=best_streak,
        months=last_months(counts, today),
        languages=rank_languages(owned),
        days=days,
        busiest_day=busiest_day,
        busiest_weekday=busiest_weekday,
        typical_day=typical_day,
    )
