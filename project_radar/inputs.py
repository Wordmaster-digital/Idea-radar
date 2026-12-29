"""Cheap, deterministic inputs for the agent: contest sites, Google News leads, recently sent titles."""
from common import links
from common.news import leads

SITES = [
    {"name": "씽굿", "url": "https://www.thinkcontest.com", "kind": "공모전 모음"},
    {"name": "위비티", "url": "https://www.wevity.com", "kind": "공모전 모음"},
    {"name": "링커리어", "url": "https://linkareer.com/list/contest", "kind": "공모전·대외활동 모음"},
    {"name": "캠퍼스픽", "url": "https://www.campuspick.com/contest", "kind": "대학생 공모전 모음"},
    {"name": "올콘", "url": "https://www.all-con.co.kr", "kind": "공모전 모음"},
    {"name": "콘테스트코리아", "url": "https://www.contestkorea.com", "kind": "공모전 모음"},
    {"name": "K-스타트업", "url": "https://www.k-startup.go.kr", "kind": "창업지원·경진대회"},
    {"name": "기업마당", "url": "https://www.bizinfo.go.kr", "kind": "소상공인·중소기업 지원사업"},
    {"name": "공공데이터포털", "url": "https://www.data.go.kr", "kind": "공공데이터 활용 공모전"},
    {"name": "서울 열린데이터광장", "url": "https://data.seoul.go.kr", "kind": "서울 데이터 활용 공모전"},
    {"name": "데이콘", "url": "https://dacon.io/competitions", "kind": "데이터·AI 경진대회"},
    {"name": "한국콘텐츠진흥원", "url": "https://www.kocca.kr", "kind": "게임·콘텐츠 지원"},
    {"name": "BIC 페스티벌", "url": "https://bicfest.org", "kind": "인디게임 전시"},
    {"name": "인디크래프트", "url": "https://indiecraft.or.kr", "kind": "인디게임 공모·전시"},
    {"name": "한국디자인진흥원", "url": "https://www.kidp.or.kr", "kind": "디자인 공모전"},
]
NEWS_QUERIES = ["공모전 대학생", "창업경진대회 모집", "공공데이터 활용 공모전", "게임 공모전", "AI 디자인 공모전",
                "해커톤 참가자 모집"]
NEWS_DAYS = 14
LIMITS = {"max_opportunities": 12}


def build(portfolio, saved, now, *, fetcher=links.get):
    return {"today": now.date().isoformat(), "portfolio": portfolio, "sites": SITES,
            "news_leads": leads(now, NEWS_QUERIES, days=NEWS_DAYS, fetcher=fetcher),
            "already_sent": list(saved.get("recent", []))[:200], "limits": dict(LIMITS)}
