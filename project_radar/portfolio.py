"""Read and validate the private project cards. Real cards live only in Secrets; errors never quote them."""
import json
import os
from pathlib import Path

EXAMPLE = Path(__file__).with_name("portfolio.example.json")
OWNERS = ("개인", "팀")
CONSENTS = ("해당 없음", "받음", "구두 동의", "필요")
TRANSFERS = ("없음", "있음", "확인 안 됨")
AWARDS = ("있음", "없음", "심사 중", "확인 안 됨")


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _strings(value, required=False):
    return isinstance(value, list) and all(map(_text, value)) and (bool(value) or not required)


def _history(value):
    return isinstance(value, list) and all(
        isinstance(row, dict) and all(isinstance(row.get(key), str) for key in ("event", "result", "date"))
        and row.get("award") in AWARDS for row in value)


def _project_checks(project):
    rights = project.get("rights") if isinstance(project.get("rights"), dict) else {}
    consent = rights.get("team_consent")
    return {
        **{key: _text(project.get(key)) for key in ("id", "name", "summary", "form", "status")},
        "fields": _strings(project.get("fields"), required=True),
        "stack": _strings(project.get("stack")),
        "assets": _strings(project.get("assets"), required=True),
        "history": _history(project.get("history")),
        "rights.owner": rights.get("owner") in OWNERS,
        # A team work must say where consent stands; "해당 없음" would hide the question.
        "rights.team_consent": consent in CONSENTS and not (rights.get("owner") == "팀" and consent == "해당 없음"),
        "rights.transfer": rights.get("transfer") in TRANSFERS,
        "rights.notes": isinstance(rights.get("notes"), str),
    }


def validate(data):
    if not isinstance(data, dict) or data.get("version") != 1:
        raise RuntimeError("프로젝트 카드 버전은 1이어야 합니다")
    applicant = data.get("applicant") if isinstance(data.get("applicant"), dict) else {}
    checks = {
        "applicant.status": _text(applicant.get("status")),
        "applicant.youth": "youth" in applicant and applicant["youth"] in (True, False, None),
        "applicant.regions": _strings(applicant.get("regions")),
        "applicant.team_ok": isinstance(applicant.get("team_ok"), bool),
    }
    projects = data.get("projects")
    if not isinstance(projects, list) or not projects or not all(isinstance(p, dict) for p in projects):
        checks["projects"] = False
    else:
        for number, project in enumerate(projects, 1):
            checks.update({f"projects[{number}].{name}": ok for name, ok in _project_checks(project).items()})
        ids = [str(project.get("id")) for project in projects]
        checks["projects.id 중복"] = len(set(ids)) == len(ids)
    problems = [name for name, ok in checks.items() if not ok]
    if problems:
        raise RuntimeError("프로젝트 카드 항목 오류: " + ", ".join(problems))


def load(path=None):
    text = os.environ.get("PROJECT_PORTFOLIO_JSON", "").strip()
    if not text and path:
        text = Path(path).read_text(encoding="utf-8-sig")
    if not text:
        raise RuntimeError("프로젝트 카드가 없습니다: Secrets에 PROJECT_PORTFOLIO_JSON을 등록해야 합니다")
    try:
        data = json.loads(text)
    except ValueError:
        raise RuntimeError("프로젝트 카드 JSON 형식이 올바르지 않습니다") from None
    validate(data)
    return data
