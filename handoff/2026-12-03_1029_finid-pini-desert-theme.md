# 인계: 피니드 — 캐릭터 피니·밤 사막 테마·자동 수집·기준 하네스 (완료분 정리)
- 작성: 2026-12-03 10:29 / 이전 세션: 핀드 열린 프로필 이어서 (local_0a1b10cf-53bc-4bbe-8255-f1017553d428)
- 작업 폴더: C:\Users\이우석\Desktop\대외활동\2026_비_마이_에이전트(Be_My_Agent)_—_AI_에이전트·MCP_공모전 · git 아님
- 이전 인계 문서: C:\Users\이우석\Desktop\대외활동\2026_비_마이_에이전트(Be_My_Agent)_—_AI_에이전트·MCP_공모전\handoff\2026-12-02_0916_open-profile-app-feel-done.md

## 새 세션에게
이 문서를 먼저 끝까지 읽고, "다음 할 일" 1번부터 시작하세요.
이미 끝난 일을 다시 하지 말고, 의심되면 파일을 직접 열어 확인만 하세요.
사용자에게 지금까지 내용을 다시 묻지 마세요 — 여기에 없는 것만 물어보세요.

## 목표
2026 Be My Agent 공모전 출품작 **피니드(finid = find + need)**. "모래알처럼 많은 정보 속에서 필요한 것만 찾아 주는 나만의 에이전트". 마감 12/11(금) 15:00(목표 제출 12/10), 빌더 공개 12/4(금). 캐릭터는 페넥여우 **피니**.

## 현재 상태
웹(find-web, React 19 + Astryx 0.7.17, 다크 '밤 사막' 테마)과 서버(find-mcp, Python, Claude API)가 로컬에서 돈다. 빌더와 상관없는 준비는 모두 끝났다. 남은 큰 일은 12/4 빌더 공개 뒤 배포·운영 주소, 기획서 양식 옮기기(사용자), 영상(사용자가 직접 — 손대지 말 것). 빌드·테마 검사(doctor 실패 0)·웹 테스트 18·서버 테스트 149 모두 통과(마지막 실행 12/3 오전).

## 끝난 일
- **이름 변경**: 앱 핀드 → **피니드(finid)**, 캐릭터 → **피니**. UI·서버 지침·문서(기획서·대본·증빙·기획.md) 모두. 저장소 키(find.*)·폴더명(find-web 등)은 데이터 때문에 그대로.
- **캐릭터 피니**: 사용자 제공 애니메이션 패키지 v5(`finid-animations-v5/`, 상태 6 + 전환 30)를 `find-web/art/finid/build.py`로 묶음 2장(`public/finid/states.webp` 0.48MB 즉시, `moves.webp` 1.2MB 3초 뒤)과 `src/finid.json`으로. 재생 규칙은 `src/finidPlayer.js`(테스트 `finidPlayer.test.js` 7개) — mori-player.js와 같은 anchor 규칙. 감정→상태: idle·think→searching·work→working·ok/happy→complete. 슬픔 없음(react('sad')는 idle).
- **피니 이동**(`Slime.jsx` RoamingSlime): 걷기·뛰기 그림이 나온 뒤에만 이동, 도착 시각을 걸음 주기(anchor)에 맞춰 바로 멈춤, 다른 감정이 오면 그 자리에 정지, 산책은 30~140px·벽 반대쪽, 더블클릭으로 뛰어옴, 처음엔 바로 가운데(문워크 제거), 이름표 없음, 바 아래쪽에 서서 사구 위에 선 느낌, 옅은 달빛 테두리(코가 보이게).
- **화면**: 시작(로딩) 화면(피니+이름, 최소 0.8초, role=status), 로그인 리디자인(가운데 피니·문구·하단 카카오 노란 버튼 48px), 사용법 팝업 `src/Guide.jsx`(4장·이전/건너뛰기/다음·다시 보지 않기 `find.guide.done`·나 탭 '사용법 다시 보기').
- **테마 '밤 사막'**(Astryx 테마 편집기, `find-web/themes/find/find.settings.json`): 배경 #15120E, 면 #1A1611/#221C15, 강조 모래색 #E6B871(다크), 본문 크림 #F5EDE0, 중립 #8A7D68, 경고 산호 #E0631C, 정보 모래회색 #9C8B70. 맨 위 바 = 사용자 제공 밤 사막 그림 `public/bg/night-desert.webp` + 아래 45% 배경색 그라데이션. 상태표시줄·manifest 색 #15120E. 대비 모두 4.5 이상 계산 확인.
- **unslop 다듬기**: 한국어 keep-all 줄바꿈, 제목 600, 숫자 고정폭(탭 개수·진행바), 데스크 '일정 주의'를 노란 상자 → 경고 점+보조 글자.
- **데스크**: '지난 분야' 탭(지운 분야의 카드, 진행 3장 포함 — 숨기지 않으려고). 전체 = 탭 합.
- **관심 분야 기준 하네스**: `find-mcp/find/category.py`(무엇·왜 필수, 조건·빼기; categories.about에 '무엇: …' 줄), `agent.py`의 propose_interest/propose_criteria가 무엇·왜 비면 코드가 거절→먼저 묻기. 기준은 discover·자동 수집·assist에 들어감. 데스크 '이렇게 찾아요' 카드 + '기준 말로 정하기'(`/api/criteria`).
- **체크리스트**: assist에 me(바쁜 기간·사실·나.md·분야 기준)를 그때만 보내 바쁜 기간 피해서 짬. '대학생' 전제 서버 전부 제거.
- **서버 자동 수집**(`find-mcp/find/auto.py`): 서버는 관심 분야 이름·기준·링크로만 찾아 verdict 없는 '판정 대기' 카드, 판정은 앱 열 때 기기(`judgePending`). AUTO_COLLECT=1일 때만 매일 AUTO_HOUR시(기본 꺼짐). `GET /api/auto`로 켜져 있으면 앱의 하루 한 번 찾기 생략. 개인정보 서버 미저장(사용자 원칙).
- **서버 성능**: 느린 Claude/웹 API 핸들러를 스레드로(`server._off`) — 웹 찾기 중 다른 요청이 3분 줄 서던 문제 해결(대화 30초).
- **시나리오 확인**(로컬, 실제 계정): 10(자동 수집 9건 → 앱 열자 모두 판정), 8(기준 없이 → '왜' 먼저 물음 → ['영화' 기준 저장] 버튼). 결과는 기획서 '확인 필요'에 기록.
- 문서: `제출물\기획서_초안.md`·`시연영상_대본.md`·`증빙자료_초안.md` 최신화(시나리오 8~10, 하네스·자동 수집·피니).

## 정한 것 / 버린 것
- 서버에 개인정보(프로필) 두지 않는다 — 자동 수집은 '찾기만 서버, 판정은 기기'.
- 위쪽 '무대 띠'(밝은 박스+테두리)는 사용자가 "너무 별로" → 제거. 대신 밤 사막 그림.
- 앱 전체 배경을 밝게 바꾸는 안은 안 씀. 테마는 밤 사막(따뜻한 어둠+모래색).
- 손그림 여우 프레임(내가 만든 것)은 버리고 사용자 패키지 사용. v4는 v5로 대체(옛 시트는 스크래치로 옮김).
- 버튼 모서리(알약형)는 그대로 — 테마 전체 변경이라 보류.
- 영화 기준 [저장]은 누르지 않음(실제 취향은 사용자가 정할 일). 영상 녹화는 사용자가 나중에 직접.

## 바뀐 파일 (주요)
| 파일 | 무엇을 바꿨나 |
|---|---|
| …\find-web\src\Slime.jsx | 피니 재생·이동 전체(파일명은 예전 이름 유지) |
| …\find-web\src\finidPlayer.js / finidPlayer.test.js | 재생 규칙 + 테스트 |
| …\find-web\src\finid.json, public\finid\*.webp, art\finid\build.py | 피니 그림 데이터·생성 스크립트(v5) |
| …\find-web\src\Guide.jsx | 사용법 팝업 |
| …\find-web\src\App.jsx | 시작 화면, 로그인, 지난 분야 탭, 기준 카드, 판정 대기 판정, 일정 주의 줄, 사용법 버튼 |
| …\find-web\src\Chat.jsx, radar.js, sessions.js | 기준 저장 액션, discover about, judgePending, serverAuto, assist me |
| …\find-web\src\globals.css | 피니·카카오 버튼·keep-all 등 |
| …\find-web\themes\find\* , src\themes\find\* , astryx-themes.js | 밤 사막 테마(편집기 결과, 직접 수정 금지) |
| …\find-web\public\bg\night-desert.webp, index.html, public\manifest.webmanifest | 맨 위 그림, 상태표시줄 색 |
| …\find-mcp\find\auto.py, category.py, agent.py, assist.py, discover.py, server.py, account.py, classify.py | 자동 수집, 기준 하네스, 성능, 학생 전제 제거 |
| …\find-mcp\tests\test_auto.py, test_criteria.py (+ test_agent.py 수정) | 서버 테스트 |
| …\find-mcp\README.md, .env.example | 자동 수집·기준·API 문서 |
| …\제출물\*.md, 기획.md | 이름·새 기능 반영 |

## 확인한 것 / 안 한 것
- 통과: `npm run build`, `npx astryx doctor --built dist`(fail 0, warn 1은 CLI 경로), 웹 `node --test src/finidPlayer.test.js src/profile.test.js src/vault.test.js src/files.test.js`(18), 서버 `find-mcp\.venv\Scripts\python.exe -m pytest -q`(149).
- 화면 확인: 피니 이동·전환(창 앞에 있을 때 실시간), 사용법 팝업 4장, 로그인·시작 화면, 데스크(밤 사막).
- **안 함**: 마지막 unslop 변경 중 맨 위 바 그림 녹아듦·데스크 '일정 주의' 줄은 로그인 필요해서 화면 미확인. 실제 폰 미확인. 같은 공고가 다른 링크로 카드 2장 되는 문제(예: 부산국제단편영화제) 미해결. 넓은 PC 화면 미확인.

## 다음 할 일
1. 사용자에게 다음 작업을 묻기. 후보: (a) 로그인 후 맨 위 바·데스크 '일정 주의' 화면 확인, (b) 같은 공고 중복 카드 해결(제목+마감으로 합치기), (c) 12/4 빌더 공개 후 사양 확인·배포·운영 주소, (d) 기획서 제공 양식 옮기기 지원.
2. 빌더가 MCP 서버를 직접 못 올리면 외부 호스팅 필요(사무국에 외부 호스팅 인정 여부 문의는 사용자 몫). 배포 때 AUTO_COLLECT 켤지 사용자에게 확인.
3. 각 작업 뒤 build + doctor + 테스트, 앱 안 브라우저(`C:\Users\이우석\Desktop\대외활동\.claude\launch.json`의 `find-web` 5173, `find-mcp` 8000)로 폰 크기(375×812) 확인 후 viewport를 desktop으로 되돌리기.

## 주의할 점
- Windows + 한글 경로. Bash는 Git Bash, `python3` 없음 → 시스템 `python`(Pillow 있음) 또는 `find-mcp\.venv\Scripts\python.exe`.
- 안전 훅(Fact-Forcing Gate)이 새 파일·첫 수정·첫 Bash 전에 사실(호출처·사용자 지시 원문)을 요구하고, 검색(Grep/Glob)을 **수정과 다른 메시지에서 먼저** 해야 통과. 거부되면 같은 배치의 다른 수정은 들어가고 그 하나만 빠질 수 있으니 반드시 다시 확인. 끄지 말 것. heredoc 안 파이썬 문자열의 `\n`이 실제 줄바꿈으로 바뀐 적 있음 → 패치 스크립트는 스크래치 파일 + raw 문자열로.
- 앱 안 브라우저: 창이 숨겨지거나 포커스를 잃으면 그리기 0fps·타이머 1초로 묶임(앱 문제 아님). 실시간 확인은 사용자가 창을 띄웠을 때만. 미리보기 재시작 시 로그아웃됨 → 카카오 로그인은 사용자가.
- 테마는 Astryx 편집기로만(`npx astryx experimental theme editor set find …`, 바꾼 뒤 `show find --png`로 그림 확인). 그림 속성은 `--mode dark` 불가(양쪽 모드). 생성 파일 직접 수정 금지.
- Astryx Layout은 footer를 `footer=` 속성으로만 받음(자식으로 두면 화면 밖).
- 비밀키는 `find-mcp/.env`에만. 키를 묻거나 출력하지 말 것. 데모 초기화(삭제)는 사용자 확인 없이 하지 말 것.
- AS_OF는 2026-12-10 고정(지름길, 심사 재현성 때문에 유지 결정).

## 사용자 선호
- 한국어, 짧고 쉬운 말. "응, 해/ㄱㄱ"로 짧게 승인 → 바로 구현. 큰 디자인 변경은 방향을 먼저 보여 주고 승인받기(디자인 스킬 규칙).
- 실제 앱처럼, 과한 장식·캐릭터 남발 싫음. 학생·공모전 고정 싫음. 개인정보 서버 저장 싫음. 자동화가 앱의 목적.
- 직접 확인해 달라고 하면 실제 화면/기록으로 확인하고, 못 본 건 못 봤다고 말하기.

## 참고
- 기획: …\기획.md, 제출물: …\제출물\
- 애니메이션 패키지: …\finid-animations-v5\ (manifest·runtime-data·mori-player.js)
- 메모리: C:\Users\이우석\.claude\projects\C--Users-----Desktop-----\memory\ (find-app-server-auto-collect.md 등)
- 디자인 크레딧: unslop(Damir Sokolovsky @heydamir, CC BY 4.0) — 공개 시 크레딧 표기
