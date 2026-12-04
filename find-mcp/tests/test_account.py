"""외부 AI용 계정 도구: 토큰 → 주인 확인 → 그 주인의 카드만 읽고 결정한다."""
import hashlib

import pytest

from find.account import decide, my_cards

TOKEN = "tok-abc"
HASH = hashlib.sha256(TOKEN.encode()).hexdigest()


class FakeStore:
    def __init__(self):
        self.owners = {HASH: "u1"}
        self.cards = [
            {"id": "c1", "user_id": "u1", "item_id": "a", "category": "contest", "title": "A", "deadline_text": "12/11", "verdict": "가능", "decision": None},
            {"id": "c2", "user_id": "u1", "item_id": "b", "category": "job", "title": "B", "deadline_text": "12/16", "verdict": "확인 필요", "decision": "진행"},
            {"id": "c3", "user_id": "u2", "item_id": "a", "category": "contest", "title": "남의 것", "deadline_text": "", "verdict": "가능", "decision": "진행"},
        ]
        self.sessions = []

    def user_for_token_hash(self, h):
        return self.owners.get(h)

    def list_cards(self, user_id, decision=None):
        return [c for c in self.cards if c["user_id"] == user_id and (decision is None or c["decision"] == decision)]

    def set_decision(self, user_id, item_id, decision):
        for c in self.cards:
            if c["user_id"] == user_id and c["item_id"] == item_id:
                c["decision"] = decision
                return c
        return None

    def ensure_session(self, user_id, card):
        self.sessions.append((user_id, card["id"]))


def test_my_cards_only_owners_cards():
    got = my_cards(FakeStore(), TOKEN)
    assert [c["title"] for c in got["cards"]] == ["A", "B"]
    assert set(got["cards"][0]) == {"item_id", "category", "title", "deadline_text", "verdict", "decision"}


def test_my_cards_filtered_by_decision():
    assert [c["title"] for c in my_cards(FakeStore(), TOKEN, decision="진행")["cards"]] == ["B"]


def test_decide_progress_opens_session():
    s = FakeStore()
    r = decide(s, TOKEN, "a", "진행")
    assert r["ok"] and s.cards[0]["decision"] == "진행" and s.sessions == [("u1", "c1")]
    assert s.cards[2]["decision"] == "진행"  # 남의 카드는 그대로


def test_decide_can_undo():
    s = FakeStore()
    assert decide(s, TOKEN, "b", None)["ok"] and s.cards[1]["decision"] is None


@pytest.mark.parametrize("store, token, item, decision, msg", [
    (None, TOKEN, "a", "진행", "설정"),
    (FakeStore(), "", "a", "진행", "토큰이 필요"),
    (FakeStore(), "wrong", "a", "진행", "맞지 않"),
    (FakeStore(), TOKEN, "a", "삭제", "진행·나중에·빼기"),
    (FakeStore(), TOKEN, "zzz", "진행", "없는 카드"),
])
def test_decide_errors(store, token, item, decision, msg, monkeypatch):
    monkeypatch.delenv("FIND_TOKEN", raising=False)
    assert msg in decide(store, token, item, decision)["error"]


def test_token_can_come_from_env(monkeypatch):
    monkeypatch.setenv("FIND_TOKEN", TOKEN)
    assert len(my_cards(FakeStore(), "")["cards"]) == 2
