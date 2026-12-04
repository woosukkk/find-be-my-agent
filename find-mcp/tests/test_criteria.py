"""관심 분야 기준 하네스: 무엇·왜가 없으면 저장 제안을 막고, 기준은 찾기·도우미에 들어간다."""
from types import SimpleNamespace

from find.agent import _Run, _live
from find.assist import assist
from find.category import format_criteria, missing_criteria, parse_criteria, refine_criteria
from find.discover import _key

FULL = {"what": "영화제 자원봉사", "why": "경력", "conditions": "서울·주말", "exclude": "유료"}


def test_format_and_parse_round_trip_and_legacy_text():
    text = format_criteria(FULL)
    assert text == "무엇: 영화제 자원봉사\n왜: 경력\n조건: 서울·주말\n빼기: 유료"
    assert parse_criteria(text) == FULL
    assert parse_criteria("해외 교환학생 모집 공고")["what"] == "해외 교환학생 모집 공고"  # 예전 한 줄 설명은 '무엇'
    assert missing_criteria(parse_criteria("")) == ["무엇", "왜"]


def test_refine_without_claude_fills_required_slots_first():
    r = refine_criteria("영화", "", "영화제 자원봉사")
    assert r["about"] == "무엇: 영화제 자원봉사" and r["missing"] == ["왜"]
    r = refine_criteria("영화", r["about"], "경력 쌓으려고")
    assert r["missing"] == [] and "왜: 경력 쌓으려고" in r["about"]


def test_agent_blocks_interest_without_what_and_why():
    run = _Run({"interests": []}, "2026-12-10", None)
    out = run.call("propose_interest", {"label": "영화", "what": "", "why": "", "conditions": "", "exclude": ""})
    assert "무엇·왜" in out["error"] and "물어" in out["error"] and run.actions == []


def test_agent_proposes_interest_and_criteria_with_saved_text():
    run = _Run({"interests": [{"label": "영화", "key": "영화"}]}, "2026-12-10", None)
    run.call("propose_interest", {"label": "장학금", **FULL})
    run.call("propose_criteria", {"key": "영화", **FULL})
    assert run.actions[0] == {"type": "add_interest", "label": "장학금", "about": format_criteria(FULL)}
    assert run.actions[1] == {"type": "set_criteria", "key": "영화", "label": "영화", "about": format_criteria(FULL)}
    assert "없어요" in run.call("propose_criteria", {"key": "없음", **FULL})["error"]


def test_agent_context_marks_interests_without_criteria():
    text = _live({"interests": [{"label": "영화", "key": "영화"}, {"label": "교환", "key": "k", "about": format_criteria(FULL)}]})
    assert "영화(key=영화, 출처 0개) 기준: 기준 없음 — 무엇·왜 모름" in text
    assert "무엇=영화제 자원봉사" in text


def test_search_cache_key_changes_with_criteria():
    assert _key("영화", []) == _key("영화", [], "", "")  # 기준이 없으면 예전 저장 결과 그대로
    assert _key("영화", [], "", "무엇: 시나리오 공모전") != _key("영화", [], "", "무엇: 영화제 자원봉사")


def test_assist_gets_busy_periods_and_criteria_without_student_assumption():
    calls = []
    fake = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(
        create=lambda **kw: calls.append(kw) or SimpleNamespace(content=[SimpleNamespace(type="text", text="ok")], stop_reason="end_turn"))))
    me = {"busy": [{"name": "출장", "start": "2026-12-14", "end": "2026-12-16"}], "facts": [{"label": "상태", "value": "직장인"}],
          "criteria": format_criteria(FULL)}
    assist({"category": "영화", "title": "부산영화제 자원봉사"}, "checklist", client=fake, me=me)
    system = calls[0]["system"]
    assert "출장 2026-12-14~2026-12-16" in system and "상태: 직장인" in system and "무엇: 영화제 자원봉사" in system
    assert "대학생" not in system and "바쁜 기간에는 할 일을 넣지 말고" in system
