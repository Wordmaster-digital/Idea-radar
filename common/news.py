"""Google News RSS leads. Headlines are hints for the agent, never postings by themselves."""
import html
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import timedelta, timezone
from email.utils import parsedate_to_datetime

from . import links

GNEWS = "https://news.google.com/rss/search?q={q}&hl=ko&gl=KR&ceid=KR:ko"
MAX_LEADS = 60


def leads(now, queries, *, days=7, fetcher=links.get):
    found = {}
    for query in queries:
        url = GNEWS.format(q=urllib.parse.quote(f"{query} when:{days}d"))
        try:
            root = ET.fromstring(fetcher(url)["body"].lstrip("\ufeff"))
        except Exception:
            print(f"[입력] 구글 뉴스 조회 실패: {query}", file=sys.stderr)
            continue
        for item in root.findall(".//item"):
            title = html.unescape(item.findtext("title") or "").strip()
            outlet = (item.findtext("source") or "").strip()
            if outlet and title.endswith(" - " + outlet):
                title = title[: -len(outlet) - 3].strip()
            try:
                published = parsedate_to_datetime(item.findtext("pubDate") or "")
            except (TypeError, ValueError):
                continue
            if published.tzinfo is None:
                published = published.replace(tzinfo=timezone.utc)
            if title and now - published <= timedelta(days=days):
                found.setdefault(title, {"title": title, "outlet": outlet, "url": (item.findtext("link") or "").strip(),
                                         "published": published.date().isoformat(), "query": query})
    return list(found.values())[:MAX_LEADS]
