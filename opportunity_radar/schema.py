"""JSON schema for the agent's answer. Every field is required so no check can be skipped silently."""
BUCKETS = ("eligible", "test_needed", "cert_needed", "not_yet", "excluded")
GRADUATION = ("재학생 가능", "졸업예정자", "졸업자", "무관", "불명")
ORG_TYPES = ("공공기관", "공기업", "민간", "외국계·해외", "기타")
STR = {"type": "string"}
STRS = {"type": "array", "items": STR}


def _object(properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


REQUIREMENTS = _object({
    "languages_required": STRS,
    "language_scores": STRS,
    "certifications_required": STRS,
    "majors_required": STRS,
    "graduation": {"type": "string", "enum": list(GRADUATION)},
    "experience_years": {"type": "integer"},
    "other": STRS,
})
POSTING = _object({
    "kind": {"type": "string", "enum": ["career", "activity"]},
    "title": STR,
    "organization": STR,
    "org_type": {"type": "string", "enum": list(ORG_TYPES)},
    "category": STR,
    "url": STR,
    "source_site": STR,
    "deadline": STR,
    "location": STR,
    "requirements": REQUIREMENTS,
    "bonus": STRS,
    "bucket": {"type": "string", "enum": list(BUCKETS)},
    "missing": STRS,
    "fit_reason": STR,
    "evidence_quote": STR,
})
OUTPUT = _object({"postings": {"type": "array", "items": POSTING}, "searched_sites": STRS})
