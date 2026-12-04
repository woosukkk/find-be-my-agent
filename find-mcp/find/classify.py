"""요청 분류: 사용자의 말 → {category, intent, query}.

Claude 자격 증명(ANTHROPIC_API_KEY 등)이 있으면 Claude로, 없거나 실패·거절이면 규칙으로 분류한다.
규칙 분류는 같은 말이면 늘 같은 답을 낸다(재실행 일관성의 바닥).
"""
from __future__ import annotations

import json
import re

from find.llm import ask

CATEGORIES = ("job", "contest", "tech", "none")
INTENTS = ("search", "todo", "paste", "add_category", "profile", "other")

SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": list(CATEGORIES)},
        "intent": {"type": "string", "enum": list(INTENTS)},
        "query": {"type": "string"},
    },
    "required": ["category", "intent", "query"],
    "additionalProperties": False,
}

SYSTEM = """너는 '피니드'의 요청 분류기다. 피니드는 사용자의 관심 분야에서 공고·소식을 모아 조건으로 판정해 주는 앱이다(사용자를 학생으로 가정하지 않는다).
사용자의 말을 읽고 JSON으로만 답한다.
- category: job(인턴·채용·지원서), contest(공모전·해커톤·대외활동), tech(개발 도구·플러그인·라이브러리 소식), none(어느 쪽도 아님)
- intent: search(찾기·추천), todo(진행 중·할 일·마감 확인), paste(공고 본문이나 링크를 붙여 판정을 부탁), add_category(새 관심 분야를 추가), profile(자기 나이·상태(재학·직장인·구직 등)·소속·사는 곳·바쁜 기간·개발 환경 등을 알려 줌), other(그 밖)
- query: 공고 제목·태그에 나올 핵심어 0~2개를 공백으로. 영어는 소문자. '마감', '이번 주', '찾아 줘' 같은 말은 넣지 않는다. 없으면 빈 문자열."""

_KW = {
    "contest": ("공모전", "해커톤", "대회", "챌린지", "경진"),
    "job": ("인턴", "채용", "지원서", "취업", "일자리", "입사"),
    "tech": ("기술", "도구", "플러그인", "라이브러리", "스킬", "프레임워크", "mcp"),
}
_TODO = ("진행 중", "진행중", "할 일", "마감순", "내 목록", "결정한")
_ADD = ("관심 있어", "관심이 생겼", "관심 생겼", "카테고리 추가")
_ASK = ("찾아", "알려", "추천", "뭐 있", "있어")
_PROFILE = re.compile(r"\d+\s*살|\d\s*학년|학과|전공|휴학|재학|기말|중간고사|시험 기간|직장|회사 다|취준|구직|프리랜서|에 살|에서 살")


def classify_rules(text: str) -> dict:
    t = text.lower()
    category = next((c for c, kws in _KW.items() if any(k in t for k in kws)), "none")
    if "http" in t or len(text) > 300:
        intent = "paste"
    elif any(k in t for k in _TODO):
        intent = "todo"
    elif any(k in t for k in _ADD):
        intent = "add_category"
    elif category == "none" and _PROFILE.search(t):
        intent = "profile"
    elif category != "none" or any(k in t for k in _ASK):
        intent = "search"
    else:
        intent = "other"
    # shortcut: 규칙 분류의 검색어는 영어 단어만 쓴다 — 한국어 핵심어는 Claude 분류가 맡는다.
    query = " ".join(dict.fromkeys(re.findall(r"[a-z][a-z0-9+#.-]+", t))) if intent == "search" else ""
    return {"category": category, "intent": intent, "query": query, "source": "rules"}


def classify(text: str, client=None) -> dict:
    raw = ask(client, SYSTEM, [{"role": "user", "content": text}], schema=SCHEMA) if client else None
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        data = {}
    if data.get("category") not in CATEGORIES or data.get("intent") not in INTENTS:
        return classify_rules(text)  # Claude 없음·실패·형식 오류 — 대화는 멈추지 않고 규칙으로
    return {"category": data["category"], "intent": data["intent"], "query": str(data.get("query", "")).strip(), "source": "llm"}
