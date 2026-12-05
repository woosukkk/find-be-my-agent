import json

import pytest

from find.catalog import load_snapshot, search, to_ics

ITEMS = [
    {"id": "b", "category": "contest", "title": "AI 에이전트 공모전", "summary": "MCP 배포", "tags": ["AI"],
     "deadline": "2026-12-11T15:00:00+09:00"},
    {"id": "a", "category": "contest", "title": "관광 프롬프톤", "summary": "", "tags": [],
     "deadline": "2026-12-11T15:00:00+09:00"},
    {"id": "c", "category": "contest", "title": "지난 공모전", "summary": "", "tags": [],
     "deadline": "2026-12-01T23:59:00+09:00"},
    {"id": "d", "category": "job", "title": "AI 엔지니어 인턴", "summary": "", "tags": ["AI"], "deadline": None},
    {"id": "e", "category": "tech", "title": "FastMCP", "summary": "MCP 서버 프레임워크", "tags": ["mcp"],
     "deadline": "2026-12-05T23:59:00+09:00"},
]


def write_snap(dirpath, day, items):
    (dirpath / f"{day}.json").write_text(json.dumps({"as_of": day, "items": items}, ensure_ascii=False),
                                         encoding="utf-8")


def test_loads_latest_snapshot_not_after_as_of(tmp_path):
    write_snap(tmp_path, "2026-12-01", [ITEMS[0]])
    write_snap(tmp_path, "2026-12-08", ITEMS)
    write_snap(tmp_path, "2026-12-20", [])
    snap = load_snapshot("2026-12-10", tmp_path)
    assert snap["as_of"] == "2026-12-08" and len(snap["items"]) == len(ITEMS)


def test_no_snapshot_before_as_of_raises(tmp_path):
    write_snap(tmp_path, "2026-12-20", ITEMS)
    with pytest.raises(LookupError):
        load_snapshot("2026-12-10", tmp_path)


def test_search_hides_closed_and_sorts_by_deadline_then_id():
    got = [p["id"] for p in search(ITEMS, as_of="2026-12-02")]
    assert got == ["e", "a", "b", "d"]  # 마감 없는 항목은 맨 뒤


def test_search_filters_by_category():
    got = [p["id"] for p in search(ITEMS, as_of="2026-12-02", category="contest")]
    assert got == ["a", "b"]


def test_search_query_matches_all_words_in_title_summary_tags():
    got = [p["id"] for p in search(ITEMS, as_of="2026-12-02", query="ai mcp")]
    assert got == ["b"]


def test_search_is_deterministic():
    assert search(ITEMS, as_of="2026-12-02") == search(list(reversed(ITEMS)), as_of="2026-12-02")


def test_ics_has_one_event_per_deadline_item():
    ics = to_ics(ITEMS[:2] + [ITEMS[3]], as_of="2026-12-10")
    assert ics.startswith("BEGIN:VCALENDAR\r\n") and ics.endswith("END:VCALENDAR\r\n")
    assert ics.count("BEGIN:VEVENT") == 2  # 마감 없는 d는 빠짐
    assert "DTSTART;VALUE=DATE:20261211" in ics and "UID:b@find" in ics


def test_ics_escapes_text_and_is_stable():
    p = {"id": "x", "title": "A, B; C", "deadline": "2026-12-11T15:00:00+09:00"}
    a, b = to_ics([p], as_of="2026-12-10"), to_ics([p], as_of="2026-12-10")
    assert a == b and "A\\, B\\; C" in a


def test_ics_puts_deadline_time_in_summary():
    ics = to_ics([{"id": "t", "title": "T", "deadline": "2026-12-22T18:00:00+09:00"}], as_of="2026-12-15")
    assert "SUMMARY:[마감 18:00] T" in ics and "DTSTART;VALUE=DATE:20261222" in ics
