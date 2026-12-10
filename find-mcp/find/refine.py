"""공고 붙여넣기 분석: 사용자가 붙여 넣은 공고 본문 → 판정 규칙이 읽는 고정 스키마 공고.

Claude가 있으면 Claude로 추출하고(같은 입력이면 캐시), 없거나 실패하면 정규식 규칙으로 뽑는다.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime

from find.classify import classify_rules
from find.llm import ask

_NULL_INT = {"anyOf": [{"type": "integer"}, {"type": "null"}]}
_NULL_STR = {"anyOf": [{"type": "string"}, {"type": "null"}]}
SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "org": _NULL_STR,
        "category": {"type": "string", "enum": ["job", "contest", "tech"]},
        "deadline": _NULL_STR,
        "deadline_text": _NULL_STR,
        "summary": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "url": _NULL_STR,
        "eligibility": {
            "type": "object",
            "properties": {
                "min_age": _NULL_INT, "max_age": _NULL_INT,
                "students_only": {"type": "boolean"},
                "grades": {"type": "array", "items": {"type": "integer"}},
                "majors": {"type": "array", "items": {"type": "string"}},
                "team": {"anyOf": [{"type": "string", "enum": ["solo_ok", "team_required"]}, {"type": "null"}]},
                "min_team": _NULL_INT,
                "other": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["min_age", "max_age", "students_only", "grades", "majors", "team", "min_team", "other"],
            "additionalProperties": False,
        },
        "events": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "date": {"type": "string"}, "attend": {"type": "boolean"}},
                "required": ["name", "date", "attend"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["title", "org", "category", "deadline", "deadline_text", "summary", "tags", "url", "eligibility", "events"],
    "additionalProperties": False,
}

SYSTEM = """너는 '피니드'의 공고 추출기다. 사용자가 붙여 넣은 공모전·인턴·기술 소식 본문에서 사실만 뽑아 JSON으로 답한다.
- 본문에 없는 것은 추측하지 말고 null·빈 목록으로 둔다.
- deadline: 접수·제출 마감 일시를 ISO 8601(+09:00)로. 시각이 없으면 23:59. 연도가 없으면 기준일 이후 가장 가까운 날짜.
- eligibility.team: 개인 참가가 되면 solo_ok, 팀만 되면 team_required, 언급이 없으면 null. 규칙으로 판정하기 어려운 조건은 other에 원문 그대로.
- events: 참석이 필요한 일정(발표·시상식 등). attend는 참석 필수 여부.
- category: job(인턴·채용), contest(공모전·해커톤·대외활동), tech(개발 도구·라이브러리 소식)."""

_CACHE: dict[tuple[str, str], dict] = {}
_FULL = re.compile(r"(\d{4})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})")
_SHORT = re.compile(r"(\d{1,2})\s*(?:월\s*|/)(\d{1,2})")
_TIME = re.compile(r"(\d{1,2}):(\d{2})")
_DEADLINE_LINE = ("마감", "접수", "기간", "까지", "~", "제출")


def _id(text: str) -> str:
    return "paste-" + hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]


def _deadline(lines: list[str], as_of: str) -> tuple[str | None, str | None]:
    today = date.fromisoformat(as_of)
    for line in lines:
        if not any(k in line for k in _DEADLINE_LINE):
            continue
        full = _FULL.findall(line)
        if full:
            y, m, d = map(int, full[-1])
        else:
            short = _SHORT.findall(line)
            if not short:
                continue
            m, d = map(int, short[-1])
            y = today.year + (date(today.year, m, d) < today)
        times = _TIME.findall(line)
        hh, mm = map(int, times[-1]) if times else (23, 59)
        return datetime(y, m, d, hh, mm).isoformat() + "+09:00", f"{m}/{d} {hh:02d}:{mm:02d}"
    return None, None


# 한 줄로 붙여도 제목이 본문 전체가 되지 않게, 이 말들 앞에서 자른다
_TITLE_CUT = re.compile(r"\s+/|\s+(?:접수|마감|참가\s*자격|지원\s*자격|모집\s*기간|기간|주최|https?://)")


def _title(first_line: str) -> str:
    return _TITLE_CUT.split(first_line, maxsplit=1)[0][:80]


def refine_rules(text: str, as_of: str) -> dict:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    url = re.search(r"https?://[^\s)>\]]+", text)
    org = re.search(r"주최\s*[:：]\s*(\S+)", text)
    deadline, deadline_text = _deadline(lines, as_of)
    category = classify_rules(text)["category"]

    e: dict = {}
    if m := re.search(r"만\s*(\d{2})\s*세\s*이상", text):
        e["min_age"] = int(m.group(1))
    if m := re.search(r"(\d{2})\s*세\s*(?:이하|까지)", text):
        e["max_age"] = int(m.group(1))
    if m := re.search(r"(?<![\d.])(\d{2})\s*세?\s*[~\-–]\s*(\d{2})\s*세", text):
        e["min_age"], e["max_age"] = int(m.group(1)), int(m.group(2))
    if "재학생" in text:
        e["students_only"] = True
    if m := re.search(r"경력\s*(\d+)\s*년\s*이상", text):  # 프로필에 경력이 없어 사람이 확인
        e["other"] = [f"관련 경력 {m.group(1)}년 이상"]
    team_n = re.search(r"(\d+)\s*인\s*이상\s*팀", text)
    if team_n or re.search(r"팀\s*(?:구성\s*)?필수", text):
        e["team"] = "team_required"
        if team_n:
            e["min_team"] = int(team_n.group(1))
    elif "개인" in text:
        e["team"] = "solo_ok"
    elif re.search(r"팀|공모전|해커톤|대회|경진", text):  # 팀으로 나갈 수 있는 행사에서만 '팀 조건 확인'을 묻는다(장학금·봉사 등은 묻지 않음)
        e["team"] = None

    return {
        "id": _id(text), "category": "contest" if category == "none" else category,
        "title": _title(lines[0]) if lines else "붙여 넣은 공고", "org": org.group(1) if org else None,
        "url": url.group(0) if url else None, "deadline": deadline, "deadline_text": deadline_text,
        "summary": " ".join(lines[1:3])[:120], "tags": [], "eligibility": e, "events": [], "source": "rules",
    }


def _clean(data: dict, text: str) -> dict | None:
    """Claude 답을 판정 규칙이 읽는 모양으로 다듬는다. 형식이 틀리면 None."""
    if not isinstance(data.get("title"), str) or data.get("category") not in ("job", "contest", "tech"):
        return None
    if data.get("deadline"):
        try:
            datetime.fromisoformat(data["deadline"])
        except (TypeError, ValueError):
            data["deadline"] = None
    raw = data.get("eligibility") or {}
    e = {k: v for k, v in raw.items() if v not in (None, [], False) and k != "team"}
    e["team"] = raw.get("team")
    return {
        "id": _id(text), "category": data["category"], "title": data["title"][:80], "org": data.get("org"),
        "url": data.get("url"), "deadline": data.get("deadline"), "deadline_text": data.get("deadline_text"),
        "summary": (data.get("summary") or "")[:200], "tags": data.get("tags") or [], "eligibility": e,
        "events": data.get("events") or [], "source": "llm",
    }


def refine(text: str, as_of: str, client=None) -> dict:
    key = (hashlib.sha1(text.encode("utf-8")).hexdigest(), as_of)
    if key in _CACHE:
        return _CACHE[key]
    raw = ask(client, f"{SYSTEM}\n기준일: {as_of}", [{"role": "user", "content": text}], effort="low", max_tokens=4096, schema=SCHEMA) if client else None
    try:
        posting = _clean(json.loads(raw), text) if raw else None
    except ValueError:
        posting = None
    if posting is None:
        return refine_rules(text, as_of)
    _CACHE[key] = posting  # 같은 공고를 다시 붙여도 같은 결과(재실행 일관성)
    return posting
