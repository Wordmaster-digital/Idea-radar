"""Cheap, deterministic inputs for the agent: site list, Google News leads, recently sent titles."""
import json
from pathlib import Path

from common import links
from common.news import leads

NEWS_QUERIES = {
    "support": ["대학생 장학생 모집", "대학생 장학금 신청", "청년 지원금 신청", "청년 지원사업 참여자 모집"],
    "activities": ["대학생 서포터즈 모집", "대학생 기자단 모집", "대학생 공모전 모집", "대학생 대외활동 프로젝트 모집",
                   "대학생 봉사단 모집"],
}
LEADS_PER_QUERY = 7
LIMITS = {"max_postings": 40, "max_support": 15, "max_activities": 25}


def sites(path=Path(__file__).with_name("sources.json")):
    return json.loads(path.read_text(encoding="utf-8"))


def news(now, *, fetcher=links.get, queries=NEWS_QUERIES, days=7):
    """Each query gets its own share, so one busy topic cannot crowd out the others."""
    found = {}
    for group, words in queries.items():
        for word in words:
            for lead in leads(now, [word], days=days, fetcher=fetcher)[:LEADS_PER_QUERY]:
                found.setdefault(lead["title"], {**lead, "group": group})
    return list(found.values())


def build(profile, saved, now, *, fetcher=links.get):
    return {"today": now.date().isoformat(), "profile": profile, "sites": sites(),
            "news_leads": news(now, fetcher=fetcher), "already_sent": list(saved.get("recent", []))[:200],
            "limits": dict(LIMITS)}
