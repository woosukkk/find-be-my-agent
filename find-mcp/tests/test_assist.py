"""세션 도우미: 규칙 체크리스트는 늘 같고, Claude가 있으면 Claude 답, 실패하면 규칙으로."""
from types import SimpleNamespace

from find.assist import assist, checklist

CARD = {
    "category": "contest", "title": "Be My Agent", "url": "https://example.com/c",
    "deadline_text": "12/11(금) 15:00",
    "reasons": [
        {"rule": "age", "ok": True, "text": "나이 조건 19세 이상, 내 나이 23세"},
        {"rule": "other", "ok": None, "text": "직접 확인: 다른 공모전 출품작 불가"},
        {"rule": "team", "ok": False, "text": "3인 이상 팀 필수, 혼자 참가라 불가"},
    ],
    "conflicts": [{"kind": "deadline_before_busy", "text": "Be My Agent: 마감 12/13이 기말고사 시작 직전"}],
}


def test_checklist_lists_deadline_conflicts_checks_and_link():
    assert checklist(CARD) == [
        "마감: 12/11(금) 15:00",
        "일정: Be My Agent: 마감 12/13이 기말고사 시작 직전",
        "주의: 3인 이상 팀 필수, 혼자 참가라 불가",
        "확인: 다른 공모전 출품작 불가",
        "원문 확인: https://example.com/c",
    ]


def test_rules_checklist_answer_is_stable():
    a = assist(CARD, "checklist")
    assert a == assist(CARD, "checklist")
    assert a["source"] == "rules" and a["text"].startswith("할 일 체크리스트")


def test_rules_ideas_gives_facts_and_task_for_the_caller_to_write():
    a = assist(CARD, "ideas")
    assert "Claude" not in a["text"] and "API_KEY" not in a["text"]  # 내부 사정을 답에 흘리지 않는다
    assert "마감: 12/11(금) 15:00" in a["text"] and "5개" in a["write"] and a["facts"]


class FakeClaude:
    def __init__(self, text="아이디어 1 ...", error=None, stop_reason="end_turn"):
        self.text, self.error, self.stop_reason, self.calls = text, error, stop_reason, []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        if self.error:
            raise self.error
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.text)], stop_reason=self.stop_reason)


def test_ideas_with_claude_asks_for_five_ideas():
    fake = FakeClaude()
    a = assist(CARD, "ideas", client=fake)
    assert a == {"text": "아이디어 1 ...", "source": "llm"}
    assert "5개" in fake.calls[0]["system"] and fake.calls[0]["model"] == "claude-opus-5-5"


def test_chat_passes_history_and_message():
    fake = FakeClaude("답")
    assist(CARD, "chat", message="이거 혼자 할 수 있어?", history=[{"role": "user", "content": "안녕"}, {"role": "assistant", "content": "네"}], client=fake)
    msgs = fake.calls[0]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"] and msgs[-1]["content"] == "이거 혼자 할 수 있어?"


def test_claude_failure_falls_back_to_rules():
    assert assist(CARD, "chat", message="?", client=FakeClaude(error=RuntimeError("x")))["source"] == "rules"
    assert assist(CARD, "ideas", client=FakeClaude(stop_reason="refusal"))["source"] == "rules"


def test_checklist_uses_server_deadline_label_and_prep_days():
    lines = checklist({**CARD, "deadline_label": "12/22(화) 18:00", "free_days": 1, "need_days": 2, "prep_kind": "교육 신청서"})
    assert lines[0] == "마감: 12/22(화) 18:00"
    assert lines[1] == "준비: 바쁜 기간을 빼고 준비할 수 있는 날 1일, 필요 2일 — 교육 신청서"


DATED = {"category": "contest", "title": "AI 공모전", "deadline": "2026-12-31T23:59:00+09:00", "need_days": 14,
         "prep_kind": "작동하는 서비스"}
EXAM = {"busy": [{"name": "기말고사", "start": "2026-12-15", "end": "2026-12-21"}]}


def test_rules_checklist_plans_by_date_around_busy_days():
    t = assist(DATED, "checklist", me=EXAM, today="2026-12-15")["text"]
    assert t == assist(DATED, "checklist", me=EXAM, today="2026-12-15")["text"]  # 모델 없이 늘 같다
    assert "- 12/22(화): 원문 공지 확인" in t and "작동하는 서비스 만들기" in t
    assert "- 12/31(목): 최종 점검 후 제출" in t and "12/15~12/21은 기말고사라" in t
    assert "10일, 필요 14일이라 4일 부족" in t and not any(f"- 12/{d}(" in t for d in range(15, 22))


def test_rules_checklist_says_when_no_free_day_left():
    t = assist({**DATED, "deadline": "2026-12-20T23:59:00+09:00"}, "checklist", me=EXAM, today="2026-12-15")["text"]
    assert "준비할 날이 없어요" in t
