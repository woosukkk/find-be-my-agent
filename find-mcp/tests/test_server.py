import json

import pytest

from find import server

AS_OF = "2026-12-10"
ME = {
    "age": 23, "student": True, "grade": 3, "major": "소프트웨어학과", "solo": True,
    "busy": [{"name": "기말고사", "start": "2026-12-15", "end": "2026-12-21"}],
    "env": {"os": "windows", "runtimes": ["python", "node", "git", "claude-code"], "free_only": True},
}


def test_lists_three_builtin_categories():
    assert [c["id"] for c in server.list_categories()] == ["job", "contest", "tech"]


def test_search_contests_by_deadline():
    got = [p["id"] for p in server.search(as_of=AS_OF, category="contest")]
    assert got[:3] == ["be-my-agent-2026", "sjcu-ai-service-dev-contest-2026-2", "hackon-ai-game-hackathon-2026"]
    assert len(got) == 8


def test_search_by_keyword_across_categories():
    got = {p["category"] for p in server.search(as_of=AS_OF, query="mcp")}
    assert got == {"contest", "tech"}


def test_check_job_combines_eligibility_and_conflicts():
    [card] = server.check(profile=ME, ids=["counterpoint-backend-data-intern"], as_of=AS_OF)
    assert card["verdict"] == "확인 필요"  # 재학생 지원 가능 여부는 사람이 확인
    assert [c["kind"] for c in card["conflicts"]] == ["deadline_in_busy"]


def test_check_rejects_employed_for_jobseeker_contest():
    [card] = server.check(profile={**ME, "employed": True}, ids=["superb-ai-bdai-vision-hackathon-2"], as_of=AS_OF)
    assert card["verdict"] == "불가"  # 현직자 불가


def test_check_tech_uses_applicability():
    [card] = server.check(profile=ME, ids=["tech-superpowers"], as_of=AS_OF)
    assert card["verdict"] == "가능" and card["category"] == "tech"


def test_check_unknown_id_reports_error():
    [card] = server.check(profile=ME, ids=["no-such-id"], as_of=AS_OF)
    assert "error" in card


def test_check_is_repeatable():
    ids = ["be-my-agent-2026", "lg-aimers-10", "tech-scrapling"]
    assert server.check(ME, ids, AS_OF) == server.check(ME, ids, AS_OF)


def test_export_ics_only_for_given_ids():
    ics = server.export_ics(ids=["be-my-agent-2026", "tech-scrapling"], as_of=AS_OF)
    assert ics.count("BEGIN:VEVENT") == 1 and "UID:be-my-agent-2026@find" in ics


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_tools_are_callable_over_mcp():
    names = {t.name for t in await server.mcp.list_tools()}
    assert {"list_categories", "search", "check", "export_ics"} <= names
    res = await server.mcp.call_tool("search", {"as_of": AS_OF, "category": "tech", "query": "python"})
    assert not res.is_error
    assert "tech-scrapling" in json.dumps(res.model_dump(), ensure_ascii=False)


def test_find_as_of_pins_the_day(monkeypatch):
    monkeypatch.setenv("FIND_AS_OF", AS_OF)
    assert server.search(as_of="2027-01-01", category="contest") == server.search(category="contest")
    assert server.search(category="contest")  # 심사 날짜가 흘러도 기준일 공고가 보인다


def test_recommend_finds_and_judges_in_one_call():
    out = server.recommend(profile={**ME, "employed": True}, category="contest", as_of=AS_OF)
    groups = [c["group"] for c in out["items"]]
    assert out["as_of"] == AS_OF and sum(out["counts"].values()) == len(groups)
    dues = [c["deadline"] for c in out["items"] if c.get("deadline")]
    assert dues == sorted(dues)  # 기본은 마감 가까운 순
    by_group = server.recommend(profile={**ME, "employed": True}, category="contest", as_of=AS_OF, sort="group")
    assert [c["group"] for c in by_group["items"]] == sorted(groups, key=server.GROUPS.index)  # 높음 → 보통 → 낮음 → 안 돼요
    assert next(c for c in out["items"] if c["id"] == "superb-ai-bdai-vision-hackathon-2")["group"] == "안 돼요"


def test_recommend_same_list_for_english_or_korean_query():
    a = [c["id"] for c in server.recommend({}, "contest", "hackathon", AS_OF)["items"]]
    b = [c["id"] for c in server.recommend({}, "contest", "해커톤", AS_OF)["items"]]
    assert a and a == b


def test_recommend_falls_back_to_whole_category_when_query_misses():
    r = server.recommend({}, "contest", "삼성", AS_OF)
    assert r["query_matched"] is False and r["items"] == server.recommend({}, "contest", None, AS_OF)["items"]


def test_recommend_groups_by_score():
    r = server.recommend({**ME, "busy": [{"name": "기말고사", "start": "2026-12-15", "end": "2026-12-21"}]}, "contest", None, "2026-12-15")
    g = {c["id"]: (c["group"], c["score"]) for c in r["items"]}
    assert g["sjcu-ai-spark-contest-2026"] == ("안 돼요", None)  # 마감이 기말 중
    assert g["sjcu-genai-agent-contest-2026"] == ("높음", 86)  # 기말 뒤 10일/필요 14일 → 36, 확인할 것 없음 → 50


def test_recommend_gives_d_day_from_pinned_day():
    r = server.recommend(ME, "contest", None, "2026-12-15")
    d = {c["id"]: c["d_day"] for c in r["items"]}
    assert d["sjcu-genai-agent-contest-2026"] == "D-16"  # 12/15 → 12/31
    assert d["superb-ai-bdai-vision-hackathon-2"] == "D-26"
    assert server._d_day({"deadline": "2026-12-15T23:59:00+09:00"}, "2026-12-15") == "D-day"
    assert server._d_day({}, "2026-12-15") == ""


def test_discover_answers_searching_then_result_within_builder_limit(monkeypatch):
    import threading
    gate, calls = threading.Event(), []

    def slow(query, as_of, sources=None, **kw):
        calls.append(query)
        gate.wait(5)
        return {"query": query, "as_of": as_of, "items": [{"id": "web-1"}]}

    monkeypatch.setattr(server, "_discover", slow)
    monkeypatch.setattr(server, "DISCOVER_WAIT", 0.2)
    monkeypatch.setattr(server, "_JOBS", {})
    first = server.discover("장학금", as_of=AS_OF)
    assert first["status"] == "searching" and first["items"] == []
    gate.set()
    again = server.discover("장학금", as_of=AS_OF)  # 같은 인자 → 같은 찾기를 이어 받음
    assert again["items"] == [{"id": "web-1"}] and calls == ["장학금"]


def test_same_person_said_differently_gets_same_verdicts_and_brief():
    plain = {"age": 23, "student": True, "grade": 3, "major": "컴퓨터공학", "solo": True}
    said = {"age": "23살", "student": "재학", "grade": "3학년", "major": "컴공", "solo": "혼자"}
    a, b = server.recommend(plain, "job", None, "2026-12-15"), server.recommend(said, "job", None, "2026-12-15")
    assert [(c["id"], c["group"], c["score"]) for c in a["items"]] == [(c["id"], c["group"], c["score"]) for c in b["items"]]
    assert a["brief"] == b["brief"] and a["brief"].startswith("12/15(화) 기준으로 인턴·채용 공고")
    assert all(c["line"][2:] in a["brief"] for c in a["items"][:5])


def test_brief_follows_reply_skeleton():
    r = server.recommend({"age": 30, "employed": True}, "contest", "Superb AI", "2026-12-15")
    assert r["brief"].splitlines()[2:] == ["- ✕ 2027 제2회 Superb AI × BDAI Vision AI 해커톤: 마감 1/10(일) 23:59 (D-26) · 미취업자만, 재직 중이라 불가",
                                          "", "조건이 바뀌면 다시 따져 드릴게요."]


def test_overseas_resident_is_blocked_from_domestic_contest():
    r = server.recommend({"overseas": "yes"}, "contest", "AI 불씨", "2026-12-15")
    assert r["items"][0]["group"] == "안 돼요" and "해외 거주라 불가" in r["brief"]


def test_closing_asks_only_for_missing_profile_fields():
    r = server.recommend({"age": 23, "student": True, "solo": True}, "contest", "Superb AI", "2026-12-15")
    assert r["brief"].endswith("취업 여부를 알려 주시면 더 정확하게 따져 드릴게요. 마음에 드는 걸 골라 주시면 준비 체크리스트를 만들어 드릴게요.")


def test_memo_keeps_llm_answer_across_calls_in_judging_mode(monkeypatch, tmp_path):
    monkeypatch.setenv("FIND_AS_OF", "2026-12-15")
    monkeypatch.setattr(server, "MEMO_DIR", tmp_path)
    answers = iter([{"text": "첫 답", "source": "llm"}, {"text": "다른 답", "source": "llm"}])
    monkeypatch.setattr(server, "_assist", lambda *a, **k: next(answers))
    card = {"id": "x", "title": "t"}
    first = server.assist(card, "checklist", me={"busy": [{"name": "기말", "start": "2026-12-15", "end": "2026-12-21"}]})
    again = server.assist({**card, "score": 1}, "checklist", me={"busy": [{"name": "시험", "start": "2026-12-15", "end": "2026-12-21"}]})
    assert first == again == {"text": "첫 답", "source": "llm"}


def test_offline_mode_never_builds_a_model_client(monkeypatch):
    from find import llm
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("FIND_OFFLINE", "1")
    assert llm.default_client() is None  # 빌더 배포: 이용자 입력을 외부 모델로 보내지 않는다


def test_assist_by_id_rebuilds_the_same_card_as_recommend(monkeypatch, tmp_path):
    monkeypatch.setenv("FIND_AS_OF", "2026-12-15")
    monkeypatch.setattr(server, "MEMO_DIR", tmp_path)
    busy = [{"name": "기말고사", "start": "2026-12-15", "end": "2026-12-21"}]
    card = server.recommend(profile={"busy": busy}, query="생성형 AI 에이전트", as_of="2026-12-15")["items"][0]
    by_id = server.assist(id=card["id"], kind="checklist", me={"busy": busy})
    assert by_id == server.assist(card, "checklist", me={"busy": busy})


def test_object_args_are_optional_so_the_builder_keeps_their_keys():
    """빌더 어댑터는 필수 object 인자의 키를 버린다 — 모델에 보이는 object 인자는 모두 선택(anyOf null)이어야 한다."""
    import anyio, json
    for t in anyio.run(server.mcp.list_tools):
        for name, prop in t.input_schema.get("properties", {}).items():
            if prop.get("type") == "object":
                raise AssertionError(f"{t.name}.{name}는 dict | None = None 이어야 한다")


def test_short_hecto_name_and_bare_link_and_career():
    assert server.recommend({}, "contest", "헥토 챌린지", "2026-12-15")["query_matched"]
    assert server.analyze_posting("이 링크 공고 봐줘 https://example.com/contest/123", {}, "2026-12-15")["items"] == []
    r = server.analyze_posting("ML 엔지니어 인턴\n자격: 관련 경력 3년 이상\n마감: 2027.01.10", {}, "2026-12-15")
    assert "관련 경력 3년 이상" in r["brief"]


def test_sort_follows_request_and_mixes_categories():
    r = server.recommend({}, "contest,job", None, "2026-12-15", sort="free_days")
    assert {c["category"] for c in r["items"]} == {"contest", "job"} and "준비일 넉넉한 순으로" in r["brief"]
    free = [c["free_days"] for c in r["items"] if c.get("free_days") is not None]
    assert free == sorted(free, reverse=True) and r["items"][-1].get("free_days") is None  # 값 없는 건 맨 뒤
    late = server.recommend({}, "contest", None, "2026-12-15", desc=True)["items"]
    assert [c["deadline"] for c in late] == sorted((c["deadline"] for c in late), reverse=True)
    assert server.recommend({}, "contest", None, "2026-12-15", sort="상금")["sort"] == "deadline"  # 모르는 기준은 기본으로


def test_due_filters_by_deadline_window_and_says_when_empty():
    r = server.recommend({}, None, None, "2026-12-15", due="tomorrow")
    assert [c["id"] for c in r["items"]] == ["counterpoint-backend-data-intern"] and "12/16까지 마감인 항목" in r["brief"]
    week = server.recommend({}, "contest", None, "2026-12-15", due="this_week")["items"]  # 화요일 → 일요일 12/20
    assert {c["id"] for c in week} == {"sjcu-ai-spark-contest-2026"}
    assert server.recommend({}, "contest", None, "2026-12-15", due="today")["brief"] == \
        "12/15(화) 기준으로 12/15까지 마감인 공모전이 없어요. 기간이나 조건을 바꿔 다시 물어봐 주세요."


def test_several_postings_in_one_query_and_events_for_detail_questions():
    r = server.recommend({}, "contest", "AI 불씨, 생성형 AI", "2026-12-15")
    assert {c["id"] for c in r["items"]} == {"sjcu-ai-spark-contest-2026", "sjcu-genai-agent-contest-2026"}
    sup = server.recommend({}, "contest", "Superb AI", "2026-12-15")["items"][0]
    assert any("오프라인" in e["name"] for e in sup["events"])


def test_tool_the_user_says_they_lack_blocks_tech_item():
    r = server.recommend({"env": {"missing": ["Claude Code"]}}, "tech", None, "2026-12-15")
    blocked = {c["id"] for c in r["items"] if c["group"] == "안 돼요"}
    assert "tech-claude-code-setup" in blocked and "tech-scrapling" not in blocked


def test_cannot_is_one_rule_for_every_category():
    no_video = server.recommend({"cannot": ["영상"]}, "contest", "AI 불씨", "2026-12-15")["items"][0]
    assert no_video["group"] == "안 돼요" and "영상 필요" in no_video["line"]
    offline = server.recommend({"cannot": ["오프라인"]}, "contest", "Superb AI", "2026-12-15")["items"][0]
    assert offline["group"] == "안 돼요"
    node = {c["id"]: c["group"] for c in server.recommend({"cannot": ["노드"]}, "tech", None, "2026-12-15")["items"]}
    assert node["tech-react-bits"] == "안 돼요" and node["tech-scrapling"] != "안 돼요"
    assert server.recommend({"cannot": ["맥"]}, "tech", "Superpowers", "2026-12-15")["items"][0]["group"] != "안 돼요"  # 여러 OS 지원


def test_fixed_notes_come_from_server():
    assert server.recommend({}, "contest", None, "2026-12-15", sort="상금")["brief"].startswith(
        "상금 기준으로는 정렬할 수 없어서 마감 가까운 순으로 보여 드릴게요.\n12/15(화) 기준으로")
    assert server.recommend({}, "contest", "삼성", "2026-12-15")["brief"].startswith("저장된 데이터에는 삼성 공고가 없어요.")


def test_level_blocks_high_schooler_only_when_said():
    hs = server.recommend({"level": "고등학생", "age": 17}, "contest", "Superb AI", "2026-12-15")["items"][0]
    assert hs["group"] == "안 돼요" and "고등학생이라 불가" in hs["line"]
    uni = server.recommend({"level": "대학생"}, "contest", "Superb AI", "2026-12-15")["items"][0]
    assert uni["group"] != "안 돼요"
    none = server.recommend({}, "contest", "Superb AI", "2026-12-15")["items"][0]
    assert "level" not in [r["rule"] for r in none["reasons"]]


def test_other_as_of_is_told_when_day_is_pinned(monkeypatch):
    monkeypatch.setenv("FIND_AS_OF", "2026-12-15")
    b = server.recommend({}, "contest", None, "2027-03-01")["brief"]
    assert b.startswith("피니는 12/15(화) 기준 공고로만 따질 수 있어서")
    assert not server.recommend({}, "contest", None, "2026-12-15")["brief"].startswith("피니는")


def test_tech_list_without_deadlines_does_not_claim_deadline_order():
    b = server.recommend({}, "tech", None, "2026-12-15")["brief"]
    assert "개발 도구 소식 6개를 따져 봤어요." in b and "마감 가까운" not in b


def test_closing_does_not_ask_for_info_only_blocked_items_need():
    b = server.recommend({"level": "고등학생"}, "contest", "Superb AI", "2026-12-15")["brief"]
    assert "취업 여부" not in b


def test_pasted_scholarship_has_clean_title_and_no_team_question():
    b = server.analyze_posting("2027 OO재단 장학생 모집 / 대상: 4년제 대학 2~4학년 재학생 / 접수 2027.1.5까지",
                               {"age": 21, "student": True}, "2026-12-15")["brief"]
    assert "2027 OO재단 장학생 모집:" in b and "팀 구성" not in b
