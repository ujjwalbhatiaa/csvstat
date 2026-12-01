# csvstat

Profile the columns of a CSV file: how many values each column has, how
many are empty, how many distinct values, the inferred type, and
type-appropriate summary statistics. Pure Python standard library — no
dependencies.

## Install

```sh
pip install .
```

## Usage

```sh
csvstat data.csv
csvstat data.csv --json
csvstat data.csv --columns age,city --top 3
cat data.csv | csvstat -
csvstat exports.tsv --delimiter $'\t'
```

## What it reports

| Type | Statistics |
| --- | --- |
| `int` / `float` | min, max, mean, median |
| `date` (ISO `YYYY-MM-DD`) | earliest, latest |
| `bool` / `string` | value lengths, most common values with counts |

Every column also reports its value count, empty count, and distinct count.
A column whose values do not share one type is reported as `string`.

## Options

| Flag | What it does |
| --- | --- |
| `-d, --delimiter C` | Field delimiter (default `,`) |
| `-c, --columns a,b` | Profile only these columns, in this order |
| `--top N` | Most-common values shown per text column (default 5) |
| `--json` | Emit the profiles as JSON instead of text |

## Example

```csv
# team.csv
name,age,city,joined
Asha,21,Edmonton,2026-01-05
Ben,25,Toronto,2026-02-11
Cara,30,Edmonton,2026-01-05
```

```sh
$ csvstat team.csv
3 rows

name (string): 3 values, 0 empty, 3 distinct
  length 3–4 chars
  1x 'Asha'
  1x 'Ben'
  1x 'Cara'

age (int): 3 values, 0 empty, 3 distinct
  min 21  max 30  mean 25.33  median 25

city (string): 3 values, 0 empty, 2 distinct
  length 7–8 chars
  2x 'Edmonton'
  1x 'Toronto'

joined (date): 3 values, 0 empty, 2 distinct
  earliest 2026-01-05  latest 2026-02-11
```

## Tests

```sh
python -m pytest -q
```
