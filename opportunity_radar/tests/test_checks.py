import copy
import unittest
from datetime import date

from common import state
from opportunity_radar import checks

TODAY = date(2026, 12, 10)
PROFILE = {
    "version": 2,
    "education": {"majors": ["영미학", "디지털경영"], "year": 3, "graduation": "2028-08"},
    "languages": {"usable": ["한국어", "영어"], "scores": [],
                  "obtainable": [{"test": "TOEIC", "level": "900"}, {"test": "OPIc", "level": "IH"}]},
    "certifications": {"held": ["한국사능력검정 1급"], "planned": ["컴퓨터활용능력 1급", "ADsP", "SQLD"]},
    "skills": [], "experiences": [], "exclude": [],
    "targets": {"roles": ["공공기관 사무"], "org_types": [], "employment": [], "regions": []},
}


def posting(**changes):
    requirements = {"languages_required": [], "language_scores": [], "certifications_required": [],
                    "majors_required": [], "graduation": "재학생 가능", "experience_years": 0, "other": []}
    requirements.update(changes.pop("requirements", {}))
    row = {"kind": "career", "title": "체험형 청년인턴", "organization": "가상공사", "org_type": "공공기관",
           "category": "인턴", "url": "https://ex.com/p1", "source_site": "잡알리오", "deadline": "2026-12-31",
           "location": "세종", "requirements": requirements, "bonus": [], "bucket": "eligible", "missing": [],
           "fit_reason": "연결", "evidence_quote": ""}
    row.update(changes)
    return row


def fake_verify(url, terms):
    return {"https://ex.com/bad": ("invalid", "없는 페이지", url),
            "https://ex.com/blocked": ("unverified", "자동 수집 제한", url)}.get(url, ("verified", "확인됨", url))


class RuleTests(unittest.TestCase):
    def rule(self, row, profile=PROFILE):
        return checks.apply_rules(row, profile, TODAY)

    def test_required_chinese_is_excluded(self):
        bucket, missing = self.rule(posting(title="대만 담당 해외영업 인턴", requirements={"languages_required": ["중국어(번체)"]}))
        self.assertEqual(bucket, "excluded")
        self.assertIn("필수 외국어: 중국어(번체)", missing)

    def test_quote_catches_required_language_the_agent_missed(self):
        row = posting(evidence_quote="중국어(번체) 필수, 영어 우대")
        self.assertEqual(self.rule(row)[0], "excluded")

    def test_preferred_language_is_not_excluded(self):
        self.assertEqual(self.rule(posting(evidence_quote="중국어 능통자 우대"))[0], "eligible")

    def test_english_requirement_is_usable(self):
        self.assertEqual(self.rule(posting(requirements={"languages_required": ["영어(비즈니스 수준)"]}))[0], "eligible")

    def test_required_experience_is_excluded(self):
        self.assertEqual(self.rule(posting(requirements={"experience_years": 2}))[0], "excluded")

    def test_graduation_timing(self):
        early = posting(deadline="2027-03-01", requirements={"graduation": "졸업예정자"})
        late = posting(deadline="2028-03-01", requirements={"graduation": "졸업예정자"})
        self.assertEqual(self.rule(early)[0], "not_yet")
        self.assertEqual(self.rule(late)[0], "eligible")

    def test_missing_score_needs_test_when_obtainable(self):
        bucket, missing = self.rule(posting(requirements={"language_scores": ["TOEIC 700 이상"]}))
        self.assertEqual(bucket, "test_needed")
        self.assertIn("어학 점수: TOEIC 700 이상", missing)

    def test_fresh_held_score_satisfies(self):
        profile = copy.deepcopy(PROFILE)
        profile["languages"]["scores"] = [{"test": "TOEIC", "score": "850", "date": "2026-05"}]
        self.assertEqual(self.rule(posting(requirements={"language_scores": ["TOEIC 700 이상"]}), profile)[0], "eligible")

    def test_certificates_use_aliases(self):
        bucket, missing = self.rule(posting(requirements={"certifications_required": ["컴활 1급"]}))
        self.assertEqual(bucket, "cert_needed")
        self.assertIn("컴활 1급 (취득 예정)", missing)
        self.assertEqual(self.rule(posting(requirements={"certifications_required": ["한국사 1급"]}))[0], "eligible")

    def test_agent_strictness_is_never_lowered(self):
        self.assertEqual(self.rule(posting(bucket="excluded"))[0], "excluded")


class ProcessTests(unittest.TestCase):
    def test_pipeline_drops_and_sorts(self):
        saved = state.empty()
        state.mark(saved, [checks.identity(posting(organization="이미보냄"))], TODAY)
        rows = [posting(organization="민간사", org_type="민간", url="https://ex.com/private"),
                posting(organization="가상공사"),
                posting(organization="가상공사"),
                posting(organization="이미보냄"),
                posting(organization="지난공고", deadline="2026-12-01"),
                posting(organization="가짜", url="https://ex.com/bad"),
                posting(organization="막힘공사", url="https://ex.com/blocked"),
                posting(kind="activity", organization="공모전주최", title="대학생 아이디어 공모전")]
        result = checks.process(rows, PROFILE, saved, TODAY, verify=fake_verify)
        self.assertEqual(result["dropped"], {"duplicate": 1, "seen": 1, "expired": 1, "invalid_link": 1, "over_limit": 0})
        eligible = [r["organization"] for r in result["career"]["eligible"]]
        self.assertEqual(eligible, ["가상공사", "민간사", "막힘공사"])
        self.assertEqual([r["organization"] for r in checks.top_cards(result["career"])], ["가상공사", "민간사"])
        self.assertEqual([r["title"] for r in result["activities"]], ["대학생 아이디어 공모전"])
        self.assertEqual(len(result["processed"]), 4)

    def test_roadmap_counts_missing_items(self):
        rows = [posting(organization="A", url="https://ex.com/a", requirements={"language_scores": ["TOEIC 700 이상"]}),
                posting(organization="B", url="https://ex.com/b", requirements={"language_scores": ["토익 800점"]}),
                posting(organization="C", url="https://ex.com/c", requirements={"certifications_required": ["컴퓨터활용능력 1급"]})]
        result = checks.process(rows, PROFILE, state.empty(), TODAY, verify=fake_verify)
        self.assertEqual(checks.roadmap(result["career"]), [("TOEIC 점수", 2), ("컴퓨터활용능력 1급", 1)])
