# Codex 제거·Claude 이전·두 레이더 개선 설계

- 작성일: 2026-12-10
- 상태: 사용자 검토 대기
- 대상: `main` (`c20854f`, PR #7 병합 시점)

## 1. 배경

### 1.1 요청

1. Codex가 제어하던 부분을 저장소와 PC에서 모두 걷어내고, Claude가 실행과 유지보수를 맡는다.
2. 파일이 많고 구조가 지저분하므로 정리한다.
3. 기회 레이더는 사용자의 전공·어학·자격증·희망 직무를 실제로 대조해서 맞는 공고만 보여 주고, 공고를 최대한 여러 사이트에서 가져온다.
4. 아이디어 레이더는 AI가 아이디어를 변형하지 않고, 해당 아이템이 **어떻게 사업화·개발되었는지 그 구조**(데이터 확보·가공·개발·검증, 사용한 툴과 플랫폼)를 핵심만 짚어 보여 준다.

### 1.2 현재 상태 (2026-12-10 조사)

| 제품 | 실행 | LLM | 비고 |
|---|---|---|---|
| 아이디어 레이더 | 매일 12:00, PC 예약 작업 `IdeaRadar-Daily` | Codex CLI + ChatGPT 구독, 하루 5회 호출 | 설치본 `AppData\Local\IdeaRadar`는 PR #4 브랜치에 멈춰 있음 |
| 아이디어 레이더(백업) | 매일 12:00, GitHub Actions | 없음 | 저장소 변수 `IDEA_LOCAL_ENABLED`가 `true`이면 건너뜀 |
| 기회 레이더 | 매일 09:00, GitHub Actions | 없음 | 로컬 모드용 Codex 웹 검색 코드는 쓰이지 않음 |

문제점:

- 루트에 파이썬 파일 20개가 구분 없이 놓여 있고, 옛 해외 다이제스트(`daily_digest.py`, `llm_enrich.py`, `kr_check.py`)가 남아 있다. 아이디어 레이더는 `daily_digest.py`의 도우미 함수 5개를 아직 쓴다.
- 기회 레이더 워크플로 YAML 안에 파이썬 약 100줄이 직접 들어 있다.
- 기회 레이더의 직무 점수는 키워드 일치로만 계산한다. 본문에 '영어'가 있으면 언어 점수를 주므로 "중국어 필수, 영어 우대" 공고도 상위에 오른다. 지원 자격을 읽고 걸러내는 단계가 없다.
- 아이디어 레이더의 2~5단계(후보 비교·피벗·재검토·심화)는 AI가 새 아이디어를 만들어 내는 구조여서, 사용자가 원하는 "실제 사례의 실행 구조"와 다르다.

## 2. 결정 사항

| 항목 | 결정 |
|---|---|
| LLM 실행 | GitHub Actions에서 Claude Code CLI를 헤드리스로 실행. 인증은 구독 토큰 `CLAUDE_CODE_OAUTH_TOKEN` |
| 저장소 구조 | 한 저장소 안에 `idea_radar/`, `opportunity_radar/`, 공용 `common/` 패키지 |
| 공용 모듈 범위 | Claude 호출(`common/claude_llm.py`)만 공용으로 둔다. 두 제품의 HTTP 수집과 디스코드 발송은 구현과 안전장치가 달라서 합치지 않는다 |
| 기회 레이더 Codex 탐색 | 1단계에서 삭제. 2단계에서 Claude 웹 검색으로 다시 설계 |
| 진행 방식 | 3단계로 나누고 단계마다 PR을 따로 만든다 |
| 개인 프로필 | 공개 저장소에 커밋하지 않는다. GitHub Secrets `OPPORTUNITY_PROFILE_JSON`으로만 전달 |
| 발송 시각·채널 | 유지 (기회 09:00, 아이디어 12:00, 기존 웹훅) |
| 구독 사용량 | Pro 요금제 기준. 단계마다 하루 호출량 상한을 코드에 둔다 |

## 3. 단계 구성

| 단계 | 목표 | 사용자 체감 변화 |
|---|---|---|
| 1. 구조 정리와 Claude 이전 | Codex 제거, 패키지 구조, 워크플로 정리 | 아이디어 레이더의 분석 모델이 GPT에서 Claude로 바뀜. 기능과 형식은 그대로 |
| 2. 기회 레이더 개선 | 프로필 기반 자격 판정, 수집 사이트 확대 | 맞지 않는 공고가 빠지고, 지원 가능 여부별로 나뉘어 옴 |
| 3. 아이디어 레이더 개선 | 사업화 구조 분석 카드 | 피벗 아이디어 대신 실제 사례의 실행 구조가 옴 |

1단계는 동작을 바꾸지 않는 것이 목표다. 그래야 문제가 생겼을 때 구조 변경과 기능 변경을 나눠서 추적할 수 있다.

## 4. 1단계: 구조 정리와 Claude 이전

### 4.1 폴더 구조

```
Idea-radar/
├── .github/workflows/   tests.yml · idea_radar.yml · opportunity_radar.yml
├── common/              __init__.py · claude_llm.py · tests/
├── idea_radar/          __init__.py · __main__.py · 기존 모듈 · web.py · tests/
├── opportunity_radar/   __init__.py · __main__.py · 기존 모듈 · receipts.py · tests/
├── docs/                specs/ · plans/ · idea-ladder-prompt.md
├── CLAUDE.md
├── README.md
├── requirements.txt
└── .gitignore
```

- 세 폴더 모두 정식 파이썬 패키지로 만든다. 모듈끼리는 상대 import(`from . import state`)를 쓰고, 실행은 `python -m idea_radar`, `python -m opportunity_radar`로 한다.
- 테스트는 각 패키지 안의 `tests/`에 두고, 저장소 루트에서 `python -m unittest discover -s <패키지>/tests -t .`로 실행한다.
- `requirements.txt`는 하나로 합친다(`reportlab==4.4.9`). Claude Code CLI는 워크플로에서 따로 설치한다.

### 4.2 옮기는 파일

| 현재 | 이동 후 | 변경 |
|---|---|---|
| `kr_digest.py`, `kr_sources.py`, `idea_ladder.py`, `idea_development.py`, `development_report.py`, `market_evidence.py`, `link_check.py`, `pdf_report.py`, `report_delivery.py`, `seen_state.py` | `idea_radar/` | import 경로만 수정 |
| `daily_digest.py`의 `clean`, `fetch`, `parse_xml`, `UA`, `gather_evidence`(와 이것이 쓰는 앱스토어·네이버 검색 함수) | `idea_radar/web.py` | 함수 내용은 그대로 |
| `tests/*.py` (아래 삭제 대상 제외) | `idea_radar/tests/` | import·patch 경로만 수정 |
| `opportunity_radar/tests/*.py` | 그대로 | 패키지 import로 수정, Codex 관련 사례 삭제 |
| `idea_ladder_prompt.md` | `docs/idea-ladder-prompt.md` | 없음 |

### 4.3 삭제하는 파일

| 파일 | 이유 |
|---|---|
| `codex_llm.py`, `opportunity_radar/codex_client.py` | `common/claude_llm.py`로 대체 |
| `local_runner.py`, `send_report.py`, `scripts/install-task.ps1`, `scripts/run-local.ps1` | PC 예약 실행 전용. 클라우드로 옮기면 필요 없음 |
| `opportunity_radar/discovery.py` | 쓰이지 않던 Codex 웹 검색 탐색. `FIELDS` 상수만 `cloud_discovery.py`로 옮긴다 |
| `daily_digest.py`, `llm_enrich.py`, `kr_check.py` | 옛 해외 다이제스트. 쓰이는 도우미 함수를 옮긴 뒤 삭제 |
| `tests/test_codex_transport.py`, `tests/test_local_runner.py`, `tests/test_llm_enrich.py` | 위 파일과 함께 삭제. Claude 전송 테스트는 새로 작성 |
| `.env.example`, `opportunity_radar/.env.example` | 로컬 실행은 미리보기용으로만 남고, 환경변수는 README에 정리 |
| `opportunity_radar/requirements.txt`, `opportunity_radar/README.md` | 루트 파일로 통합 |
| `docs/superpowers/` (9월 설계·계획 문서) | git 기록에 남아 있으므로 삭제 |
| `.github/workflows/daily_digest.yml`, `opportunity_tests.yml` | 새 워크플로로 대체 |

`opportunity_radar/radar.py`에서는 클라우드가 아닌 실행 경로(Codex 탐색, `--check`의 Codex 확인, `--no-llm`, `OPPORTUNITY_LLM_MODE`·`OPPORTUNITY_MODEL`·`OPPORTUNITY_CODEX_BIN` 설정)를 지우고, 클라우드 모드를 기본 동작으로 만든다.

### 4.4 Claude 전송 모듈 `common/claude_llm.py`

지금 Codex 모듈과 같은 인터페이스를 제공해서, 호출하는 쪽은 import만 바꾸면 되게 한다.

```python
class ClaudeError(RuntimeError): ...            # 호출 쪽이 LLM 없는 보고서로 넘어가는 신호
def is_available() -> bool: ...                 # CLI가 있고 인증 정보가 있으면 True
class ClaudeClient:
    def __init__(self, model=None): ...         # CLI·인증 확인, usage 기록 목록 준비
    def generate(self, system, payload, schema, effort, tools=()) -> dict: ...
```

`generate`는 빈 임시 폴더에서 다음과 같이 실행한다.

```
claude -p --output-format json --json-schema <schema>
       --system-prompt <안전 지시문 + system>
       --tools <tools, 기본은 빈 문자열> --effort <effort> --model <model>
       --strict-mcp-config --max-turns <상한>
입력(stdin): {"data": payload}
```

- 결과 JSON의 `structured_output`이 없거나, 오류로 끝났거나, 시간이 초과되면 `ClaudeError`를 던진다. 원문 stderr는 비밀값이 섞일 수 있으므로 기록하지 않는다.
- 하위 프로세스 환경변수는 허용 목록으로만 넘긴다. 인증은 `CLAUDE_CODE_OAUTH_TOKEN`만 넘기고, `ANTHROPIC_API_KEY`와 디스코드 웹훅 같은 다른 비밀값은 넘기지 않는다. API 키가 섞여 들어가 의도치 않게 API 요금이 나가는 일을 막기 위해서다.
- 저장소의 설정 파일·`CLAUDE.md`·MCP 서버를 읽지 않도록 빈 임시 폴더를 작업 폴더로 쓴다. 정확한 플래그(설정 파일 무시, 세션 저장 끄기, 웹 도구 자동 허용)는 계획 단계에서 공식 문서로 확인한다.
- 호출마다 토큰 사용량을 `[LLM] provider=claude auth=subscription model=… input_tokens=… output_tokens=…` 형식으로 stderr에 남기고 `usage`에 쌓는다. 지금 보고서 JSON에 사용량을 저장하는 방식을 그대로 유지하기 위해서다.
- 모델은 환경변수(`IDEA_MODEL`, 2단계부터 `OPPORTUNITY_MODEL`)로 바꿀 수 있고, 워크플로에서는 저장소 변수로 넘긴다.
- 기존 Codex 모듈의 `effort` 값(`low`·`medium`·`high`)은 Claude Code의 `--effort` 값과 같은 이름이라 그대로 넘긴다.

아이디어 레이더의 `idea_ladder.py`는 `codex_llm` 대신 `common.claude_llm`을 쓰고, `IDEA_LLM_MODE`의 값은 `claude`·`off`로 바꾼다.

### 4.5 워크플로

| 파일 | 실행 | 단계 |
|---|---|---|
| `tests.yml` | PR, `main` push | Ubuntu·Windows × Python 3.11·3.12에서 세 패키지 테스트 |
| `idea_radar.yml` | 매일 03:00 UTC(12:00 KST), 수동 실행 | 체크아웃 → Python·한글 글꼴·Claude Code 설치 → 테스트 → 발송 기록 캐시 복원 → `python -m idea_radar` → 캐시 저장 → 보고서 파일을 Actions 아티팩트로 30일 보관 |
| `opportunity_radar.yml` | 매일 00:00 UTC(09:00 KST), 수동 실행 | 지금과 같다. 다만 YAML 안의 수신 확인·요약 코드를 `opportunity_radar/receipts.py`로 옮기고 `python -m opportunity_radar.receipts`로 호출한다 |

- `idea_radar.yml`의 예약 실행은 지금 백업 워크플로처럼 저장소 변수 `IDEA_LOCAL_ENABLED`가 `true`이면 건너뛴다. 수동 실행은 항상 돈다. 이 장치로 전환 기간에 PC와 클라우드가 동시에 보내는 일을 막는다.
- 보고서 아티팩트는 PC 설치본의 `reports/` 폴더를 대신한다.

### 4.6 전환 순서

1. 브랜치에서 구현하고 테스트를 통과시킨다.
2. 사용자가 앱 터미널에서 `claude setup-token`을 실행하고, 토큰을 Secrets `CLAUDE_CODE_OAUTH_TOKEN`에 등록한다. 토큰은 비밀값이라 Claude가 다루지 않는다.
3. PR을 병합하고 `idea_radar.yml`을 수동 실행한다. 디스코드 메시지, PDF 첨부, 로그의 `[LLM] provider=claude` 줄을 확인한다.
4. 확인되면 사용자의 승인을 받아 PC의 예약 작업 `IdeaRadar-Daily`를 삭제한다. 설치본 폴더 `AppData\Local\IdeaRadar`(비밀값이 든 `.env`와 9월 이후 보고서 포함)는 보관할지 지울지 그때 사용자가 정한다.
5. 저장소 변수 `IDEA_LOCAL_ENABLED`를 지우거나 `false`로 바꿔 클라우드 예약 실행을 켠다.

### 4.7 `CLAUDE.md`

Claude가 이 저장소를 맡을 때 따를 규칙을 적는다.

- 폴더 구조와 각 패키지의 진입점, 테스트 실행 명령
- 사용자에게 보이는 문자열과 로그는 한국어로 쓴다
- 비밀값과 개인 프로필을 커밋하지 않는다. 프로필은 Secrets에만 있다
- 워크플로 예약 시각과 저장소 변수의 의미
- 이 PC에서 작업할 때의 제약: 셸 작업 폴더가 매번 초기화되고, Git 푸시는 사용자가 터미널에서 실행한다

### 4.8 1단계 검증

- 기존 테스트를 새 구조로 옮긴 뒤 모두 통과해야 한다. 옮기기 전과 후의 테스트 수를 비교해서, 삭제 대상 테스트 외에는 줄지 않았는지 확인한다.
- `common/claude_llm.py`는 가짜 `claude` 실행 파일로 명령 인자, 환경변수 허용 목록, `structured_output` 누락·오류 종료·시간 초과 처리를 테스트한다.
- 아이디어 레이더 미리보기(`python -m idea_radar --dry-run --no-llm`)와 기회 레이더 미리보기(`python -m opportunity_radar --dry-run`)가 실제 출처를 대상으로 정상 종료해야 한다.
- 실제 Claude 호출은 전환 순서 3번의 수동 실행에서 확인한다.

## 5. 2단계: 기회 레이더 개선

### 5.1 목표

인턴·일경험·채용 공고를 사용자의 실제 자격과 대조해서, 지원할 수 없는 공고는 빼고 나머지를 "지금 지원 가능"과 "무엇이 더 필요한지"로 나눠 보여 준다. 공고는 공공기관 채용을 중심으로 민간 채용 사이트까지 넓혀서 모은다. 공모전·대외활동 메시지는 이번 단계에서 바꾸지 않는다.

### 5.2 프로필 v2 (Secrets `OPPORTUNITY_PROFILE_JSON`)

공개 저장소의 `career_profile.json`은 형식 예시로만 남기고 실제 값은 Secrets에서 읽는다. 필드는 다음과 같다.

| 묶음 | 필드 |
|---|---|
| 학력 | 1·2전공, 현재 학년, 졸업 예정 연월 |
| 어학 | 사용 가능한 언어 목록, 보유한 시험 점수(점수·취득일), 응시하면 받을 수 있는 예상 수준 |
| 자격 | 보유 자격증, 취득 예정 자격증(예정 시기) |
| 역량 | 툴·기술, 경험(한 줄 요약 목록) |
| 희망 | 직무 우선순위, 기관 유형 우선순위, 근무 형태, 지역 |
| 제외 | 지원하지 않을 조건 목록 |

### 5.3 수집 확대

| 경로 | 대상 | 조건 |
|---|---|---|
| 공공 채용 API | 공공기관 채용정보(잡알리오), 고용24 채용·일경험 | API 키가 Secrets에 있을 때만 사용. 발급처와 절차는 계획 단계에서 공식 문서로 확인해 안내 |
| Claude 웹 검색 | 잡코리아, 원티드, 사람인, 인크루트, 캠퍼스픽, 슈퍼루키, 링커리어, KOTRA, 월드잡플러스, 링크드인 등 | 프로필의 희망 직무·기관 유형으로 검색어를 만들고, 사이트가 한쪽으로 쏠리지 않게 나눠 검색 |
| 기존 경로 | `sources.json` 25개 출처, Bing·네이버 웹 검색 | 그대로 유지 |

Claude 웹 검색은 공고 목록을 `FIELDS` 형식으로 돌려주고, 기존 `verify`·`net` 모듈이 원문 페이지를 다시 확인한 공고만 다음 단계로 넘긴다. 로그인해야 보이는 공고와 이미지·PDF에만 조건이 적힌 공고는 놓칠 수 있다.

### 5.4 자격 판정

1. 규칙으로 후보를 먼저 좁힌다: 유형(인턴·일경험·채용), 마감, 중복, 지역.
2. Claude가 공고 원문을 10건씩 묶어 읽고, 공고마다 다음을 JSON으로 돌려준다.
   - 추출한 지원 자격: 필수 언어, 어학 점수, 자격증, 전공, 학력·졸업 조건, 경력, 근무지
   - 프로필과 대조한 분류와 이유
   - 부족한 항목(무엇을, 언제까지)
   - 희망 직무와의 연결 이유 한두 줄
3. 코드가 추출된 자격에 고정 규칙을 한 번 더 적용한다. LLM이 실수해도 결과가 뒤집히지 않게 하기 위해서다.
   - 사용 가능한 언어 밖의 언어가 필수이면 제외
   - 졸업자·졸업예정자 조건이 졸업 예정 시기와 맞지 않으면 시기 미도래
   - 경력 연수가 필수이면 제외

| 분류 | 기준 |
|---|---|
| ✅ 지금 지원 가능 | 현재 자격으로 필수 요건을 모두 충족 |
| 🟡 시험만 보면 가능 | 어학 점수만 부족하고, 응시하면 받을 수 있는 수준 |
| 🟠 자격 보완 필요 | 취득 예정 자격증이나 그 밖의 자격이 필요 |
| ⏸ 시기 미도래 | 졸업 조건 때문에 아직 지원할 수 없음 |
| ❌ 제외 | 언어·경력·전공 등 필수 요건을 맞출 수 없음 (메시지에는 개수만 표시) |

✅ 안에서는 기관 유형(공공기관 인턴 > 공공기관 채용 연계 > 무역·물류·KOTRA 유사 > 공공기관 취업에 도움이 되는 직무), 직무 연결, 마감 임박, 지역 순서로 정렬한다.

### 5.5 발송 형식

인턴·일경험·채용 메시지를 다음 순서로 바꾼다.

1. ✅ 추천 카드 최대 10개: 기관·직무·마감·연결 이유·가산점 해당 여부
2. 🟡·🟠·⏸ 목록: 공고마다 한 줄로 "무엇이 부족한지"를 표시
3. 자격 로드맵 한 줄: 지금 쌓인 공고 기준으로 어떤 자격이나 점수를 먼저 갖추면 지원 가능한 공고가 몇 건 늘어나는지
4. 첨부 PDF: 전체 판정 결과, 추출한 자격 요건, 근거 링크

### 5.6 사용량 상한과 실패 처리

- 하루 판정 공고 수는 최대 40건(10건씩 4회), Claude 웹 검색 탐색은 하루 최대 6회로 시작한다. 실제 사용량을 보고 조정한다.
- Claude 호출이 실패하면 지금의 규칙 점수로 순위를 매기고 메시지에 경고를 붙인다. 이때도 제2외국어 필수 같은 제외 조건은 정규식으로 검사해서 걸러 낸다.

### 5.7 검증

- 가짜 Claude 클라이언트로 분류·정렬·발송 형식을 테스트한다.
- "중국어 필수, 영어 우대" 같은 실제 실패 사례를 회귀 테스트로 고정한다.
- 고정 규칙(언어·졸업 시기·경력)은 LLM 없이 단위 테스트한다.

## 6. 3단계: 아이디어 레이더 개선

### 6.1 목표

AI가 아이디어를 변형하는 단계를 없앤다. 대신 국내에서 새로 나온 아이템 중 하루 2개를 골라, 그 아이템이 **어떻게 만들어지고 사업화되었는지** 실행 구조를 조사해서 보여 준다. 사용자가 비슷한 부류의 아이디어에 같은 구조를 그대로 적용할 수 있을 만큼 구체적이되, 설명은 핵심만 남긴다.

### 6.2 파이프라인

| 단계 | 지금 | 3단계 이후 |
|---|---|---|
| 수집·정리 | 국내 뉴스·매체·앱 차트 | 그대로 |
| 1. 아이템 카드 | Claude가 신규 서비스 분류 | 그대로 |
| 2~5. 후보 비교·피벗·재검토·심화 | AI가 대안 아이디어를 만들고 평가 | **삭제** |
| 선정 | 없음 | 코드가 2개를 고른다: 만든 주체가 스타트업·개인·소규모 팀이고, 보도 매체 2곳 이상·성과 수치·앱 차트 진입 중 하나 이상의 신호가 있는 아이템 |
| 구조 분석 | 없음 | 아이템마다 Claude가 웹 검색·웹 페이지 읽기로 조사해 구조 카드를 만든다 |

조건을 만족하는 아이템이 2개보다 적은 날에는 있는 만큼만 분석하고, 기준에 못 미치는 아이템으로 억지로 채우지 않는다.

`idea_development.py`와 `market_evidence.py`(수요·트렌드 뉴스 수집)는 새 흐름에서 쓰이지 않으면 삭제한다.

### 6.3 구조 카드

| 칸 | 내용 |
|---|---|
| 개요 | 서비스명, 만든 팀(규모·배경), 개발 기간 |
| 문제 | 어떤 불편을 누구에게서 풀었는지 |
| 데이터 | 데이터 이름, 제공처, 확보 방법(공개 다운로드·API 신청·제휴·직접 수집), 승인 절차와 걸린 시간 |
| 가공 | 데이터를 서비스 기능으로 바꾼 방법 |
| 개발 | 사용한 기술·툴·플랫폼(노코드, 프레임워크, 미니앱 플랫폼 등) |
| 출시·확산 | 첫 출시 채널, 사용자가 모인 경로 |
| 검증 | 사용자 검증 방법과 지표 |
| 수익 | 수익 구조 |
| 재활용 | 이 구조를 한 줄로 요약하고, 같은 구조를 쓸 수 있는 아이디어 유형 2~3개 |
| 근거 | 출처 링크와 각 출처가 뒷받침하는 칸 |

- 모든 칸은 출처가 있어야 한다. 출처가 없는 칸은 코드가 "확인 안 됨"으로 바꾼다. 추측으로 빈칸을 채우지 않게 하기 위해서다.
- 디스코드에는 카드 2장을 칸마다 한 줄로 요약해 보내고, 오늘 수집한 아이템 목록은 지금처럼 이어서 보낸다. PDF에는 카드 전문과 출처를 담는다.

### 6.4 사용량 상한과 실패 처리

- 하루 Claude 호출은 아이템 카드 1회와 구조 분석 2회다. 구조 분석 1회의 웹 검색·페이지 읽기 횟수는 `--max-turns`로 제한한다.
- 구조 분석이 실패한 아이템은 "조사 실패"로 표시하고 넘어간다. 둘 다 실패하면 아이템 목록만 보낸다.

### 6.5 검증

- 가짜 Claude 클라이언트로 선정 규칙, 카드 스키마 검증, 출처 없는 칸의 "확인 안 됨" 처리, 디스코드·PDF 렌더링을 테스트한다.
- 첫 실제 실행 결과를 사용자와 함께 보고 카드 항목과 길이를 조정한다.

## 7. 위험과 한계

- Claude Code CLI의 플래그나 출력 형식이 바뀔 수 있다. 워크플로에서 CLI 버전을 고정하고, 올릴 때는 테스트를 먼저 돌린다.
- 구독 사용량은 대화로 쓰는 Claude와 한도를 함께 쓴다. 단계마다 상한을 두고, 한도에 자주 걸리면 상한을 낮추거나 요금제를 바꿔야 한다.
- 구독 토큰(`claude setup-token`)의 유효 기간은 계획 단계에서 확인한다. 인증이 실패하면 LLM 없는 보고서로 내려가고, 메시지에 토큰을 다시 만들라는 경고를 붙인다.
- 국내 채용 사이트는 로그인 벽이나 검색 미노출로 공고를 놓칠 수 있다. 공공 채용 API 키가 없으면 공공기관 공고도 웹 검색에 의존한다.
- LLM 판정과 조사는 틀릴 수 있다. 자격 판정은 코드의 고정 규칙으로, 구조 카드는 출처 강제로 보완한다. 최종 지원 여부는 사용자가 원문으로 확인해야 한다.
- 공개 저장소의 예약 워크플로는 60일 동안 커밋이 없으면 GitHub가 자동으로 끈다.

## 8. 완료 기준

| 단계 | 기준 |
|---|---|
| 1 | Codex 관련 파일과 PC 예약 작업이 없다. 루트 항목이 9개 이하다. 세 패키지 테스트가 모두 통과한다. `idea_radar.yml` 수동 실행에서 Claude 분석 결과가 디스코드와 PDF로 온다. 기회 레이더 09:00 발송이 지금과 같은 형식으로 온다 |
| 2 | 인턴·일경험·채용 메시지가 다섯 분류로 나뉘어 온다. 제2외국어 필수 공고가 추천에 나타나지 않는다. 출처 수가 늘었음을 실행 요약에서 확인할 수 있다 |
| 3 | 아이디어 레이더 메시지에 구조 카드 2장이 오고, 모든 칸에 출처나 "확인 안 됨"이 붙어 있다. 피벗·파생 아이디어가 더 이상 오지 않는다 |
