"""수집 배치: GitHub 검색 결과 → 기술 항목, 이전 스냅샷과 합쳐 날짜별 스냅샷을 만든다."""
import json

from find.collect import build_snapshot, from_github, write_snapshot

REPO = {
    "full_name": "acme/mcp-calendar", "name": "mcp-calendar", "description": "MCP server for calendars",
    "html_url": "https://github.com/acme/mcp-calendar", "language": "TypeScript", "topics": ["mcp", "mcp-server"],
    "license": {"spdx_id": "MIT"}, "stargazers_count": 1234, "pushed_at": "2026-11-28T10:00:00Z", "owner": {"login": "acme"},
}


def test_github_repo_becomes_tech_item():
    item = from_github(REPO)
    assert item["id"] == "gh-acme-mcp-calendar" and item["category"] == "tech"
    assert item["title"] == "mcp-calendar — MCP server for calendars"
    assert item["requirements"] == {"runtimes": ["node"], "cost": "free", "license": "MIT"}
    assert item["deadline"] is None and item["tags"] == ["mcp", "mcp-server"]
    assert "GitHub ★1234" in item["source"]


def test_unknown_license_and_language_stay_unknown():
    item = from_github({**REPO, "license": None, "language": None})
    assert item["requirements"] == {"cost": "free"}


def test_snapshot_keeps_open_postings_and_adds_new_tech():
    prev = {"as_of": "2026-11-20", "items": [
        {"id": "old-contest", "category": "contest", "deadline": "2026-11-25T23:59:00+09:00"},  # 지남 → 빠짐
        {"id": "open-contest", "category": "contest", "deadline": "2026-12-20T23:59:00+09:00"},
        {"id": "gh-acme-mcp-calendar", "category": "tech", "deadline": None, "title": "옛 설명"},
    ]}
    snap = build_snapshot("2026-11-30", prev, [from_github(REPO)])
    ids = [i["id"] for i in snap["items"]]
    assert ids == ["open-contest", "gh-acme-mcp-calendar"]
    assert snap["items"][1]["title"].startswith("mcp-calendar")  # 새로 모은 것으로 바뀜
    assert snap["as_of"] == "2026-11-30"


def test_write_snapshot_refuses_to_overwrite(tmp_path):
    snap = {"as_of": "2026-11-30", "items": []}
    p = write_snapshot(snap, tmp_path)
    assert json.loads(p.read_text(encoding="utf-8"))["as_of"] == "2026-11-30"
    try:
        write_snapshot(snap, tmp_path)
    except FileExistsError:
        pass
    else:
        raise AssertionError("같은 날짜 스냅샷을 덮어쓰면 안 된다(재실행 일관성)")
