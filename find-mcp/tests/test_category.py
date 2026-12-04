"""새 관심 분야(카테고리) 초안: 규칙은 말에서 이름만 뽑고, Claude가 있으면 이름·판정 방식·설명까지."""
import json
from types import SimpleNamespace

import pytest

from find.category import draft_category, draft_rules


@pytest.mark.parametrize("text, label", [
    ("요즘 해외 교환학생도 관심 있어", "해외 교환학생"),
    ("장학금 카테고리 추가해 줘", "장학금"),
    ("나 대외활동 서포터즈에 관심이 생겼어", "대외활동 서포터즈"),
])
def test_rules_take_the_topic_words(text, label):
    d = draft_rules(text)
    assert d["label"] == label and d["judge"] == "eligibility" and d["source"] == "rules"
    assert d["key"].startswith("custom-")


def test_rules_key_is_stable():
    assert draft_rules("장학금 카테고리 추가해 줘")["key"] == draft_rules("장학금 관심 있어")["key"]


def test_claude_draft_used_when_valid():
    payload = {"label": "교환학생", "judge": "eligibility", "about": "해외 교환·어학연수 모집"}
    fake = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: SimpleNamespace(
        content=[SimpleNamespace(type="text", text=json.dumps(payload))], stop_reason="end_turn"))))
    d = draft_category("요즘 해외 교환학생도 관심 있어", client=fake)
    assert d == {**payload, "key": draft_rules("교환학생 관심 있어")["key"], "source": "llm"}
