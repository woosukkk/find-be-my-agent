"""대화로 프로필 받기: 사용자의 말에서 판정용 프로필의 '바뀐 칸'만 뽑는다.

프로필은 열린 형식이다 — 학생을 전제하지 않는다. 판정 규칙이 읽는 칸(age·student·grade·major·solo·busy·env)은
말했을 때만 채우고, 그 밖의 나에 대한 사실(상태=직장인/재학/휴학/구직, 소속, 사는 곳 등)은 facts 목록에 둔다.

서버는 뽑기만 하고 저장하지 않는다 — 앱이 확인을 받은 뒤 기기에만 저장한다.
Claude가 있으면 Claude로, 없거나 실패하면 정규식 규칙으로 뽑는다.
"""
from __future__ import annotations

import json
import re
from datetime import date

from find.llm import ask

_N = lambda t: {"anyOf": [{"type": t}, {"type": "null"}]}  # noqa: E731
SCHEMA = {
    "type": "object",
    "properties": {
        "age": _N("integer"), "student": _N("boolean"), "school": _N("string"), "grade": _N("integer"), "major": _N("string"), "solo": _N("boolean"),
        "busy": {"type": "array", "items": {
            "type": "object",
            "properties": {"name": {"type": "string"}, "start": {"type": "string"}, "end": {"type": "string"}},
            "required": ["name", "start", "end"], "additionalProperties": False}},
        "facts": {"type": "array", "items": {
            "type": "object", "properties": {"label": {"type": "string"}, "value": {"type": "string"}},
            "required": ["label", "value"], "additionalProperties": False}},
        "env": {"type": "object", "properties": {
            "os": {"anyOf": [{"type": "string", "enum": ["windows", "macos", "linux"]}, {"type": "null"}]},
            "runtimes": {"type": "array", "items": {"type": "string"}}, "free_only": _N("boolean")},
            "required": ["os", "runtimes", "free_only"], "additionalProperties": False},
    },
    # strict 도구·구조화 출력은 모든 칸을 요구한다. 대신 모든 칸이 null·빈 목록을 허용해서 '말한 것만' 채운다.
    "required": ["age", "student", "school", "grade", "major", "solo", "busy", "facts", "env"],
    "additionalProperties": False,
}
SYSTEM = """너는 '피니드'의 프로필 정리기다. 사용자가 자기 정보를 말하면, 말한 것만 JSON 칸에 넣고 나머지는 null·빈 목록으로 둔다.
사용자는 학생일 수도, 직장인·구직자·프리랜서일 수도 있다. 학생이라고 가정하지 않는다.
- facts: 나에 대한 사실을 짧은 {label, value}로. label은 상태·소속·사는 곳·관심·조건처럼 2~5자. 예: {상태, 직장인}, {소속, 네이버}, {사는 곳, 부산}.
  상태(재학·휴학·졸업·직장인·구직 중·프리랜서 등)를 말하면 꼭 넣는다. 아래 칸에 들어가는 것(나이·학교·학년·전공·바쁜 기간·개발 도구)은 facts에 또 넣지 않는다.
- school: 다니는 학교 이름(말한 그대로, 예: 세종대). 모르면 null.
- student: 재학 중이면 true, 휴학·졸업·직장인·구직 중이면 false, 말하지 않았으면 null. solo: 혼자 참가면 true, 팀이면 false.
- busy: 시험·여행 같은 바쁜 기간. 날짜는 YYYY-MM-DD, 연도가 없으면 기준일 이후 가장 가까운 날짜.
- env.runtimes: 설치된 개발 도구를 소문자로(python, node, git, java, docker, claude-code 등)."""

_BUSY_NAME = (("기말", "기말고사"), ("중간", "중간고사"), ("시험", "시험 기간"), ("여행", "여행"))
_MD = re.compile(r"(\d{1,2})\s*(?:월|/)\s*(\d{1,2})")
# (말에 들어 있으면, 상태, 재학 여부) — 앞에 있는 것이 먼저
_STATUS = (("휴학", "휴학", False), ("졸업", "졸업", False), ("직장", "직장인", False), ("회사 다", "직장인", False),
           ("취준", "구직 중", False), ("구직", "구직 중", False), ("프리랜서", "프리랜서", False), ("재학", "재학", True))
_RUNTIMES = {"python": "python", "파이썬": "python", "node": "node", "노드": "node", "git": "git", "java": "java",
             "자바": "java", "docker": "docker", "도커": "docker", "claude code": "claude-code", "클로드 코드": "claude-code"}
_OS = {"윈도우": "windows", "windows": "windows", "맥": "macos", "mac": "macos", "리눅스": "linux", "linux": "linux"}


def _day(m: int, d: int, as_of: str) -> str:
    today = date.fromisoformat(as_of)
    y = today.year + (date(today.year, m, d) < today)  # 연도가 없으면 기준일 이후 가장 가까운 날
    return date(y, m, d).isoformat()


def _busy(t: str, as_of: str) -> list[dict]:
    name = next((full for key, full in _BUSY_NAME if key in t), None)
    pairs = _MD.findall(t)
    if not name or not pairs:
        return []
    if len(pairs) >= 2:
        (m1, d1), (m2, d2) = map(lambda p: map(int, p), pairs[:2])
    else:  # "12월 15일부터 21일까지"
        m1, d1 = map(int, pairs[0])
        rest = re.search(r"부터\s*(\d{1,2})\s*일", t)
        if not rest:
            return []
        m2, d2 = m1, int(rest.group(1))
    return [{"name": name, "start": _day(m1, d1, as_of), "end": _day(m2, d2, as_of)}]


def extract_rules(text: str, as_of: str) -> dict:
    t = text.lower()
    c: dict = {}
    if m := re.search(r"(\d{2})\s*(?:살|세)", t):
        c["age"] = int(m.group(1))
    if m := re.search(r"(\d)\s*학년", t):
        c["grade"] = int(m.group(1))
    if m := re.search(r"([가-힣]{2,}대학교)", text) or re.search(r"([가-힣]{2,}대)\s*(?:다녀|다니|재학|학생|생)", text):
        c["school"] = m.group(1)
    if m := re.search(r"([가-힣a-z]+(?:학과|학부|전공))", text):
        c["major"] = m.group(1)
    facts = []
    if st := next((s for s in _STATUS if s[0] in t), None):
        facts.append({"label": "상태", "value": st[1]})
        c["student"] = st[2]
    elif "grade" in c:
        c["student"] = True
    if m := re.search(r"([가-힣]{2,})(?:에서|에)\s*살", text):
        facts.append({"label": "사는 곳", "value": m.group(1)})
    if "혼자" in t:
        c["solo"] = True
    elif "팀으로" in t or "팀이 있" in t:
        c["solo"] = False
    if busy := _busy(t, as_of):
        c["busy"] = busy
    if facts:
        c["facts"] = facts
    env = {}
    if os_ := next((v for k, v in _OS.items() if k in t), None):
        env["os"] = os_
    if rts := list(dict.fromkeys(v for k, v in _RUNTIMES.items() if k in t)):
        env["runtimes"] = rts
    if "무료만" in t:
        env["free_only"] = True
    if env:
        c["env"] = env
    return {"changes": c, "source": "rules"}


def _mentioned(data: dict) -> dict:
    """Claude 답에서 말한 칸만 남긴다(null·빈 값 제거)."""
    c = {k: data[k] for k in ("age", "student", "school", "grade", "major", "solo") if data.get(k) is not None}
    if data.get("busy"):
        c["busy"] = data["busy"]
    facts = [{"label": f["label"].strip()[:10], "value": f["value"].strip()[:60]}
             for f in data.get("facts") or [] if f.get("label", "").strip() and f.get("value", "").strip()][:10]
    if facts:
        c["facts"] = facts
    env = {k: v for k, v in (data.get("env") or {}).items() if v not in (None, [])}
    if env:
        c["env"] = env
    return c


def extract_profile(text: str, as_of: str, client=None) -> dict:
    raw = ask(client, f"{SYSTEM}\n기준일: {as_of}", [{"role": "user", "content": text}], schema=SCHEMA) if client else None
    try:
        return {"changes": _mentioned(json.loads(raw)), "source": "llm"} if raw else extract_rules(text, as_of)
    except (ValueError, AttributeError):
        return extract_rules(text, as_of)
