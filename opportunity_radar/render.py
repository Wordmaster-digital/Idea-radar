"""Discord messages and the PDF report text for the opportunity radar."""
from . import checks
from .schema import BUCKETS

LABELS = {"eligible": "✅ 지금 지원 가능", "test_needed": "🟡 시험만 보면 가능", "cert_needed": "🟠 자격 보완 필요",
          "not_yet": "⏸ 시기 미도래", "excluded": "❌ 제외"}
LIST_LIMIT = 6
COLOR = 0x2E7D32


def _cut(text, limit):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _deadline(row):
    return row["deadline"] or "상시·확인 필요"


def _link(row):
    return f"[{_cut(row['organization'] + ' · ' + row['title'], 80)}]({row['url']})"


def fit_content(lines, limit=1900):
    lines, trimmed = list(lines), False
    while len("\n".join(lines)) > limit - 40:
        index = max((i for i, line in enumerate(lines) if line.startswith("· ")), default=None)
        if index is None:
            return "\n".join(lines)[:limit]
        lines.pop(index)
        trimmed = True
    if trimmed:
        lines.append("· 나머지 목록은 첨부 PDF에 있습니다")
    return "\n".join(lines)


def _card_embed(cards):
    fields = []
    for index, row in enumerate(cards, 1):
        parts = [f"{row['category']} · 마감 {_deadline(row)} · {row['location'] or '지역 확인 필요'}",
                 "연결: " + _cut(row["fit_reason"], 160)]
        if row["bonus"]:
            parts.append("가산점: " + _cut(", ".join(row["bonus"]), 80))
        parts.append(f"[공고 보기]({row['url']})")
        fields.append({"name": _cut(f"{index}. {row['organization']} · {row['title']}", 100),
                       "value": _cut("\n".join(parts), 450) if len("\n".join(parts)) > 450 else "\n".join(parts)})
    return {"title": f"✅ 지금 지원 가능 TOP {len(cards)}", "color": COLOR, "fields": fields}


def career_message(results, today, degraded=None, leads=()):
    career = results["career"]
    lines = [f"🧭 기회 레이더 · 인턴·일경험·채용 · {today.isoformat()}",
             " · ".join(f"{LABELS[b].split()[0]} {len(career[b])}" for b in BUCKETS)]
    if degraded:
        lines.append("⚠ " + degraded)
    unverified = [r for r in career["eligible"] if r["link_status"] != "verified"]
    if unverified:
        lines.append(f"✅ 중 원문 확인 필요 {len(unverified)}건은 첨부 PDF에 있습니다")
    for bucket in ("test_needed", "cert_needed", "not_yet"):
        rows = career[bucket]
        if rows:
            lines += ["", f"**{LABELS[bucket]}**"]
            lines += [f"· {_link(r)} · 마감 {_deadline(r)} — {_cut(', '.join(r['missing']) or '조건 확인 필요', 120)}"
                      for r in rows[:LIST_LIMIT]]
            if len(rows) > LIST_LIMIT:
                lines.append(f"· 외 {len(rows) - LIST_LIMIT}건은 첨부 PDF에 있습니다")
    road = checks.roadmap(career)
    if road:
        lines += ["", "📈 자격 로드맵: " + " / ".join(f"{_cut(name, 30)} → +{count}건" for name, count in road)]
    lines.append(f"❌ 제외 {len(career['excluded'])}건 (필수 외국어·경력 등)")
    if leads:
        lines += ["", "**📰 오늘 수집한 모집 소식 (AI 판정 없음)**"]
        lines += [f"· [{_cut(lead['title'], 90)}]({lead['url']}) · {lead['outlet']}" for lead in list(leads)[:10]]
    cards = checks.top_cards(career)
    return fit_content(lines), ([_card_embed(cards)] if cards else [])


def activities_message(results, today):
    rows = results["activities"]
    lines = [f"🧭 기회 레이더 · 공모전·대외활동 · {today.isoformat()}", f"{len(rows)}건"]
    if not rows:
        lines.append("오늘 새로 찾은 공모전·대외활동이 없습니다.")
    lines += [f"· {_link(r)} · 마감 {_deadline(r)} — {_cut(r['fit_reason'], 100)}" for r in rows[:15]]
    return fit_content(lines)


def _requirements(row):
    r = row["requirements"]
    parts = [("필수 외국어", ", ".join(r["languages_required"])), ("어학 점수", ", ".join(r["language_scores"])),
             ("자격증", ", ".join(r["certifications_required"])), ("전공", ", ".join(r["majors_required"])),
             ("학력·졸업", r["graduation"]), ("경력", f"{r['experience_years']}년" if r["experience_years"] else ""),
             ("기타", ", ".join(r["other"]))]
    return " / ".join(f"{name}: {value}" for name, value in parts if value) or "원문 확인 필요"


def _section(row):
    lines = [f"### {row['organization']} · {row['title']}",
             f"- {row['category']} · 마감 {_deadline(row)} · {row['location'] or '지역 확인 필요'} · 출처 {row['source_site']}",
             f"- 원문: [{row['url']}]({row['url']})"]
    if row.get("link_status") != "verified":
        lines.append(f"- ⚠ 원문 확인 필요: {row.get('link_reason', '')}")
    lines += [f"- 연결: {row['fit_reason']}", f"- 지원 자격(원문): {row['evidence_quote'] or '발췌 없음'}",
              f"- 필수 조건: {_requirements(row)}"]
    if row["bonus"]:
        lines.append("- 가산점: " + ", ".join(row["bonus"]))
    if row["missing"]:
        lines.append("- 부족: " + ", ".join(row["missing"]))
    return lines


def markdown(results, today, usage, degraded=None, leads=()):
    career, dropped = results["career"], results["dropped"]
    lines = [f"# 기회 레이더 · {today.isoformat()}"]
    if degraded:
        lines.append("⚠ " + degraded)
    lines += ["## 요약", "- " + " · ".join(f"{LABELS[b]} {len(career[b])}건" for b in BUCKETS),
              f"- 공모전·대외활동 {len(results['activities'])}건",
              "- 제외: " + ", ".join(f"{k} {v}" for k, v in dropped.items()),
              "- 에이전트: " + " ".join(f"{k}={v}" for k, v in (usage or {}).items() if v is not None)]
    for bucket in BUCKETS:
        if career[bucket]:
            lines.append(f"## {LABELS[bucket]} ({len(career[bucket])})")
            for row in career[bucket]:
                lines += _section(row)
    if results["activities"]:
        lines.append(f"## 공모전·대외활동 ({len(results['activities'])})")
        for row in results["activities"]:
            lines += _section(row)
    if leads:
        lines.append("## 오늘 수집한 모집 소식")
        lines += [f"- [{lead['title']}]({lead['url']}) · {lead['outlet']}" for lead in leads]
    return "\n".join(lines)
