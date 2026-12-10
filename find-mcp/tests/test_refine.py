"""공고 붙여넣기 분석: 본문 → 고정 스키마 공고. 규칙 추출은 늘 같고, Claude 답은 같은 입력이면 캐시."""
import json
from types import SimpleNamespace

from find.refine import refine, refine_rules

POST = """[모집] 2027 대학생 AI 해커톤
주최: 핀드재단
접수 기간: 2026.12.01 ~ 2026.12.18 23:59
참가 자격: 만 19세 이상 대학(원) 재학생, 3인 이상 팀 필수
시상식: 2027년 1월 8일 (수상팀 참석 필수)
자세히: https://example.com/hackathon"""


def test_rules_extract_core_fields():
    p = refine_rules(POST, as_of="2026-12-10")
    assert p["title"] == "[모집] 2027 대학생 AI 해커톤"
    assert p["url"] == "https://example.com/hackathon"
    assert p["category"] == "contest"
    assert p["deadline"] == "2026-12-18T23:59:00+09:00"
    assert p["eligibility"] == {"min_age": 19, "students_only": True, "team": "team_required", "min_team": 3}
    assert p["source"] == "rules" and p["id"].startswith("paste-")


def test_one_line_paste_gets_short_title_and_deadline_text():
    p = refine_rules("[모집] 2027 대학생 AI 해커톤 접수 마감 2026.12.18 23:59 참가 자격 만 19세 이상 https://x.com/a", "2026-12-10")
    assert p["title"] == "[모집] 2027 대학생 AI 해커톤"
    assert p["deadline_text"] == "12/18 23:59"


def test_rules_are_stable_and_id_follows_text():
    assert refine_rules(POST, "2026-12-10") == refine_rules(POST, "2026-12-10")
    assert refine_rules(POST, "2026-12-10")["id"] != refine_rules(POST + " ", "2026-12-10")["id"]


def test_month_day_without_year_uses_next_occurrence():
    p = refine_rules("인턴 모집\n마감 1월 5일까지, 개인 지원", as_of="2026-12-10")
    assert p["deadline"] == "2027-01-05T23:59:00+09:00"
    assert p["category"] == "job" and p["eligibility"]["team"] == "solo_ok"


def test_age_range_is_read_both_ends():
    for s in ("만 19~29세 청년", "19세 ~ 29세", "19-29세"):
        e = refine_rules(f"청년 공모전\n참가 자격: {s}", as_of="2026-12-10")["eligibility"]
        assert (e["min_age"], e["max_age"]) == (19, 29), s


def test_unknown_conditions_stay_unknown():
    p = refine_rules("세미나 안내", as_of="2026-12-10")
    assert p["deadline"] is None and p["eligibility"] == {}  # 팀 행사가 아니면 팀 조건을 묻지 않는다


class FakeClaude:
    def __init__(self, payload):
        self.payload, self.calls = payload, 0
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls += 1
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(self.payload))], stop_reason="end_turn")


LLM = {"title": "AI 해커톤", "org": "핀드재단", "category": "contest", "deadline": "2026-12-18T23:59:00+09:00",
       "deadline_text": "12/18 23:59", "summary": "대학생 AI 해커톤", "tags": ["AI"], "url": "https://example.com/hackathon",
       "eligibility": {"min_age": 19, "max_age": None, "students_only": True, "grades": [], "majors": [],
                       "team": "team_required", "min_team": 3, "other": []},
       "events": [{"name": "시상식", "date": "2027-01-08", "attend": True}]}


def test_claude_result_is_cleaned_and_cached():
    fake = FakeClaude(LLM)
    a = refine(POST, "2026-12-10", client=fake)
    b = refine(POST, "2026-12-10", client=fake)
    assert a == b and fake.calls == 1
    assert a["source"] == "llm" and a["eligibility"] == {"min_age": 19, "students_only": True, "team": "team_required", "min_team": 3}
    assert a["events"] == [{"name": "시상식", "date": "2027-01-08", "attend": True}]


def test_bad_claude_answer_falls_back_to_rules():
    assert refine("x 공모전", "2026-12-10", client=FakeClaude({"title": 1}))["source"] == "rules"
