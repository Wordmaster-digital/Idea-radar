import unittest
from datetime import date

from opportunity_radar import render
from opportunity_radar.schema import BUCKETS

TODAY = date(2026, 12, 10)


def row(org, bucket="eligible", status="verified", **changes):
    base = {"id": org, "kind": "career", "title": "체험형 청년인턴", "organization": org, "org_type": "공공기관",
            "category": "인턴", "url": f"https://ex.com/{org}", "source_site": "잡알리오", "deadline": "2026-12-31",
            "location": "세종", "requirements": {"languages_required": [], "language_scores": [],
                                                  "certifications_required": [], "majors_required": [],
                                                  "graduation": "재학생 가능", "experience_years": 0, "other": []},
            "bonus": [], "bucket": bucket, "missing": [], "fit_reason": "영어 전공과 해외사업 직무가 이어짐",
            "evidence_quote": "학력·전공 무관", "link_status": status, "link_reason": "확인됨"}
    base.update(changes)
    return base


def results(career=None, activities=()):
    filled = {bucket: [] for bucket in BUCKETS}
    filled.update(career or {})
    return {"career": filled, "activities": list(activities), "dropped": {"duplicate": 0, "seen": 0, "expired": 0,
            "invalid_link": 1, "over_limit": 0}, "processed": [], "labels": []}


class RenderTests(unittest.TestCase):
    def test_career_message_sections(self):
        data = results({"eligible": [row("가"), row("막힘", status="unverified")],
                        "test_needed": [row("나", "test_needed", missing=["어학 점수: TOEIC 700 이상"])],
                        "excluded": [row("대만", "excluded")]})
        content, embeds = render.career_message(data, TODAY)
        for text in ("✅", "🟡", "TOEIC 700", "원문 확인 필요 1건", "❌ 제외 1건", "자격 로드맵"):
            self.assertIn(text, content)
        self.assertEqual([f["name"] for f in embeds[0]["fields"]], ["1. 가 · 체험형 청년인턴"])

    def test_card_link_is_never_cut(self):
        url = "https://ex.com/" + "a" * 300
        data = results({"eligible": [row("가", url=url, fit_reason="긴 설명 " * 60, bonus=["가산점 " * 30])]})
        value = render.career_message(data, TODAY)[1][0]["fields"][0]["value"]
        self.assertTrue(value.endswith(f"[공고 보기]({url})"))
        self.assertLessEqual(len(value), 450)

    def test_limits_hold_with_many_long_rows(self):
        long = "긴 설명 " * 200
        data = results({"eligible": [row(f"기관{n}", fit_reason=long) for n in range(15)],
                        "cert_needed": [row(f"보완{n}", "cert_needed", missing=[long]) for n in range(30)]})
        content, embeds = render.career_message(data, TODAY)
        self.assertLessEqual(len(content), 1900)
        self.assertEqual(len(embeds[0]["fields"]), 10)
        size = len(embeds[0]["title"]) + sum(len(f["name"]) + len(f["value"]) for f in embeds[0]["fields"])
        self.assertLessEqual(size, 6000)

    def test_degraded_message_shows_reason_and_leads(self):
        leads = [{"title": "가상공사 인턴 모집", "outlet": "가상일보", "url": "https://news.example/a"}]
        content, embeds = render.career_message(results(), TODAY, "구독 토큰 인증 실패", leads)
        self.assertIn("⚠ 구독 토큰 인증 실패", content)
        self.assertIn("가상공사 인턴 모집", content)
        self.assertEqual(embeds, [])

    def test_activities_message(self):
        self.assertIn("새로 찾은 공모전·대외활동이 없습니다", render.activities_message(results(), TODAY))
        text = render.activities_message(results(activities=[row("공모전주최", kind="activity")]), TODAY)
        self.assertIn("[공모전주최 · 체험형 청년인턴](https://ex.com/공모전주최)", text)

    def test_markdown_has_evidence_and_link_warning(self):
        text = render.markdown(results({"eligible": [row("막힘", status="unverified", link_reason="자동 수집 제한")]}),
                               TODAY, {"turns": 12})
        self.assertIn("학력·전공 무관", text)
        self.assertIn("⚠ 원문 확인 필요: 자동 수집 제한", text)
        self.assertIn("turns=12", text)
