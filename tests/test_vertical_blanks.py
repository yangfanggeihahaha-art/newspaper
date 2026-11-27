import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "review_materials.py"


class VerticalBlankTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ledger = self.root / "ledger.json"
        self.batch = self.root / "batch.json"
        self.html = self.root / "review.html"
        image = Image.new("L", (150, 120), 245)
        draw = ImageDraw.Draw(image)
        draw.rectangle((12, 11, 34, 21), fill=24)
        draw.rectangle((12, 50, 30, 62), fill=24)
        draw.rectangle((62, 54, 92, 62), fill=24)
        draw.line((100, 0, 100, 119), fill=5, width=3)
        image.save(self.root / "p0001.png")
        cols = []
        for left in (100, 50, 0):
            cols.append(dict(box=[left, 0, left+50, 120], mapping_status="checked",
                             cell_boxes=[[left, y, left+50, y+40] for y in (0, 40, 80)],
                             tokens=[dict(text="", state="空白版面") for _ in range(3)]))
        cols[1]["tokens"][0] = "字"
        self.ledger.write_text(json.dumps([dict(image="p0001.png", image_size=[150, 120],
            page_number=1, source_name="fixture", geometry="specified-3x3", source_kind="newspaper",
            orientation="vertical", draft_complete=True, columns=cols)]), encoding="utf8")

    def run_cli(self, subcommand, *options):
        return subprocess.run([sys.executable, "-X", "utf8", str(SCRIPT), subcommand,
                               str(self.ledger), *map(str, options)], capture_output=True, encoding="utf8")

    def test_final_pack_rejects_ink_in_omitted_column_and_elsewhere(self):
        result = self.run_cli("pack", "--output", self.html)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("C03:01,02", result.stderr)
        self.assertIn("C02:02", result.stderr)
        self.assertNotIn("C01:", result.stderr)
        self.assertFalse(self.html.exists())

    def test_progress_html_keeps_suspect_cells_editable_and_labelled(self):
        result = self.run_cli("pack", "--allow-incomplete", "--output", self.html)
        self.assertEqual(result.returncode, 0, result.stderr)
        html = self.html.read_text(encoding="utf8")
        data = json.loads(re.search(r'<script id="materials"[^>]*>(.*?)</script>', html, re.S)[1])
        col = data["ledger"][0]["columns"][2]
        self.assertEqual(col["blank_ink_slots"], [1, 2])
        self.assertEqual(col["mapping_status"], "checked")
        self.assertEqual(col["tokens"][0]["text"], "○")
        self.assertEqual(col["tokens"][2]["text"], "")

    def test_confirmed_false_positive_and_corrected_column_can_pack(self):
        self.batch.write_text(json.dumps({"page":1,"bands":{
            "C02":{"tokens":["字","_","_"], "verified_blank_slots":[2]},
            "C03":{"tokens":["补","字","_"]}}}), encoding="utf8")
        result = self.run_cli("apply", self.batch, "--replace")
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_cli("pack", "--output", self.html)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.html.is_file())

    def test_prepare_still_generates_vertical_numbered_aids(self):
        source = self.root / "source.pdf"
        work = self.root / "prepared"
        with Image.open(self.root / "p0001.png") as image:
            image.convert("RGB").save(source)
        args = [sys.executable, "-X", "utf8", str(SCRIPT), "prepare", str(source), "--work", str(work),
                "--layout", "vertical", "--grid", "3x3", "--bounds", "0,0,1,1"]
        result = subprocess.run(args, capture_output=True, encoding="utf8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(any((work / "read-p0001").glob("C*.jpg")))


if __name__ == "__main__":
    unittest.main()
