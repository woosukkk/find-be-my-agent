# find-mcp

핀드(find) MCP 서버 — 공모전·인턴(지원서)·기술 소식을 찾고, 내 조건으로 판정하고, 진행할 일을 돕는다.
같은 서버를 **웹앱**(`../find-web`, HTTP API), **빌더 에이전트**, **다른 AI**(Claude 등, MCP)가 함께 쓴다.

- 판정(자격·적용·일정 충돌)은 규칙 코드라 같은 `as_of`면 결과가 늘 같다.
- Claude(`ANTHROPIC_API_KEY`가 있을 때)는 요청 분류·공고 추출·프로필 추출·도우미 답변에만 쓰고, 없거나 실패·거절이면 규칙으로 대신한다(답의 `source`: `llm` / `rules`). 모델 `claude-opus-5-5`, 거절 시 서버 측 대체(`fallbacks: "default"`).
- 프로필(나이·학교·일정)은 호출 인자로만 받고 서버에 저장하지 않는다.

## MCP 도구
| 도구 | 하는 일 |
|---|---|
| `list_categories` | 기본 카테고리(지원서·공모전·기술)와 판정 방식 |
| `search(as_of, category?, query?)` | 마감 안 지난 항목을 마감순으로 |
| `check(profile, ids, as_of)` | 자격(지원서·공모전) 또는 적용 가능(기술) 판정 + 일정 충돌 → 가능 / 확인 필요 / 불가 + 근거 |
| `analyze_posting(text, profile, as_of)` | 붙여 넣은 공고 본문을 추출(Claude·규칙)해 바로 판정 |
| `classify(text)` | 요청 분류 → category, intent(search·todo·paste·add_category·profile·other), query |
| `extract_profile(text, as_of)` | 말에서 프로필의 바뀐 칸만 `{changes}` |
| `draft_category(text)` | 새 관심 분야 초안 `{key, label, judge, about}` |
| `assist(card, kind, message?, history?)` | 진행 카드 도우미. kind: `checklist` · `ideas`(공모전 5개·지원서 A/B·기술 3안) · `chat` |
| `export_ics(ids, as_of)` | 스냅샷 항목의 마감 캘린더(.ics) |
| `my_cards(decision?, token)` | **내** 카드 목록(앱 데스크와 같은 것) |
| `decide(item_id, decision, token)` | 내 카드 결정(진행·나중에·빼기, null=되돌리기). 진행이면 앱에 세션이 생긴다 |

`my_cards`·`decide`는 앱 데스크의 [외부 AI 연결 토큰]으로 발급한 토큰이 필요하다(`token` 인자 또는 `FIND_TOKEN` 환경변수). DB에는 토큰의 SHA-256 해시만 있다.

## 웹앱용 HTTP API (`--http` 모드, 같은 함수)
`GET /api/search` · `POST /api/check` · `POST /api/analyze` · `POST /api/classify` · `POST /api/profile-extract` · `POST /api/category-draft` · `POST /api/assist`(+ `me`: 그때만 쓰는 바쁜 기간·사실·나.md·분야 기준) · `POST /api/criteria`(관심 분야 기준 말로 정하기) · `GET /api/auto`(매일 자동 수집 켜짐 여부) · `POST /api/ics`. 어느 것도 사용자 데이터를 저장하지 않는다(저장은 웹앱이 로그인 세션으로 Supabase에).

## 실행
```powershell
uv venv; uv pip install "mcp[cli]" anthropic pytest
.venv\Scripts\python -m pytest -q          # 테스트
.venv\Scripts\python -m find.server         # stdio (Claude 데스크톱·Claude Code)
.venv\Scripts\python -m find.server --http  # Streamable HTTP, http://127.0.0.1:8000/mcp (+ /api/*)
```

환경변수(모두 선택, 서버에만). `.env.example`을 `.env`로 복사해 채우면 서버 시작 때 읽는다(.gitignore에 있음):
| 이름 | 없으면 |
|---|---|
| `ANTHROPIC_API_KEY` | 규칙 분류·추출·체크리스트로 동작 |
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | `my_cards`·`decide`가 "설정 없음" 오류 |
| `FIND_TOKEN` | `my_cards`·`decide`에 `token` 인자를 넘겨야 함 |
| `AUTO_COLLECT=1` (+ `AUTO_HOUR`, 기본 8) | 매일 자동 수집을 안 함(앱을 열 때만 찾음) |

Claude Code에 연결(내 토큰까지):
```powershell
claude mcp add find -e FIND_TOKEN=<앱에서 발급한 토큰> -- "<이 폴더>\.venv\Scripts\python.exe" -m find.server
```

## 관심 분야 기준 (하네스)
관심 분야 이름만으로는 무엇을 찾을지 모른다('영화' = 영화제 자원봉사? 시나리오 공모전?). 그래서 분야마다 **무엇·왜**(필수)와 **조건·빼기**를 `categories.about`에 `무엇: …` 줄로 둔다(`find/category.py`).
- 대화 에이전트의 `propose_interest`·`propose_criteria`는 무엇·왜가 비면 **코드가 거절**하고 "한 번에 하나씩, 예시 2~3개와 함께 물어보라"고 돌려준다. 기준 없는 분야는 맥락에 '기준 없음 — 먼저 묻기'로 표시된다.
- 기준은 웹 찾기(`discover(about=…)`, 캐시 키에도 포함)와 자동 수집에 들어가고, 도우미(체크리스트)는 기준과 나의 제약(바쁜 기간 등)에 맞춰 짠다.

## 자동 수집 (앱을 닫아도 매일)
`find/auto.py` — 서버가 `AUTO_COLLECT=1`로 켜져 있으면 매일 `AUTO_HOUR`시(KST)에 모든 사용자의 관심 분야를 찾아 **판정 대기 카드**(verdict 없음)로 넣는다. 지금 한 번 돌리려면 `python -m find.auto`.
- **개인정보는 서버에 두지 않는다**: 서버는 관심 분야 이름·출처 링크(`categories`)로만 찾는다. 판정은 앱을 열 때 기기의 내 정보로 한다(`judgePending`).
- 이미 있는 카드(같은 user_id·item_id)는 건드리지 않는다 — 판정·결정이 그대로 남는다. 찾아낸 공식 페이지는 그 분야의 `sources`에 더한다.
- 앱은 `GET /api/auto`로 켜져 있는지 보고, 켜져 있으면 열 때 하던 하루 한 번 찾기를 건너뛴다.
- 지름길: 관심 분야가 있는 사용자는 모두 돈다(따로 켜고 끄는 설정 없음). 기준일은 `FIND_AS_OF`(기본 2026-12-10, 웹앱 `AS_OF`와 같게).

## 데이터
- `data/snapshots/YYYY-MM-DD.json` — 그 날짜 기준 공고 묶음. `as_of`보다 늦지 않은 가장 최근 파일을 쓴다.
- 데모·심사용 `2026-12-10.json`(공모전 9, 인턴 6, 기술 6): 미르 리포트 카드에서 공고 정보만 옮겼고 항목마다 `source`(출처·확인 시점)가 있다. 웹앱은 이 날짜로 고정(`find-web/src/radar.js`의 `AS_OF`).
- 수집 배치: `python -m find.collect [YYYY-MM-DD]` — 이전 스냅샷에서 마감 안 지난 항목을 이어받고, GitHub 공개 검색(키 없이)으로 기술 소식을 더해 그 날짜 파일을 만든다. 같은 날짜 파일은 덮어쓰지 않는다. 예: `2026-11-30.json`(기술 20건).

## 배포 (한 서버로)
`python -m find.server --http` 하나가 `/mcp`(MCP) + `/api/*`(웹앱 API) + 웹앱 화면(`../find-web/dist`, 먼저 `npm run build`)을 같은 주소로 낸다(같은 출처라 CORS 불필요). 켜질 때 Claude 스키마 4종을 백그라운드에서 미리 불러 첫 응답 지연(~45초)을 없앤다.

| 환경변수 | 기본 | 배포 때 |
|---|---|---|
| `HOST` / `PORT` | `127.0.0.1` / `8000` | `0.0.0.0` / 호스팅이 주는 포트 |
| `FIND_ALLOWED_HOSTS` | (없음 = localhost만) | 공개 도메인, 예: `find.example.com` |

배포 주소가 정해지면: 카카오 리다이렉트 URI에 `https://<도메인>/` 추가, Supabase Auth Site URL을 그 주소로.

## DB (Supabase)
- 프로젝트 `find` (서울 ap-northeast-2), URL `https://qwzislthlhrifyiqxikr.supabase.co`
- 스키마: [db/schema.sql](db/schema.sql) — `categories`, `cards`(판정·결정), `sessions`(메인 대화 + 진행 카드당 1개), `messages`(+`data`), `mcp_tokens`(해시만), `vault`(폰·PC 동기화용 암호문 — 기기에서 사용자 암호로 암호화, 서버는 못 읽음). 평문 프로필 테이블은 없다.
- 모든 표 RLS(본인 행만), `anon` 접근 회수, `cards`·`sessions`·`messages` 실시간 동기화.
- 웹앱에는 publishable 키만 쓴다. service_role 키는 이 서버 환경변수에만.

## 아직 없는 것
- 공공 API 출처(고용24·온통청년) — 키가 생기면 `find/collect.py`에 `from_github`와 같은 모양으로 추가
- 매일 자동 수집 예약(지금은 수동 실행)
- 사용자 카테고리의 출처 연결(지금은 붙여 넣은 공고로만 채움)
- 실제 배포·빌더 연결(12/4 공개)
- 사용자당 메인 대화 1개 DB 제약(빈 중복 세션 정리 뒤 적용 — `db/schema.sql` 끝)
