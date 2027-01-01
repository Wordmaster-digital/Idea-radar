"""One Discord message and the PDF report text for the project radar."""
from common.text import card_value, cut, fit_content, iso_date, link
from .schema import BUCKETS

LABELS = {"ready": "🟢 바로 제출", "improve": "🟡 보완 후 제출", "remix": "🔵 자산 재활용", "caution": "⚠ 규정 확인"}
DROPPED = {"over_limit": "개수 초과", "duplicate": "중복", "seen": "이미 보냄", "expired": "마감 지남",
           "invalid_link": "링크 오류", "ineligible": "자격 미달", "unknown_project": "프로젝트 불명"}
CARD_LIMIT = 8
LIST_LIMIT = 6
EMBED_LIMIT = 5800
COLOR = 0x3F51B5


def _day(row):
    deadline = iso_date(row["deadline"])
    return f"~{deadline:%m/%d}" if deadline else "마감 확인 필요"


def _project(row):
    return f"[{cut(row['project_name'], 20)}] " if row["project_name"] else ""


def _line(row, detail=""):
    made = f"· {_project(row)}{link(cut(row['title'], 70), row['url'])} · {_day(row)}"
    return made + (f" — {cut(detail, 110)}" if detail else "")


def _section(title, rows, detail):
    if not rows:
        return []
    lines = ["", f"**{title}**"] + [_line(row, detail(row)) for row in rows[:LIST_LIMIT]]
    if len(rows) > LIST_LIMIT:
        lines.append(f"· 외 {len(rows) - LIST_LIMIT}건은 첨부 PDF에 있습니다")
    return lines


def _embeds(cards):
    fields, size = [], 0
    for row in cards[:CARD_LIMIT]:
        plan = row["plan"]
        parts = ["재활용: " + cut(", ".join(plan["reuse"]) or plan["angle"], 100)]
        if plan["work"]:
            parts.append(f"보완(약 {plan['effort_days']}일): " + cut(" / ".join(plan["work"]), 150))
        if row["submission_format"]:
            parts.append("제출: " + cut(row["submission_format"], 80))
        field = {"name": f"{LABELS[plan['tier']].split()[0]} {_project(row)}{cut(row['title'], 60)} · {_day(row)}",
                 "value": card_value(parts, link("공고 보기", row["url"]))}
        size += len(field["name"]) + len(field["value"])
        if size > EMBED_LIMIT:
            break
        fields.append(field)
    return [{"title": "이번 주 추천", "color": COLOR, "fields": fields}] if fields else []


def _removed(results):
    return ", ".join(f"{DROPPED[key]} {count}" for key, count in results["dropped"].items() if count)


def message(results, reminders, today, degraded=None, leads=()):
    buckets = results["buckets"]
    submit = buckets["ready"] + buckets["improve"]
    cards = [row for row in submit if row["link_status"] == "verified"]
    embeds = _embeds(cards)
    shown = len(embeds[0]["fields"]) if embeds else 0
    lines = [f"🧩 프로젝트 레이더 · {today.month}월 {today.day}일({'월화수목금토일'[today.weekday()]})"]
    if degraded:
        lines.append("⚠ " + degraded)
    elif any(buckets.values()):
        lines.append(" · ".join(f"{LABELS[bucket]} {len(buckets[bucket])}" for bucket in BUCKETS))
    elif _removed(results):
        lines.append(f"찾은 후보 {sum(results['dropped'].values())}건을 모두 제외했습니다 ({_removed(results)}).")
    else:
        lines.append("이번 주에 새로 찾은 공모전이 없습니다.")
    lines += _section("⏰ 마감 임박 (이전 추천)", reminders, lambda row: "")
    lines += _section("원문 확인 필요 (바로 제출·보완 후 제출)",
                      [row for row in submit if row["link_status"] != "verified"],
                      lambda row: row["link_reason"])
    lines += _section(LABELS["remix"], buckets["remix"], lambda row: row["plan"]["angle"])
    lines += _section(LABELS["caution"], buckets["caution"], lambda row: row["cautions"][0])
    if len(cards) > shown:
        lines += ["", f"· 추천 카드 외 {len(cards) - shown}건은 첨부 PDF에 있습니다"]
    if leads:
        lines += ["", "**📰 최근 모집 소식 (AI 판정 없음)**"]
        lines += [f"· {link(cut(lead['title'], 90), lead['url'])} · {lead['outlet']}" for lead in list(leads)[:10]]
    return fit_content(lines), embeds


def _details(row):
    plan = row["plan"]
    facts = [row["category"], _day(row), row["prize"], "출처 " + row["source_site"]]
    lines = [f"### {_project(row)}{row['organizer']} · {row['title']}", "- " + " · ".join(filter(None, facts)),
             f"- 원문: {link(row['url'], row['url'])}"]
    if row["link_status"] != "verified":
        lines.append(f"- 주의: 원문 확인 필요, {row['link_reason']}")
    lines += [f"- 주의: {text}" for text in row["cautions"]] + [f"- 참고: {text}" for text in row["notes"]]
    work = " ".join(f"{number}) {task}" for number, task in enumerate(plan["work"], 1))
    named = [("활용 방향", plan["angle"]), ("재활용 자산", ", ".join(plan["reuse"])),
             (f"보완 작업(약 {plan['effort_days']}일)", work), ("제출 형식", row["submission_format"]),
             ("연결", row["fit_reason"]), ("응모 자격", row["eligibility_note"]),
             ("규정 원문", " / ".join(f"“{quote}”" for quote in row["rule_quotes"])),
             ("공고 원문", f"“{row['evidence_quote']}”" if row["evidence_quote"] else "")]
    return lines + [f"- {name}: {value}" for name, value in named if value]


def markdown(results, reminders, today, usage, searched=(), degraded=None, leads=()):
    buckets = results["buckets"]
    names = {bucket: label.split(" ", 1)[1] for bucket, label in LABELS.items()}  # The PDF font has no emoji.
    lines = [f"# 프로젝트 레이더 · {today.isoformat()}"]
    if degraded:
        lines.append("주의: " + degraded)
    lines += ["## 요약", "- " + " · ".join(f"{names[bucket]} {len(buckets[bucket])}건" for bucket in BUCKETS)]
    removed = _removed(results)
    if removed:
        lines.append("- 뺀 항목: " + removed)
    if searched:
        lines.append("- 조사한 사이트: " + ", ".join(searched))
    if usage:
        lines.append("- 에이전트: " + " ".join(f"{key}={value}" for key, value in usage.items() if value is not None))
    if reminders:
        lines += ["## 마감 임박 (이전 추천)"] + ["- " + _line(row)[2:] for row in reminders]
    for bucket in BUCKETS:
        if buckets[bucket]:
            lines.append(f"## {names[bucket]} ({len(buckets[bucket])})")
            for row in buckets[bucket]:
                lines += _details(row)
    if leads:
        lines.append("## 최근 모집 소식 (AI 판정 없음)")
        lines += [f"- {link(lead['title'], lead['url'])} · {lead['outlet']}" for lead in leads]
    return "\n".join(lines)
