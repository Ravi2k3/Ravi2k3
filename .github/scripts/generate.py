#!/usr/bin/env python3
"""Draw the profile hi-fi from live GitHub numbers: dark and light, wide and phone."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from github import fetch_stats
from hifi import PAGES, SIZES, draw_hifi
from model import Stats

FONT_PATH: Path = Path(__file__).resolve().parent / "google-sans-flex.b64"


def read_font(
    path: Path,
) -> str:
    font_data = "".join(path.read_text(encoding="utf-8").split())
    if not font_data:
        raise ValueError(f"Font file is empty: {path}")
    return font_data


def write_pictures(
    stats: Stats,
    folder: Path,
) -> None:
    font_data = read_font(FONT_PATH)
    folder.mkdir(parents=True, exist_ok=True)
    for size in SIZES:
        for page in PAGES:
            (folder / f"hifi-{size}-{page}.svg").write_text(f"{draw_hifi(stats, size, page, font_data)}\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="Folder for the SVG files.")
    folder: Path = parser.parse_args().out.resolve()
    token = os.environ.get("GH_TOKEN", "").strip()
    if not token:
        raise RuntimeError("GH_TOKEN is empty. Set the STATS_TOKEN secret so private repositories are counted.")
    write_pictures(fetch_stats(token, datetime.now(timezone.utc).date()), folder)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1) from error
