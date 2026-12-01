"""Tests for csvstat."""

import io
import json
import subprocess
import sys

import pytest

from csvstat import format_text, infer_type, profile_column, profile_rows, main


def make_rows(text):
    """Parse CSV text the same way read_csv does for stdin."""
    import csv as _csv

    reader = _csv.DictReader(text.splitlines())
    return reader.fieldnames, list(reader)


# --- type inference -------------------------------------------------------

@pytest.mark.parametrize(
    "values, expected",
    [
        (["1", "2", "42"], "int"),
        (["-3", "0", "7"], "int"),
        (["1.5", "2", "3.25"], "float"),
        (["1", "2.5"], "float"),
        (["true", "False", "yes"], "bool"),
        (["2026-01-01", "2026-12-31"], "date"),
        (["hello", "world"], "string"),
        (["1", "two"], "string"),
        (["2026-01-01", "not-a-date"], "string"),
        ([], "string"),
    ],
)
def test_infer_type(values, expected):
    assert infer_type(values) == expected


# --- column profiles ------------------------------------------------------

def test_int_column_stats():
    profile = profile_column("age", ["21", "25", "30", "", "25"])
    assert profile["type"] == "int"
    assert profile["count"] == 4
    assert profile["empty"] == 1
    assert profile["distinct"] == 3
    assert profile["min"] == 21
    assert profile["max"] == 30
    assert profile["mean"] == 25.25
    assert profile["median"] == 25


def test_float_column_median_even_count():
    profile = profile_column("score", ["1.5", "2.5", "3.5", "4.5"])
    assert profile["type"] == "float"
    assert profile["median"] == 3.0
    assert profile["mean"] == 3.0


def test_string_column_top_values():
    profile = profile_column("city", ["Edmonton", "Toronto", "Edmonton", "Calgary", "Edmonton"])
    assert profile["type"] == "string"
    assert profile["distinct"] == 3
    assert profile["top"][0] == {"value": "Edmonton", "count": 3}
    assert profile["min_length"] == 7
    assert profile["max_length"] == 8


def test_date_column_range():
    profile = profile_column("day", ["2026-01-05", "2026-03-01", "2026-01-05"])
    assert profile["type"] == "date"
    assert profile["min"] == "2026-01-05"
    assert profile["max"] == "2026-03-01"
    assert profile["distinct"] == 2


def test_bool_column():
    profile = profile_column("active", ["true", "false", "true"])
    assert profile["type"] == "bool"
    assert profile["count"] == 3
    assert profile["distinct"] == 2
    assert profile["top"][0] == {"value": "true", "count": 2}


def test_all_empty_column():
    profile = profile_column("note", ["", "", ""])
    assert profile["type"] == "string"
    assert profile["count"] == 0
    assert profile["empty"] == 3
    assert profile["distinct"] == 0
    assert "min" not in profile


def test_mixed_column_is_string():
    profile = profile_column("mixed", ["1", "two", "3"])
    assert profile["type"] == "string"


def test_top_n_limit():
    profile = profile_column("x", ["a", "b", "c", "a", "b", "a"], top_n=2)
    assert len(profile["top"]) == 2
    assert profile["top"][0]["value"] == "a"


# --- whole-file profiling -------------------------------------------------

def test_profile_rows_subset_and_order():
    header, rows = make_rows("name,age,city\nAsha,21,Edmonton\nBen,25,Toronto\n")
    profiles = profile_rows(["city", "name"], rows)
    assert [p["column"] for p in profiles] == ["city", "name"]
    assert profiles[0]["type"] == "string"
    assert profiles[1]["top"][0] == {"value": "Asha", "count": 1}


def test_format_text_contains_stats():
    header, rows = make_rows("age,city\n21,Edmonton\n25,Toronto\n")
    text = format_text(profile_rows(header, rows), len(rows))
    assert "2 rows" in text
    assert "age (int)" in text
    assert "min 21" in text and "max 25" in text
    assert "city (string)" in text
    assert "Edmonton" in text


# --- CLI ------------------------------------------------------------------

def run_cli(*args, stdin=None):
    return subprocess.run(
        [sys.executable, "-m", "csvstat", *args],
        input=stdin,
        capture_output=True,
        text=True,
        cwd=".",
    )


def test_cli_text_output(tmp_path):
    csv_file = tmp_path / "sample.csv"
    csv_file.write_text("name,age\nAsha,21\nBen,25\nCara,30\n")
    result = run_cli(str(csv_file))
    assert result.returncode == 0
    assert "3 rows" in result.stdout
    assert "age (int)" in result.stdout
    assert "mean 25.33" in result.stdout


def test_cli_json_output(tmp_path):
    csv_file = tmp_path / "sample.csv"
    csv_file.write_text("name,age\nAsha,21\nBen,25\n")
    result = run_cli(str(csv_file), "--json")
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert data["rows"] == 2
    assert data["columns"][1]["column"] == "age"
    assert data["columns"][1]["mean"] == 23


def test_cli_columns_subset(tmp_path):
    csv_file = tmp_path / "sample.csv"
    csv_file.write_text("a,b,c\n1,2,3\n")
    result = run_cli(str(csv_file), "--columns", "c,a")
    assert result.returncode == 0
    assert "c (int)" in result.stdout
    assert "b (int)" not in result.stdout


def test_cli_stdin():
    result = run_cli("-", stdin="x,y\n1,2\n3,4\n")
    assert result.returncode == 0
    assert "x (int)" in result.stdout
    assert "2 rows" in result.stdout


def test_cli_delimiter(tmp_path):
    csv_file = tmp_path / "semi.csv"
    csv_file.write_text("a;b\n1;2\n3;4\n")
    result = run_cli(str(csv_file), "--delimiter", ";")
    assert result.returncode == 0
    assert "a (int)" in result.stdout


def test_cli_missing_file():
    result = run_cli("does-not-exist.csv")
    assert result.returncode == 2
    assert "no such file" in result.stderr


def test_cli_empty_file(tmp_path):
    csv_file = tmp_path / "empty.csv"
    csv_file.write_text("")
    result = run_cli(str(csv_file))
    assert result.returncode == 2
    assert "empty" in result.stderr


def test_cli_unknown_column(tmp_path):
    csv_file = tmp_path / "sample.csv"
    csv_file.write_text("a,b\n1,2\n")
    result = run_cli(str(csv_file), "--columns", "a,zzz")
    assert result.returncode == 2
    assert "unknown column" in result.stderr


def test_cli_bad_top(tmp_path):
    csv_file = tmp_path / "sample.csv"
    csv_file.write_text("a\n1\n")
    result = run_cli(str(csv_file), "--top", "0")
    assert result.returncode == 2


def test_cli_version():
    result = run_cli("--version")
    assert result.returncode == 0
    assert "1.0.0" in result.stdout


def test_main_returns_zero(tmp_path, monkeypatch):
    csv_file = tmp_path / "sample.csv"
    csv_file.write_text("a\n1\n2\n")
    monkeypatch.chdir(tmp_path)
    assert main([str(csv_file)]) == 0
    assert main([str(csv_file), "--json"]) == 0
