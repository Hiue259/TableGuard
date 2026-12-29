import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / "examples/quality-gate/gate.py"
CONTRACT = ROOT / "examples/orders.contract.json"


def gate(name, *extra):
    return subprocess.run(
        [sys.executable, str(GATE), str(ROOT / "examples" / name),
         "--contract", str(CONTRACT), *map(str, extra)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


class QualityGateExampleTests(unittest.TestCase):
    def test_complete_clean_export_continues(self):
        result = gate("orders.good.csv")
        self.assertEqual(result.returncode, 0)
        self.assertIn("CONTINUE:", result.stdout)

    def test_corrupted_export_stops_and_writes_counts_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "quality.local.json"
            result = gate("orders.bad.csv", "--report", report)
            self.assertEqual(result.returncode, 1)
            self.assertNotIn("CONTINUE:", result.stdout)
            data = json.loads(report.read_text(encoding="utf-8"))
            self.assertTrue(data["complete"])
            self.assertEqual(data["status"], "failed")
            self.assertEqual(data["violation_count"], 9)
            self.assertEqual(data["samples"], [])

    def test_incomplete_scan_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "quality.local.json"
            result = gate("orders.good.csv", "--max-rows", 1, "--report", report)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("CONTINUE:", result.stdout)
            data = json.loads(report.read_text(encoding="utf-8"))
            self.assertFalse(data["complete"])
            self.assertEqual(data["status"], "error")

    def test_no_report_blocks_without_creating_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "quality.local.json"
            result = gate("not-a-fixture.csv", "--report", report)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("CONTINUE:", result.stdout)
            self.assertFalse(report.exists())

    def test_report_write_failure_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "quality.local.json"
            report.write_text("previous report", encoding="utf-8")
            result = gate("orders.good.csv", "--report", report)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("CONTINUE:", result.stdout)
            self.assertEqual(report.read_text(encoding="utf-8"), "previous report")


if __name__ == "__main__":
    unittest.main()
