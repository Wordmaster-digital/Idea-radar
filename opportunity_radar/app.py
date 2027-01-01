"""Opportunity radar: cheap inputs → Claude agent → deterministic checks → Discord and PDF → state."""
import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from common import agent, discord, links, report, state
from . import checks, inputs, render, schema
from . import profile as profiles

KST = timezone(timedelta(hours=9))
PROMPT = Path(__file__).with_name("prompt.md")
TTL_DAYS = 60
MAX_TURNS = 120
MIN_TURNS = 15  # Real research takes 50 steps or more; runs that gave up early took 4 to 7.
TIMEOUT = 1500
USERNAME = "기회 레이더"


def parse_args(argv):
    parser = argparse.ArgumentParser(description="기회 레이더")
    parser.add_argument("--dry-run", action="store_true", help="발송하지 않고 미리보기만 출력 (기록 변경 없음)")
    parser.add_argument("--force", action="store_true", help="오늘 이미 보냈어도 다시 보냄")
    parser.add_argument("--state", default=os.path.join("state", "opportunity.json"), help="발송 기록 파일")
    parser.add_argument("--profile", help="로컬 미리보기용 프로필 파일 (환경변수가 우선)")
    parser.add_argument("--out", default="reports", help="보고서 폴더")
    return parser.parse_args(argv)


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
        profile = profiles.load(args.profile)
        saved = state.load(args.state, today, TTL_DAYS)
        pending = [g for g in ("activities", "career") if args.force or not state.delivered(saved, g, today)]
        if not pending:
            print("오늘의 기회 레이더는 이미 발송했습니다")
            return 0
        payload = inputs.build(profile, saved, now, fetcher=fetcher)
        degraded, usage, postings = None, {}, []
        try:
            output, usage = agent_run(PROMPT, payload, schema.OUTPUT, tools=agent.ALLOWED_TOOLS,
                                      max_turns=MAX_TURNS, min_turns=MIN_TURNS, effort="high",
                                      timeout=TIMEOUT,
                                      model=os.environ.get("OPPORTUNITY_MODEL", "").strip() or None,
                                      label="opportunity")
            postings = output.get("postings", [])
        except agent.AgentError as error:
            degraded = str(error)
        results = checks.process(postings, profile, saved, today, verify=verify)
        leads = payload["news_leads"] if degraded else []
        text = render.markdown(results, today, usage, degraded, leads)
        attachment = report.write(Path(args.out) / f"{today.isoformat()}_opportunity", text, USERNAME)
        activity_text = render.activities_message(results, today, degraded)
        career_text, embeds = render.career_message(results, today, degraded, leads)
        if args.dry_run:
            print(activity_text, career_text, sep="\n\n")
            print(f"[미리보기] 추천 카드 {len(embeds[0]['fields']) if embeds else 0}개 · 첨부 {attachment}")
            return 0
        career_rows = [row for bucket in schema.BUCKETS for row in results["career"][bucket]]
        deliveries = {
            "activities": (results["activities"], lambda: send(webhook, activity_text, username=USERNAME)),
            "career": (career_rows, lambda: send(webhook, career_text, attachment=attachment,
                                                 embeds=embeds, username=USERNAME)),
        }
        try:
            for group in pending:
                rows, deliver = deliveries[group]
                message_id = deliver()
                if degraded:  # Leave the day open, so a manual run can try again.
                    continue
                state.record_delivery(saved, group, today, message_id)
                state.mark(saved, [row["id"] for row in rows], today)
                saved["recent"] = ([checks.label(row) for row in rows] + list(saved.get("recent", [])))[:200]
        finally:
            state.save(args.state, saved)
        print("기회 레이더 발송 완료", file=sys.stderr)
        return 0
    except (RuntimeError, ValueError, OSError) as error:
        print("기회 레이더 실행 실패: " + str(error), file=sys.stderr)
        return 1
