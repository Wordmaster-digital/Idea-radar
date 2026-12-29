# 프로젝트 레이더 구현 계획

> 실행 방식: 이 세션에서 executing-plans 절차로 바로 구현한다. 코드 전문은 여기에 옮겨 적지 않고 저장소 파일을 원본으로 둔다. 이 문서에는 모듈 사이의 약속(이름·인자·반환값)과 확인할 동작만 적는다.

**목표:** 사용자의 기존 프로젝트를 재활용하거나 보완해 낼 수 있는 공모전·대외활동을 주 1회 디스코드로 추천한다.

**구조:** `opportunity_radar`와 같은 흐름(값싼 입력 → Claude 에이전트 → 코드 검증 → 발송 → 기록)을 별도 패키지 `project_radar`로 만든다. 두 제품이 함께 쓰는 함수는 `common/`으로 옮긴다.

**명세:** `docs/specs/2026-12-11-project-radar-design.md`

## 공통 제약

- Python 3.11 이상, 외부 패키지는 `reportlab`만 쓴다.
- 프로젝트 카드 내용은 저장소, Actions 로그, 아티팩트, `bot-state` 브랜치에 남기지 않는다.
- 에이전트 도구는 WebSearch와 WebFetch만 쓴다. 코드는 판정을 더 엄격한 쪽으로만 바꾼다.
- 디스코드 본문은 1,900자, 임베드 합계는 6,000자를 넘지 않는다.
- 작업마다 테스트를 먼저 쓰고, 실패를 확인하고, 구현한 뒤 커밋한다.

## Task 1: 공용 함수 옮기기

- 새 파일: `common/text.py`, `common/news.py`, `common/tests/test_text.py`, `common/tests/test_news.py`
- 수정: `opportunity_radar/inputs.py`, `checks.py`, `render.py`
- 약속
  - `text.cut(value, limit) -> str`: 공백을 정리하고 넘치면 `…`로 자른다.
  - `text.link(label, url) -> str`: 대괄호와 괄호가 들어 있어도 깨지지 않는 마크다운 링크.
  - `text.fit_content(lines, limit=1900) -> str`: 넘치면 아래쪽 `· ` 줄부터 뺀다.
  - `text.iso_date(value) -> date | None`
  - `text.identity(*parts) -> str`: 정규화한 값의 sha256 앞 24자.
  - `text.title_terms(organization, title, generic) -> list[str]`
  - `news.leads(now, queries, *, days=7, fetcher=links.get) -> list[dict]`
- 확인: 기존 기회 레이더 테스트가 수정 없이 통과한다. `identity` 값이 옮기기 전과 같다.

## Task 2: 프로젝트 카드와 입력

- 새 파일: `project_radar/{__init__,__main__,portfolio,inputs,schema}.py`, `portfolio.example.json`, `prompt.md`, 테스트 3개
- 약속
  - `portfolio.load(path=None) -> dict`, `portfolio.validate(data)`, `portfolio.EXAMPLE`
  - `inputs.build(portfolio, saved, now, *, fetcher) -> dict`
  - `schema.TIERS`, `schema.BUCKETS = TIERS + ("caution",)`, `schema.RULES`(규정 이름 → 한국어 이름), `schema.OUTPUT`

## Task 3: 검증 규칙

- 새 파일: `project_radar/checks.py`, `tests/test_checks.py`
- 약속
  - `checks.process(rows, portfolio, saved, today, *, verify) -> {"buckets": {...}, "dropped": {...}}`
  - 결과 항목에는 `id`, `project_name`, `link_status`, `link_reason`, `cautions`, `notes`가 더해진다.
  - `checks.due(saved, portfolio, today) -> list[dict]`: 다시 알릴 항목. `project_name`을 카드에서 찾아 붙인다.
  - `checks.prune(saved, today)`: 마감이 지난 `watch` 항목을 지운다.
- 확인: 제거 사유 7가지, ⚠ 규칙 8가지, 참고 사항 3가지, 다시 알림의 7일 경계와 한 번만 알림.

## Task 4: 메시지와 보고서

- 새 파일: `project_radar/render.py`, `tests/test_render.py`
- 약속
  - `render.message(results, reminders, today, degraded=None, leads=()) -> (content, embeds)`
  - `render.markdown(results, reminders, today, usage, searched=(), degraded=None, leads=()) -> str`
- 확인: 긴 제목·긴 주소·항목이 많은 경우에도 글자 수 한도를 지키고, 카드의 링크가 잘리지 않는다.

## Task 5: 실행 흐름

- 새 파일: `project_radar/app.py`, `tests/test_app.py`
- 약속: `app.main(argv=None, *, now, agent_run, verify, send, fetcher) -> 0 | 1`
- 확인: 정상 발송과 기록, 같은 주 재실행 생략, 다음 주 재실행, 미리보기 무기록, 에이전트 실패 후 재시도 가능, 발송 실패 시 무기록, 기록에 프로젝트 이름 없음.

## Task 6: 워크플로와 문서

- 새 파일: `.github/workflows/project_radar.yml`
- 수정: `opportunity_radar.yml`(아티팩트 제거, 푸시 재시도), `tests.yml`, `README.md`
- 확인: 임시 저장소 두 개로 기록 푸시 충돌을 재현해, 두 제품의 기록이 모두 남는지 본다.

## Task 7: 마무리 확인

- 전체 테스트, 토큰 없는 실제 미리보기, PDF 확인, 변경분 재검토.
- 실제 프로젝트 카드 JSON은 채팅으로만 전달하고, 전달 전에 `portfolio.validate`로 검사한다.
