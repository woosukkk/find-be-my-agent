"""대화로 프로필 받기: 말에서 바뀐 칸만 뽑는다. 저장은 앱이 기기에만 한다."""
import json
from types import SimpleNamespace

import pytest

from find.profile import extract_profile, extract_rules

AS_OF = "2026-12-10"


@pytest.mark.parametrize("text, changes", [
    ("나 23살 소프트웨어학과 3학년이고 12/15부터 12/21까지 기말이야",
     {"age": 23, "grade": 3, "major": "소프트웨어학과", "student": True,
      "busy": [{"name": "기말고사", "start": "2026-12-15", "end": "2026-12-21"}]}),
    ("12월 15일부터 21일까지 기말", {"busy": [{"name": "기말고사", "start": "2026-12-15", "end": "2026-12-21"}]}),
    ("1/5~1/9 중간고사 있어", {"busy": [{"name": "중간고사", "start": "2027-01-05", "end": "2027-01-09"}]}),
    ("이번에 휴학했어", {"student": False, "facts": [{"label": "상태", "value": "휴학"}]}),
    ("혼자 나갈 거야", {"solo": True}),
    ("팀으로 나갈 거야", {"solo": False}),
    ("윈도우에 python이랑 node 있어, 무료만 쓸래", {"env": {"os": "windows", "runtimes": ["python", "node"], "free_only": True}}),
    ("세종대 다니는 2학년이야", {"school": "세종대", "grade": 2, "student": True}),
    ("서울대학교 경영학과 재학 중", {"school": "서울대학교", "major": "경영학과", "student": True,
                                  "facts": [{"label": "상태", "value": "재학"}]}),
    # 학생이 아니어도 된다 — 상태·사는 곳 같은 사실로 남는다
    ("31살 직장인이고 부산에 살아", {"age": 31, "student": False,
                                "facts": [{"label": "상태", "value": "직장인"}, {"label": "사는 곳", "value": "부산"}]}),
    ("요즘 취준 중이야", {"student": False, "facts": [{"label": "상태", "value": "구직 중"}]}),
    ("안녕", {}),
])
def test_rules(text, changes):
    assert extract_rules(text, AS_OF) == {"changes": changes, "source": "rules"}


def test_claude_answer_keeps_only_mentioned_fields():
    payload = {"age": 24, "student": None, "grade": None, "major": "경영학과", "solo": None,
               "busy": [], "facts": [{"label": "소속", "value": " 네이버 "}, {"label": "", "value": "x"}],
               "env": {"os": None, "runtimes": [], "free_only": None}}
    fake = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: SimpleNamespace(
        content=[SimpleNamespace(type="text", text=json.dumps(payload))], stop_reason="end_turn"))))
    assert extract_profile("24살 경영학과고 네이버 다녀", AS_OF, client=fake) == {
        "changes": {"age": 24, "major": "경영학과", "facts": [{"label": "소속", "value": "네이버"}]}, "source": "llm"}


def test_claude_failure_uses_rules():
    def boom(**kw):
        raise RuntimeError("x")
    fake = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=boom)))
    assert extract_profile("23살이야", AS_OF, client=fake) == {"changes": {"age": 23}, "source": "rules"}
