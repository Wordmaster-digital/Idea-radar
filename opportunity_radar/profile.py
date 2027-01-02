"""Read and validate the private profile (version 2). Real values live only in Secrets."""
import json
import os
import re
from datetime import date
from pathlib import Path

EXAMPLE = Path(__file__).with_name("profile.example.json")
# Optional. Scholarships and subsidies depend on these; whatever is missing is reported as "확인 필요".
SUPPORT_TEXT = ("residence", "school", "gpa", "income", "availability")


def _strings(value, required=False):
    return isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value) and (bool(value) or not required)


def _rows(value, fields):
    return isinstance(value, list) and all(isinstance(r, dict) and all(isinstance(r.get(f), str) for f in fields) for r in value)


def validate(p):
    if not isinstance(p, dict) or p.get("version") != 2:
        raise RuntimeError("프로필 버전은 2여야 합니다")
    education, languages = p.get("education") or {}, p.get("languages") or {}
    certs, targets = p.get("certifications") or {}, p.get("targets") or {}
    checks = {
        "education.majors": _strings(education.get("majors"), required=True),
        "education.year": isinstance(education.get("year"), int),
        "education.graduation": bool(re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", str(education.get("graduation", "")))),
        "languages.usable": _strings(languages.get("usable"), required=True),
        "languages.scores": _rows(languages.get("scores"), ("test", "score", "date")),
        "languages.obtainable": _rows(languages.get("obtainable"), ("test", "level")),
        "certifications.held": _strings(certs.get("held")),
        "certifications.planned": _strings(certs.get("planned")),
        "skills": _strings(p.get("skills")),
        "experiences": _strings(p.get("experiences")),
        "exclude": _strings(p.get("exclude")),
        "targets.roles": _strings(targets.get("roles"), required=True),
        "targets.org_types": _strings(targets.get("org_types")),
        "targets.employment": _strings(targets.get("employment")),
        "targets.regions": _strings(targets.get("regions")),
    }
    support = p.get("support", {})
    checks["support"] = isinstance(support, dict)
    if checks["support"]:
        checks.update({f"support.{name}": isinstance(support[name], str) for name in SUPPORT_TEXT if name in support})
        if "birth_year" in support:
            checks["support.birth_year"] = type(support["birth_year"]) is int
        if "interests" in support:
            checks["support.interests"] = _strings(support["interests"])
    problems = [name for name, ok in checks.items() if not ok]
    if problems:
        raise RuntimeError("프로필 항목 오류: " + ", ".join(problems))


def load(path=None):
    text = os.environ.get("OPPORTUNITY_PROFILE_JSON", "").strip()
    if not text and path:
        text = Path(path).read_text(encoding="utf-8")
    if not text:
        raise RuntimeError("프로필이 없습니다: Secrets에 OPPORTUNITY_PROFILE_JSON을 등록해야 합니다")
    try:
        data = json.loads(text)
    except ValueError:
        raise RuntimeError("프로필 JSON 형식이 올바르지 않습니다") from None
    validate(data)
    return data


def graduation(p):
    year, month = map(int, p["education"]["graduation"].split("-"))
    return date(year, month, 1)
