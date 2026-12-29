import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    return subprocess.run([sys.executable, "-m", "tableguard", *map(str, args)],
                          cwd=ROOT, capture_output=True, text=True, encoding="utf-8")


class CliTests(unittest.TestCase):
    def test_good_fixture(self):
        r = run("examples/orders.good.csv", "--contract", "examples/orders.contract.json")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(json.loads(r.stdout)["data_rows_scanned"], 3)

    def test_bad_fixture(self):
        r = run("examples/orders.bad.csv", "--contract", "examples/orders.contract.json")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(json.loads(r.stdout)["violation_count"], 9)
        self.assertEqual(json.loads(r.stdout)["data_rows_with_violations"], 4)
        self.assertNotIn("DEMO-", r.stdout)

    def test_row_cap(self):
        r = run("examples/orders.good.csv", "--contract", "examples/orders.contract.json", "--max-rows", 1)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(json.loads(r.stdout)["status"], "error")

    def test_bom_crlf_and_delimiter(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data.csv"
            config = Path(tmp) / "contract.json"
            data.write_bytes(b"\xef\xbb\xbfcode;other\r\nABC;1\r\n")
            config.write_text('{"version":1,"columns":[{"name":"code","type":"string"},{"name":"other","type":"number"}]}', encoding="utf-8")
            r = run(data, "--contract", config, "--delimiter", ";")
            self.assertEqual(r.returncode, 0)
            self.assertEqual(json.loads(r.stdout)["data_rows_scanned"], 1)

    def test_invalid_utf8(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data.csv"
            data.write_bytes(b"order_id\n\xff")
            r = run(data, "--contract", "examples/orders.contract.json")
            self.assertEqual(r.returncode, 2)
            self.assertNotIn(str(data), r.stderr)

    def test_missing_file_sanitized(self):
        r = run("secret-private-file.csv", "--contract", "examples/orders.contract.json")
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("secret-private-file", r.stdout + r.stderr)

    def test_bad_config_sanitized(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "secret.json"
            config.write_text('{"version":1,"secret-config-value":4}', encoding="utf-8")
            r = run("examples/orders.good.csv", "--contract", config)
            self.assertEqual(r.returncode, 2)
            self.assertNotIn("secret", r.stdout + r.stderr)

    def test_extreme_json_exponent_is_sanitized(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "private-filename.json"
            config.write_text('{"version":1,"columns":[{"name":"id","type":"number","min":1e99999999999999999999999999999}]}', encoding="utf-8")
            r = run("examples/orders.good.csv", "--contract", config)
            self.assertEqual(r.returncode, 2)
            self.assertNotIn("Traceback", r.stderr)
            self.assertNotIn("private-filename", r.stderr)

    def test_synthetic_generator(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "generated.csv"
            generated = subprocess.run([sys.executable, "examples/generate_orders.py", "--rows", "100", "--corrupt", "--output", str(data)], cwd=ROOT, capture_output=True)
            self.assertEqual(generated.returncode, 0)
            r = run(data, "--contract", "examples/orders.contract.json")
            self.assertEqual(r.returncode, 1)
            d = json.loads(r.stdout)
            self.assertEqual(d["counts"], {"below_min":1,"duplicate_key":1,"invalid_date":1,"not_in_enum":1})
            self.assertEqual(d["data_rows_scanned"], 100)
            self.assertEqual(d["data_rows_with_violations"], 4)

    def test_large_field_sanitized(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data.csv"
            config = Path(tmp) / "contract.json"
            data.write_text("id\n" + "SECRET" * 200000 + "\n", encoding="utf-8")
            config.write_text('{"version":1,"columns":[{"name":"id","type":"string"}]}', encoding="utf-8")
            r = run(data, "--contract", config)
            self.assertEqual(r.returncode, 2)
            self.assertEqual(json.loads(r.stdout)["counts"], {"csv_read_error": 1})
            self.assertNotIn("SECRET", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
