"""자동 수집: 관심 분야 이름·링크로만 찾고(프로필 없음), 판정 전 카드로 새 것만 넣는다."""
from datetime import datetime

from find import auto


class FakeStore:
    def __init__(self, cats):
        self.cats, self.cards, self.sources = cats, [], {}

    def all_categories(self):
        return self.cats

    def set_sources(self, user_id, key, sources):
        self.sources[(user_id, key)] = sources

    def list_cards(self, user_id):
        return [c for c in self.cards if c["user_id"] == user_id]

    def add_new_cards(self, rows):
        have = {(c["user_id"], c["item_id"]) for c in self.cards}
        new = [r for r in rows if (r["user_id"], r["item_id"]) not in have]
        self.cards += new
        return len(new)


def test_built_in_category_adds_unjudged_cards_once():
    store = FakeStore([{"user_id": "u1", "key": "contest", "label": "공모전", "sources": []}])
    first = auto.run_all(store, "2026-12-10")
    assert first["u1"] > 0
    assert all(c["verdict"] is None and c["category"] == "contest" and c["user_id"] == "u1" for c in store.cards)
    assert auto.run_all(store, "2026-12-10") == {"u1": 0}  # 이미 있는 카드는 다시 넣지 않는다


def test_custom_category_uses_web_without_profile_and_learns_sources(monkeypatch):
    seen = {}

    def fake_discover(query, as_of, sources=None, client=None, **kw):
        seen.update(query=query, sources=sources, kw=kw)
        return {"items": [{"id": "web-1", "title": "교환학생 모집", "url": "https://a.ac.kr/1", "deadline": None}],
                "found_sources": ["https://a.ac.kr/notice"]}

    monkeypatch.setattr(auto, "discover", fake_discover)
    store = FakeStore([{"user_id": "u1", "key": "custom-x", "label": "해외 교환학생", "sources": ["https://b.kr"], "about": "무엇: 교환학생"}])
    assert auto.run_all(store, "2026-12-10") == {"u1": 1}
    assert seen == {"query": "해외 교환학생", "sources": ["https://b.kr"], "kw": {"about": "무엇: 교환학생", "known": []}}  # 기준만, 프로필(context)은 안 넘긴다
    assert store.cards[0]["category"] == "custom-x" and store.cards[0]["verdict"] is None
    assert store.sources[("u1", "custom-x")] == ["https://b.kr", "https://a.ac.kr/notice"]
    auto.run_all(store, "2026-12-10")
    assert seen["kw"]["known"] == [{"title": "교환학생 모집", "url": "https://a.ac.kr/1"}]  # 다음엔 이미 있는 카드를 알려 준다


def test_one_user_failing_does_not_stop_others(monkeypatch):
    def boom(*a, **kw):
        raise RuntimeError("웹 오류")

    monkeypatch.setattr(auto, "discover", boom)
    store = FakeStore([{"user_id": "u1", "key": "영화", "label": "영화", "sources": []},
                       {"user_id": "u2", "key": "job", "label": "지원서", "sources": []}])
    out = auto.run_all(store, "2026-12-10")
    assert str(out["u1"]).startswith("error") and out["u2"] > 0


def test_next_run_is_today_or_tomorrow_at_hour():
    assert auto.next_run(datetime(2026, 12, 2, 8, 0, tzinfo=auto.KST), 9) == datetime(2026, 12, 2, 9, 0, tzinfo=auto.KST)
    assert auto.next_run(datetime(2026, 12, 2, 9, 0, tzinfo=auto.KST), 9) == datetime(2026, 12, 3, 9, 0, tzinfo=auto.KST)


def test_auto_status_api(monkeypatch):
    from starlette.testclient import TestClient

    from find import server

    monkeypatch.delenv("AUTO_COLLECT", raising=False)
    with TestClient(server.mcp.streamable_http_app(), base_url="http://127.0.0.1:8000") as c:
        assert c.get("/api/auto").json() == {"enabled": False, "hour": 8}
