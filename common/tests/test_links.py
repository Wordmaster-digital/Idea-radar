import unittest
import urllib.error
from unittest.mock import patch

from common import links

HTML = """<html><head><title>t</title><script>var x = 1</script></head><body>
<h1>2027 한국무역보험공사 체험형 청년인턴 모집</h1><p>지원 자격: 전공 무관, 영어 우수자 우대</p>
<a href="/apply">지원하기</a></body></html>"""


def fake_page(status, text=""):
    return {"ok": status == "ok", "status": status, "reason": status, "url": "https://ex.com/p", "text": text, "links": []}


class LinksTests(unittest.TestCase):
    def test_canonical_drops_tracking_only(self):
        self.assertEqual(links.canonical("HTTPS://Ex.com/a?id=1&utm_source=x#f"), "https://ex.com/a?id=1")

    def test_private_address_rejected(self):
        with patch("socket.getaddrinfo", return_value=[(0, 0, 0, "", ("10.0.0.1", 443))]):
            self.assertFalse(links.public_url("https://internal.example"))

    def test_page_extracts_visible_text_and_links(self):
        response = {"url": "https://ex.com/post", "body": HTML, "type": "text/html"}
        with patch.object(links, "public_url", return_value=True), patch.object(links, "get", return_value=response):
            result = links.page("https://ex.com/post", robots=False)
        self.assertEqual(result["status"], "ok")
        self.assertIn("체험형 청년인턴", result["text"])
        self.assertNotIn("var x", result["text"])
        self.assertEqual(result["links"][0]["url"], "https://ex.com/apply")

    def test_unresolvable_address_is_missing(self):
        with patch.object(links, "public_url", return_value=False):
            self.assertEqual(links.page("https://nope.invalid/x")["status"], "missing")

    def test_http_404_is_missing(self):
        error = urllib.error.HTTPError("https://ex.com/x", 404, "Not Found", {}, None)
        with patch.object(links, "public_url", return_value=True), patch.object(links, "get", side_effect=error):
            self.assertEqual(links.page("https://ex.com/x", robots=False)["status"], "missing")

    def test_verify_classifies_pages(self):
        text = "한국무역보험공사 체험형 청년인턴 모집 공고"
        with patch.object(links, "page", return_value=fake_page("ok", text)):
            self.assertEqual(links.verify("https://ex.com/p", ["한국무역보험공사", "청년인턴"])[0], "verified")
            self.assertEqual(links.verify("https://ex.com/p", ["대만", "해외영업"])[0], "invalid")
        with patch.object(links, "page", return_value=fake_page("blocked")):
            self.assertEqual(links.verify("https://ex.com/p", ["x"])[0], "unverified")
        with patch.object(links, "page", return_value=fake_page("missing")):
            self.assertEqual(links.verify("https://ex.com/p", ["x"])[0], "invalid")

    def test_mentions_needs_two_terms_when_available(self):
        self.assertTrue(links.mentions("가 나다 라마", ["나다", "라마"]))
        self.assertFalse(links.mentions("가 나다", ["나다", "라마"]))
        self.assertTrue(links.mentions("가 나다", ["나다"]))
