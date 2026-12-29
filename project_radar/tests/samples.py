"""Builders shared by the project radar tests. All values are fictional."""
import copy
from datetime import date

from project_radar import schema

TODAY = date(2027, 1, 4)


def project(id="app", name="가상 지도", owner="개인", consent="해당 없음", transfer="없음", awards=()):
    return {"id": id, "name": name, "summary": "요약", "fields": ["공공데이터"], "form": "웹앱", "stack": [],
            "assets": ["시제품"], "status": "완성",
            "history": [{"event": "대회", "result": "결과", "award": award, "date": "2026"} for award in awards],
            "rights": {"owner": owner, "team_consent": consent, "transfer": transfer, "notes": ""}}


def portfolio(*projects, regions=("세종",)):
    return {"version": 1, "applicant": {"status": "대학생", "youth": True, "regions": list(regions), "team_ok": True},
            "projects": list(projects) or [project()]}


def opportunity(title="데이터 활용 공모전", organizer="가상청", rules=None, plan=None, **changes):
    row = {"title": title, "organizer": organizer, "category": "공모전·경진대회", "url": "https://ex.com/a",
           "source_site": "씽굿", "deadline": "2027-02-10", "prize": "상금 100만 원", "project_id": "app",
           "eligible": "yes", "eligibility_note": "대학생 참가 가능",
           "rules": {**{name: "no" for name in schema.RULES}, "team_allowed": "yes", **(rules or {})},
           "rule_quotes": ["타 공모전 수상작은 제외한다"], "submission_format": "기획서 10쪽",
           "plan": {"tier": "improve", "angle": "시민 안전 관점", "reuse": ["시제품"], "work": ["기획서 작성"],
                    "effort_days": 5, **(plan or {})},
           "fit_reason": "공공데이터를 활용함", "evidence_quote": "접수 마감 2월 10일"}
    row.update(changes)
    return copy.deepcopy(row)


def verified(url, terms):
    return "verified", "확인됨", url
