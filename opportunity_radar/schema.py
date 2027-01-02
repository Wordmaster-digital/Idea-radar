"""JSON schema for the agent's answer. Every field is required so no check can be skipped silently."""
BUCKETS = ("eligible", "check", "prepare", "not_yet", "excluded")
# One Discord message per group. Internships and jobs are not a kind: Job Radar sends those.
GROUPS = {"support": ("scholarship", "subsidy"),
          "activities": ("supporters", "project", "volunteer", "program")}
KINDS = tuple(kind for kinds in GROUPS.values() for kind in kinds)
GRADUATION = ("재학생 가능", "졸업예정자", "졸업자", "무관", "불명")
STR = {"type": "string"}
STRS = {"type": "array", "items": STR}


def _object(properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


REQUIREMENTS = _object({
    "income": STR,
    "gpa": STR,
    "residence": STR,
    "age": STR,
    "school": STR,
    "graduation": {"type": "string", "enum": list(GRADUATION)},
    "majors_required": STRS,
    "languages_required": STRS,
    "language_scores": STRS,
    "certifications_required": STRS,
    "other": STRS,
})
POSTING = _object({
    "kind": {"type": "string", "enum": list(KINDS)},
    "title": STR,
    "organization": STR,
    "benefit": STR,
    "url": STR,
    "source_site": STR,
    "opens": STR,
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
