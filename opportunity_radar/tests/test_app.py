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
from opportunity_radar import app, profile

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 10, 8, 41, tzinfo=KST)
HOOK = "https://discord.com/api/webhooks/1/abc"
EMPTY_RSS = {"url": "x", "body": "<rss><channel></channel></rss>", "type": "application/xml"}


def posting(kind, org, title, **changes):
    return {"kind": kind, "title": title, "organization": org, "benefit": "", "url": f"https://ex.com/{kind}",
            "source_site": "가상사이트", "opens": "", "deadline": "2026-12-31", "location": "",
            "requirements": {"income": "", "gpa": "", "residence": "", "age": "", "school": "", "graduation": "재학생 가능",
                             "majors_required": [], "languages_required": [], "language_scores": [],
                             "certifications_required": [], "other": []},
            "bonus": [], "bucket": "eligible", "missing": [], "fit_reason": "연결", "evidence_quote": "전공 무관", **changes}


OUTPUT = {"postings": [posting("scholarship", "가상재단", "2027년 1학기 장학생 선발"),
                       posting("supporters", "가상기관", "3기 서포터즈 모집")], "searched_sites": ["가상사이트"]}


class Fakes:
    def __init__(self, error=None, fail_on=None, output=OUTPUT):
        self.error, self.fail_on, self.agent_calls, self.sent, self.options = error, fail_on, 0, [], {}
        self.output = output

    def agent_run(self, *args, **kwargs):
        self.agent_calls += 1
        self.options = kwargs
        if self.error:
            raise self.error
        return self.output, {"turns": 9}

    def verify(self, url, terms):
        return "verified", "확인됨", url

    def send(self, webhook, content, **options):
        if self.fail_on and self.fail_on in content:
            raise RuntimeError("Discord 발송 오류: HTTP 500")
        self.sent.append((content, options))
        return str(100 + len(self.sent))

    def fetch(self, url):
        return EMPTY_RSS


class AppTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.state_path = self.root / "state.json"
        env = {"DISCORD_WEBHOOK_URL": HOOK, "OPPORTUNITY_PROFILE_JSON": profile.EXAMPLE.read_text(encoding="utf-8"),
               "REPORT_FONT": str(self.root / "no-font.ttf"), "OPPORTUNITY_MODEL": ""}
        patcher = patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_app(self, fakes, *extra, now=NOW):
        argv = ["--state", str(self.state_path), "--out", str(self.root / "reports"), *extra]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return app.main(argv, now=now, agent_run=fakes.agent_run, verify=fakes.verify,
                            send=fakes.send, fetcher=fakes.fetch)

    def saved(self):
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def test_sends_two_messages_and_saves_state(self):
        fakes = Fakes()
        self.assertEqual(self.run_app(fakes), 0)
        self.assertEqual(len(fakes.sent), 2)
        self.assertIn("장학금·지원금", fakes.sent[0][0])
        self.assertIn("서포터즈·프로젝트·봉사", fakes.sent[1][0])
        self.assertIsNone(fakes.sent[0][1]["attachment"])
        self.assertTrue(fakes.sent[1][1]["attachment"].exists())
        self.assertEqual([len(options["embeds"][0]["fields"]) for _, options in fakes.sent], [1, 1])
        saved = self.saved()
        self.assertEqual(set(saved["deliveries"]), {"support", "activities"})
        self.assertEqual(len(saved["seen"]), 2)
        self.assertIn("가상재단 · 2027년 1학기 장학생 선발", saved["recent"])

    def test_post_that_opens_later_is_announced_again_once(self):
        later = {"postings": [posting("scholarship", "가상재단", "2027년 1학기 장학생 선발", opens="2026-12-12")], "searched_sites": []}
        nothing = {"postings": [], "searched_sites": []}
        first = Fakes(output=later)
        self.run_app(first)
        self.assertIn("접수 시작 2026-12-12", first.sent[0][0])
        days = []
        for day in (1, 3, 4):  # The run on the opening day itself may be skipped.
            fakes = Fakes(output=nothing)
            self.run_app(fakes, now=NOW + timedelta(day))
            days.append("접수가 시작됐어요" in fakes.sent[0][0] and "가상재단" in fakes.sent[0][0])
        self.assertEqual(days, [False, True, False])

    def test_second_run_same_day_does_nothing(self):
        self.run_app(Fakes())
        fakes = Fakes()
        self.assertEqual(self.run_app(fakes), 0)
        self.assertEqual((fakes.agent_calls, fakes.sent), (0, []))

    def test_dry_run_sends_nothing_and_keeps_no_state(self):
        fakes = Fakes()
        with patch.dict(os.environ, {"DISCORD_WEBHOOK_URL": ""}):
            self.assertEqual(self.run_app(fakes, "--dry-run"), 0)
        self.assertEqual(fakes.sent, [])
        self.assertFalse(self.state_path.exists())

    def test_auth_failure_still_sends_with_warning(self):
        fakes = Fakes(error=agent.AuthError(agent.AUTH_MESSAGE))
        self.assertEqual(self.run_app(fakes), 0)
        self.assertIn("다시 발급", fakes.sent[1][0])

    def test_unfinished_research_is_reported_and_leaves_the_day_open(self):
        fakes = Fakes(error=agent.AgentError("AI가 조사를 마치지 않고 끝냈습니다"))
        self.assertEqual(self.run_app(fakes), 0)
        self.assertTrue(all("조사를 마치지 않고" in content for content, _ in fakes.sent))
        self.assertFalse(any("새로 찾은" in content for content, _ in fakes.sent))
        self.assertEqual(self.saved()["deliveries"], {})
        again = Fakes()
        self.run_app(again)
        self.assertEqual(len(again.sent), 2)
        options = again.options
        self.assertEqual((options["min_turns"], options["max_turns"], options["effort"]), (15, 120, "high"))

    def test_missing_webhook_or_profile_fails(self):
        for key in ("DISCORD_WEBHOOK_URL", "OPPORTUNITY_PROFILE_JSON"):
            with self.subTest(key=key), patch.dict(os.environ, {key: ""}):
                self.assertEqual(self.run_app(Fakes()), 1)

    def test_failed_run_is_reported_on_discord(self):
        fakes = Fakes()
        with patch.dict(os.environ, {"OPPORTUNITY_PROFILE_JSON": ""}):
            self.run_app(fakes)
            self.run_app(fakes, "--dry-run")
        self.assertEqual(len(fakes.sent), 1)
        self.assertIn("OPPORTUNITY_PROFILE_JSON", fakes.sent[0][0])

    def test_failed_second_send_keeps_first_receipt_only(self):
        self.assertEqual(self.run_app(Fakes(fail_on="서포터즈·프로젝트·봉사")), 1)
        saved = self.saved()
        self.assertEqual(list(saved["deliveries"]), ["support"])
        self.assertEqual(len(saved["seen"]), 1)
