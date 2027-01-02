import unittest
from datetime import datetime, timedelta, timezone

from opportunity_radar import inputs

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 10, 9, 0, tzinfo=KST)
RSS = """<?xml version="1.0" encoding="UTF-8"?><rss><channel>
<item><title>가상공사 체험형 인턴 모집 - 가상일보</title><link>https://news.google.com/rss/articles/A</link>
<pubDate>Wed, 09 Dec 2026 01:00:00 GMT</pubDate><source url="https://ex.com">가상일보</source></item>
<item><title>오래된 기사 - 가상일보</title><link>https://news.google.com/rss/articles/B</link>
<pubDate>Sun, 01 Nov 2026 01:00:00 GMT</pubDate><source url="https://ex.com">가상일보</source></item>
</channel></rss>"""


def fetch_rss(url):
    return {"url": url, "body": RSS, "type": "application/xml"}


def boom(url):
    raise OSError("down")


class InputsTests(unittest.TestCase):
    def test_sites_cover_support_and_activities_but_not_jobs(self):
        rows = inputs.sites()
        names = [r["name"] for r in rows]
        for name in ("한국장학재단", "온통청년", "링커리어 대외활동", "1365 자원봉사포털"):
            self.assertIn(name, names)
        for name in ("잡알리오", "나라일터", "링커리어 인턴", "사람인"):
            self.assertNotIn(name, names)
        self.assertEqual(len({r["url"] for r in rows}), len(rows))

    def test_news_strips_outlet_filters_old_and_dedupes(self):
        leads = inputs.news(NOW, fetcher=fetch_rss, queries={"support": ["q1"], "activities": ["q2"]})
        self.assertEqual([(lead["title"], lead["group"]) for lead in leads], [("가상공사 체험형 인턴 모집", "support")])
        self.assertEqual(leads[0]["published"], "2026-12-09")

    def test_news_survives_fetch_failure(self):
        self.assertEqual(inputs.news(NOW, fetcher=boom, queries={"support": ["q"]}), [])

    def test_build_contains_everything_the_agent_needs(self):
        payload = inputs.build({"version": 2}, {"recent": ["가상공사 · 인턴"]}, NOW, fetcher=fetch_rss)
        self.assertEqual(payload["today"], "2026-12-10")
        self.assertEqual(payload["already_sent"], ["가상공사 · 인턴"])
        self.assertEqual(payload["limits"], {"max_postings": 40, "max_support": 15, "max_activities": 25})
        self.assertTrue(payload["sites"] and payload["news_leads"])
