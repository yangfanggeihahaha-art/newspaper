import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image
from playwright.sync_api import sync_playwright


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "review_materials.py"


class ReviewEfficiencyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.ledger = self.root / "ledger.json"
        self.pages = []
        for number, tokens in enumerate([
            ["字", {"text": "改", "uncertain": True}, "请"],
            [{"text": "○", "state": "划除不可辨"}, "○", "人"],
        ], 1):
            name = f"p{number:04}.png"
            image = Image.new("RGB", (150, 220), "white")
            image.paste("black", (20, 185, 35, 200))
            image.save(self.root / name)
            self.pages.append({
                "image": name, "image_size": [150, 220], "page_number": number,
                "source_name": "fixture", "source_kind": "newspaper",
                "orientation": "horizontal", "geometry": "specified-3x1", "draft_complete": True,
                "rows": [{"box": [20, 60, 140, 105],
                          "cell_boxes": [[x, 60, x+40, 105] for x in (20, 60, 100)],
                          "mapping_status": "checked", "tokens": tokens}],
            })
        self.write_ledger()

    def write_ledger(self):
        self.ledger.write_text(json.dumps(self.pages, ensure_ascii=False), encoding="utf8")

    def run_cli(self, command, *options):
        output = subprocess.run(
            [sys.executable, "-X", "utf8", str(SCRIPT), command, str(self.ledger), *map(str, options)],
            capture_output=True, encoding="utf8",
        )
        self.assertEqual(output.returncode, 0, output.stderr)
        return output.stdout

    def test_regenerate_only_selected_page_with_margin_and_numbered_images(self):
        self.run_cli("aids", "--pages", "2")
        folder = self.root / "read-p0002"
        self.assertFalse((self.root / "read-p0001").exists())
        for name in ("overlay.jpg", "margins.jpg", "L01-L01.jpg"):
            self.assertTrue((folder / name).is_file(), name)
        with Image.open(folder / "margins.jpg") as image:
            self.assertLess(min(image.convert("L").getextrema()), 40)

    def test_status_points_to_first_unread_band(self):
        self.pages[1]["rows"][0]["tokens"][0] = None
        self.pages[1]["draft_complete"] = False
        self.write_ledger()
        status = self.run_cli("status")
        self.assertIn("续录位置：PDF 第 2 页 L01", status)

    def test_newspaper_prepare_prompts_for_edition_search_in_both_orientations(self):
        source = self.root / "fixture.pdf"
        with Image.open(self.root / "p0001.png") as image:
            image.save(source)
        for orientation in ("horizontal", "vertical"):
            with self.subTest(orientation=orientation):
                result = subprocess.run(
                    [sys.executable, "-X", "utf8", str(SCRIPT), "prepare", str(source),
                     "--work", str(self.root / orientation), "--source-kind", "newspaper",
                     "--layout", orientation, "--grid", "3x3", "--bounds", "0,0,1,1"],
                    capture_output=True, encoding="utf8",
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("未命中本地刊本指纹", result.stdout)
                self.assertIn("首录前", result.stdout)
                self.assertFalse((self.root / orientation / "edition-match.json").exists())

    def test_doubt_navigation_and_resume_from_saved_html(self):
        html = self.root / "review.html"
        self.run_cli("pack", "--output", html)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge")
            context = browser.new_context(offline=True, accept_downloads=True)
            tab = context.new_page()
            tab.goto(html.as_uri())
            tab.locator(".slot").last.wait_for()
            next_doubt = tab.get_by_role("button", name="下一个疑字")
            self.assertEqual(next_doubt.count(), 1)
            next_doubt.click()
            self.assertIn("来源 1", tab.locator("#current").inner_text())
            self.assertIn("格2", tab.locator("#current").inner_text())
            tab.locator("#reviewer").fill("校对员")
            tab.locator("#highlight-off").click()
            next_doubt.click()
            self.assertIn("来源 2", tab.locator("#current").inner_text())
            self.assertIn("格2", tab.locator("#current").inner_text())
            with tab.expect_download() as download:
                tab.locator("#save").click()
            saved = self.root / "saved.html"
            download.value.save_as(saved)
            context.close()
            reopened = browser.new_context(offline=True).new_page()
            reopened.goto(saved.as_uri())
            reopened.get_by_role("button", name="继续校对").click()
            self.assertIn("来源 2", reopened.locator("#current").inner_text())
            self.assertIn("格2", reopened.locator("#current").inner_text())
            browser.close()
