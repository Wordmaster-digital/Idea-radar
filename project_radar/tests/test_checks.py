import json
import unittest
from datetime import timedelta

from common import state
from project_radar import checks
from project_radar.schema import BUCKETS, RULES
from project_radar.tests.samples import TODAY, opportunity, portfolio, project, verified


class ProcessTests(unittest.TestCase):
    def run_checks(self, rows, cards=None, saved=None, verify=verified):
        return checks.process(rows, cards or portfolio(), saved or state.empty(), TODAY, verify=verify)

    def only(self, row, cards=None, **options):
        buckets = self.run_checks([row], cards, **options)["buckets"]
        found = [(bucket, item) for bucket in BUCKETS for item in buckets[bucket]]
        self.assertEqual(len(found), 1)
        return found[0]

    def assert_caution(self, row, cards, phrase):
        bucket, item = self.only(row, cards)
        self.assertEqual(bucket, "caution")
        self.assertTrue(any(phrase in text for text in item["cautions"]), item["cautions"])

    def assert_kept(self, row, cards=None):
        bucket, item = self.only(row, cards)
        self.assertEqual((bucket, item["cautions"]), (row["plan"]["tier"], []))
        return item

    # removal
    def test_drops_every_unusable_row_and_counts_the_reason(self):
        saved = state.empty()
        state.mark(saved, [checks.identity(opportunity(title="이미 보낸 공모전"))], TODAY)
        rows = [opportunity(), opportunity(title="데이터 활용  공모전"), opportunity(title="이미 보낸 공모전"),
                opportunity(title="지난 공모전", deadline="2027-01-03"), opportunity(title="못 내는 공모전", eligible="no"),
                opportunity(title="없는 프로젝트", project_id="none"), opportunity(title="죽은 링크", url="https://ex.com/dead")]

        def verify(url, terms):
            return ("invalid", "HTTP 404", url) if url.endswith("dead") else verified(url, terms)
        result = self.run_checks(rows, saved=saved, verify=verify)
        self.assertEqual(sum(map(len, result["buckets"].values())), 1)
        self.assertEqual(result["dropped"], {"over_limit": 0, "duplicate": 1, "seen": 1, "expired": 1,
                                             "invalid_link": 1, "ineligible": 1, "unknown_project": 1})

    def test_over_limit(self):
        result = self.run_checks([opportunity(title=f"공모전 {chr(0xAC00 + n)}번") for n in range(23)])
        self.assertEqual(result["dropped"]["over_limit"], 3)
        self.assertEqual(len(result["buckets"]["improve"]), 20)

    def test_same_contest_for_two_projects_is_kept_twice(self):
        cards = portfolio(project(), project("game", "가상 게임"))
        result = self.run_checks([opportunity(), opportunity(project_id="game")], cards)
        self.assertEqual([r["project_name"] for r in result["buckets"]["improve"]], ["가상 지도", "가상 게임"])

    def test_deadline_today_and_unknown_deadline_are_kept(self):
        self.assert_kept(opportunity(deadline=TODAY.isoformat()))
        self.assert_kept(opportunity(deadline="상시"))

    def test_rows_are_sorted_by_deadline_with_unknown_last(self):
        rows = [opportunity(title="다", deadline=""), opportunity(title="나", deadline="2027-03-01"),
                opportunity(title="가", deadline="2027-01-20")]
        self.assertEqual([r["title"] for r in self.run_checks(rows)["buckets"]["improve"]], ["가", "나", "다"])

    def test_unverified_link_is_kept_with_its_reason(self):
        _, item = self.only(opportunity(), verify=lambda url, terms: ("unverified", "자동 수집 제한", url))
        self.assertEqual((item["link_status"], item["link_reason"]), ("unverified", "자동 수집 제한"))

    # caution rules
    def test_prior_award_rule(self):
        row = opportunity(rules={"prior_award_banned": "yes"})
        for award in ("있음", "확인 안 됨"):
            self.assert_caution(row, portfolio(project(awards=["없음", award])), "기수상작")
        self.assert_kept(row, portfolio(project(awards=["없음", "심사 중"])))
        self.assert_kept(opportunity(), portfolio(project(awards=["있음"])))

    def test_unpublished_rule_spares_new_work(self):
        cards = portfolio(project(awards=["없음"]))
        self.assert_caution(opportunity(rules={"unpublished_required": "yes"}), cards, "미발표작")
        self.assert_kept(opportunity(rules={"unpublished_required": "yes"}, plan={"tier": "remix"}), cards)
        self.assert_kept(opportunity(rules={"unpublished_required": "yes"}))

    def test_duplicate_submission_rule(self):
        row = opportunity(rules={"duplicate_banned": "yes"})
        for award in ("심사 중", "확인 안 됨"):
            self.assert_caution(row, portfolio(project(awards=[award])), "중복 응모")
        self.assert_kept(row, portfolio(project(awards=["없음", "있음"])))

    def test_rights_transfer_rule_applies_to_every_tier(self):
        for tier in ("ready", "improve", "remix"):
            self.assert_caution(opportunity(rules={"rights_transfer": "yes"}, plan={"tier": tier}), None, "저작권")

    def test_licensed_work_rule(self):
        for transfer in ("있음", "확인 안 됨"):
            cards = portfolio(project(transfer=transfer))
            self.assert_caution(opportunity(), cards, "이용 허락")
            item = self.assert_kept(opportunity(plan={"tier": "remix"}), cards)
            self.assertTrue(any("이용 허락 범위" in note for note in item["notes"]))

    def test_team_rules(self):
        self.assert_caution(opportunity(), portfolio(project(owner="팀", consent="필요")), "팀원 동의")
        team = portfolio(project(owner="팀", consent="받음"))
        self.assert_caution(opportunity(rules={"team_allowed": "no"}), team, "개인만")
        self.assert_kept(opportunity(rules={"team_allowed": "no"}))
        self.assertEqual(self.assert_kept(opportunity(), team)["notes"], [])

    def test_verbal_consent_only_adds_a_note(self):
        item = self.assert_kept(opportunity(), portfolio(project(owner="팀", consent="구두 동의")))
        self.assertTrue(any("서면 동의" in note for note in item["notes"]))

    def test_unknown_eligibility_and_region(self):
        self.assert_caution(opportunity(eligible="unknown"), None, "응모 자격")
        row = opportunity(rules={"region_limited": "yes"})
        self.assert_caution(row, portfolio(regions=()), "지역 제한")
        self.assert_kept(row)

    def test_unread_rules_are_named(self):
        item = self.assert_kept(opportunity(rules={"rights_transfer": "unknown", "duplicate_banned": "unknown"}))
        self.assertIn("요강에서 확인하지 못한 규정: 중복 응모 제한, 저작권 귀속", item["notes"])
        item = self.assert_kept(opportunity(rules={name: "unknown" for name in RULES}))
        self.assertTrue(any("첨부 요강" in note for note in item["notes"]))


class ReminderTests(unittest.TestCase):
    def saved(self, **deadlines):
        data = state.empty()
        for title, days in deadlines.items():
            row = opportunity(title=title, deadline=(TODAY + timedelta(days=days)).isoformat())
            checks.watch(data, [{**row, "id": checks.identity(row)}])
        return data

    def test_due_covers_today_through_seven_days(self):
        saved = self.saved(어제=-1, 오늘=0, 일주일=7, 여드레=8)
        due = checks.due(saved, portfolio(), TODAY)
        self.assertEqual([r["title"] for r in due], ["오늘", "일주일"])
        self.assertEqual(due[0]["project_name"], "가상 지도")

    def test_due_only_once(self):
        saved = self.saved(오늘=0)
        checks.mark_reminded(saved, checks.due(saved, portfolio(), TODAY))
        self.assertEqual(checks.due(saved, portfolio(), TODAY), [])

    def test_removed_project_still_reminds_without_a_name(self):
        self.assertEqual(checks.due(self.saved(오늘=0), portfolio(project("other")), TODAY)[0]["project_name"], "")

    def test_prune_removes_only_passed_deadlines(self):
        saved = self.saved(어제=-1, 오늘=0)
        checks.prune(saved, TODAY)
        self.assertEqual([r["title"] for r in saved["watch"].values()], ["오늘"])
        checks.prune(state.empty(), TODAY)

    def test_unknown_deadline_is_not_watched_and_project_is_never_stored(self):
        saved = state.empty()
        rows = [opportunity(deadline=""), opportunity(title="나")]
        checks.watch(saved, [{**row, "id": checks.identity(row), "project_name": "가상 지도"} for row in rows])
        self.assertEqual(len(saved["watch"]), 1)
        text = json.dumps(saved, ensure_ascii=False)
        self.assertNotIn("가상 지도", text)
        self.assertNotIn("project", text)
