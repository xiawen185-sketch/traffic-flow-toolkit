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

    def test_cli_rejects_duplicate_required_columns(self):
        examples = (
            ("timestamp,count,count", "2026-01-01 07:00,2,99", "count"),
            ("timestamp,count,timestamp", "2026-01-01 07:00,2,2026-01-01 08:00", "timestamp"),
        )
        for header, row, repeated in examples:
            with self.subTest(repeated=repeated), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / "duplicated.csv"
                source.write_text(f"{header}\n{row}\n", encoding="utf-8-sig")
                out = Path(tmp) / "out"
                result = subprocess.run([sys.executable, str(ROOT / "traffic_flow.py"), str(source),
                                         "--out", str(out)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertIn(f"Duplicate required CSV columns: {repeated}", result.stderr)
                self.assertFalse(out.exists())

    def test_cli_conflict_preserves_existing_reports_and_warns(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "out"
            source = root / "counts.csv"
            command = [sys.executable, str(ROOT / "traffic_flow.py"), str(source), "--out", str(out)]
            source.write_text("timestamp,count\n2026-01-01 07:00,3\n", encoding="utf-8")
            subprocess.run(command, capture_output=True, text=True, check=True)
            paths = [out / name for name in ("summary.csv", "quality.csv", "peak.svg")]
            before = [path.read_bytes() for path in paths]
            source.write_text("timestamp,count\n2026-01-01 07:00,3\n2026-01-01T07:00:00,9\n",
                              encoding="utf-8")
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("Conflicting counts", result.stderr)
            self.assertIn("No new reports were written", result.stderr)
            self.assertIn("Existing files in the output folder are unchanged", result.stderr)
            self.assertEqual([path.read_bytes() for path in paths], before)

    def test_cli_write_failure_warns_of_incomplete_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "quality.csv").mkdir()
            result = subprocess.run([sys.executable, str(ROOT / "traffic_flow.py"),
                                     str(ROOT / "examples/synthetic.csv"), "--out", tmp],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertTrue((out / "summary.csv").is_file())
            self.assertIn("Report writing did not complete", result.stderr)
            self.assertNotIn("Existing files in the output folder are unchanged", result.stderr)

    def test_cli_rejects_unclosed_quotes_without_losing_rows_silently(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "out"
            source = root / "counts.csv"
            command = [sys.executable, str(ROOT / "traffic_flow.py"), str(source), "--out", str(out)]
            source.write_text(
                'timestamp,count,note\n2026-01-01 07:00,4,"valid\nmultiline"\n'
                '2026-01-01 07:15,100,valid\n',
                encoding="utf-8",
            )
            valid = subprocess.run(command, capture_output=True, text=True, check=True)
            self.assertIn("100 observed vehicles", valid.stdout)
            paths = [out / name for name in ("summary.csv", "quality.csv", "peak.svg")]
            before = [path.read_bytes() for path in paths]

            source.write_text(
                'timestamp,count,note\n2026-01-01 07:00,4,"unfinished\n2026-01-01 07:15,100,valid\n',
                encoding="utf-8",
            )
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("Invalid CSV format", result.stderr)
            self.assertIn("No new reports were written", result.stderr)
            self.assertEqual([path.read_bytes() for path in paths], before)

    def test_cli_rejects_surplus_fields_and_preserves_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "out"
            source = root / "counts.csv"
            command = [sys.executable, str(ROOT / "traffic_flow.py"), str(source), "--out", str(out)]
            source.write_text(
                'timestamp,count,note\n2026-01-01 07:00,1200,"first line,\nsecond line"\n'
                '2026-01-01 07:15,95,valid\n',
                encoding="utf-8",
            )
            result = subprocess.run(command, capture_output=True, text=True, check=True)
            self.assertIn("07:00 (1200 observed vehicles)", result.stdout)
            paths = [out / name for name in ("summary.csv", "quality.csv", "peak.svg")]
            before = [path.read_bytes() for path in paths]

            source.write_text(
                "timestamp,count\n2026-01-01 07:00,1,200\n2026-01-01 07:15,95\n",
                encoding="utf-8",
            )
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("CSV record ending at line 2 has more fields than its header", result.stderr)
            self.assertIn("No new reports were written", result.stderr)
            self.assertEqual([path.read_bytes() for path in paths], before)

    def test_invalid_headers(self):
        with self.assertRaisesRegex(ValueError, "timestamp and count"):
            collect(io.StringIO("clock,number\n"))


if __name__ == "__main__":
    unittest.main()
