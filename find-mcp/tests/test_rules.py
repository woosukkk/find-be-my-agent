from find.rules import check_applicability, check_conflicts, check_eligibility

STUDENT = {
    "age": 23,
    "student": True,
    "grade": 3,
    "major": "소프트웨어학과",
    "solo": True,
    "busy": [{"name": "기말고사", "start": "2026-12-15", "end": "2026-12-21"}],
}


def contest(**elig):
    return {"id": "c1", "title": "테스트 공모전", "deadline": "2026-12-11T15:00:00+09:00", "eligibility": elig}


# --- 자격 판정 ---

def test_open_contest_is_eligible():
    r = check_eligibility(STUDENT, contest(min_age=19, team="solo_ok"))
    assert r["verdict"] == "가능"


def test_team_required_rejects_solo_applicant():
    r = check_eligibility(STUDENT, contest(team="team_required", min_team=3))
    assert r["verdict"] == "불가"
    assert any(x["rule"] == "team" and x["ok"] is False for x in r["reasons"])


def test_too_young_is_rejected():
    r = check_eligibility({**STUDENT, "age": 18}, contest(min_age=19))
    assert r["verdict"] == "불가"


def test_age_text_reads_naturally():
    texts = [check_eligibility(STUDENT, contest(**e))["reasons"][0]["text"]
             for e in ({"min_age": 19}, {"max_age": 34}, {"min_age": 19, "max_age": 29})]
    assert [t.split(",")[0] for t in texts] == ["나이 조건 19세 이상", "나이 조건 34세 이하", "나이 조건 19~29세"]


def test_over_max_age_is_rejected():
    r = check_eligibility({**STUDENT, "age": 35}, contest(max_age=34))
    assert r["verdict"] == "불가"


def test_students_only_rejects_non_student():
    r = check_eligibility({**STUDENT, "student": False}, contest(students_only=True))
    assert r["verdict"] == "불가"


def test_grade_not_in_allowed_list_is_rejected():
    r = check_eligibility(STUDENT, contest(grades=[4]))
    assert r["verdict"] == "불가"


def test_major_matches_by_keyword():
    r = check_eligibility(STUDENT, contest(majors=["컴퓨터", "소프트웨어"]))
    assert r["verdict"] == "가능"


def test_major_mismatch_is_rejected():
    r = check_eligibility(STUDENT, contest(majors=["경영"]))
    assert r["verdict"] == "불가"


def test_missing_profile_field_needs_check():
    profile = {k: v for k, v in STUDENT.items() if k != "age"}
    r = check_eligibility(profile, contest(min_age=19))
    assert r["verdict"] == "확인 필요"


def test_unknown_posting_condition_needs_check():
    r = check_eligibility(STUDENT, contest(team=None))
    assert r["verdict"] == "확인 필요"


def test_unjudgeable_condition_needs_manual_check():
    r = check_eligibility(STUDENT, contest(min_age=19, other=["미취업·고용보험 미가입"]))
    assert r["verdict"] == "확인 필요"
    assert any(x["rule"] == "other" and "고용보험" in x["text"] for x in r["reasons"])


def test_every_reason_has_evidence_text():
    r = check_eligibility(STUDENT, contest(min_age=19, team="solo_ok", majors=["소프트웨어"]))
    assert r["reasons"] and all(x["text"] for x in r["reasons"])


# --- 일정 충돌 ---

def test_deadline_inside_busy_period_warns():
    p = {"id": "c2", "title": "A", "deadline": "2026-12-16T23:59:00+09:00"}
    w = check_conflicts(STUDENT, [p], as_of="2026-12-10")
    assert [x["kind"] for x in w] == ["deadline_in_busy"]


def test_deadline_just_before_busy_warns():
    p = {"id": "c3", "title": "B", "deadline": "2026-12-13T23:59:00+09:00"}
    w = check_conflicts(STUDENT, [p], as_of="2026-12-10")
    assert [x["kind"] for x in w] == ["deadline_before_busy"]


def test_attendance_event_in_busy_warns():
    p = {"id": "c4", "title": "C", "deadline": "2026-12-11T15:00:00+09:00",
         "events": [{"name": "시상식", "date": "2026-12-18", "attend": True}]}
    w = check_conflicts(STUDENT, [p], as_of="2026-12-10")
    assert [x["kind"] for x in w] == ["event_in_busy"]


def test_past_deadline_warns():
    p = {"id": "c5", "title": "D", "deadline": "2026-12-01T23:59:00+09:00"}
    w = check_conflicts(STUDENT, [p], as_of="2026-12-10")
    assert [x["kind"] for x in w] == ["deadline_passed"]


def test_far_deadline_has_no_conflict():
    p = {"id": "c6", "title": "E", "deadline": "2027-01-10T23:59:00+09:00"}
    assert check_conflicts(STUDENT, [p], as_of="2026-12-10") == []


def test_no_deadline_has_no_conflict():
    p = {"id": "c7", "title": "F", "deadline": None}
    assert check_conflicts(STUDENT, [p], as_of="2026-12-10") == []


# --- 적용 판정 (기술) ---

DEV = {"env": {"os": "windows", "runtimes": ["python", "node"], "free_only": True}}


def tool(**req):
    return {"id": "t1", "title": "테스트 도구", "requirements": req}


def test_tool_fitting_env_is_applicable():
    r = check_applicability(DEV, tool(os=["windows", "macos"], runtimes=["node"], cost="free", license="MIT"))
    assert r["verdict"] == "가능"


def test_unsupported_os_is_rejected():
    r = check_applicability(DEV, tool(os=["macos"], cost="free", license="MIT"))
    assert r["verdict"] == "불가"


def test_paid_tool_rejected_when_free_only():
    r = check_applicability(DEV, tool(cost="paid", license="proprietary"))
    assert r["verdict"] == "불가"


def test_missing_runtime_needs_check():
    r = check_applicability(DEV, tool(runtimes=["rust"], cost="free", license="MIT"))
    assert r["verdict"] == "확인 필요"


def test_unknown_license_needs_check():
    r = check_applicability(DEV, tool(cost="free"))
    assert r["verdict"] == "확인 필요"


def test_unemployed_only_rejects_employed_and_asks_when_unknown():
    assert check_eligibility({**STUDENT, "employed": True}, contest(unemployed_only=True))["verdict"] == "불가"
    assert check_eligibility({**STUDENT, "employed": False}, contest(unemployed_only=True))["verdict"] == "가능"
    assert check_eligibility(STUDENT, contest(unemployed_only=True))["verdict"] == "확인 필요"


def test_domestic_only_rejects_overseas_and_leaves_unknown_alone():
    c = contest(domestic_only=True, other=["해외 거주자 불가"])
    assert check_eligibility({**STUDENT, "overseas": True}, c)["verdict"] == "불가"
    assert check_eligibility(STUDENT, c) == check_eligibility(STUDENT, contest(other=["해외 거주자 불가"]))


def test_no_target_condition_is_not_assumed_open():
    r = check_eligibility(STUDENT, contest(team="solo_ok"))
    assert r["verdict"] == "확인 필요" and any(x["rule"] == "target" for x in r["reasons"])


# --- 막힘·점수 ---
from find.rules import free_days, score  # noqa: E402

BUSY = {"busy": [{"name": "기말고사", "start": "2026-12-15", "end": "2026-12-21"}]}


def _score(profile, posting, as_of="2026-12-15"):
    j = check_eligibility(profile, posting)
    return score(profile, posting, j, check_conflicts(profile, [posting], as_of), as_of)


def test_free_days_skip_busy():
    assert free_days(BUSY, "2026-12-22T18:00:00+09:00", "2026-12-15") == 1
    assert free_days({}, "2026-12-22", "2026-12-15") == 8


def test_deadline_in_busy_is_blocked():
    p = {"id": "x", "title": "X", "category": "contest", "deadline": "2026-12-20T23:59:00+09:00", "eligibility": {"min_age": 19}}
    r = _score({**BUSY, "age": 23}, p)
    assert r["group"] == "안 돼요" and r["score"] is None and "기말고사" in r["blocked"]


def test_score_is_room_plus_certainty():
    p = {"id": "x", "title": "X", "category": "contest", "deadline": "2026-12-31T23:59:00+09:00",
         "eligibility": {"min_age": 19, "other": ["무언가"]}, "prep": {"days": 14, "kind": "개발"}}
    r = _score({**BUSY, "age": 23}, p)  # 남은 10일/필요 14일 → 36, 확인 1개 → 25
    assert (r["free_days"], r["score"], r["group"]) == (10, 61, "보통")


def test_open_to_everyone_confirmed_is_not_unknown():
    r = check_eligibility(STUDENT, contest(team="solo_ok", open_to="일반인 및 재학생"))
    assert r["verdict"] == "가능" and not any(x["rule"] == "target" and x["ok"] is None for x in r["reasons"])
