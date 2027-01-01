import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from common import agent
from project_radar import app, portfolio
from project_radar.tests.samples import opportunity, verified

MONDAY = datetime(2027, 1, 4, 8, 17, tzinfo=timezone(timedelta(hours=9)))
CARDS = json.loads(portfolio.EXAMPLE.read_text(encoding="utf-8"))


class Fakes:
    def __init__(self, error=None, rows=None, send_error=False):
        self.error, self.send_error, self.agent_calls, self.sent = error, send_error, [], []
        self.rows = rows or [opportunity(project_id="sample-app", deadline="2027-01-15")]

    def agent_run(self, prompt, payload, schema, **options):
        self.agent_calls.append((payload, options))
        if self.error:
            raise self.error
        return {"opportunities": self.rows, "searched_sites": ["씽굿"]}, {"turns": 9}

    def send(self, webhook, content, **options):
        if self.send_error:
            raise RuntimeError("Discord 발송 오류: HTTP 500")
        self.sent.append((content, options))
        return "101"

    def fetch(self, url):
        return {"body": "<rss><channel></channel></rss>"}


class AppTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.state_path = self.root / "project.json"
        patcher = patch.dict(os.environ, {
            "DISCORD_WEBHOOK_URL": "https://discord.com/api/webhooks/1/abc", "PROJECT_MODEL": "",
            "PROJECT_PORTFOLIO_JSON": json.dumps(CARDS), "REPORT_FONT": str(self.root / "no-font.ttf")})
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_app(self, fakes, *extra, now=MONDAY):
        argv = ["--state", str(self.state_path), "--out", str(self.root / "reports"), *extra]
        self.log = io.StringIO()
        with contextlib.redirect_stdout(self.log), contextlib.redirect_stderr(self.log):
            return app.main(argv, now=now, agent_run=fakes.agent_run, verify=verified, send=fakes.send,
                            fetcher=fakes.fetch)

    def saved(self):
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def test_sends_one_message_with_card_and_report(self):
        fakes = Fakes()
        self.assertEqual(self.run_app(fakes), 0)
        self.assertEqual(len(fakes.sent), 1)
        content, options = fakes.sent[0]
        self.assertIn("프로젝트 레이더", content)
        self.assertEqual(len(options["embeds"][0]["fields"]), 1)
        self.assertTrue(options["attachment"].exists())
        self.assertEqual(options["username"], "프로젝트 레이더")
        _, agent_options = fakes.agent_calls[0]
        self.assertEqual(agent_options["tools"], agent.ALLOWED_TOOLS)
        self.assertIsNone(agent_options["model"])

    def test_public_state_and_logs_never_name_the_projects(self):
        self.run_app(Fakes())
        saved = self.saved()
        self.assertEqual((len(saved["seen"]), len(saved["watch"])), (1, 1))
        self.assertEqual(saved["recent"], ["가상청 · 데이터 활용 공모전"])
        public = json.dumps(saved, ensure_ascii=False) + self.log.getvalue()
        for project in CARDS["projects"]:
            self.assertNotIn(project["name"], public)
            self.assertNotIn(project["id"], public)

    def test_backup_run_in_the_same_week_does_nothing(self):
        self.run_app(Fakes())
        for days in (0, 6):
            fakes = Fakes()
            self.assertEqual(self.run_app(fakes, now=MONDAY + timedelta(days=days, hours=6)), 0)
            self.assertEqual((fakes.agent_calls, fakes.sent), ([], []))

    def test_force_sends_again(self):
        self.run_app(Fakes())
        fakes = Fakes()
        self.run_app(fakes, "--force")
        self.assertEqual(len(fakes.sent), 1)
        self.assertEqual(fakes.agent_calls[0][0]["already_sent"], ["가상청 · 데이터 활용 공모전"])

    def test_unfinished_research_is_reported_and_leaves_the_week_open(self):
        fakes = Fakes(error=agent.AgentError("AI가 조사를 마치지 않고 끝냈습니다"))
        self.run_app(fakes)
        self.assertNotIn("새로 찾은 공모전이 없습니다", fakes.sent[0][0])
        self.assertEqual(self.saved()["deliveries"], {})
        again = Fakes()
        self.run_app(again)
        self.assertEqual(len(again.sent), 1)
        options = again.agent_calls[0][1]
        self.assertEqual((options["min_turns"], options["max_turns"], options["effort"]), (15, 120, "high"))

    def test_next_week_runs_and_reminds_once(self):
        self.run_app(Fakes())
        fakes = Fakes(rows=[opportunity(title="새 디자인 공모전", project_id="sample-app")])
        self.run_app(fakes, now=MONDAY + timedelta(days=7))
        self.assertIn("마감 임박", fakes.sent[0][0])
        self.assertIn("[가상 산책 지도]", fakes.sent[0][0])
        again = Fakes()
        self.run_app(again, "--force", now=MONDAY + timedelta(days=8))
        self.assertNotIn("마감 임박", again.sent[0][0])

    def test_dry_run_sends_nothing_and_keeps_no_state(self):
        fakes = Fakes()
        with patch.dict(os.environ, {"DISCORD_WEBHOOK_URL": ""}):
            self.assertEqual(self.run_app(fakes, "--dry-run"), 0)
        self.assertEqual(fakes.sent, [])
        self.assertFalse(self.state_path.exists())
        self.assertIn("[미리보기]", self.log.getvalue())

    def test_agent_failure_is_reported_and_the_backup_run_retries(self):
        failed = Fakes(error=agent.LimitError(agent.LIMIT_MESSAGE))
        self.assertEqual(self.run_app(failed), 0)
        self.assertIn(agent.LIMIT_MESSAGE, failed.sent[0][0])
        self.assertEqual((self.saved()["seen"], self.saved()["deliveries"]), ({}, {}))
        retry = Fakes()
        self.run_app(retry, now=MONDAY + timedelta(hours=6))
        self.assertEqual(len(retry.sent), 1)
        self.assertEqual(len(self.saved()["seen"]), 1)

    def test_agent_failure_still_marks_reminders(self):
        self.run_app(Fakes())
        failed = Fakes(error=agent.AgentError("실패"))
        self.run_app(failed, now=MONDAY + timedelta(days=7))
        self.assertIn("마감 임박", failed.sent[0][0])
        retry = Fakes()
        self.run_app(retry, now=MONDAY + timedelta(days=7, hours=6))
        self.assertNotIn("마감 임박", retry.sent[0][0])

    def test_failed_send_records_nothing(self):
        self.assertEqual(self.run_app(Fakes(send_error=True)), 1)
        self.assertFalse(self.state_path.exists())

    def test_missing_webhook_or_cards_fails_before_the_agent(self):
        for key in ("DISCORD_WEBHOOK_URL", "PROJECT_PORTFOLIO_JSON"):
            fakes = Fakes()
            with self.subTest(key=key), patch.dict(os.environ, {key: ""}):
                self.assertEqual(self.run_app(fakes), 1)
                self.assertIn(key, self.log.getvalue())
            self.assertEqual(fakes.agent_calls, [])
