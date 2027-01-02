import json
import os
import unittest
from datetime import date
from unittest.mock import patch

from opportunity_radar import profile

EXAMPLE = profile.EXAMPLE


class ProfileTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.dict(os.environ, {"OPPORTUNITY_PROFILE_JSON": ""})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.data = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def test_example_file_is_valid(self):
        self.assertEqual(profile.load(EXAMPLE)["version"], 2)

    def test_environment_wins_over_file(self):
        changed = {**self.data, "skills": ["환경변수"]}
        with patch.dict(os.environ, {"OPPORTUNITY_PROFILE_JSON": json.dumps(changed, ensure_ascii=False)}):
            self.assertEqual(profile.load(EXAMPLE)["skills"], ["환경변수"])

    def test_missing_profile_fails(self):
        with self.assertRaises(RuntimeError):
            profile.load()

    def test_wrong_version_fails(self):
        with patch.dict(os.environ, {"OPPORTUNITY_PROFILE_JSON": json.dumps({**self.data, "version": 1})}):
            with self.assertRaises(RuntimeError):
                profile.load()

    def test_missing_majors_named_in_error(self):
        broken = {**self.data, "education": {**self.data["education"], "majors": []}}
        with self.assertRaises(RuntimeError) as caught:
            profile.validate(broken)
        self.assertIn("education.majors", str(caught.exception))

    def test_support_is_optional_but_checked(self):
        without = {key: value for key, value in self.data.items() if key != "support"}
        profile.validate(without)
        profile.validate({**without, "support": {"residence": "가상시"}})
        with self.assertRaises(RuntimeError) as caught:
            profile.validate({**without, "support": {"gpa": 3.5, "birth_year": "2004"}})
        self.assertIn("support.gpa, support.birth_year", str(caught.exception))
        self.assertNotIn("3.5", str(caught.exception))

    def test_graduation_date(self):
        self.assertEqual(profile.graduation(self.data), date(2028, 2, 1))
