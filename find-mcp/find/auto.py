"""자동 수집: 앱을 닫아도 매일 관심 분야를 찾아 '판정 대기' 카드로 넣어 둔다.

개인정보(판정용 프로필)는 쓰지도 두지도 않는다 — 서버는 관심 분야 이름·출처 링크(categories 표)로 찾기만 하고,
판정은 사용자가 앱을 열 때 기기에서 한다(프로필은 기기에만). 이미 있는 카드는 건드리지 않는다(판정·결정 보존).

실행: python -m find.auto            (지금 한 번, 모든 사용자)
      서버(python -m find.server --http)를 AUTO_COLLECT=1로 켜면 매일 AUTO_HOUR(기본 8 — 아침 보고 8:30 전에 끝나게)시 KST에 스스로 돈다.
"""
from __future__ import annotations

import os
import threading
import time
from datetime import datetime, timedelta, timezone

from find.account import SupabaseStore
from find.catalog import load_snapshot, search
from find.discover import discover
from find.llm import default_client

BUILT_IN = ("contest", "job", "tech")  # 모아 둔 공고(스냅샷)에서 찾는 분야
KST = timezone(timedelta(hours=9))
# shortcut: 웹앱 radar.js의 AS_OF와 같은 날짜로 고정(데모 스냅샷 기준). 실제 운영 땐 오늘 날짜로 바꾼다.
AS_OF = os.environ.get("FIND_AS_OF", "2026-12-10")


def _card(user_id: str, key: str, p: dict, as_of: str) -> dict:
    """찾은 공고 → 판정 전 카드. verdict가 비어 있으면 앱이 열릴 때 기기에서 판정한다."""
    return {"user_id": user_id, "category": key, "item_id": p["id"], "title": p["title"], "url": p.get("url"),
            "deadline": p.get("deadline"), "deadline_text": p.get("deadline_text"), "summary": p.get("summary"),
            "verdict": None, "as_of": as_of}


def collect_user(store, user_id: str, cats: list[dict], as_of: str, client) -> int:
    """한 사람의 관심 분야를 모두 찾아 새 카드만 넣는다. 넣은 수를 돌려준다."""
    added, mine = 0, None
    for cat in cats:
        if cat["key"] in BUILT_IN:
            items = search(load_snapshot(as_of)["items"], as_of, category=cat["key"])
        else:
            sources = cat.get("sources") or []
            mine = store.list_cards(user_id) if mine is None else mine
            known = [{"title": c.get("title"), "url": c.get("url")} for c in mine if c.get("category") == cat["key"]]
            # 분야 기준으로 찾고, 이미 있는 카드와 같은 공고는 그 링크로 맞춘다(중복 카드 방지)
            snap = discover(cat["label"], as_of, sources, client=client, about=cat.get("about") or "", known=known)
            found = [s for s in snap.get("found_sources", []) if s not in sources]
            if found:  # 찾아낸 공식 페이지는 다음부터 먼저 본다(앱의 learnSources와 같은 일)
                store.set_sources(user_id, cat["key"], sources + found)
            items = snap["items"]
        if items:
            added += store.add_new_cards([_card(user_id, cat["key"], p, as_of) for p in items])
    return added


def run_all(store, as_of: str = AS_OF, client=None) -> dict:
    """관심 분야가 있는 모든 사용자를 한 번씩. {user_id: 새 카드 수}. 한 사람이 실패해도 다음 사람은 돈다."""
    by_user: dict[str, list[dict]] = {}
    for c in store.all_categories():
        by_user.setdefault(c["user_id"], []).append(c)
    out = {}
    for uid, cats in by_user.items():
        try:
            out[uid] = collect_user(store, uid, cats, as_of, client)
        except Exception as e:  # noqa: BLE001 — 한 사람의 오류(웹·DB)로 전체 수집이 멈추지 않게
            out[uid] = f"error: {e}"
    return out


def next_run(now: datetime, hour: int) -> datetime:
    """now 다음에 오는 hour시(KST)."""
    at = now.astimezone(KST).replace(hour=hour, minute=0, second=0, microsecond=0)
    return at if at > now else at + timedelta(days=1)


def enabled() -> bool:
    return os.environ.get("AUTO_COLLECT") == "1" and SupabaseStore.from_env() is not None


def start_schedule() -> bool:
    """AUTO_COLLECT=1이고 DB 설정이 있으면 매일 AUTO_HOUR시에 run_all을 도는 스레드를 띄운다."""
    if not enabled():
        return False
    hour = int(os.environ.get("AUTO_HOUR", "8"))

    def loop():
        while True:
            time.sleep(max(1.0, (next_run(datetime.now(KST), hour) - datetime.now(KST)).total_seconds()))
            print("[auto] 수집 결과:", run_all(SupabaseStore.from_env(), client=default_client()), flush=True)

    threading.Thread(target=loop, daemon=True, name="auto-collect").start()
    return True


if __name__ == "__main__":
    from find.dotenv import load_dotenv

    load_dotenv()
    store = SupabaseStore.from_env()
    if store is None:
        raise SystemExit("SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY가 필요합니다")
    print(run_all(store, client=default_client()))
