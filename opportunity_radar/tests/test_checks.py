import copy
import unittest
from datetime import date

from common import state
from opportunity_radar import checks

TODAY = date(2026, 12, 10)
PROFILE = {
    "version": 2,
    "education": {"majors": ["가상어문학"], "year": 3, "graduation": "2028-07"},
    "languages": {"usable": ["한국어", "영어"], "scores": [],
                  "obtainable": [{"test": "TOEIC", "level": "850"}, {"test": "OPIc", "level": "IH"}]},
    "certifications": {"held": ["한국사능력검정 1급"], "planned": ["컴퓨터활용능력 1급", "ADsP", "SQLD"]},
    "skills": [], "experiences": [], "exclude": [],
    "targets": {"roles": ["공공기관 사무"], "org_types": [], "employment": [], "regions": []},
}


def posting(**changes):
    requirements = {"income": "", "gpa": "", "residence": "", "age": "", "school": "", "graduation": "재학생 가능",
                    "majors_required": [], "languages_required": [], "language_scores": [],
                    "certifications_required": [], "other": []}
    requirements.update(changes.pop("requirements", {}))
    row = {"kind": "supporters", "title": "3기 서포터즈 모집", "organization": "가상공사", "benefit": "",
           "url": "https://ex.com/p1", "source_site": "가상사이트", "opens": "", "deadline": "2026-12-31",
           "location": "", "requirements": requirements, "bonus": [], "bucket": "eligible", "missing": [],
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
        bucket, missing = self.rule(posting(title="대만 홍보 서포터즈", requirements={"languages_required": ["중국어(번체)"]}))
        self.assertEqual(bucket, "excluded")
        self.assertIn("필수 외국어: 중국어(번체)", missing)

    def test_quote_catches_required_language_the_agent_missed(self):
        row = posting(evidence_quote="중국어(번체) 필수, 영어 우대")
        self.assertEqual(self.rule(row)[0], "excluded")

    def test_preferred_language_is_not_excluded(self):
        self.assertEqual(self.rule(posting(evidence_quote="중국어 능통자 우대"))[0], "eligible")

    def test_english_requirement_is_usable(self):
        self.assertEqual(self.rule(posting(requirements={"languages_required": ["영어(비즈니스 수준)"]}))[0], "eligible")

    def test_personal_condition_needs_a_profile_value(self):
        row = posting(kind="scholarship", requirements={"income": "학자금 지원 8구간 이하", "residence": "경기도 거주"})
        bucket, missing = self.rule(row)
        self.assertEqual(bucket, "check")
        self.assertEqual(missing, ["소득 조건: 학자금 지원 8구간 이하", "거주지 조건: 경기도 거주"])
        known = {**PROFILE, "support": {"income": "가상 구간", "residence": "가상 지역"}}
        self.assertEqual(self.rule(row, known), ("eligible", []))

    def test_not_open_yet(self):
        self.assertEqual(self.rule(posting(opens="2027-02-01")), ("not_yet", ["접수 시작 2027-02-01"]))
        self.assertEqual(self.rule(posting(opens="2026-12-10"))[0], "eligible")

    def test_graduation_timing(self):
        early = posting(deadline="2027-03-01", requirements={"graduation": "졸업예정자"})
        late = posting(deadline="2028-03-01", requirements={"graduation": "졸업예정자"})
        self.assertEqual(self.rule(early)[0], "not_yet")
        self.assertEqual(self.rule(late)[0], "eligible")

    def test_missing_score_needs_test_when_obtainable(self):
        bucket, missing = self.rule(posting(requirements={"language_scores": ["TOEIC 700 이상"]}))
        self.assertEqual(bucket, "prepare")
        self.assertIn("어학 점수: TOEIC 700 이상 (응시하면 가능)", missing)
        self.assertIn("어학 점수: TOEIC 950 이상", self.rule(posting(requirements={"language_scores": ["TOEIC 950 이상"]}))[1])

    def test_fresh_held_score_satisfies(self):
        profile = copy.deepcopy(PROFILE)
        profile["languages"]["scores"] = [{"test": "TOEIC", "score": "850", "date": "2026-05"}]
        self.assertEqual(self.rule(posting(requirements={"language_scores": ["TOEIC 700 이상"]}), profile)[0], "eligible")

    def test_certificates_use_aliases(self):
        bucket, missing = self.rule(posting(requirements={"certifications_required": ["컴활 1급"]}))
        self.assertEqual(bucket, "prepare")
        self.assertIn("컴활 1급 (취득 예정)", missing)
        self.assertEqual(self.rule(posting(requirements={"certifications_required": ["한국사 1급"]}))[0], "eligible")

    def test_agent_strictness_is_never_lowered(self):
        self.assertEqual(self.rule(posting(bucket="excluded"))[0], "excluded")


class ProcessTests(unittest.TestCase):
    def test_pipeline_drops_and_sorts(self):
        saved = state.empty()
        state.mark(saved, [checks.identity(posting(organization="이미보냄"))], TODAY)
        rows = [posting(organization="나중마감", deadline="2027-01-31"),
                posting(organization="가상공사"),
                posting(organization="가상공사"),
                posting(organization="이미보냄"),
                posting(organization="지난공고", deadline="2026-12-01"),
                posting(organization="가짜", url="https://ex.com/bad"),
                posting(organization="막힘공사", url="https://ex.com/blocked"),
                posting(kind="project", organization="채용사", title="체험형 청년인턴 모집"),
                posting(kind="subsidy", organization="가상시", title="자격증 응시료 지원")]
        result = checks.process(rows, PROFILE, saved, TODAY, verify=fake_verify)
        self.assertEqual(result["dropped"], {"duplicate": 1, "seen": 1, "expired": 1, "job": 1, "invalid_link": 1, "over_limit": 0})
        activities, support = result["groups"]["activities"], result["groups"]["support"]
        self.assertEqual([r["organization"] for r in activities["eligible"]], ["가상공사", "나중마감", "막힘공사"])
        self.assertEqual([r["organization"] for r in checks.top_cards(activities)], ["가상공사", "나중마감"])
        self.assertEqual([r["title"] for r in checks.rows_of(support)], ["자격증 응시료 지원"])

    def test_jobs_are_left_to_job_radar(self):
        for title in ("2027년 체험형 청년인턴 모집", "글로벌 마케팅 인턴십", "기간제 근로자 채용 공고", "2027년 신입사원 공개채용", "주말 아르바이트 모집"):
            self.assertTrue(checks.JOB.search(title), title)
        for title in ("2027년 1학기 국가근로장학금 신청", "청년 정책 서포터즈 모집", "근로자 자녀 장학생 선발", "대학생 해외봉사단 모집",
                      "공공데이터 활용 공모전", "미취업 청년 자격증 응시료 지원", "신규 장학생 선발"):
            self.assertFalse(checks.JOB.search(title), title)

    def test_cards_take_turns_between_kinds(self):
        rows = [posting(kind="project", organization=f"공모전{n}", deadline="2026-12-20") for n in range(15)]
        rows += [posting(kind="volunteer", organization="봉사단체"), posting(organization="서포터즈기관")]
        result = checks.process(rows, PROFILE, state.empty(), TODAY, verify=fake_verify)
        kinds = [r["kind"] for r in checks.top_cards(result["groups"]["activities"])]
        self.assertEqual(kinds, ["supporters"] + ["project"] * 8 + ["volunteer"])


if __name__ == "__main__":
    unittest.main()
