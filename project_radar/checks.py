"""Deterministic checks on the agent's answer: removal, contest-rule cautions, order and reminders."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from common import links, state
from common.text import identity as text_identity, iso_date, title_terms
from .schema import BUCKETS, RULES

MAX_ROWS = 20
REMIND_DAYS = 7
GENERIC = {"공모전", "경진대회", "대회", "모집", "공고", "안내", "참가자", "참가자모집", "대학생", "아이디어", "해커톤"}


def _key(project_id, row):
    return text_identity(project_id, row["organizer"], row["title"])


def identity(row):
    return _key(row["project_id"], row)


def label(row):
    return f"{row['organizer']} · {row['title']}"


def _cautions(row, project, applicant):
    rules, rights = row["rules"], project["rights"]
    new_work = row["plan"]["tier"] == "remix"
    awards = {entry["award"] for entry in project["history"]}
    found = []
    if row["eligible"] == "unknown":
        found.append("응모 자격을 확인하지 못했습니다" + (f": {row['eligibility_note']}" if row["eligibility_note"] else ""))
    if rules["prior_award_banned"] == "yes" and awards & {"있음", "확인 안 됨"}:
        found.append("기수상작을 받지 않는 공모전입니다. " + ("이 프로젝트에 수상 이력이 있습니다" if "있음" in awards
                                             else "이 프로젝트의 수상 여부를 먼저 확인해야 합니다"))
    if rules["unpublished_required"] == "yes" and project["history"] and not new_work:
        found.append("미발표작만 받습니다. 이 프로젝트는 다른 대회에 낸 적이 있습니다")
    if rules["duplicate_banned"] == "yes" and awards & {"심사 중", "확인 안 됨"}:
        found.append("중복 응모를 막습니다. 다른 대회의 심사가 끝났는지 확인해야 합니다")
    if rules["rights_transfer"] == "yes":
        found.append("저작권이나 독점 사용권이 주최 측에 넘어갑니다. 이후 같은 작품을 쓰지 못할 수 있습니다")
    if rights["transfer"] != "없음" and not new_work:
        found.append("이 작품의 저작권 이용 허락 상태를 먼저 확인해야 합니다" if rights["transfer"] == "확인 안 됨"
                     else "이 작품은 이미 다른 곳에 저작권 이용 허락을 했습니다")
    if rights["owner"] == "팀" and rights["team_consent"] == "필요":
        found.append("팀 작품이라 팀원 동의가 필요합니다")
    if rights["owner"] == "팀" and rules["team_allowed"] == "no":
        found.append("개인만 참가할 수 있는데 이 프로젝트는 팀 작품입니다")
    if rules["region_limited"] == "yes" and not applicant["regions"]:
        found.append("지역 제한이 있습니다. 카드에 지역이 없어 판단하지 못했습니다")
    return found


def _notes(row, project):
    rights, found = project["rights"], []
    if rights["owner"] == "팀" and rights["team_consent"] == "구두 동의":
        found.append("팀 동의가 구두로만 되어 있습니다. 제출 전에 팀원 서면 동의를 받는 것이 안전합니다")
    if rights["transfer"] != "없음" and row["plan"]["tier"] == "remix":
        found.append("새 작품이라도 원작의 이용 허락 범위를 확인해야 합니다")
    unread = [name for rule, name in RULES.items() if row["rules"][rule] == "unknown"]
    if len(unread) == len(RULES):
        found.append("규정을 읽지 못했습니다. 첨부 요강을 직접 확인해야 합니다")
    elif unread:
        found.append("요강에서 확인하지 못한 규정: " + ", ".join(unread))
    return found


def process(rows, portfolio, saved, today, *, verify=links.verify):
    projects = {project["id"]: project for project in portfolio["projects"]}
    dropped = {"over_limit": max(0, len(rows) - MAX_ROWS), "duplicate": 0, "seen": 0, "expired": 0,
               "invalid_link": 0, "ineligible": 0, "unknown_project": 0}
    unique = {}
    for row in rows[:MAX_ROWS]:
        key, deadline = identity(row), iso_date(row["deadline"])
        if row["project_id"] not in projects:
            dropped["unknown_project"] += 1
        elif key in unique:
            dropped["duplicate"] += 1
        elif state.is_seen(saved, key):
            dropped["seen"] += 1
        elif deadline and deadline < today:
            dropped["expired"] += 1
        elif row["eligible"] == "no":
            dropped["ineligible"] += 1
        else:
            unique[key] = {**row, "id": key, "deadline": deadline.isoformat() if deadline else ""}
    kept = list(unique.values())
    with ThreadPoolExecutor(max_workers=5) as pool:
        checked = list(pool.map(lambda r: verify(r["url"], title_terms(r["organizer"], r["title"], GENERIC)), kept))
    buckets = {bucket: [] for bucket in BUCKETS}
    for row, (status, reason, final_url) in zip(kept, checked):
        if status == "invalid":
            dropped["invalid_link"] += 1
            continue
        project = projects[row["project_id"]]
        cautions = _cautions(row, project, portfolio["applicant"])
        buckets["caution" if cautions else row["plan"]["tier"]].append({
            **row, "url": final_url or row["url"], "project_name": project["name"], "link_status": status,
            "link_reason": reason, "cautions": cautions, "notes": _notes(row, project)})
    for items in buckets.values():
        items.sort(key=lambda r: r["deadline"] or "9999")
    return {"buckets": buckets, "dropped": dropped}


def watch(saved, rows):
    """Remember deadlines for one reminder. bot-state is public, so the project is never written there."""
    entries = saved.setdefault("watch", {})
    for row in rows:
        if row["deadline"]:
            entries[row["id"]] = {"organizer": row["organizer"], "title": row["title"], "url": row["url"],
                                  "deadline": row["deadline"], "reminded": False}


def due(saved, portfolio, today):
    rows = []
    for key, entry in saved.get("watch", {}).items():
        deadline = iso_date(entry["deadline"])
        if entry["reminded"] or not deadline or not today <= deadline <= today + timedelta(days=REMIND_DAYS):
            continue
        name = next((p["name"] for p in portfolio["projects"] if _key(p["id"], entry) == key), "")
        rows.append({**entry, "id": key, "project_name": name})
    return sorted(rows, key=lambda r: r["deadline"])


def mark_reminded(saved, rows):
    for row in rows:
        saved["watch"][row["id"]]["reminded"] = True


def prune(saved, today):
    saved["watch"] = {key: entry for key, entry in saved.get("watch", {}).items()
                      if (iso_date(entry["deadline"]) or today) >= today}
