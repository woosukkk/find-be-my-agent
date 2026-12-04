"""요청 분류: 규칙 분류는 늘 같은 답, Claude가 있으면 Claude 답, 실패하면 규칙으로."""
import json
from types import SimpleNamespace

import pytest

from find.classify import classify, classify_rules


@pytest.mark.parametrize("text, category, intent, query", [
    ("이번 달 마감 AI 공모전 찾아 줘", "contest", "search", "ai"),
    ("인턴 뭐 있어?", "job", "search", ""),
    ("요즘 MCP 서버 만드는 도구 뭐 있어?", "tech", "search", "mcp"),
    ("진행 중인 거 마감순으로 보여 줘", "none", "todo", ""),
    ("요즘 해외 교환학생도 관심 있어", "none", "add_category", ""),
    ("안녕", "none", "other", ""),
    ("나 23살 소프트웨어학과 3학년이고 12/15부터 기말이야", "none", "profile", ""),
    ("이번에 휴학했어", "none", "profile", ""),
])
def test_rules(text, category, intent, query):
    assert classify_rules(text) == {"category": category, "intent": intent, "query": query, "source": "rules"}


def test_pasted_posting_is_paste():
    text = "[모집] 2027 AI 해커톤 https://example.com/contest 참가 자격: 대학생, 3인 이상 팀 " + "상세 요강 " * 40
    assert classify_rules(text)["intent"] == "paste"


class FakeClaude:
    def __init__(self, payload=None, error=None, stop_reason="end_turn"):
        self.payload, self.error, self.stop_reason = payload, error, stop_reason
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))
        self.calls = []

    def _create(self, **kw):
        self.calls.append(kw)
        if self.error:
            raise self.error
        block = SimpleNamespace(type="text", text=json.dumps(self.payload))
        return SimpleNamespace(content=[block], stop_reason=self.stop_reason)


def test_uses_claude_answer_when_available():
    fake = FakeClaude({"category": "contest", "intent": "search", "query": "에이전트"})
    assert classify("에이전트 대회 있어?", client=fake) == {
        "category": "contest", "intent": "search", "query": "에이전트", "source": "llm"}
    assert fake.calls[0]["model"] == "claude-opus-5-5"


def test_falls_back_to_rules_when_claude_fails():
    fake = FakeClaude(error=RuntimeError("no key"))
    assert classify("인턴 뭐 있어?", client=fake)["source"] == "rules"


def test_falls_back_to_rules_on_refusal():
    fake = FakeClaude({"category": "job", "intent": "search", "query": ""}, stop_reason="refusal")
    assert classify("인턴 뭐 있어?", client=fake)["source"] == "rules"


def test_no_client_uses_rules():
    assert classify("인턴 뭐 있어?", client=None)["source"] == "rules"
