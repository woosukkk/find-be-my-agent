"""웹앱이 부르는 HTTP API(/api/*). MCP 도구와 같은 함수를 쓰므로 결과도 같아야 한다."""
import pytest
from starlette.testclient import TestClient

from find import server

ME = {"age": 23, "student": True, "grade": 3, "major": "소프트웨어학과", "solo": True,
      "busy": [{"name": "기말고사", "start": "2026-12-15", "end": "2026-12-21"}]}


@pytest.fixture(scope="module")
def client():
    with TestClient(server.mcp.streamable_http_app(), base_url="http://127.0.0.1:8000") as c:
        yield c


def test_search_returns_same_as_tool(client):
    r = client.get("/api/search", params={"as_of": "2026-12-10", "category": "contest"})
    assert r.status_code == 200
    assert r.json() == server.search(as_of="2026-12-10", category="contest")


def test_search_requires_as_of(client):
    r = client.get("/api/search")
    assert r.status_code == 400 and "as_of" in r.json()["error"]


def test_check_returns_verdicts(client):
    body = {"profile": ME, "ids": ["counterpoint-backend-data-intern"], "as_of": "2026-12-10"}
    r = client.post("/api/check", json=body)
    assert r.status_code == 200
    assert r.json() == server.check(**body)


def test_check_rejects_bad_body(client):
    r = client.post("/api/check", json={"ids": "not-a-list"})
    assert r.status_code == 400 and "error" in r.json()


def test_classify_routes_request(client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    r = client.post("/api/classify", json={"text": "이번 달 마감 AI 공모전 찾아 줘"})
    assert r.status_code == 200
    assert r.json() == {"category": "contest", "intent": "search", "query": "ai", "source": "rules"}


def test_classify_requires_text(client):
    assert client.post("/api/classify", json={}).status_code == 400


def test_assist_returns_rules_checklist_without_claude(client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    card = {"category": "contest", "title": "A", "deadline_text": "12/11", "reasons": [], "conflicts": []}
    r = client.post("/api/assist", json={"card": card, "kind": "checklist"})
    assert r.status_code == 200 and r.json() == {"text": "할 일 체크리스트\n- 마감: 12/11", "source": "rules"}


def test_assist_rejects_unknown_kind(client):
    assert client.post("/api/assist", json={"card": {}, "kind": "poem"}).status_code == 400


def test_analyze_pasted_posting_extracts_and_judges(client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    text = "2027 AI 해커톤\n접수 마감 2026.12.18\n참가 자격: 3인 이상 팀 필수"
    r = client.post("/api/analyze", json={"text": text, "profile": ME, "as_of": "2026-12-10"})
    assert r.status_code == 200
    card = r.json()
    assert card["id"].startswith("paste-") and card["category"] == "contest" and card["source"] == "rules"
    assert card["verdict"] == "불가"  # 혼자 참가인데 팀 필수
    assert [c["kind"] for c in card["conflicts"]] == ["deadline_in_busy"]  # 12/18은 기말 중


def test_analyze_requires_text(client):
    assert client.post("/api/analyze", json={"profile": ME, "as_of": "2026-12-10"}).status_code == 400


def test_category_draft(client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    r = client.post("/api/category-draft", json={"text": "장학금 카테고리 추가해 줘"})
    assert r.status_code == 200 and r.json()["label"] == "장학금"


def test_profile_extract(client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    r = client.post("/api/profile-extract", json={"text": "나 23살이고 혼자 나가", "as_of": "2026-12-10"})
    assert r.status_code == 200 and r.json() == {"changes": {"age": 23, "solo": True}, "source": "rules"}


def test_ics_for_my_cards(client):
    items = [{"id": "paste-1", "title": "내 공고", "deadline": "2026-12-18T23:59:00+09:00", "url": "https://x.com"},
             {"id": "t", "title": "마감 없음", "deadline": None}]
    r = client.post("/api/ics", json={"items": items, "as_of": "2026-12-10"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/calendar")
    assert r.text.count("BEGIN:VEVENT") == 1 and "UID:paste-1@find" in r.text


def test_unknown_snapshot_date_is_400(client):
    r = client.get("/api/search", params={"as_of": "2020-01-01"})
    assert r.status_code == 400
