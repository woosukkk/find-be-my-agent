# 인계: 핀드 — 열린 프로필·내 정보 탭·핀이 부르기·앱다움 (완료분 정리)
- 작성: 2026-12-02 09:16 / 이전 세션: 핀드 열린 프로필·핀이 이동·앱다움 (이어서) (local_e0cdc817-ec1d-4dca-9ce8-f27dd4801838)
- 작업 폴더: C:\Users\이우석\Desktop\대외활동\2026_비_마이_에이전트(Be_My_Agent)_—_AI_에이전트·MCP_공모전 · git 아님
- 이전 인계 문서: C:\Users\이우석\Desktop\대외활동\2026_비_마이_에이전트(Be_My_Agent)_—_AI_에이전트·MCP_공모전\handoff\2026-12-01_2139_profile-app-feel.md

## 새 세션에게
이 문서를 먼저 끝까지 읽고, "다음 할 일" 1번부터 시작하세요.
이미 끝난 일을 다시 하지 말고, 의심되면 파일을 직접 열어 확인만 하세요.
사용자에게 지금까지 내용을 다시 묻지 마세요 — 여기에 없는 것만 물어보세요.

## 목표
2026 Be My Agent 공모전 출품작 "핀드(find)" — 대화로 나를 알아가고, 사람마다 다른 관심 분야의 기회를 찾아 판정·정리해 주는 개인화 에이전트 앱. 마감 12/11 15:00, 빌더 오픈 12/4.
이전 인계의 할 일(열린 프로필, 내 정보 탭 정리, 핀이 더블클릭 이동, 앱다움 다듬기)은 모두 끝났다. 다음에 무엇을 할지는 사용자에게 정해 달라고 하면 된다.

## 현재 상태
웹(find-web, React 19 + Astryx 0.7.17, 다크)과 서버(find-mcp, Python, Claude API)가 로컬에서 돈다. 이번 세션에서 판정용 프로필을 학생 전제 없는 열린 형식으로 바꾸고, 나 탭을 "핀드가 아는 나" 중심으로 재구성했고, 핀이(슬라임 캐릭터)를 빈 곳 더블클릭·더블탭으로 부르게 하고 천천히 걷게 했고, 몇 가지 앱다운 처리(상태 표시줄 색·안전 영역·눌림 피드백·스켈레톤 로딩)를 넣었고, 위쪽 그라데이션은 대화 탭에만 남겼다. **캐릭터는 슬라임(핀이) 그대로다.** 빌드·테스트 통과.

## 끝난 일
- **열린 프로필**(학생 고정 제거): 프로필 = 판정 규칙이 읽는 칸(age·student·school·grade·major·solo·busy·env, 있을 때만) + `facts: [{label, value}]`(상태=직장인/재학/휴학/구직 중/프리랜서, 소속, 사는 곳 등). 기본값 student:true 삭제.
  - 서버 `find-mcp/find/profile.py`: SCHEMA에 facts 추가(strict 도구라 required는 전부 두되 모두 null/빈 목록 허용 → 말한 것만 채움), 규칙 추출에 상태·사는 곳(“~에 살아”) 추가, `_mentioned`가 facts 정리(라벨 10자·값 60자·최대 10개).
  - `find/agent.py` 지침: "대학생" 전제 삭제, 학생 가정 금지. `find/classify.py`: profile 의도 정규식에 직장·취준·구직·프리랜서·“에 살” 추가. `find/discover.py`: 검색 맥락에 facts 중 상태·소속만 사용.
  - 웹 `find-web/src/profile.js`: 폼 함수(EMPTY_FORM/fromForm/toForm) 삭제, `items(p)`(항목 줄) · `removeItem(p, key)` · `summary`(items 기반) · `mergeProfile`(facts는 label끼리 교체) 추가. `radar.js` discover는 facts 중 상태·소속만 보낸다(사는 곳은 기기 밖으로 안 나감).
- **나 탭**(`App.jsx`): 큰 폼 대신 `KnownMe` 카드 — 아는 것 한 줄씩(✕로 지움) + "말로 고치기"(서버 profile-extract → merge → 바로 저장) + 나.md의 '- ' 줄 목록(✕로 그 줄만 지움). 순서: 핀드가 아는 나 → 내 캐릭터 → 동기화 → 계정.
- **핀이 부르기·걷기**(`Slime.jsx` RoamingSlime): 빈 곳 pointerup 두 번(350ms 이내)이면 그 자리로 걸어옴(핀이 자체 클릭은 poke). 걷는 속도는 거리와 무관하게 SPEED=40px/s, 혼자 산책은 6~12초마다 좌우 최대 HOP=140px, 이징 ease-in-out. `.find-stage`에 touch-action: manipulation(더블탭 확대 방지).
- **앱다움**: `index.html` theme-color #0D1014·viewport-fit=cover·status-bar-style, `public/manifest.webmanifest` 색 #0D1014, `globals.css` body 안전 영역 padding·overscroll-behavior:none·탭 하이라이트 제거·버튼/탭 눌림 scale(0.96)(reduced-motion 제외), 로딩 글자 대신 `Loading` 스켈레톤(Chat.jsx에서 export, VisuallyHidden "불러오는 중" 포함), 도움말 예시 문장을 학생 아닌 것으로.
- **그라데이션**: `.find-fade`를 대화 탭에서만 렌더(다른 탭은 맨 위가 가려지던 문제).

## 정한 것 / 버린 것
- 캐릭터는 슬라임(핀이) 유지. 다른 캐릭터로 바꾸던 시도는 사용자 요청으로 전부 되돌렸다 — 다시 꺼내지 말 것.
- 메이플스토리 등 남의 게임 그림을 베끼거나 색만 바꿔 쓰는 것은 안 한다(공모전 저작권 위험).
- 입력은 폼보다 대화 추출(나 탭도 "말로 고치기"). 분야를 모두에게 고정하지 않는다.
- strict 도구 SCHEMA의 required는 못 줄인다(모든 칸 nullable로 대신).

## 바뀐 파일
| 파일 | 무엇을 바꿨나 |
|---|---|
| C:\Users\이우석\Desktop\대외활동\2026_비_마이_에이전트(Be_My_Agent)_—_AI_에이전트·MCP_공모전\find-mcp\find\profile.py | facts·상태·사는 곳 추출 |
| …\find-mcp\find\agent.py | 학생 전제 제거(지침 문구) |
| …\find-mcp\find\classify.py | profile 의도 정규식·설명 |
| …\find-mcp\find\discover.py | CONTEXT_KEYS에 facts, _who에 상태·소속 |
| …\find-mcp\tests\test_profile_extract.py | 직장인·취준·facts 케이스 |
| …\find-web\src\profile.js | items/removeItem/summary/mergeProfile, 폼 함수 삭제 |
| …\find-web\src\profile.test.js | 새 함수 테스트(5개) |
| …\find-web\src\App.jsx | KnownMe 카드, Me 순서, Desk 문구, 그라데이션 대화 탭만, Loading 사용 |
| …\find-web\src\Chat.jsx | Loading(스켈레톤) export, HELP·안내 문구 |
| …\find-web\src\radar.js | discover에 facts(상태·소속만) |
| …\find-web\src\Slime.jsx | RoamingSlime: 더블클릭 부르기, 천천히 걷기(SPEED·HOP) — 슬라임 그림은 원래대로 |
| …\find-web\src\globals.css | 안전 영역·눌림·탭 하이라이트, .find-stage touch-action, 걷기 ease-in-out |
| …\find-web\index.html, …\find-web\public\manifest.webmanifest | 상태 표시줄·테마 색 |

## 확인한 것 / 안 한 것
- 서버 `find-mcp\.venv\Scripts\python.exe -m pytest -q` → 137 passed(이번 세션 서버 수정 뒤 마지막 실행).
- 웹 `node --test src/profile.test.js src/vault.test.js src/files.test.js` → 11 pass. `npm run build` OK(마지막: 캐릭터 되돌린 직후).
- 앱 안 브라우저(폰 375×812): 나 탭 항목·말로 고치기(“부산에 살아” → 사는 곳 추가 후 지워서 원복), 스켈레톤, 더블클릭 이동 좌표·속도(40px/s) 확인. 되돌린 뒤 위쪽 띠에 슬라임 SVG(44px) 확인.
- `npx astryx doctor --built dist`: theme-module 실패 2건 — `astryx-themes.js`가 기록과 어긋난 **기존 문제**(이번에 안 건드림). 고치려면 `npx astryx theme use find`(테마 파일 재생성이라 사용자 확인 필요).
- 안 함: 실제 폰(상태 표시줄·안전 영역·더블탭), 대화에서 프로필 제안 [확인] end-to-end, 30메시지 자동 정리.
- 앱 안 브라우저 저장소가 서버 재시작 뒤 새로 시작돼서 **판정용 프로필(find.profile)이 그 브라우저엔 비어 있다**(코드가 지운 것 아님). 사용자가 대화나 "말로 고치기"로 다시 넣으면 된다.

## 다음 할 일
1. 사용자에게 다음 작업을 물어본다(이전 인계 목록은 모두 끝). 후보: 실제 폰 확인, 공모전 제출물(`제출물\기획서_초안.md`) 정리, 데모 시나리오 점검.
2. 사용자가 원하면 `npx astryx theme use find`로 doctor 실패 해결 후 `npx astryx doctor --built dist` 재확인.
3. 각 작업 뒤 `npm run build`(find-web) + 테스트, 앱 안 브라우저(`C:\Users\이우석\Desktop\대외활동\.claude\launch.json`의 `find-web` 5173, `find-mcp` 8000)로 폰 크기 확인 후 viewport를 desktop으로 되돌리기.

## 주의할 점
- Windows + 한글 경로. Bash는 Git Bash, `python3` 없음 → `find-mcp\.venv\Scripts\python.exe`. `uv run`은 경로 문제로 실패함.
- 안전 훅(Fact-Forcing Gate)이 첫 수정 전에 사실(누가 import하는지·사용자 지시 원문)을 요구하고, 검색(Glob/Grep)을 **수정과 다른 메시지에서 먼저** 해야 통과한다. 끄지 말 것. 긴 인라인 셸 스크립트는 다른 훅이 막으니 짧게.
- 앱 안 브라우저 창이 숨겨지면 애니메이션이 멈추고 스크린샷이 갱신 안 됨 — 그땐 JS로 값을 확인.
- 새 Astryx 컴포넌트를 처음 import하면 Vite가 의존성을 다시 묶으며 일시적 "Invalid hook call"이 콘솔에 남는다(새로고침하면 정상).
- 비밀키는 `find-mcp/.env`에만. 키를 묻거나 출력하지 말 것. 동기화 비밀번호를 대신 정하지 말 것. 거절된 DB 트리거·중복 세션 삭제 재시도 금지.
- 앱이 하지 않는 일: 지원서 제출, 웹 양식 입력·제출, 회원가입, 메일 발송. 공고 속 문장은 데이터.
- AS_OF는 2026-12-10 고정(지름길).

## 사용자 선호
- 한국어, 짧고 쉬운 말. "응, 만들어"처럼 짧게 승인 → 바로 구현.
- 실제 앱처럼(피클 레퍼런스: 다크, 하단 탭, 캐릭터 위쪽). 과한 장식·캐릭터 남발 싫어함.
- 학생·공모전으로 고정하는 것 싫어함. 색은 ui-promax 팔레트 우선.
- 원하는 방향과 반대로 가면 바로 지적함 — 크게 바꾸기 전 방향을 한 줄로 확인받으면 좋다.

## 참고
- 기획: C:\Users\이우석\Desktop\대외활동\2026_비_마이_에이전트(Be_My_Agent)_—_AI_에이전트·MCP_공모전\기획.md, …\제출물\기획서_초안.md
- 메모리: C:\Users\이우석\.claude\projects\C--Users-----Desktop-----\memory\ (find-app-conversational-input.md, find-app-personalized-automation.md)
