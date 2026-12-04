"""수집 배치: 출처에서 항목을 모아 날짜별 스냅샷(data/snapshots/YYYY-MM-DD.json)을 만든다.

지금 출처: GitHub 공개 검색(키 없이, 시간당 요청 제한 있음) → '기술' 카테고리.
고용24·온통청년 같은 공공 API는 키가 생기면 같은 모양(from_*)으로 붙인다.
같은 날짜 스냅샷은 덮어쓰지 않는다 — 스냅샷이 고정돼야 같은 as_of의 판정이 늘 같다.

실행: python -m find.collect            (오늘 날짜)
      python -m find.collect 2026-12-01 (그 날짜)
"""
from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from find.catalog import SNAPSHOT_DIR, load_snapshot
from find.rules import _day

# GitHub 검색어: 최근 한 달 안에 갱신된, 별이 많은 저장소
GITHUB_QUERIES = (
    "topic:mcp-server stars:>300 pushed:>{since}",
    "claude-code plugin in:name,description,topics stars:>100 pushed:>{since}",
)
_RUNTIME = {"TypeScript": "node", "JavaScript": "node", "Python": "python", "Go": "go", "Rust": "rust", "Java": "java"}


def from_github(repo: dict) -> dict:
    req: dict = {"cost": "free"}
    if runtime := _RUNTIME.get(repo.get("language") or ""):
        req["runtimes"] = [runtime]
    if (repo.get("license") or {}).get("spdx_id") not in (None, "NOASSERTION"):
        req["license"] = repo["license"]["spdx_id"]
    desc = (repo.get("description") or "").strip()
    return {
        "id": "gh-" + repo["full_name"].replace("/", "-").lower(),
        "category": "tech",
        "title": f"{repo['name']} — {desc}"[:100] if desc else repo["name"],
        "org": (repo.get("owner") or {}).get("login"),
        "url": repo["html_url"],
        "deadline": None,
        "summary": desc[:200],
        "tags": repo.get("topics") or [],
        "requirements": req,
        "source": f"GitHub ★{repo.get('stargazers_count', 0)}, 갱신 {str(repo.get('pushed_at', ''))[:10]}",
    }


def fetch_github(query: str, per_page: int = 10) -> list[dict]:
    url = "https://api.github.com/search/repositories?" + urllib.parse.urlencode(
        {"q": query, "sort": "stars", "order": "desc", "per_page": per_page})
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "find-collector"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())["items"]


def build_snapshot(as_of: str, previous: dict | None, new_items: list[dict]) -> dict:
    """이전 스냅샷에서 마감이 안 지난 항목을 이어받고, 새로 모은 항목으로 같은 id를 바꾼다."""
    today = _day(as_of)
    kept = [p for p in (previous or {}).get("items", []) if not p.get("deadline") or _day(p["deadline"]) >= today]
    by_id = {p["id"]: p for p in kept}
    by_id.update({p["id"]: p for p in new_items})
    return {"as_of": as_of, "note": "수집 배치로 만든 스냅샷. source는 출처와 확인 시점.", "items": list(by_id.values())}


def write_snapshot(snap: dict, snapshot_dir: Path = SNAPSHOT_DIR) -> Path:
    path = Path(snapshot_dir) / f"{snap['as_of']}.json"
    if path.exists():
        raise FileExistsError(f"{path.name}이 이미 있습니다 — 같은 날짜 스냅샷은 덮어쓰지 않습니다")
    path.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def main(as_of: str | None = None) -> Path:
    as_of = as_of or date.today().isoformat()
    since = (date.fromisoformat(as_of) - timedelta(days=30)).isoformat()
    try:
        previous = load_snapshot(as_of)
    except LookupError:
        previous = None
    new = [from_github(r) for q in GITHUB_QUERIES for r in fetch_github(q.format(since=since))]
    path = write_snapshot(build_snapshot(as_of, previous, new))
    print(f"{path.name}: 새 기술 {len(new)}건, 이전에서 이어받음 {len((previous or {}).get('items', []))}건 중 유효분 포함")
    return path


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
