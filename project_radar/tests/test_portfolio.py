import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from project_radar import portfolio

GOOD = json.loads(portfolio.EXAMPLE.read_text(encoding="utf-8"))


class PortfolioTests(unittest.TestCase):
    def broken(self, change):
        data = copy.deepcopy(GOOD)
        change(data)
        with self.assertRaises(RuntimeError) as caught:
            portfolio.validate(data)
        return str(caught.exception)

    def test_example_is_valid(self):
        portfolio.validate(copy.deepcopy(GOOD))

    def test_unknown_youth_and_empty_history_are_allowed(self):
        data = copy.deepcopy(GOOD)
        data["applicant"].update(youth=None, regions=[])
        data["projects"][0]["history"] = []
        portfolio.validate(data)

    def test_rejects_wrong_version_and_shape(self):
        self.assertIn("버전", self.broken(lambda d: d.update(version=2)))
        self.assertIn("projects", self.broken(lambda d: d.update(projects=[])))
        self.assertIn("applicant.youth", self.broken(lambda d: d["applicant"].update(youth="예")))
        self.assertIn("applicant.regions", self.broken(lambda d: d["applicant"].pop("regions")))

    def test_error_names_the_position_and_field_but_not_the_content(self):
        message = self.broken(lambda d: d["projects"][1].update(assets=[]))
        self.assertIn("projects[2].assets", message)
        self.assertNotIn("가상 분리배출 게임", message)

    def test_rejects_values_outside_the_fixed_choices(self):
        rights = lambda d: d["projects"][0]["rights"]
        self.assertIn("rights.owner", self.broken(lambda d: rights(d).update(owner="회사")))
        self.assertIn("rights.team_consent", self.broken(lambda d: rights(d).update(team_consent="아마도")))
        self.assertIn("rights.transfer", self.broken(lambda d: rights(d).update(transfer="모름")))
        self.assertIn("history", self.broken(lambda d: d["projects"][0]["history"][0].update(award="대상")))

    def test_team_project_cannot_skip_consent(self):
        self.assertIn("rights.team_consent",
                      self.broken(lambda d: d["projects"][1]["rights"].update(team_consent="해당 없음")))

    def test_rejects_duplicate_ids(self):
        self.assertIn("id", self.broken(lambda d: d["projects"][1].update(id="sample-app")))

    def test_environment_wins_over_file(self):
        other = copy.deepcopy(GOOD)
        other["projects"][0]["name"] = "환경변수 카드"
        with patch.dict(os.environ, {"PROJECT_PORTFOLIO_JSON": json.dumps(other)}):
            self.assertEqual(portfolio.load(portfolio.EXAMPLE)["projects"][0]["name"], "환경변수 카드")

    def test_file_is_used_without_environment(self):
        with patch.dict(os.environ, {"PROJECT_PORTFOLIO_JSON": ""}):
            self.assertEqual(portfolio.load(portfolio.EXAMPLE), GOOD)

    def test_missing_or_broken_json_never_echoes_the_text(self):
        with patch.dict(os.environ, {"PROJECT_PORTFOLIO_JSON": ""}), self.assertRaisesRegex(RuntimeError, "PROJECT_PORTFOLIO_JSON"):
            portfolio.load()
        with patch.dict(os.environ, {"PROJECT_PORTFOLIO_JSON": "{비밀 내용"}), self.assertRaises(RuntimeError) as caught:
            portfolio.load()
        self.assertNotIn("비밀", str(caught.exception))
        self.assertIsNone(caught.exception.__cause__)

    def test_reads_a_file_saved_with_bom(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"PROJECT_PORTFOLIO_JSON": ""}):
            path = Path(folder) / "card.json"
            path.write_text(json.dumps(GOOD), encoding="utf-8-sig")
            self.assertEqual(portfolio.load(path), GOOD)
