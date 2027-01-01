import unittest

from common import discord
from project_radar import render
from project_radar.schema import BUCKETS
from project_radar.tests.samples import TODAY, opportunity

DROPPED = {"over_limit": 0, "duplicate": 0, "seen": 2, "expired": 0, "invalid_link": 1, "ineligible": 3,
           "unknown_project": 0}


def item(title="데이터 활용 공모전", status="verified", cautions=(), notes=(), **changes):
    return {**opportunity(title=title, **changes), "id": title, "project_name": "가상 지도", "link_status": status,
            "link_reason": "자동 수집 제한", "cautions": list(cautions), "notes": list(notes)}


def results(**buckets):
    return {"buckets": {bucket: buckets.get(bucket, []) for bucket in BUCKETS}, "dropped": DROPPED}


REMINDER = {"id": "r", "organizer": "가상청", "title": "지난주 공모전", "url": "https://ex.com/r",
            "deadline": "2027-01-08", "reminded": False, "project_name": "가상 지도"}


class MessageTests(unittest.TestCase):
    def test_sections_and_counts(self):
        data = results(ready=[item("바로", plan={"tier": "ready"})], improve=[item("보완"), item("막힘", "unverified")],
                       remix=[item("새 작품")], caution=[item("주의", cautions=["저작권이 넘어갑니다", "둘째 사유"])])
        content, embeds = render.message(data, [REMINDER], TODAY)
        self.assertTrue(content.startswith("🧩 프로젝트 레이더 · 1월 4일(월)"))
        for part in ("🟢 바로 제출 1", "🟡 보완 후 제출 2", "🔵 자산 재활용 1", "⚠ 규정 확인 1", "지난주 공모전",
                     "01/08", "원문 확인 필요", "막힘", "시민 안전 관점", "저작권이 넘어갑니다"):
            self.assertIn(part, content)
        self.assertNotIn("둘째 사유", content)
        self.assertEqual([f["name"] for f in embeds[0]["fields"]],
                         ["🟢 [가상 지도] 바로 · ~02/10", "🟡 [가상 지도] 보완 · ~02/10"])
        value = embeds[0]["fields"][1]["value"]
        for part in ("재활용: 시제품", "보완(약 5일): 기획서 작성", "제출: 기획서 10쪽", "(https://ex.com/a)"):
            self.assertIn(part, value)

    def test_limits_hold_with_many_long_rows(self):
        long = "긴 설명 " * 100
        rows = [item(f"{long}{n}", url="https://ex.com/" + "a" * 300, plan={"work": [long] * 3, "reuse": [long]},
                     submission_format=long) for n in range(12)]
        content, embeds = render.message(
            results(improve=rows, remix=rows, caution=[{**r, "cautions": [long]} for r in rows]), [REMINDER] * 10, TODAY)
        self.assertLessEqual(len(content), 1900)
        self.assertLessEqual(len(embeds[0]["fields"]), 8)
        self.assertTrue(all(f["value"].endswith(")") and len(f["value"]) <= 450 for f in embeds[0]["fields"]))
        discord._check_embeds(embeds)
        self.assertIn("첨부 PDF", content)

    def test_empty_week(self):
        content, embeds = render.message(results(), [], TODAY)
        self.assertIn("찾은 후보 6건을 모두 제외했습니다 (이미 보냄 2, 링크 오류 1, 자격 미달 3)", content)
        self.assertEqual(embeds, [])
        nothing = {**results(), "dropped": dict.fromkeys(DROPPED, 0)}
        self.assertIn("이번 주에 새로 찾은 공모전이 없습니다", render.message(nothing, [], TODAY)[0])

    def test_degraded_shows_reason_reminders_and_leads(self):
        lead = {"title": "[가상] 공모전 개최", "url": "https://news.example/1", "outlet": "가상일보"}
        content, _ = render.message(results(), [REMINDER], TODAY, "구독 토큰 인증 실패", [lead])
        for part in ("⚠ 구독 토큰 인증 실패", "지난주 공모전", "(가상) 공모전 개최", "AI 판정 없음"):
            self.assertIn(part, content)
        self.assertNotIn("새로 찾은 공모전이 없습니다", content)

    def test_missing_deadline_is_labelled(self):
        _, embeds = render.message(results(ready=[item("상시", deadline="", plan={"tier": "ready"})]), [], TODAY)
        self.assertIn("마감 확인 필요", embeds[0]["fields"][0]["name"])


class MarkdownTests(unittest.TestCase):
    def test_report_has_every_detail(self):
        data = results(improve=[item(notes=["서면 동의 권장"])],
                       caution=[item("주의", "unverified", cautions=["첫째 사유", "둘째 사유"])])
        text = render.markdown(data, [REMINDER], TODAY, {"turns": 9}, ["씽굿"])
        for part in ("# 프로젝트 레이더 · 2027-01-04", "## 보완 후 제출 (1)", "### [가상 지도] 가상청 · 데이터 활용 공모전",
                     "- 주의: 첫째 사유", "- 주의: 둘째 사유", "- 참고: 서면 동의 권장", "상금 100만 원", "타 공모전 수상작은 제외한다",
                     "대학생 참가 가능", "접수 마감 2월 10일", "공공데이터를 활용함", "자동 수집 제한", "지난주 공모전",
                     "조사한 사이트: 씽굿", "자격 미달 3", "링크 오류 1"):
            self.assertIn(part, text)

    def test_report_avoids_symbols_the_korean_font_cannot_draw(self):
        data = results(ready=[item("막힘", "unverified")], caution=[item("주의", cautions=["사유"])])
        text = render.markdown(data, [REMINDER], TODAY, {}, degraded="실패")
        self.assertNotRegex(text, "[🟢🟡🔵⚠⏰]")

    def test_empty_fields_do_not_leave_blank_lines(self):
        row = item(rule_quotes=[], prize="", eligibility_note="", submission_format="", evidence_quote="",
                   plan={"work": [], "reuse": []})
        text = render.markdown(results(improve=[row]), [], TODAY, {})
        self.assertNotRegex(text, r"(?m)[:：]\s*$")
