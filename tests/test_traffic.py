import csv
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree
from traffic_flow import collect

ROOT = Path(__file__).resolve().parents[1]


class TrafficTests(unittest.TestCase):
    def test_cli_and_svg(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run([sys.executable, str(ROOT / "traffic_flow.py"), str(ROOT / "examples/synthetic.csv"),
                                     "--out", tmp], capture_output=True, text=True, check=True)
            self.assertIn("75 observed vehicles", result.stdout)
            with (Path(tmp) / "summary.csv").open(encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([r["observed_count"] for r in rows], ["44", "75", "", "49", "0"])
            with (Path(tmp) / "quality.csv").open(encoding="utf-8-sig") as f:
                self.assertEqual([r["issue"] for r in csv.DictReader(f)], ["duplicate_ignored", "invalid_count"])
            self.assertTrue(ElementTree.parse(Path(tmp) / "peak.svg").getroot().tag.endswith("svg"))

    def test_conflict(self):
        with self.assertRaisesRegex(ValueError, "Conflicting counts"):
            collect(io.StringIO("timestamp,count\n2026-01-01 07:00,1\n2026-01-01T07:00:00,2\n"))

    def test_boundaries_and_invalid_values(self):
        data = "timestamp,count\n2026-01-01 23:59:59,3\n2026-01-02 00:00,0\ninvalid,1\n2026-01-02 00:15,-2\n"
        rows, issues = collect(io.StringIO(data))
        self.assertEqual([r[1] for r in rows], [3, 0])
        self.assertEqual([i[1] for i in issues], ["invalid_timestamp", "invalid_count"])

    def test_invalid_headers(self):
        with self.assertRaisesRegex(ValueError, "timestamp and count"):
            collect(io.StringIO("clock,number\n"))


if __name__ == "__main__":
    unittest.main()
