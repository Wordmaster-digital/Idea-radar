import unittest
from datetime import datetime, timedelta, timezone

from project_radar import inputs

NOW = datetime(2027, 1, 4, 8, 17, tzinfo=timezone(timedelta(hours=9)))


class InputsTests(unittest.TestCase):
    def test_build_contains_everything_the_agent_needs(self):
        urls = []

        def fetch(url):
            urls.append(url)
            return {"body": "<rss><channel></channel></rss>"}
        payload = inputs.build({"version": 1}, {"recent": [f"주최 · 공모전 {n}" for n in range(300)]}, NOW, fetcher=fetch)
        self.assertEqual(set(payload), {"today", "portfolio", "sites", "news_leads", "already_sent", "limits"})
        self.assertEqual(payload["today"], "2027-01-04")
        self.assertEqual(len(payload["already_sent"]), 200)
        self.assertEqual(payload["limits"], {"max_opportunities": 12})
        self.assertEqual(len(urls), len(inputs.NEWS_QUERIES))
        self.assertTrue(all("when%3A14d" in url for url in urls))

    def test_sites_are_unique_https_addresses(self):
        urls = [site["url"] for site in inputs.SITES]
        self.assertEqual(len(set(urls)), len(urls))
        self.assertTrue(all(url.startswith("https://") for url in urls))
