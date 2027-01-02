import unittest
from datetime import date

from opportunity_radar import render
from opportunity_radar.schema import BUCKETS, GROUPS

TODAY = date(2026, 12, 10)


def row(org, bucket="eligible", status="verified", **changes):
    base = {"id": org, "kind": "supporters", "title": "3기 서포터즈 모집", "organization": org, "benefit": "활동비 월 10만 원",
            "url": f"https://ex.com/{org}", "source_site": "가상사이트", "opens": "", "deadline": "2026-12-31", "location": "세종",
            "requirements": {"income": "", "gpa": "", "residence": "", "age": "만 19~34세", "school": "", "graduation": "재학생 가능",
                             "majors_required": [], "languages_required": [], "language_scores": [],
                             "certifications_required": [], "other": []},
            "bonus": [], "bucket": bucket, "missing": [], "fit_reason": "마케팅 관심 분야와 이어짐",
            "evidence_quote": "대학 재학생 누구나", "link_status": status, "link_reason": "확인됨"}
    base.update(changes)
    return base


def results(**groups):
    return {"groups": {group: {bucket: groups.get(group, {}).get(bucket, []) for bucket in BUCKETS} for group in GROUPS},
            "dropped": {"duplicate": 0, "seen": 0, "expired": 0, "job": 0, "invalid_link": 1, "over_limit": 0}}


class RenderTests(unittest.TestCase):
    def test_message_sections(self):
        data = results(activities={"eligible": [row("가"), row("막힘", status="unverified")],
                                   "prepare": [row("나", "prepare", missing=["어학 점수: TOEIC 700 이상"])],
                                   "check": [row("다", "check", missing=["학교 조건: 비수도권 대학"])],
                                   "excluded": [row("대만", "excluded")]})
        content, embeds = render.message("activities", data, TODAY)
        for text in ("서포터즈·프로젝트·봉사", "✅ 지금 신청 가능 2", "❌ 제외 1", "TOEIC 700", "비수도권 대학",
                     "링크를 확인하지 못함", "[막힘 · 3기 서포터즈 모집](https://ex.com/막힘)"):
            self.assertIn(text, content)
        self.assertNotIn("대만", content)
        self.assertEqual([f["name"] for f in embeds[0]["fields"]], ["1. [서포터즈] 가 · 3기 서포터즈 모집"])
        self.assertIn("활동비 월 10만 원 · 마감 2026-12-31", embeds[0]["fields"][0]["value"])
        self.assertIn("새로 찾은 장학금·지원금 공고가 없습니다", render.message("support", data, TODAY)[0])

    def test_eligible_posts_beyond_the_cards_are_still_listed(self):
        data = results(activities={"eligible": [row(f"기관{n}") for n in range(12)]})
        content, embeds = render.message("activities", data, TODAY)
        self.assertEqual(len(embeds[0]["fields"]), 10)
        self.assertIn("그 밖에 신청 가능", content)
        self.assertIn("기관11", content)

    def test_card_link_is_never_cut(self):
        url = "https://ex.com/" + "a" * 300
        data = results(support={"eligible": [row("가", kind="subsidy", url=url, fit_reason="긴 설명 " * 60, bonus=["우대 " * 30])]})
        value = render.message("support", data, TODAY)[1][0]["fields"][0]["value"]
        self.assertTrue(value.endswith(f"[공고 보기]({url})"))
        self.assertLessEqual(len(value), 450)

    def test_limits_hold_with_many_long_rows(self):
        long = "긴 설명 " * 200
        data = results(activities={"eligible": [row(f"기관{n}", fit_reason=long, benefit=long) for n in range(15)],
                                   "check": [row(f"확인{n}", "check", missing=[long]) for n in range(30)]})
        content, embeds = render.message("activities", data, TODAY)
        self.assertLessEqual(len(content), 1900)
        self.assertEqual(len(embeds[0]["fields"]), 10)
        size = len(embeds[0]["title"]) + sum(len(f["name"]) + len(f["value"]) for f in embeds[0]["fields"])
        self.assertLessEqual(size, 6000)

    def test_degraded_message_shows_reason_and_own_leads(self):
        leads = [{"title": "가상재단 장학생 모집", "outlet": "가상일보", "url": "https://news.example/a", "group": "support"},
                 {"title": "가상기관 봉사단 모집", "outlet": "가상일보", "url": "https://news.example/b", "group": "activities"}]
        content, embeds = render.message("support", results(), TODAY, "구독 토큰 인증 실패", leads)
        self.assertIn("⚠ 구독 토큰 인증 실패", content)
        self.assertIn("가상재단 장학생 모집", content)
        self.assertNotIn("봉사단", content)
        self.assertNotIn("없습니다", content)
        self.assertEqual(embeds, [])

    def test_markdown_has_evidence_and_link_warning(self):
        text = render.markdown(results(support={"eligible": [row("막힘", kind="scholarship", status="unverified", link_reason="자동 수집 제한")]}),
                               TODAY, {"turns": 12})
        for part in ("대학 재학생 누구나", "⚠ 원문 확인 필요: 자동 수집 제한", "turns=12", "### [장학금] 막힘", "나이: 만 19~34세"):
            self.assertIn(part, text)
