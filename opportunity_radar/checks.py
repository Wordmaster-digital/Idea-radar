"""Deterministic checks on the agent's postings: links, duplicates, deadlines, hard rules, ranking."""
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from common import links, state
from common.text import identity as text_identity, iso_date, title_terms
from . import profile as profiles
from .schema import BUCKETS, GROUPS, KINDS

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
TESTS = {"toeic": ("toeic", "토익"), "opic": ("opic", "오픽"), "toefl": ("toefl", "토플"), "teps": ("teps", "텝스")}
OPIC_LEVELS = ("nl", "nm", "nh", "il", "im1", "im2", "im3", "ih", "al")
GENERIC = {"모집", "공고", "모집공고", "안내", "참가자", "참여자", "신청", "선발", "대학생", "청년", "장학생", "장학금",
           "지원금", "지원사업", "서포터즈", "봉사단", "공모전", "대외활동"}
# Job Radar sends jobs and internships. The agent is told to skip them; this catches the ones it lets through.
JOB = re.compile(r"인턴|아르바이트|알바생|(신입|경력|신규|직원|공개|수시|정규직|계약직|기간제|근로자)[^\n]{0,8}(채용|공채)|채용 ?공고")
# A condition on one of these can only be judged when the profile has the matching value.
PERSONAL = {"income": ("income", "소득 조건"), "gpa": ("gpa", "성적 조건"), "residence": ("residence", "거주지 조건"),
            "age": ("birth_year", "나이 조건"), "school": ("school", "학교 조건")}


def identity(row):
    return text_identity(row["organization"], row["title"])


def label(row):
    return f"{row['organization']} · {row['title']}"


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
    deadline = iso_date(row["deadline"]) or today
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
    requirements, known = row["requirements"], profile.get("support") or {}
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
    opens = iso_date(row["opens"])
    if opens and opens > today:
        raise_to("not_yet", f"접수 시작 {opens.isoformat()}")
    if graduation_blocked(row, profile, today):
        raise_to("not_yet", f"졸업 조건 미충족 ({requirements['graduation']})")
    for score in requirements["language_scores"]:
        if not score_ok(score, profile, today):
            raise_to("prepare", "어학 점수: " + score + (" (응시하면 가능)" if obtainable_ok(score, profile) else ""))
    held = {_cert_key(c) for c in profile["certifications"]["held"]}
    planned = {_cert_key(c) for c in profile["certifications"]["planned"]}
    for cert in requirements["certifications_required"]:
        key = _cert_key(cert)
        if key not in held:
            raise_to("prepare", cert + (" (취득 예정)" if key in planned else ""))
    for field, (source, name) in PERSONAL.items():
        if requirements[field].strip() and not known.get(source):
            raise_to("check", f"{name}: {requirements[field].strip()}")
    return bucket, missing


def _sort_key(row):
    return row["link_status"] != "verified", row["deadline"] or "9999", KINDS.index(row["kind"])


def process(postings, profile, saved, today, *, verify=links.verify):
    dropped = {"duplicate": 0, "seen": 0, "expired": 0, "job": 0, "invalid_link": 0,
               "over_limit": max(0, len(postings) - MAX_POSTINGS)}
    unique = {}
    for row in postings[:MAX_POSTINGS]:
        key = identity(row)
        deadline = iso_date(row["deadline"])
        if key in unique:
            dropped["duplicate"] += 1
        elif state.is_seen(saved, key):
            dropped["seen"] += 1
        elif deadline and deadline < today:
            dropped["expired"] += 1
        elif JOB.search(row["title"]):
            dropped["job"] += 1
        else:
            unique[key] = {**row, "id": key}
    rows = list(unique.values())
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda r: verify(r["url"], title_terms(r["organization"], r["title"], GENERIC)), rows))
    groups = {group: {bucket: [] for bucket in BUCKETS} for group in GROUPS}
    for row, (status, reason, final_url) in zip(rows, results):
        if status == "invalid":
            dropped["invalid_link"] += 1
            continue
        bucket, missing = apply_rules(row, profile, today)
        group = next(name for name, kinds in GROUPS.items() if row["kind"] in kinds)
        groups[group][bucket].append({**row, "url": final_url or row["url"], "link_status": status,
                                      "link_reason": reason, "bucket": bucket, "missing": missing})
    for buckets in groups.values():
        for found in buckets.values():
            found.sort(key=_sort_key)
    return {"groups": groups, "dropped": dropped}


def rows_of(buckets):
    return [row for bucket in BUCKETS for row in buckets[bucket]]


def top_cards(buckets, limit=10):
    """Take turns between kinds, so many contests cannot push out the few volunteer or supporter posts."""
    queues = [[r for r in buckets["eligible"] if r["link_status"] == "verified" and r["kind"] == kind] for kind in KINDS]
    picked = []
    while len(picked) < limit and any(queues):
        for queue in queues:
            if queue and len(picked) < limit:
                picked.append(queue.pop(0))
    return sorted(picked, key=lambda r: KINDS.index(r["kind"]))


def remember_openings(saved, group, rows, today):
    """A post is sent once. Keep the ones not open yet, so the radar can say when applications start."""
    waiting = saved.setdefault("upcoming", {})
    for row in rows:
        opens = iso_date(row["opens"])
        if row["bucket"] == "not_yet" and opens and opens > today:
            waiting[row["id"]] = {"group": group, "label": label(row), "url": row["url"], "opens": opens.isoformat(),
                                  "deadline": row["deadline"]}


def opened(saved, group, today):
    """(id, post) of remembered posts whose applications have started and not ended."""
    return [(key, post) for key, post in sorted(saved.get("upcoming", {}).items(), key=lambda kv: kv[1]["opens"])
            if post["group"] == group and post["opens"] <= today.isoformat()
            and (not iso_date(post["deadline"]) or iso_date(post["deadline"]) >= today)]


def forget_openings(saved, group, today):
    saved["upcoming"] = {key: post for key, post in saved.get("upcoming", {}).items()
                         if post["group"] != group or post["opens"] > today.isoformat()}
