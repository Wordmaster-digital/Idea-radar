"""Discord messages and the PDF report text for the opportunity radar."""
from common.text import card_value, cut as _cut, fit_content, link
from . import checks
from .schema import BUCKETS, GROUPS

LABELS = {"eligible": "✅ 지금 신청 가능", "check": "🔎 조건 확인 필요", "prepare": "🟡 준비하면 가능",
          "not_yet": "⏸ 시기 미도래", "excluded": "❌ 제외"}
TITLES = {"support": "장학금·지원금", "activities": "서포터즈·프로젝트·봉사"}
KIND_NAMES = {"scholarship": "장학금", "subsidy": "지원금", "supporters": "서포터즈", "project": "프로젝트·공모전",
              "volunteer": "봉사", "program": "교육·멘토링"}
LIST_LIMIT = 6
COLORS = {"support": 0xF9A825, "activities": 0x2E7D32}


def _deadline(row):
    return row["deadline"] or "상시·확인 필요"


def _link(row):
    return link(_cut(row['organization'] + ' · ' + row['title'], 80), row['url'])


def _card_embed(cards, group):
    fields = []
    for index, row in enumerate(cards, 1):
        parts = [" · ".join(x for x in (_cut(row["benefit"], 80), f"마감 {_deadline(row)}", _cut(row["location"], 30)) if x),
                 "연결: " + _cut(row["fit_reason"], 160)]
        if row["bonus"]:
            parts.append("우대: " + _cut(", ".join(row["bonus"]), 80))
        fields.append({"name": _cut(f"{index}. [{KIND_NAMES[row['kind']]}] {row['organization']} · {row['title']}", 100),
                       "value": card_value(parts, link("공고 보기", row["url"]))})
    return {"title": f"✅ 지금 신청 가능 {len(cards)}건", "color": COLORS[group], "fields": fields}


def message(group, results, today, degraded=None, leads=(), opened=()):
    buckets, name = results["groups"][group], TITLES[group]
    lines = [f"🧭 기회 레이더 · {name} · {today.isoformat()}"]
    if degraded:
        lines.append("⚠ " + degraded)
    elif not checks.rows_of(buckets):
        lines.append(f"오늘 새로 찾은 {name} 공고가 없습니다.")
    else:
        lines.append(" · ".join(f"{LABELS[b]} {len(buckets[b])}" for b in BUCKETS if buckets[b]))
    if opened:
        lines += ["", "**🔔 접수가 시작됐어요**"]
        lines += [f"· {link(_cut(post['label'], 80), post['url'])} · 마감 {_deadline(post)}" for _, post in opened]
    cards = checks.top_cards(buckets)
    shown = {row["id"] for row in cards}
    sections = [("✅ 조건은 맞지만 링크를 확인하지 못함", [r for r in buckets["eligible"] if r["link_status"] != "verified"]),
                ("✅ 그 밖에 신청 가능", [r for r in buckets["eligible"] if r["link_status"] == "verified" and r["id"] not in shown])]
    sections += [(LABELS[bucket], buckets[bucket]) for bucket in ("check", "prepare", "not_yet")]
    for title, rows in sections:
        if rows:
            lines += ["", f"**{title}**"]
            lines += [f"· [{KIND_NAMES[r['kind']]}] {_link(r)} · 마감 {_deadline(r)} — "
                      f"{_cut(', '.join(r['missing']) or r['fit_reason'], 120)}" for r in rows[:LIST_LIMIT]]
            if len(rows) > LIST_LIMIT:
                lines.append(f"· 외 {len(rows) - LIST_LIMIT}건은 첨부 PDF에 있습니다")
    leads = [lead for lead in leads if lead["group"] == group]
    if leads:
        lines += ["", "**📰 오늘 수집한 모집 소식 (AI 판정 없음)**"]
        lines += [f"· {link(_cut(lead['title'], 90), lead['url'])} · {lead['outlet']}" for lead in leads[:10]]
    return fit_content(lines), ([_card_embed(cards, group)] if cards else [])


def _requirements(row):
    r = row["requirements"]
    parts = [("소득", r["income"]), ("성적", r["gpa"]), ("거주지", r["residence"]), ("나이", r["age"]), ("학교", r["school"]),
             ("학력·졸업", r["graduation"]), ("전공", ", ".join(r["majors_required"])),
             ("필수 외국어", ", ".join(r["languages_required"])), ("어학 점수", ", ".join(r["language_scores"])),
             ("자격증", ", ".join(r["certifications_required"])), ("기타", ", ".join(r["other"]))]
    return " / ".join(f"{name}: {value}" for name, value in parts if value) or "원문 확인 필요"


def _section(row):
    lines = [f"### [{KIND_NAMES[row['kind']]}] {row['organization']} · {row['title']}",
             f"- 혜택: {row['benefit'] or '원문 확인 필요'}",
             f"- 마감 {_deadline(row)} · {row['location'] or '지역 확인 필요'} · 출처 {row['source_site']}",
             f"- 원문: {link(row['url'], row['url'])}"]
    if row.get("link_status") != "verified":
        lines.append(f"- ⚠ 원문 확인 필요: {row.get('link_reason', '')}")
    lines += [f"- 연결: {row['fit_reason']}", f"- 신청 자격(원문): {row['evidence_quote'] or '발췌 없음'}",
              f"- 필수 조건: {_requirements(row)}"]
    if row["bonus"]:
        lines.append("- 우대: " + ", ".join(row["bonus"]))
    if row["missing"]:
        lines.append("- 확인·준비할 것: " + ", ".join(row["missing"]))
    return lines


def markdown(results, today, usage, degraded=None, leads=()):
    lines = [f"# 기회 레이더 · {today.isoformat()}"]
    if degraded:
        lines.append("⚠ " + degraded)
    lines.append("## 요약")
    for group in GROUPS:
        buckets = results["groups"][group]
        lines.append(f"- {TITLES[group]}: " + " · ".join(f"{LABELS[b]} {len(buckets[b])}건" for b in BUCKETS))
    lines += ["- 제외: " + ", ".join(f"{k} {v}" for k, v in results["dropped"].items()),
              "- 에이전트: " + " ".join(f"{k}={v}" for k, v in (usage or {}).items() if v is not None)]
    for group in GROUPS:
        for bucket in BUCKETS:
            rows = results["groups"][group][bucket]
            if rows:
                lines.append(f"## {TITLES[group]} · {LABELS[bucket]} ({len(rows)})")
                for row in rows:
                    lines += _section(row)
    if leads:
        lines.append("## 오늘 수집한 모집 소식")
        lines += [f"- {link(lead['title'], lead['url'])} · {lead['outlet']}" for lead in leads]
    return "\n".join(lines)
