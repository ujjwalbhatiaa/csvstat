"""csvstat — profile the columns of a CSV file.

For every column, report how many values are present, how many are empty,
how many distinct values there are, the inferred type, and type-appropriate
summary statistics: min/max/mean/median for numbers, earliest/latest for
dates, and the most common values for anything else.

Pure Python standard library — no dependencies.
"""

import argparse
import csv
import json
import math
import statistics
import sys
from collections import Counter
from datetime import date

__version__ = "1.0.0"

_MISSING = ("",)


def _is_int(text):
    try:
        int(text)
        return True
    except ValueError:
        return False


def _is_float(text):
    try:
        float(text)
        return True
    except ValueError:
        return False


def _is_bool(text):
    return text.lower() in ("true", "false", "yes", "no", "y", "n")


def _is_date(text):
    try:
        date.fromisoformat(text)
        return True
    except ValueError:
        return False


def infer_type(values):
    """Return the narrowest type covering all non-empty values.

    Precedence: int > float > bool > date > string. A column whose values
    do not share one type is reported as ``string``.
    """
    if not values:
        return "string"
    if all(_is_int(v) for v in values):
        return "int"
    if all(_is_float(v) for v in values):
        return "float"
    if all(_is_bool(v) for v in values):
        return "bool"
    if all(_is_date(v) for v in values):
        return "date"
    return "string"


def _number(value, kind):
    return int(value) if kind == "int" else float(value)


def _round(value):
    """Round floats for display, keeping ints intact."""
    if isinstance(value, float):
        return round(value, 4)
    return value


def profile_column(name, values, top_n=5):
    """Compute the profile of one column's non-empty values."""
    present = [v for v in values if v not in _MISSING]
    empty = len(values) - len(present)
    kind = infer_type(present)
    profile = {
        "column": name,
        "type": kind,
        "count": len(present),
        "empty": empty,
        "distinct": len(set(present)),
    }
    if not present:
        return profile
    if kind in ("int", "float"):
        nums = [_number(v, kind) for v in present]
        profile["min"] = _round(min(nums))
        profile["max"] = _round(max(nums))
        profile["mean"] = _round(statistics.fmean(nums))
        profile["median"] = _round(statistics.median(nums))
    elif kind == "date":
        days = [date.fromisoformat(v) for v in present]
        profile["min"] = min(days).isoformat()
        profile["max"] = max(days).isoformat()
    else:
        profile["min_length"] = min(len(v) for v in present)
        profile["max_length"] = max(len(v) for v in present)
        profile["top"] = [
            {"value": value, "count": count}
            for value, count in Counter(present).most_common(top_n)
        ]
    return profile


def profile_rows(header, rows, top_n=5):
    """Profile every column of the given rows (list of dicts)."""
    columns = {}
    for row in rows:
        for name in header:
            columns.setdefault(name, []).append(row.get(name, ""))
    return [profile_column(name, columns[name], top_n) for name in header]


def read_csv(source, delimiter=","):
    """Read a CSV file (or stdin when source is ``-``).

    Returns ``(header, rows)``. Raises ``ValueError`` on an empty file.
    """
    if source == "-":
        text = sys.stdin.read()
        lines = text.splitlines()
        reader = csv.DictReader(lines, delimiter=delimiter)
        header = reader.fieldnames
        if not header:
            raise ValueError("empty input: no header row found")
        return header, list(reader)
    with open(source, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter=delimiter)
        header = reader.fieldnames
        if not header:
            raise ValueError(f"{source}: empty file, no header row found")
        return header, list(reader)


def format_text(profiles, row_count):
    """Render profiles as a readable plain-text report."""
    lines = [f"{row_count} rows"]
    for profile in profiles:
        lines.append("")
        lines.append(
            f"{profile['column']} ({profile['type']}): "
            f"{profile['count']} values, {profile['empty']} empty, "
            f"{profile['distinct']} distinct"
        )
        if profile["type"] in ("int", "float"):
            lines.append(
                f"  min {profile['min']}  max {profile['max']}  "
                f"mean {profile['mean']}  median {profile['median']}"
            )
        elif profile["type"] == "date":
            lines.append(f"  earliest {profile['min']}  latest {profile['max']}")
        elif "top" in profile:
            lines.append(
                f"  length {profile['min_length']}–{profile['max_length']} chars"
            )
            for entry in profile["top"]:
                lines.append(f"  {entry['count']}x {entry['value']!r}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="csvstat",
        description="Profile the columns of a CSV file: types, counts, "
        "and summary statistics per column.",
    )
    parser.add_argument("file", help="CSV file to profile (use - for stdin)")
    parser.add_argument(
        "-d", "--delimiter", default=",", help="field delimiter (default ',')"
    )
    parser.add_argument(
        "-c",
        "--columns",
        help="comma-separated subset of columns to profile, in order",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=5,
        help="how many most-common values to show per text column (default 5)",
    )
    parser.add_argument(
        "--json", action="store_true", help="emit the profiles as JSON"
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)

    if args.top < 1:
        parser.error("--top must be at least 1")
    if len(args.delimiter) != 1:
        parser.error("--delimiter must be a single character")

    try:
        header, rows = read_csv(args.file, args.delimiter)
    except FileNotFoundError:
        print(f"csvstat: {args.file}: no such file", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"csvstat: {exc}", file=sys.stderr)
        return 2

    wanted = header
    if args.columns:
        wanted = [c.strip() for c in args.columns.split(",")]
        unknown = [c for c in wanted if c not in header]
        if unknown:
            print(
                f"csvstat: unknown column(s): {', '.join(unknown)}",
                file=sys.stderr,
            )
            return 2

    profiles = profile_rows(wanted, rows, args.top)
    if args.json:
        print(json.dumps({"rows": len(rows), "columns": profiles}, indent=2))
    else:
        print(format_text(profiles, len(rows)), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
