"""Compare two CSV exports at their shared business key."""

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path


@dataclass
class Row:
    values: dict[str, str]
    numbers: dict[str, Fraction | None]


def parse_number(value: str, location: str) -> Fraction:
    try:
        decimal = Decimal(value)
    except InvalidOperation as error:
        raise ValueError(f"{location}: invalid decimal {value!r}") from error
    if not decimal.is_finite():
        raise ValueError(f"{location}: expected a finite decimal, got {value!r}")
    # Bound the space needed to convert scientific notation to an exact ratio.
    if abs(decimal.as_tuple().exponent) > 1000:
        raise ValueError(f"{location}: decimal exponent must be between -1000 and 1000")
    return Fraction(decimal)


def read_export(
    path: Path, keys: list[str], numeric: list[str], delimiter: str
) -> tuple[list[str], dict[tuple[str, ...], Row]]:
    rows = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, delimiter=delimiter, strict=True)
        try:
            columns = next(reader, [])
            if not columns or any(not column.strip() for column in columns):
                raise ValueError(f"{path}: expected a header with nonempty column names")
            if len(set(columns)) != len(columns):
                raise ValueError(f"{path}: duplicate column names")
            missing = (set(keys) | set(numeric)) - set(columns)
            if missing:
                raise ValueError(f"{path}: missing required columns {sorted(missing)}")

            for record in reader:
                if not record:
                    continue
                location = f"{path}:{reader.line_num}"
                if len(record) != len(columns):
                    raise ValueError(f"{location}: expected {len(columns)} fields, got {len(record)}")
                values = dict(zip(columns, record, strict=True))
                key = tuple(values[column] for column in keys)
                if any(not part.strip() for part in key):
                    raise ValueError(f"{location}: blank key field")
                if key in rows:
                    raise ValueError(f"{location}: duplicate key {key!r}")
                numbers = {
                    column: parse_number(values[column], f"{location} [{column}]")
                    if values[column].strip()
                    else None
                    for column in numeric
                }
                rows[key] = Row(values, numbers)
        except (csv.Error, UnicodeError) as error:
            raise ValueError(f"{path}: {error}") from error
    return columns, rows


def compare_rows(left: Row, right: Row, columns: list[str], tolerance: Fraction) -> dict:
    differences = {}
    for column in columns:
        left_value = left.values[column]
        right_value = right.values[column]
        if column in left.numbers:
            left_number = left.numbers[column]
            right_number = right.numbers[column]
            if left_number is None or right_number is None:
                matches = left_number is right_number
            else:
                matches = abs(left_number - right_number) <= tolerance
        else:
            matches = left_value == right_value
        if not matches:
            differences[column] = {"left": left_value, "right": right_value}
    return differences


def reconcile(
    left_path: Path,
    right_path: Path,
    keys: list[str],
    numeric: list[str],
    tolerance_text: str,
    delimiter: str,
) -> dict:
    tolerance = parse_number(tolerance_text, "--tolerance")
    if tolerance < 0:
        raise ValueError("--tolerance must be zero or greater")
    left_columns, left_rows = read_export(left_path, keys, numeric, delimiter)
    right_columns, right_rows = read_export(right_path, keys, numeric, delimiter)
    left_headers = set(left_columns)
    right_headers = set(right_columns)
    if left_headers != right_headers:
        raise ValueError(
            f"Different CSV columns. Left only: {sorted(left_headers - right_headers)}. "
            f"Right only: {sorted(right_headers - left_headers)}."
        )

    compare_columns = [column for column in left_columns if column not in keys]
    left_only = [dict(zip(keys, key)) for key in sorted(left_rows.keys() - right_rows.keys())]
    right_only = [dict(zip(keys, key)) for key in sorted(right_rows.keys() - left_rows.keys())]
    shared_keys = left_rows.keys() & right_rows.keys()
    changed = []
    for key in sorted(shared_keys):
        differences = compare_rows(left_rows[key], right_rows[key], compare_columns, tolerance)
        if differences:
            changed.append({"key": dict(zip(keys, key)), "columns": differences})

    return {
        "key_columns": keys,
        "numeric_columns": numeric,
        "absolute_tolerance": tolerance_text,
        "counts": {
            "left_rows": len(left_rows),
            "right_rows": len(right_rows),
            "matched": len(shared_keys) - len(changed),
            "changed": len(changed),
            "left_only": len(left_only),
            "right_only": len(right_only),
        },
        "changed": changed,
        "left_only": left_only,
        "right_only": right_only,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left", type=Path, help="Left CSV export")
    parser.add_argument("right", type=Path, help="Right CSV export")
    parser.add_argument("--key", action="append", required=True, metavar="COLUMN",
                        help="Key column. Repeat to build a composite key.")
    parser.add_argument("--numeric", action="append", default=[], metavar="COLUMN",
                        help="Compare this column as a decimal. Repeat for each numeric column.")
    parser.add_argument("--tolerance", default="0", metavar="DECIMAL",
                        help="Absolute tolerance for numeric columns (default: 0).")
    parser.add_argument("--delimiter", default=",", help="Field separator for both files (default: comma).")
    args = parser.parse_args(argv)
    if len(set(args.key)) != len(args.key) or len(set(args.numeric)) != len(args.numeric):
        parser.error("--key and --numeric each require distinct column names")
    if set(args.key) & set(args.numeric):
        parser.error("key columns are compared as text and cannot be declared numeric")
    if len(args.delimiter) != 1 or args.delimiter in '\r\n\0"':
        parser.error("--delimiter must be one character other than a newline, NUL, or double quote")
    try:
        report = reconcile(args.left, args.right, args.key, args.numeric, args.tolerance, args.delimiter)
    except (OSError, ValueError) as error:
        print(f"csv_reconcile: {error}", file=sys.stderr)
        return 2

    print(json.dumps(report, indent=2))
    return int(bool(report["changed"] or report["left_only"] or report["right_only"]))


if __name__ == "__main__":
    raise SystemExit(main())
