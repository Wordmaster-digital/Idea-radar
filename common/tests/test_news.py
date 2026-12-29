import contextlib
import io
import unittest
from datetime import datetime, timedelta, timezone

from common import news

NOW = datetime(2026, 12, 30, 9, 0, tzinfo=timezone(timedelta(hours=9)))


def rss(count, day="Tue, 29 Dec 2026 01:00:00 GMT"):
    items = "".join(f"<item><title>가상 공모전 {i} - 가상일보</title><link>https://news.google.com/{i}</link>"
                    f"<pubDate>{day}</pubDate><source>가상일보</source></item>" for i in range(count))
    return {"body": f"\ufeff<rss><channel>{items}</channel></rss>"}


class NewsTests(unittest.TestCase):
    def test_reads_leads_and_puts_the_day_window_in_the_query(self):
        urls = []
        leads = news.leads(NOW, ["게임 공모전"], days=14, fetcher=lambda url: urls.append(url) or rss(1))
        self.assertIn("when%3A14d", urls[0])
        self.assertEqual(leads, [{"title": "가상 공모전 0", "outlet": "가상일보", "url": "https://news.google.com/0",
                                  "published": "2026-12-29", "query": "게임 공모전"}])

    def test_drops_items_older_than_the_window(self):
        old = "Tue, 01 Dec 2026 01:00:00 GMT"
        self.assertEqual(news.leads(NOW, ["q"], days=14, fetcher=lambda url: rss(1, old)), [])

    def test_caps_leads_and_survives_failures(self):
        self.assertEqual(len(news.leads(NOW, ["q"], fetcher=lambda url: rss(90))), 60)

        def boom(url):
            raise OSError("down")
        with contextlib.redirect_stderr(io.StringIO()) as log:
            self.assertEqual(news.leads(NOW, ["q"], fetcher=boom), [])
        self.assertIn("구글 뉴스 조회 실패", log.getvalue())
