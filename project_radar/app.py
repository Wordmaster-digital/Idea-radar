"""Project radar: project cards → Claude agent → contest-rule checks → one Discord message and PDF → state."""
import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from common import agent, discord, links, report, state
from common.text import iso_date
from . import checks, inputs, portfolio, render, schema

KST = timezone(timedelta(hours=9))
PROMPT = Path(__file__).with_name("prompt.md")
GROUP = "weekly"
TTL_DAYS = 120
MAX_TURNS = 120
MIN_TURNS = 15  # Real research takes 50 steps or more; runs that gave up early took 4 to 7.
TIMEOUT = 1500
USERNAME = "프로젝트 레이더"


def parse_args(argv):
    parser = argparse.ArgumentParser(description=USERNAME)
    parser.add_argument("--dry-run", action="store_true", help="발송하지 않고 미리보기만 출력 (기록 변경 없음)")
    parser.add_argument("--force", action="store_true", help="이번 주에 이미 보냈어도 다시 보냄")
    parser.add_argument("--state", default=os.path.join("state", "project.json"), help="발송 기록 파일")
    parser.add_argument("--portfolio", help="로컬 미리보기용 프로젝트 카드 파일 (환경변수가 우선)")
    parser.add_argument("--out", default="reports", help="보고서 폴더")
    return parser.parse_args(argv)


def sent_this_week(saved, today):
    sent = iso_date((saved["deliveries"].get(GROUP) or {}).get("date"))
    return bool(sent) and sent.isocalendar()[:2] == today.isocalendar()[:2]


def main(argv=None, *, now=None, agent_run=agent.run, verify=links.verify, send=discord.send, fetcher=links.get):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = parse_args(argv)
    now = now or datetime.now(KST)
    today = now.date()
    try:
        webhook = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
        if not args.dry_run and not webhook:
            raise RuntimeError("DISCORD_WEBHOOK_URL이 설정되지 않았습니다")
        cards = portfolio.load(args.portfolio)
        saved = state.load(args.state, today, TTL_DAYS)
        if sent_this_week(saved, today) and not args.force:
            print("이번 주 프로젝트 레이더는 이미 발송했습니다")
            return 0
        checks.prune(saved, today)
        payload = inputs.build(cards, saved, now, fetcher=fetcher)
        degraded, usage, output = None, {}, {}
        try:
            output, usage = agent_run(PROMPT, payload, schema.OUTPUT, tools=agent.ALLOWED_TOOLS,
                                      max_turns=MAX_TURNS, min_turns=MIN_TURNS, effort="high", timeout=TIMEOUT,
                                      model=os.environ.get("PROJECT_MODEL", "").strip() or None, label="project")
        except agent.AgentError as error:
            degraded = str(error)
        results = checks.process(output.get("opportunities", []), cards, saved, today, verify=verify)
        reminders = checks.due(saved, cards, today)
        leads = payload["news_leads"] if degraded else []
        text = render.markdown(results, reminders, today, usage, output.get("searched_sites", []), degraded, leads)
        attachment = report.write(Path(args.out) / f"{today.isoformat()}_project", text, USERNAME)
        content, embeds = render.message(results, reminders, today, degraded, leads)
        if args.dry_run:
            print(content)
            print(f"[미리보기] 추천 카드 {len(embeds[0]['fields']) if embeds else 0}개 · 첨부 {attachment}")
            return 0
        message_id = send(webhook, content, attachment=attachment, embeds=embeds, username=USERNAME)
        checks.mark_reminded(saved, reminders)
        if not degraded:  # A failed week stays open, so the backup schedule tries again.
            rows = [row for bucket in schema.BUCKETS for row in results["buckets"][bucket]]
            state.record_delivery(saved, GROUP, today, message_id)
            state.mark(saved, [row["id"] for row in rows], today)
            checks.watch(saved, rows)
            saved["recent"] = list(dict.fromkeys([checks.label(row) for row in rows] + saved.get("recent", [])))[:200]
        state.save(args.state, saved)
        print("프로젝트 레이더 발송 완료", file=sys.stderr)
        return 0
    except (RuntimeError, ValueError, OSError) as error:
        print("프로젝트 레이더 실행 실패: " + str(error), file=sys.stderr)
        return 1
