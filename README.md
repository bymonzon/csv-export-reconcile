# CSV Export Reconcile

Compare two CSV exports by business key and get a JSON report of missing rows and changed values. The tool is designed for analysts validating a report against a source export, checking a data migration, or adding a reconciliation step to a scheduled workflow.

It runs locally with Python 3.10 or later and uses the standard library. Composite keys support exports at the order-line, invoice-line, or product-location level. Numeric columns can use an absolute tolerance for rounding differences.

## Quick start

Clone the repository or download `csv_reconcile.py` from GitHub. Save the following sample exports as `source.csv` and `report.csv` in the same directory.

**`source.csv`**

```csv
order_id,line_id,amount,status
001,1,19.50,open
001,2,8.00,open
002,1,13.20,closed
```

**`report.csv`**

```csv
order_id,line_id,amount,status
001,1,19.51,open
001,2,8.00,closed
003,1,4.75,open
```

```sh
python csv_reconcile.py source.csv report.csv --key order_id --key line_id --numeric amount --tolerance 0.01 > reconciliation.json
```

The report records one match within tolerance, one status change for order `001` line `2`, one left-only key, and one right-only key. Its `changed` array includes the left and right values for each mismatched column. The `left_only` and `right_only` arrays list missing keys.

## Input and comparison rules

| Setting | Behavior |
| --- | --- |
| Files | Use UTF-8 CSV exports with headers. A UTF-8 byte order mark is accepted. Supply the same column names in both files. Column and row order can differ. |
| `--key COLUMN` | Repeat for each part of the key. Key values use exact text, including leading zeros. Each key combination must be unique and contain a value in every key column. |
| `--numeric COLUMN` | Repeat for each column to compare numerically. Use finite decimals with a period, such as `12.50`. Scientific notation is accepted within a decimal exponent range of −1000 to 1000. Blank numeric values match other blanks. |
| `--tolerance DECIMAL` | Set an inclusive absolute tolerance across the specified numeric columns. The default is `0`. `0.01` treats `19.50` and `19.51` as equal. Other columns use exact text comparison. |
| `--delimiter CHAR` | Set the separator for both exports. For semicolon-delimited exports, pass `--delimiter ";"`. |

The tool loads both exports into memory to match rows by key. The JSON report contains original values for changed cells, so handle it with the same care as the input files.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | All rows match at the configured tolerance. |
| `1` | At least one key is missing or a shared row differs. The report is written to standard output. |
| `2` | Invalid arguments or input. The diagnostic is written to standard error. |

## Tests

```sh
python -m unittest -v
```

Open an issue with a synthetic example if you encounter an export format or comparison rule the tool should cover.

## License

MIT. See [LICENSE](LICENSE).
