"""새 관심 분야(카테고리) 초안 만들기. 저장은 사용자가 확인한 뒤 앱이 한다.

Claude가 있으면 이름·판정 방식·설명을 정하고, 없으면 말에서 주제어만 뽑아 이름으로 쓴다.
"""
from __future__ import annotations

import hashlib
import json
import re

from find.llm import ask

SCHEMA = {
    "type": "object",
    "properties": {
        "label": {"type": "string"},
        "judge": {"type": "string", "enum": ["eligibility", "applicability"]},
        "about": {"type": "string"},
    },
    "required": ["label", "judge", "about"],
    "additionalProperties": False,
}
SYSTEM = """너는 '피니드'의 관심 분야 정리기다. 사용자가 새로 관심 생긴 분야를 말하면 카테고리 초안을 JSON으로 만든다.
- label: 2~10자 한국어 이름(예: 교환학생, 장학금, 서포터즈)
- judge: 모집·지원처럼 자격을 따지면 eligibility, 도구·기술처럼 내 환경에 맞는지 따지면 applicability
- about: 어떤 공고·소식을 모으는지 한 줄"""

# 말에서 뺄 낱말과, 주제어 끝에 붙는 조사(주제어만 남긴다)
_STOP = {"요즘", "나", "나는", "저", "저는", "카테고리", "추가", "추가해", "줘", "관심", "관심이", "있어", "생겼어", "생김", "있음", "좀"}
_PARTICLE = re.compile(r"(에도|에|도|은|는|이|가|을|를)$")


def _key(label: str) -> str:
    return "custom-" + hashlib.sha1(label.encode("utf-8")).hexdigest()[:8]


def draft_rules(text: str) -> dict:
    kept = [w for w in re.split(r"\s+", text.strip(" ?.!")) if w and w not in _STOP]
    if kept:
        kept[-1] = _PARTICLE.sub("", kept[-1])
    label = " ".join(w for w in kept if w) or "새 관심 분야"
    return {"key": _key(label), "label": label, "judge": "eligibility", "about": "", "source": "rules"}


def draft_category(text: str, client=None) -> dict:
    raw = ask(client, SYSTEM, [{"role": "user", "content": text}], schema=SCHEMA) if client else None
    try:
        d = json.loads(raw) if raw else {}
    except ValueError:
        d = {}
    if not isinstance(d.get("label"), str) or not d["label"].strip() or d.get("judge") not in ("eligibility", "applicability"):
        return draft_rules(text)
    label = d["label"].strip()[:20]
    return {"label": label, "judge": d["judge"], "about": str(d.get("about", "")), "key": _key(label), "source": "llm"}


# --- 관심 분야 기준: 이름만으로는 무엇을 찾을지 모른다(예: '영화' = 영화제 자원봉사? 시나리오 공모전?) ---
# categories.about에 '무엇: …' 줄들로 저장한다(사람이 읽기 쉽고 DB 칸을 늘리지 않는다). 무엇·왜는 꼭 있어야 한다.
CRITERIA = (("what", "무엇"), ("why", "왜"), ("conditions", "조건"), ("exclude", "빼기"))
REQUIRED = ("what", "why")
_LINE = re.compile(r"^\s*(무엇|왜|조건|빼기)\s*:\s*(.*)$")

CRITERIA_SCHEMA = {
    "type": "object",
    "properties": {k: {"type": "string"} for k, _ in CRITERIA},
    "required": [k for k, _ in CRITERIA],
    "additionalProperties": False,
}
CRITERIA_SYSTEM = """너는 '피니드'의 관심 분야 기준 정리기다. 지금 기준과 사용자가 새로 한 말을 합쳐 기준 네 칸을 JSON으로 돌려준다.
- what(무엇): 어떤 종류의 기회를 찾는지(예: 영화제 자원봉사, 시나리오 공모전)
- why(왜): 왜 찾는지(예: 포트폴리오, 취미, 경력)
- conditions(조건): 지역·온라인·비용·팀/개인·기간 같은 바라는 조건
- exclude(빼기): 원하지 않는 것
- 사용자가 바꾼 칸만 바꾸고 나머지는 지금 기준 그대로 둔다. 말하지 않은 것은 지어내지 말고 빈 문자열."""


def parse_criteria(about: str | None) -> dict:
    """about 글 → {what, why, conditions, exclude}. 예전 한 줄 설명(접두어 없음)은 '무엇'으로 본다."""
    names = {label: key for key, label in CRITERIA}
    out = {k: "" for k, _ in CRITERIA}
    for line in (about or "").splitlines():
        if m := _LINE.match(line):
            out[names[m.group(1)]] = m.group(2).strip()
    if not any(out.values()) and (about or "").strip():
        out["what"] = about.strip()
    return out


def format_criteria(d: dict) -> str:
    return "\n".join(f"{label}: {str(d.get(k) or '').strip()}" for k, label in CRITERIA if str(d.get(k) or "").strip())


def missing_criteria(d: dict) -> list[str]:
    """비어 있는 필수 칸의 이름(무엇·왜)."""
    return [label for k, label in CRITERIA if k in REQUIRED and not str(d.get(k) or "").strip()]


def refine_criteria(label: str, about: str, text: str, client=None) -> dict:
    """'말로 정하기': 지금 기준 + 사용자 말 → 새 기준 {about, missing, source}. Claude가 없으면 빈 필수 칸부터 채운다."""
    cur = parse_criteria(about)
    raw = ask(client, CRITERIA_SYSTEM, [{"role": "user", "content": f"관심 분야: {label}\n지금 기준:\n{format_criteria(cur) or '(없음)'}\n\n사용자 말: {text}"}],
              schema=CRITERIA_SCHEMA) if client else None
    try:
        new = {k: str(v).strip()[:200] for k, v in json.loads(raw).items() if k in cur} if raw else None
    except (ValueError, AttributeError):
        new = None
    if new is None:  # 규칙: 비어 있는 필수 칸(무엇→왜)부터, 다 있으면 조건에 덧붙인다
        new = dict(cur)
        slot = next((k for k in REQUIRED if not cur[k]), "conditions")
        new[slot] = f"{cur[slot]}, {text.strip()}" if cur[slot] else text.strip()
    merged = {**cur, **new}
    return {"about": format_criteria(merged), "missing": missing_criteria(merged), "source": "llm" if raw and new else "rules"}
