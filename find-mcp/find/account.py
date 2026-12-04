"""외부 AI(Claude 등)가 MCP로 '내' 카드를 보고 결정하게 하는 도구.

앱에서 발급한 개인 토큰 → SHA-256 해시로 주인을 찾고, 그 주인의 카드만 읽고 쓴다.
DB 접근은 서버 환경변수의 Supabase 관리자 키로만 하므로(SupabaseStore), 모든 조회에 주인 user_id를 건다.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

DECISIONS = ("진행", "나중에", "빼기")

_SEEN: dict[str, float] = {}  # 확인한 로그인 토큰 → 다시 물어볼 시각


def signed_in(authorization: str) -> bool:
    """웹앱 요청의 'Bearer <Supabase 로그인 토큰>'이 살아 있는지 Supabase에 묻는다. 맞으면 5분 동안은 다시 묻지 않는다.

    설정(SUPABASE_URL·SUPABASE_SERVICE_ROLE_KEY)이 없거나 Supabase에 닿지 않으면 거절한다(열어 두지 않는다).
    """
    token = authorization[7:].strip() if authorization.startswith("Bearer ") else ""
    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
    if not token or not url or not key:
        return False
    now = time.time()
    if _SEEN.get(token, 0) > now:
        return True
    req = urllib.request.Request(url.rstrip("/") + "/auth/v1/user", headers={"apikey": key, "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            ok = r.status == 200
    except (urllib.error.URLError, TimeoutError):  # 401(만료·가짜)도 HTTPError로 여기 온다
        return False
    if ok:
        if len(_SEEN) > 1000:  # 오래 켜 둔 서버에서 끝없이 쌓이지 않게
            _SEEN.clear()
        _SEEN[token] = now + 300
    return ok
_BRIEF = ("item_id", "category", "title", "deadline_text", "verdict", "decision")


class AccountError(Exception):
    pass


def _owner(store, token: str) -> str:
    if store is None:
        raise AccountError("서버에 계정 연결 설정이 없습니다(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)")
    token = token or os.environ.get("FIND_TOKEN", "")
    if not token:
        raise AccountError("피니드 앱에서 발급한 MCP 토큰이 필요합니다(token 인자 또는 FIND_TOKEN 환경변수)")
    uid = store.user_for_token_hash(hashlib.sha256(token.encode()).hexdigest())
    if not uid:
        raise AccountError("토큰이 맞지 않습니다(폐기됐거나 잘못 입력)")
    return uid


def my_cards(store, token: str, decision: str | None = None) -> dict:
    try:
        uid = _owner(store, token)
    except AccountError as e:
        return {"error": str(e)}
    return {"cards": [{k: c.get(k) for k in _BRIEF} for c in store.list_cards(uid, decision)]}


def decide(store, token: str, item_id: str, decision: str | None) -> dict:
    if decision is not None and decision not in DECISIONS:
        return {"error": "decision은 진행·나중에·빼기 중 하나(되돌리려면 null)"}
    try:
        uid = _owner(store, token)
    except AccountError as e:
        return {"error": str(e)}
    card = store.set_decision(uid, item_id, decision)
    if card is None:
        return {"error": f"내 카드 중 없는 카드입니다: {item_id}"}
    if decision == "진행":
        store.ensure_session(uid, card)  # 앱의 대화 탭에 이 항목 세션이 생긴다
    return {"ok": True, "card": {k: card.get(k) for k in _BRIEF}}


class SupabaseStore:
    """Supabase REST(PostgREST)를 관리자 키로 부른다. 키는 서버에만 있고, 모든 요청에 user_id 조건을 건다."""

    def __init__(self, url: str, key: str):
        self.base, self.key = url.rstrip("/") + "/rest/v1/", key

    @classmethod
    def from_env(cls):
        url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        return cls(url, key) if url and key else None

    def _req(self, method: str, table: str, params: dict, body=None, prefer: str = "return=representation"):
        url = self.base + table + "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None, headers={
            "apikey": self.key, "Authorization": f"Bearer {self.key}",
            "Content-Type": "application/json", "Prefer": prefer,
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read() or "null")

    def user_for_token_hash(self, h: str):
        rows = self._req("GET", "mcp_tokens", {"token_hash": f"eq.{h}", "select": "user_id"})
        return rows[0]["user_id"] if rows else None

    def list_cards(self, user_id: str, decision: str | None = None):
        params = {"user_id": f"eq.{user_id}", "select": "*", "order": "deadline.asc.nullslast,item_id.asc"}
        if decision:
            params["decision"] = f"eq.{decision}"
        return self._req("GET", "cards", params)

    def set_decision(self, user_id: str, item_id: str, decision: str | None):
        rows = self._req("PATCH", "cards", {"user_id": f"eq.{user_id}", "item_id": f"eq.{item_id}"},
                         {"decision": decision, "decided_at": datetime.now(timezone.utc).isoformat() if decision else None})
        return rows[0] if rows else None

    # --- 자동 수집(find.auto): 관심 분야 이름·링크만 읽고, 판정 전 카드만 새로 넣는다 ---
    def all_categories(self):
        return self._req("GET", "categories", {"select": "user_id,key,label,sources,about"})

    def set_sources(self, user_id: str, key: str, sources: list[str]) -> None:
        self._req("PATCH", "categories", {"user_id": f"eq.{user_id}", "key": f"eq.{key}"}, {"sources": sources})

    def add_new_cards(self, rows: list[dict]) -> int:
        """이미 있는 카드(user_id·item_id)는 그대로 두고 새 것만 넣는다. 넣은 수."""
        got = self._req("POST", "cards", {"on_conflict": "user_id,item_id"}, rows,
                        prefer="return=representation,resolution=ignore-duplicates")
        return len(got or [])

    def ensure_session(self, user_id: str, card: dict) -> None:
        if self._req("GET", "sessions", {"user_id": f"eq.{user_id}", "card_id": f"eq.{card['id']}", "select": "id"}):
            return
        self._req("POST", "sessions", {}, {"user_id": user_id, "card_id": card["id"], "category": card["category"], "title": card["title"]})
