"""Run with python -m unittest -v."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


class ReconciliationTests(unittest.TestCase):
    def run_cli(self, left: str, right: str, *options: str) -> subprocess.CompletedProcess:
        script = Path(__file__).with_name("csv_reconcile.py")
        with TemporaryDirectory() as folder:
            left_path = Path(folder) / "left.csv"
            right_path = Path(folder) / "right.csv"
            left_path.write_text(left, encoding="utf-8")
            right_path.write_text(right, encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(script), str(left_path), str(right_path), *options],
                capture_output=True, text=True, check=False,
            )

    def test_composite_keys_reordered_columns_and_complete_report(self):
        result = self.run_cli(
            "order,line,amount,status\n0001,1,12.10,open\n0001,2,8,open\n0002,1,3,open\n",
            "line,status,order,amount\n3,open,0001,4\n2,closed,0001,9\n1,open,0001,12.11\n",
            "--key", "order", "--key", "line", "--numeric", "amount", "--tolerance", "0.01",
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["counts"], {
            "left_rows": 3, "right_rows": 3, "matched": 1, "changed": 1,
            "left_only": 1, "right_only": 1,
        })
        self.assertEqual(report["left_only"], [{"order": "0002", "line": "1"}])
        self.assertEqual(report["right_only"], [{"order": "0001", "line": "3"}])
        self.assertEqual(report["changed"], [{
            "key": {"order": "0001", "line": "2"},
            "columns": {
                "amount": {"left": "8", "right": "9"},
                "status": {"left": "open", "right": "closed"},
            },
        }])

    def test_quoted_fields_semicolon_bom_and_blank_numbers(self):
        export = 'id;note;amount\n1;"A;B\nC";\n'
        result = self.run_cli("\ufeff" + export, export, "--key", "id", "--numeric", "amount",
                              "--delimiter", ";")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["counts"]["matched"], 1)

    def test_blank_number_differs_from_zero(self):
        result = self.run_cli("id,amount\n1,\n", "id,amount\n1,0\n",
                              "--key", "id", "--numeric", "amount")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["changed"][0]["columns"], {
            "amount": {"left": "", "right": "0"},
        })

    def test_tolerance_uses_exact_decimal_values(self):
        result = self.run_cli(
            "id,amount\n1,0\n", "id,amount\n1,0.01000000000000000000000000000001\n",
            "--key", "id", "--numeric", "amount", "--tolerance", "0.01",
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["counts"]["changed"], 1)

    def test_rejects_ambiguous_or_malformed_exports(self):
        for export, diagnostic in [
            ("id,id\n1,0\n", "duplicate column names"),
            ("id,amount\n1,0\n1,0\n", "duplicate key"),
            ("id,amount\n ,0\n", "blank key field"),
            ("id,amount\n1\n", "expected 2 fields"),
            ("id,amount\n1,NaN\n", "expected a finite decimal"),
        ]:
            with self.subTest(diagnostic=diagnostic):
                result = self.run_cli(export, "id,amount\n1,0\n",
                                      "--key", "id", "--numeric", "amount")
                self.assertEqual(result.returncode, 2)
                self.assertIn(diagnostic, result.stderr)
                self.assertEqual(result.stdout, "")

    def test_rejects_different_column_sets(self):
        result = self.run_cli("id,amount\n1,0\n", "id,total\n1,0\n", "--key", "id")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Different CSV columns", result.stderr)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
