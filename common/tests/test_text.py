import unittest
from datetime import date

from common import report, text


class TextTests(unittest.TestCase):
    def test_cut_collapses_spaces_and_limits_length(self):
        self.assertEqual(text.cut("가  나\n다", 10), "가 나 다")
        self.assertEqual(text.cut("가나다라마", 3), "가나…")

    def test_link_survives_brackets_in_title_and_url(self):
        made = text.link("[가상시] 공모전 (2차)", "https://ex.com/a(1)?q=2")
        self.assertEqual(made, "[(가상시) 공모전 (2차)](https://ex.com/a%281%29?q=2)")
        self.assertIn('href="https://ex.com/a%281%29?q=2"', report.inline(made))

    def test_fit_content_drops_bottom_list_lines_first(self):
        lines = ["제목", "· 위쪽 항목"] + [f"· 항목 {i} " + "가" * 80 for i in range(40)]
        fitted = text.fit_content(lines)
        self.assertLessEqual(len(fitted), 1900)
        self.assertTrue(fitted.startswith("제목\n· 위쪽 항목"))
        self.assertIn("첨부 PDF", fitted)

    def test_iso_date(self):
        self.assertEqual(text.iso_date("2027-01-15"), date(2027, 1, 15))
        for bad in ("", "상시", "2027-13-01", None):
            self.assertIsNone(text.iso_date(bad))

    def test_identity_is_stable_across_releases(self):
        # Saved delivery records use these keys. A changed value would resend everything.
        self.assertEqual(text.identity("가상공사", "2027 체험형 인턴"), "2ec2c5a7226916c9fae3dc0f")
        self.assertEqual(text.identity("가상 공사", "2027체험형-인턴"), text.identity("가상공사", "2027 체험형 인턴"))

    def test_title_terms_skip_generic_words_and_numbers(self):
        self.assertEqual(text.title_terms("가상청", "2027 공공데이터 활용 공모전", {"공모전"}), ["가상청", "공공데이터", "활용"])

    def test_card_value_keeps_the_link_whole(self):
        tail = text.link("공고 보기", "https://ex.com/" + "a" * 200)
        value = text.card_value(["첫 줄", "가" * 600], tail)
        self.assertLessEqual(len(value), 450)
        self.assertTrue(value.startswith("첫 줄\n"))
        self.assertTrue(value.endswith(tail))

    def test_card_value_replaces_an_oversized_link(self):
        value = text.card_value(["본문"], text.link("공고 보기", "https://ex.com/" + "a" * 900))
        self.assertEqual(value, "본문\n링크는 첨부 PDF에 있습니다")
