"""Cheap, deterministic inputs for the agent: site list, Google News leads, recently sent titles."""
import json
from pathlib import Path

from common import links
from common.news import leads

JOB_SITES = [
    {"name": "잡알리오", "url": "https://job.alio.go.kr", "kind": "공공기관 채용"},
    {"name": "나라일터", "url": "https://www.gojobs.go.kr", "kind": "공공 채용"},
    {"name": "고용24", "url": "https://www.work24.go.kr", "kind": "채용·일경험"},
    {"name": "KOTRA", "url": "https://www.kotra.or.kr", "kind": "무역투자 공공기관"},
    {"name": "잡코리아", "url": "https://www.jobkorea.co.kr", "kind": "민간 채용"},
    {"name": "사람인", "url": "https://www.saramin.co.kr", "kind": "민간 채용"},
    {"name": "원티드", "url": "https://www.wanted.co.kr", "kind": "민간 채용"},
    {"name": "인크루트", "url": "https://www.incruit.com", "kind": "민간 채용"},
    {"name": "캠퍼스픽", "url": "https://www.campuspick.com", "kind": "대학생 인턴·대외활동"},
    {"name": "슈퍼루키", "url": "https://www.superookie.com", "kind": "신입·인턴"},
    {"name": "월드잡플러스", "url": "https://www.worldjob.or.kr", "kind": "해외 취업·인턴"},
    {"name": "링크드인", "url": "https://www.linkedin.com/jobs", "kind": "외국계·해외"},
]
NEWS_QUERIES = ["공공기관 체험형 인턴 모집", "공기업 청년인턴 채용", "무역 물류 인턴 모집",
                "대학생 공모전 모집", "대학생 대외활동 서포터즈 모집"]
LIMITS = {"max_postings": 40, "max_activities": 15}


def sites(path=Path(__file__).with_name("sources.json")):
    extra = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    rows, seen = [], set()
    for row in JOB_SITES + [{"name": r["name"], "url": r["url"], "kind": r.get("kind", "")} for r in extra]:
        if row["url"] not in seen:
            seen.add(row["url"])
            rows.append(row)
    return rows


def news(now, *, fetcher=links.get, queries=NEWS_QUERIES, days=7):
    return leads(now, queries, days=days, fetcher=fetcher)


def build(profile, saved, now, *, fetcher=links.get):
    return {"today": now.date().isoformat(), "profile": profile, "sites": sites(),
            "news_leads": news(now, fetcher=fetcher), "already_sent": list(saved.get("recent", []))[:200],
            "limits": dict(LIMITS)}
