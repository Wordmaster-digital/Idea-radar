# 프로젝트 레이더 설계

작성 2026-12-11 · 상위 설계 `docs/specs/2026-12-10-claude-migration-design.md` · 브랜치 `feat/project-radar`

## 1. 배경

### 1.1 요청

사용자가 이미 만든 웹앱, 게임, 디자인 작품을 재활용하거나 조금 보완해서 낼 수 있는 공모전·대외활동·프로젝트를 주기적으로 추천한다.

### 1.2 사용자 결정 (2026-12-11)

| 항목 | 결정 |
|---|---|
| 실행 방식 | 기회 레이더와 별개인 제품, 주 1회 |
| 프로젝트 정보 보관 | GitHub Secrets `PROJECT_PORTFOLIO_JSON` (저장소는 공개 상태) |

어떤 프로젝트가 대상인지, 수상 이력과 권리 상태가 어떤지는 이 문서에도 적지 않는다. Secrets에 등록하는 카드에만 둔다.

### 1.3 왜 따로 만드는가

공모전은 마감까지 보통 몇 주가 남아 있어서 매일 볼 필요가 없다. 반면 요강을 읽고 응모 자격, 중복 응모 제한, 저작권 귀속을 확인한 뒤 재활용 계획까지 세우는 일은 기회 레이더의 하루치 판정보다 무겁다. 기회 레이더에 붙이면 매일 실행이 무거워지고 구독 사용량이 늘어난다. 그래서 같은 공용 모듈을 쓰는 별도 패키지로 만들고 주 1회 실행한다.

## 2. 흐름

```
프로젝트 카드(Secrets) + 조사 사이트 목록 + 구글 뉴스 단서 + 이미 보낸 목록
  → Claude 에이전트(WebSearch, WebFetch): 후보 조사, 요강 판독, 재활용 계획
  → 코드 검증: 마감·중복·이미 보냄·링크·규정 위험
  → 디스코드 메시지 1개(카드 임베드) + PDF
  → 발송 기록(bot-state 브랜치 project.json), 마감 7일 전 다시 알림
```

코드가 하는 일은 기회 레이더와 같다. 값싼 입력을 모으고, 에이전트 답을 검증하고, 보내고, 기록한다. 조사와 판단은 에이전트가 하고, 코드는 판정을 더 엄격한 쪽으로만 바꾼다.

## 3. 프로젝트 카드 (Secrets `PROJECT_PORTFOLIO_JSON`, version 1)

```json
{
  "version": 1,
  "applicant": {
    "status": "대학생 2학년 (2029-02 졸업 예정)",
    "youth": true,
    "regions": ["대전"],
    "team_ok": true
  },
  "projects": [
    {
      "id": "sample-app",
      "name": "가상 산책 지도",
      "summary": "한 줄 요약",
      "fields": ["공공데이터", "생활 안전"],
      "form": "웹앱(PWA)",
      "stack": ["React", "Node.js"],
      "assets": ["재활용할 수 있는 결과물"],
      "history": [{"event": "가상대학교 아이디어 대회", "result": "예선 탈락", "award": "없음", "date": "2026-05"}],
      "rights": {"owner": "개인", "team_consent": "해당 없음", "transfer": "없음", "notes": ""},
      "status": "지금 상태"
    }
  ]
}
```

- `applicant.youth`: 청년 조건 충족 여부. `null`이면 모름이다.
- `applicant.regions`: 지역 제한 공모전 판단에 쓴다. 비어 있으면 지역 제한이 있는 공모전을 ⚠로 둔다.
- `rights.owner`: `개인` 또는 `팀`.
- `rights.team_consent`: `해당 없음`, `받음`, `구두 동의`, `필요` 가운데 하나.
- `rights.transfer`: 이 작품의 저작권을 다른 곳에 넘기거나 독점 이용을 허락했는지 적는다. `없음`, `있음`, `확인 안 됨` 가운데 하나.
- `history[].result`: 자유 서술이다. 모르면 `확인 안 됨`이라고 적는다.
- `history[].award`: `있음`, `없음`, `심사 중`, `확인 안 됨` 가운데 하나. "수상 실패" 같은 서술을 코드가 잘못 읽지 않도록 규칙 판정에는 이 값만 쓴다.

카드 초안은 Claude가 로컬 프로젝트 폴더(README, CLAUDE.md, 발표 자료)를 근거로 만들어 채팅으로 전달한다. 저장소에는 가상 값으로 된 `portfolio.example.json`만 둔다. 팀원 이름, 연락처, 주소는 카드에 넣지 않는다.

## 4. 에이전트 입력과 출력

### 4.1 입력

| 키 | 내용 |
|---|---|
| `today` | 오늘 날짜(KST) |
| `portfolio` | 프로젝트 카드 전체 |
| `sites` | 조사 사이트 목록 (아래) |
| `news_leads` | 구글 뉴스 RSS 최근 14일 제목·링크 |
| `already_sent` | 최근 보낸 공고 이름 200개 |
| `limits` | 추천 최대 12건, 프로젝트마다 최소 1건 시도 |

조사 사이트: 씽굿, 위비티, 링커리어, 캠퍼스픽, 올콘, 콘테스트코리아, K-Startup, 공공데이터포털 공모전, 서울 열린데이터광장, 한국콘텐츠진흥원, BIC 페스티벌, 인디크래프트, 한국디자인진흥원, 지자체·공공기관 공모 게시판. 구글 뉴스 검색어는 `공모전 대학생`, `창업경진대회 모집`, `공공데이터 활용 공모전`, `게임 공모전`, `AI 디자인 공모전`, `해커톤 참가자 모집`이다.

### 4.2 출력 (모든 필드 필수, 닫힌 객체)

```
opportunities[]:
  title, organizer, category(공모전·경진대회|해커톤·게임잼|창업지원·IR|대외활동|전시·쇼케이스|기타),
  url, source_site, deadline(YYYY-MM-DD 또는 ""), prize,
  project_id, eligible(yes|no|unknown), eligibility_note,
  rules: prior_award_banned, unpublished_required, duplicate_banned,
         rights_transfer, team_allowed, region_limited   (각각 yes|no|unknown)
  rule_quotes[], submission_format,
  plan: tier(ready|improve|remix), angle, reuse[], work[], effort_days
  fit_reason, evidence_quote
searched_sites[]
```

- `tier`
  - `ready`: 형식만 맞추면 그대로 낼 수 있다(작업 2일 이하).
  - `improve`: 보완한 뒤 낸다. `work`에는 핵심 작업을 3개 이내로 적는다.
  - `remix`: 기존 코드·데이터·디자인으로 새 작품을 만든다.
- `rule_quotes`: 요강 원문에서 규정 판단에 쓴 문장이다. 없으면 빈 목록이다.
- `evidence_quote`: 공고 페이지에서 제목이나 마감을 확인한 문장이다.

## 5. 코드 검증과 분류

### 5.1 제거

| 사유 | 조건 |
|---|---|
| `over_limit` | 20건을 넘는 답 |
| `duplicate` | 프로젝트+주최+제목 정규화가 같은 항목. 같은 공모전이라도 프로젝트가 다르면 따로 추천한다 |
| `seen` | 이미 보낸 항목 (기록 유지 120일) |
| `expired` | 마감이 오늘보다 이전 |
| `invalid_link` | 링크가 404·410이거나, DNS가 실패하거나, 본문에 공고명이 없음 |
| `ineligible` | 에이전트가 `eligible: no`로 판정 |
| `unknown_project` | `project_id`가 카드에 없음 |

### 5.2 ⚠ 규정 확인 필요로 내리는 조건

에이전트가 매긴 `tier`보다 아래 규칙이 우선한다. 사유는 모두 `cautions`에 모아 화면에 보인다.

1. `prior_award_banned`가 yes인데, 프로젝트 이력에 `award`가 `있음` 또는 `확인 안 됨`인 항목이 있다.
2. `unpublished_required`가 yes인데, 프로젝트 이력이 하나라도 있고 `tier`가 `remix`가 아니다.
3. `duplicate_banned`가 yes인데, `award`가 `심사 중` 또는 `확인 안 됨`인 이력이 있다.
4. `rights_transfer`가 yes다. 수상하면 이후 같은 작품을 재활용하지 못할 수 있다.
5. 카드의 `rights.transfer`가 `있음` 또는 `확인 안 됨`이고 `tier`가 `remix`가 아니다.
6. 팀 작품인데 `team_consent`가 `필요`다. 또는 `team_allowed`가 no다.
7. `eligible`이 unknown이다.
8. `region_limited`가 yes인데 `applicant.regions`가 비어 있다.

분류는 바꾸지 않고 참고 사항(`notes`)만 붙이는 경우는 다음과 같다.

- 팀 작품의 `team_consent`가 `구두 동의`이다: "제출 전 팀원 서면 동의 권장"
- 카드의 `rights.transfer`가 `없음`이 아닌데 `tier`가 `remix`이다: "원작의 이용 허락 범위 확인"
- 규정 값 가운데 unknown이 있다: 확인하지 못한 규정 이름. 모두 unknown이면 "첨부 요강 확인 필요"

### 5.3 마감 임박 다시 알림

보낸 항목은 발송 기록의 `watch`에 주최, 제목, 링크, 마감일과 함께 남긴다. `bot-state` 브랜치는 공개되므로 프로젝트 이름은 남기지 않고, 화면에 보일 때 카드와 다시 맞춰 찾는다. 실행할 때마다 마감이 오늘부터 7일 안에 들어온 항목을 한 번만 다시 알린다. 마감이 지난 항목은 `watch`에서 지운다. 주 1회 실행이므로 마감 7일 전 창에 한 번 걸린다.

## 6. 발송 형식

디스코드 메시지는 하나로 보낸다.

- 본문(1,900자 이내)
  - 제목 줄: `🧩 프로젝트 레이더 · 12월 14일(월)`
  - 분류별 개수: 🟢 바로 제출 · 🟡 보완 후 제출 · 🔵 자산 재활용 · ⚠ 규정 확인
  - ⏰ 마감 임박 다시 알림 목록
  - 🔵와 ⚠ 항목은 한 줄 목록으로 보인다. ⚠ 항목에는 첫 번째 사유를 붙인다.
- 임베드: 링크 검증이 `verified`인 🟢·🟡 카드 최대 8개. 나머지 🟢·🟡는 본문 목록에 "⚠ 원문 확인 필요"를 붙여 싣는다.
  - 이름: `🟡 [가상 산책 지도] 공모전 이름 · ~01/15`
  - 값: 재활용 자산 → 보완 작업(약 N일) → 제출 형식 → 링크
- PDF 첨부: 항목마다 재활용 자산, 보완 작업, 제출 형식, 응모 자격, 규정 원문 인용, 근거 문장을 모두 싣는다.

에이전트가 실패하면 원인과 구글 뉴스 단서를 담은 메시지를 보낸다. 이때는 새 항목을 발송 기록에 남기지 않는다. 다만 마감 임박 다시 알림은 에이전트 결과와 상관없이 실패 메시지에도 싣고, 다시 알렸다고 기록한다.

## 7. 파일 구조

```
common/news.py          구글 뉴스 RSS 단서 (opportunity_radar/inputs.py에서 옮김)
common/text.py          두 제품이 함께 쓰는 글자 수 제한·날짜·링크·공고 식별 함수 (opportunity_radar에서 옮김)
project_radar/
  __init__.py, __main__.py
  portfolio.py          카드 읽기·검증 (환경변수 우선, --portfolio 파일은 로컬 미리보기용)
  portfolio.example.json
  inputs.py             사이트 목록, 뉴스 검색어, 입력 묶음
  schema.py             에이전트 출력 스키마
  prompt.md             조사 지시문
  checks.py             제거·⚠ 규칙·정렬·다시 알림
  render.py             디스코드 본문·임베드, PDF용 마크다운
  app.py                실행 흐름
  tests/
.github/workflows/project_radar.yml
```

`opportunity_radar/inputs.py`의 `news()`는 `common/news.py`로 옮기고, 기회 레이더는 그것을 불러 쓴다. 두 제품이 같은 함수를 쓰게 하려는 것이며 동작은 바꾸지 않는다.

## 8. 워크플로

- 예약: `17 23 * * 0` (월요일 08:17 KST). 정각을 피한다. GitHub 예약은 누락될 때가 있고 주 1회 실행은 한 번 빠지면 일주일이 비므로, `47 5 * * 1` (월요일 14:47 KST)에 예비 실행을 둔다. 같은 주에 이미 정상 발송했으면 에이전트를 부르지 않고 끝낸다. 아침 실행에서 에이전트가 실패했으면 예비 실행이 다시 시도한다.
- 수동 실행 입력: `force`.
- 순서는 기회 레이더와 같다. Python 3.12와 Node 22를 설치하고, Claude Code CLI와 나눔고딕을 설치한다. 테스트를 돌린 뒤 `bot-state` 작업 트리를 준비하고 `python -m project_radar --state _state/project.json --out reports`를 실행한다. 마지막으로 기록을 커밋한다.
- 보고서는 아티팩트로 올리지 않는다. 공개 저장소의 아티팩트는 GitHub에 로그인한 누구나 받을 수 있어서, Secrets에 둔 프로젝트 정보가 새어 나간다. PDF는 디스코드로만 보낸다. 기회 레이더 워크플로의 아티팩트 단계도 같은 이유로 없앤다.
- 기록 푸시 충돌 대비: 두 워크플로가 같은 `bot-state` 브랜치에 푸시하므로, 푸시가 거절되면 원격을 받아 리베이스한 뒤 한 번 더 푸시한다. 두 제품은 서로 다른 파일만 바꾸므로 리베이스 충돌은 생기지 않는다. 기회 레이더 워크플로에도 같은 처리를 넣는다.
- 환경변수
  - `CLAUDE_CODE_OAUTH_TOKEN`
  - `PROJECT_PORTFOLIO_JSON`
  - `DISCORD_WEBHOOK_URL` (`PROJECT_DISCORD_WEBHOOK_URL`이 있으면 그것)
  - `PROJECT_MODEL` (저장소 변수, 선택)
  - `REPORT_FONT`, `PYTHONUTF8`
- 에이전트 실행: `max_turns=70`, `effort="medium"`, 도구는 WebSearch와 WebFetch만 쓴다.
- `tests.yml`에 `project_radar/tests` 묶음을 더한다.

## 9. 테스트 방침

네트워크와 에이전트는 모두 주입한 가짜로 대신한다.

- `portfolio`: 정상 카드 통과, 버전·필수 칸·허용 값 오류, 환경변수 우선.
- `schema`: 모든 객체가 닫혀 있고 모든 필드가 필수인지.
- `inputs`: 입력 묶음의 키, 이미 보낸 목록 200개 제한.
- `checks`: 제거 사유 7가지, ⚠ 규칙 8가지 각각, 구두 동의 경고, 정렬(마감 빠른 순), 다시 알림(7일 창, 한 번만, 지난 항목 삭제).
- `render`: 본문 1,900자 이내, 임베드 개수·길이 한도, 빈 결과 문구, 실패 문구.
- `app`: 미리보기는 기록을 바꾸지 않음, 발송 후 `seen`·`watch` 기록, 같은 주에 두 번 보내지 않음, 에이전트 실패 시 단서 발송과 기록 생략 뒤 재시도, 기록 파일에 프로젝트 이름이 남지 않음.
- `common/news`: 옮긴 뒤에도 기존 기회 레이더 테스트가 그대로 통과해야 한다.
- 실제 미리보기: 토큰 없이 `python -m project_radar --dry-run --portfolio project_radar/portfolio.example.json`을 실행해 종료 코드 0, 실패 문구, PDF 생성을 확인한다.

## 10. 위험과 한계

- 요강이 PDF나 HWP 첨부로만 있으면 에이전트가 규정을 읽지 못할 수 있다. 이때 규정 값은 unknown이 되고, 화면에 "요강 첨부 확인 필요"라고 적는다.
- 수상 이력과 권리 상태를 모르면 ⚠가 많이 나온다. 카드의 `확인 안 됨`을 채울수록 🟢·🟡가 늘어난다.
- 구두 동의는 기록으로 남지 않는다. 실제 제출 전에는 서면 동의를 받도록 안내한다.
- 공모전 사이트 상당수가 로그인이나 robots.txt로 막혀 있다. 링크 검증이 `unverified`이면 카드에 "⚠ 원문 확인 필요"를 붙이고 임베드에서 뺀다.

## 11. 완료 기준

1. 위 테스트와 기존 테스트(공용, 기회 레이더, 아이디어 레이더)가 모두 통과한다.
2. 토큰 없이 돌린 실제 미리보기가 종료 코드 0으로 끝나고 PDF를 만든다.
3. 사용자가 Secrets에 카드를 등록하고 수동 실행했을 때, 디스코드에 메시지 하나와 PDF가 오고 `bot-state`에 `project.json`이 생긴다.
