"""Deterministic checks on the agent's postings: links, duplicates, deadlines, hard rules, ranking."""
import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from common import links, state
from . import profile as profiles
from .schema import BUCKETS

RANK = {bucket: index for index, bucket in enumerate(BUCKETS)}
MAX_POSTINGS = 40
FOREIGN = ("중국어", "일본어", "베트남어", "스페인어", "독일어", "프랑스어", "러시아어", "아랍어", "태국어",
           "인도네시아어", "포르투갈어", "이탈리아어", "말레이어", "힌디어", "몽골어", "튀르키예어", "터키어")
# "중국어(번체) 필수" matches; "중국어 능통자 우대" does not. A comma ends the clause.
FOREIGN_REQUIRED = re.compile("(" + "|".join(FOREIGN) + r")[^\n.,]{0,15}?(필수|능통자|원어민)(?![^\n.,]{0,6}우대)")
# "국어" is not an alias: it would match inside "중국어".
LANGUAGE_ALIASES = (("영어", "english", "영문"), ("한국어", "korean"))
CERT_ALIASES = {
    "컴퓨터활용능력1급": ("컴활1급", "컴퓨터활용능력1급"),
    "컴퓨터활용능력2급": ("컴활2급", "컴퓨터활용능력2급"),
    "한국사능력검정1급": ("한국사1급", "한국사능력검정1급", "한국사능력검정시험1급"),
    "adsp": ("adsp", "데이터분석준전문가"),
    "sqld": ("sqld", "sql개발자"),
}
CERT_NAMES = {"컴퓨터활용능력1급": "컴퓨터활용능력 1급", "컴퓨터활용능력2급": "컴퓨터활용능력 2급",
              "한국사능력검정1급": "한국사능력검정 1급", "adsp": "ADsP", "sqld": "SQLD"}
TESTS = {"toeic": ("toeic", "토익"), "opic": ("opic", "오픽"), "toefl": ("toefl", "토플"), "teps": ("teps", "텝스")}
TEST_NAMES = {"toeic": "TOEIC 점수", "opic": "OPIc 등급", "toefl": "TOEFL 점수", "teps": "TEPS 점수"}
OPIC_LEVELS = ("nl", "nm", "nh", "il", "im1", "im2", "im3", "ih", "al")
ORG_PRIORITY = {"공공기관": 0, "공기업": 0, "민간": 1, "외국계·해외": 1, "기타": 2}
GENERIC = {"모집", "공고", "채용", "인턴", "인턴십", "체험형", "채용형", "청년", "신입", "모집공고", "안내", "참가자"}


def identity(row):
    key = links.norm(row["organization"]) + "|" + links.norm(row["title"])
    return hashlib.sha256(key.encode()).hexdigest()[:24]


def label(row):
    return f"{row['organization']} · {row['title']}"


def _date(text):
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def _usable(profile):
    keys = {links.norm(lang) for lang in profile["languages"]["usable"]}
    for group in LANGUAGE_ALIASES:
        normalized = {links.norm(alias) for alias in group}
        if keys & normalized:
            keys |= normalized
    return keys


def foreign_required(row, profile):
    usable = _usable(profile)
    found = [lang for lang in row["requirements"]["languages_required"]
             if not any(key and key in links.norm(lang) for key in usable)]
    for match in FOREIGN_REQUIRED.finditer(row["evidence_quote"] + " " + row["title"]):
        if links.norm(match[1]) not in usable and match[1] not in found:
            found.append(match[1])
    return found


def graduation_blocked(row, profile, today):
    kind = row["requirements"]["graduation"]
    graduation = profiles.graduation(profile)
    deadline = _date(row["deadline"]) or today
    if kind == "졸업자":
        return graduation > deadline
    if kind == "졸업예정자":
        return graduation > deadline + timedelta(days=210)
    return False


def _test_of(text):
    key = links.norm(text)
    return next((name for name, aliases in TESTS.items() if any(alias in key for alias in aliases)), None)


def _level(test, text):
    key = links.norm(text)
    if test == "opic":
        return next((OPIC_LEVELS.index(level) for level in reversed(OPIC_LEVELS) if level in key), None)
    match = re.search(r"\d{2,3}", text)
    return int(match.group()) if match else None


def _fresh(month, today):
    try:
        year, number = map(int, month.split("-")[:2])
    except ValueError:
        return False
    return (today.year - year) * 12 + (today.month - number) <= 24


def score_ok(requirement, profile, today):
    test = _test_of(requirement)
    need = _level(test, requirement) if test else None
    if need is None:
        return False
    return any(_test_of(s["test"]) == test and _fresh(s["date"], today)
               and (_level(test, s["score"]) or -1) >= need for s in profile["languages"]["scores"])


def obtainable_ok(requirement, profile):
    test = _test_of(requirement)
    need = _level(test, requirement) if test else None
    for row in profile["languages"]["obtainable"]:
        if _test_of(row["test"]) == test:
            have = _level(test, row["level"])
            return need is None or (have is not None and have >= need)
    return False


def _cert_key(name):
    key = links.norm(name)
    return next((canon for canon, aliases in CERT_ALIASES.items() if any(links.norm(a) in key for a in aliases)), key)


def apply_rules(row, profile, today):
    requirements = row["requirements"]
    bucket = row["bucket"] if row["bucket"] in RANK else "excluded"
    missing = list(row["missing"])

    def raise_to(level, note):
        nonlocal bucket
        if RANK[level] > RANK[bucket]:
            bucket = level
        if note not in missing:
            missing.append(note)

    languages = foreign_required(row, profile)
    if languages:
        raise_to("excluded", "필수 외국어: " + ", ".join(languages))
    if requirements["experience_years"] > 0:
        raise_to("excluded", f"경력 {requirements['experience_years']}년 이상 필수")
    if graduation_blocked(row, profile, today):
        raise_to("not_yet", f"졸업 조건 미충족 ({requirements['graduation']})")
    for score in requirements["language_scores"]:
        if not score_ok(score, profile, today):
            raise_to("test_needed" if obtainable_ok(score, profile) else "cert_needed", "어학 점수: " + score)
    held = {_cert_key(c) for c in profile["certifications"]["held"]}
    planned = {_cert_key(c) for c in profile["certifications"]["planned"]}
    for cert in requirements["certifications_required"]:
        key = _cert_key(cert)
        if key not in held:
            raise_to("cert_needed", cert + (" (취득 예정)" if key in planned else ""))
    return bucket, missing


def _terms(row):
    words = [w for w in re.split(r"[\s·,/()\[\]]+", row["title"])
             if len(links.norm(w)) >= 2 and links.norm(w) not in GENERIC and not w.isdigit()]
    return [row["organization"]] + words[:4]


def _sort_key(row):
    return (row["link_status"] != "verified", ORG_PRIORITY.get(row["org_type"], 2), row["deadline"] or "9999")


def process(postings, profile, saved, today, *, verify=links.verify):
    dropped = {"duplicate": 0, "seen": 0, "expired": 0, "invalid_link": 0,
               "over_limit": max(0, len(postings) - MAX_POSTINGS)}
    unique = {}
    for row in postings[:MAX_POSTINGS]:
        key = identity(row)
        deadline = _date(row["deadline"])
        if key in unique:
            dropped["duplicate"] += 1
        elif state.is_seen(saved, key):
            dropped["seen"] += 1
        elif deadline and deadline < today:
            dropped["expired"] += 1
        else:
            unique[key] = {**row, "id": key}
    rows = list(unique.values())
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda r: verify(r["url"], _terms(r)), rows))
    kept = []
    for row, (status, reason, final_url) in zip(rows, results):
        if status == "invalid":
            dropped["invalid_link"] += 1
        else:
            kept.append({**row, "url": final_url or row["url"], "link_status": status, "link_reason": reason})
    career, activities = {bucket: [] for bucket in BUCKETS}, []
    for row in kept:
        if row["kind"] == "activity":
            activities.append(row)
            continue
        bucket, missing = apply_rules(row, profile, today)
        career[bucket].append({**row, "bucket": bucket, "missing": missing})
    career["eligible"].sort(key=_sort_key)
    for bucket in BUCKETS[1:]:
        career[bucket].sort(key=lambda r: r["deadline"] or "9999")
    activities.sort(key=lambda r: r["deadline"] or "9999")
    return {"career": career, "activities": activities, "dropped": dropped,
            "processed": [r["id"] for r in kept], "labels": [label(r) for r in kept]}


def top_cards(career, limit=10):
    return [row for row in career["eligible"] if row["link_status"] == "verified"][:limit]


def _roadmap_name(item):
    test = _test_of(item)
    if test:
        return TEST_NAMES[test]
    key = _cert_key(item.replace("(취득 예정)", ""))
    return CERT_NAMES.get(key, item.replace(" (취득 예정)", "").strip())


def roadmap(career, limit=3):
    counts = {}
    for bucket in ("test_needed", "cert_needed"):
        for row in career[bucket]:
            for name in {_roadmap_name(item) for item in row["missing"]}:
                counts[name] = counts.get(name, 0) + 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]
