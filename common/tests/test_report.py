import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from common import report

TEXT = "# 제목\n## 섹션\n- 항목 [공고](https://ex.com/a?x=1&y=2)\n본문 <b>태그</b>"


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.stem = Path(self.dir.name) / "reports" / "2026-12-10_radar"

    def test_falls_back_to_markdown_without_font(self):
        with patch.dict(os.environ, {"REPORT_FONT": str(Path(self.dir.name) / "none.ttf")}):
            path = report.write(self.stem, TEXT, "테스트")
        self.assertEqual(path.suffix, ".md")
        self.assertEqual(path.read_text(encoding="utf-8"), TEXT)

    def test_inline_links_and_escaping(self):
        line = report.inline("본문 <b> [공고](https://ex.com/a?x=1&y=2)")
        self.assertIn("&lt;b&gt;", line)
        self.assertIn('<link href="https://ex.com/a?x=1&amp;y=2" color="blue">공고</link>', line)

    @unittest.skipUnless(report.font_path(), "한글 글꼴이 없는 환경")
    def test_pdf_is_created_when_font_exists(self):
        path = report.write(self.stem, TEXT, "테스트")
        self.assertEqual(path.suffix, ".pdf")
        self.assertTrue(path.read_bytes().startswith(b"%PDF"))
