import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from PIL import Image
from playwright.sync_api import sync_playwright


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "review_materials.py"
W = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


class WordFormattingTests(unittest.TestCase):
    def test_body_sized_heading_and_table_header_in_exported_word(self):
        def band(y, text, **fields):
            return dict(box=[0, y, 100, y+20], cell_boxes=[[0, y, 100, y+20]],
                        tokens=[text], mapping_status="checked", **fields)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            Image.new("RGB", (100, 120), "white").save(root / "p0001.png")
            rows = [band(0, "书名", role="display_title"), band(20, "（一）工作经过", role="title"),
                    band(40, "这是正文。"), band(60, "姓名", table_columns=[1]),
                    band(80, "张三", table_columns=[1])]
            ledger = root / "ledger.json"
            ledger.write_text(json.dumps([dict(image="p0001.png", image_size=[100, 120],
                page_number=1, source_name="fixture", orientation="horizontal", source_kind="book",
                draft_complete=True, rows=rows)]), encoding="utf8")
            html = root / "review.html"
            subprocess.run([sys.executable, str(SCRIPT), "pack", str(ledger), "--output", str(html)],
                           check=True, capture_output=True)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="msedge")
                tab = browser.new_page(offline=True, accept_downloads=True)
                tab.goto(html.as_uri())
                tab.locator(".slot").last.wait_for()
                with tab.expect_download() as download:
                    tab.locator("#word").click()
                with ZipFile(download.value.path()) as docx:
                    document = ET.fromstring(docx.read("word/document.xml"))
                browser.close()
        def paragraph(text):
            return next(p for p in document.findall(".//w:p", W)
                        if "".join(t.text or "" for t in p.findall(".//w:t", W)) == text)

        def attr(node, path, attribute):
            return node.find(path, W).get(f"{{{W['w']}}}{attribute}")

        title = paragraph("（一）工作经过")
        self.assertEqual(attr(title, ".//w:rFonts", "eastAsia"), "仿宋_GB2312")
        self.assertEqual(attr(title, ".//w:sz", "val"), "32")
        self.assertEqual(attr(title, ".//w:spacing", "line"), "560")
        self.assertEqual(attr(title, ".//w:ind", "firstLineChars"), "200")
        self.assertEqual(attr(paragraph("书名"), ".//w:sz", "val"), "44")
        self.assertIsNotNone(paragraph("姓名").find(".//w:b", W))
        self.assertIsNone(paragraph("张三").find(".//w:b", W))
        self.assertEqual(attr(paragraph("姓名"), ".//w:sz", "val"), "32")


if __name__ == "__main__":
    unittest.main()
