"""JSON schema for the agent's answer. Every field is required so no rule check can be skipped silently."""
TIERS = ("ready", "improve", "remix")
BUCKETS = TIERS + ("caution",)
CATEGORIES = ("공모전·경진대회", "해커톤·게임잼", "창업지원·IR", "대외활동", "전시·쇼케이스", "기타")
RULES = {
    "prior_award_banned": "기수상작 제한",
    "unpublished_required": "미발표작 조건",
    "duplicate_banned": "중복 응모 제한",
    "rights_transfer": "저작권 귀속",
    "team_allowed": "팀 참가 가능 여부",
    "region_limited": "지역 제한",
}
STR = {"type": "string"}
STRS = {"type": "array", "items": STR}
ANSWER = {"type": "string", "enum": ["yes", "no", "unknown"]}


def _object(properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


PLAN = _object({
    "tier": {"type": "string", "enum": list(TIERS)},
    "angle": STR,
    "reuse": STRS,
    "work": STRS,
    "effort_days": {"type": "integer"},
})
OPPORTUNITY = _object({
    "title": STR,
    "organizer": STR,
    "category": {"type": "string", "enum": list(CATEGORIES)},
    "url": STR,
    "source_site": STR,
    "deadline": STR,
    "prize": STR,
    "project_id": STR,
    "eligible": ANSWER,
    "eligibility_note": STR,
    "rules": _object({name: ANSWER for name in RULES}),
    "rule_quotes": STRS,
    "submission_format": STR,
    "plan": PLAN,
    "fit_reason": STR,
    "evidence_quote": STR,
})
OUTPUT = _object({"opportunities": {"type": "array", "items": OPPORTUNITY}, "searched_sites": STRS})
