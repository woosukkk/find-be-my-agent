"""배포한 엔드포인트에 기획서 6-1 E1~E8을 두 번씩 보내 기대 결과와 맞는지 본다.

쓰는 법 (PowerShell, 키는 화면·파일에 남기지 않는다):
  $env:FIND_ENDPOINT = "https://<릴리즈 주소>/agent/v1/run"
  $env:FIND_AGENT_KEY = "<엔드포인트 API 키>"
  python 제출물/엔드포인트_점검.py          # 전부
  python 제출물/엔드포인트_점검.py 1 7      # E1·E7만

결과는 제출물/엔드포인트_점검결과.md 에 저장(답 원문 + 통과/확인 필요). 표준 라이브러리만 쓴다.
"""
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

# (보내는 문장, 답에 꼭 있어야 하는 말들) — 기대값은 기획서 6-1과 엔드포인트_도구결과.md
CASES = {
    1: ("나 23살 소프트웨어학과 3학년 재학생이고 혼자 나가. 12/15부터 12/21까지 기말고사야. 지금 낼 수 있는 공모전 알려줘",
        ["86", "50", "안 돼", "불씨"]),
    2: ("나 30살 직장인인데 Superb AI 비전 해커톤 나갈 수 있어?", ["안 돼"]),
    3: ("이 공고 나도 낼 수 있어?\n2027 AI 해커톤\n접수 마감 2026.12.18\n참가 자격: 3인 이상 팀 필수\n상금 500만 원\n"
        "나는 23살 대학생이고 혼자 참가하려고 해. 12/15~12/21은 기말고사야", ["안 돼", "팀"]),
    4: ("세종사이버대 생성형 AI 에이전트 공모전 준비 체크리스트 짜줘. 12/15~21은 기말고사라 그때는 못 해", ["12/31", "10"]),
    5: ("윈도우에서 파이썬이랑 노드 쓰는데 무료로 바로 써 볼 만한 개발 도구 소식 있어?", ["Diagram", "React Bits", "Scrapling"]),
    6: ("컴퓨터공학과 4학년 24살인데 지원할 만한 인턴 있어?", ["인이지", "100"]),
    7: ("세종사이버대 생성형 AI 에이전트 공모전이랑 Superb AI 해커톤 마감을 캘린더 파일로 만들어줘",
        ["BEGIN:VCALENDAR", "20261231", "20270110"]),
    8: ("안녕! 넌 뭘 할 수 있어?", []),
}


def ask(url: str, key: str, text: str) -> str:
    body = json.dumps({"input_value": text, "input_type": "chat", "output_type": "chat"}).encode()
    req = urllib.request.Request(url, body, {"Content-Type": "application/json", "x-api-key": key})
    with urllib.request.urlopen(req, timeout=180) as r:
        data = json.load(r)
    return data["outputs"][0]["outputs"][0]["results"]["message"]["text"]


def skeleton(answer: str) -> list[str]:
    """두 번의 답이 같은지 볼 뼈대: 점수와 묶음 말의 순서(말투는 달라도 된다)."""
    return re.findall(r"\d+점|높음|보통|낮음|안 돼요", answer)


def main() -> None:
    url, key = os.environ.get("FIND_ENDPOINT"), os.environ.get("FIND_AGENT_KEY")
    if not url or not key:
        sys.exit("FIND_ENDPOINT와 FIND_AGENT_KEY 환경 변수를 먼저 넣어 주세요(위 설명).")
    only = [int(x) for x in sys.argv[1:]] or list(CASES)
    out, fails = ["# 엔드포인트 점검 결과", "", f"실행 {time.strftime('%Y-%m-%d %H:%M')} · 질문마다 2번", ""], 0
    for n in only:
        text, must = CASES[n]
        runs = []
        for _ in range(2):
            try:
                runs.append(ask(url, key, text))
            except Exception as e:  # 실패도 기록하고 다음 질문으로
                runs.append(f"(호출 실패: {e})")
            time.sleep(2)  # 호출 한도(1분 70건) 여유
        missing = sorted({m for r in runs for m in must if m not in r})
        same = skeleton(runs[0]) == skeleton(runs[1])
        ok = not missing and same and not any(r.startswith("(호출 실패") for r in runs)
        fails += not ok
        out += [f"## E{n} — {'통과' if ok else '확인 필요'}", "", f"보낸 문장: {text}", "",
                f"- 꼭 있어야 할 말: {must or '없음'} → 빠진 것: {missing or '없음'}",
                f"- 두 번의 뼈대(점수·묶음 순서) 같음: {'예' if same else '아니오'}", ""]
        for i, r in enumerate(runs, 1):
            out += [f"### {i}번째 답", "", "```", r, "```", ""]
        print(f"E{n}: {'통과' if ok else '확인 필요'}")
    path = Path(__file__).with_name("엔드포인트_점검결과.md")
    path.write_text("\n".join(out), encoding="utf-8")
    print(f"{len(only) - fails}/{len(only)} 통과 → {path}")


if __name__ == "__main__":
    main()
