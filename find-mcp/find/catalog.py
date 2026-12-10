"""공고 스냅샷 조회와 캘린더 내보내기. 날짜(as_of)가 같으면 결과도 같다."""
from __future__ import annotations

import json
from pathlib import Path

from find.rules import _day

SNAPSHOT_DIR = Path(__file__).resolve().parent.parent / "data" / "snapshots"


def load_snapshot(as_of: str, snapshot_dir: Path = SNAPSHOT_DIR) -> dict:
    """as_of 날짜 이전(포함) 스냅샷 중 가장 최근 것."""
    days = sorted(p.stem for p in Path(snapshot_dir).glob("*.json") if p.stem <= as_of)
    if not days:
        raise LookupError(f"{as_of} 이전 스냅샷이 없습니다")
    return json.loads((Path(snapshot_dir) / f"{days[-1]}.json").read_text(encoding="utf-8"))


# 같은 뜻 다른 말(영어·줄임말)을 같은 결과로. 모델이 검색어를 어떻게 뽑든 목록이 같게.
ALIASES = {"hackathon": ("해커톤",), "해커톤": ("hackathon",), "contest": ("공모전",), "competition": ("공모전",),
           "intern": ("인턴",), "internship": ("인턴",), "인턴": ("intern",), "agent": ("에이전트",), "에이전트": ("agent",),
           "에이머스": ("aimers",), "에이마스": ("aimers",), "aimers": ("에이머스",),
           "챌린지": ("challenge",), "challenge": ("챌린지",), "헥토": ("hecto",)}


def _sort_key(p: dict) -> tuple:
    return (p.get("deadline") is None, p.get("deadline") or "", p["id"])


def search(items: list[dict], as_of: str, category: str | None = None, query: str | None = None) -> list[dict]:
    """마감 안 지난 항목만, 마감 → id 순. query는 공백으로 나눈 단어가 모두 들어 있어야 한다."""
    today = _day(as_of)
    words = (query or "").lower().split()
    out = []
    for p in items:
        if category and p.get("category") != category:
            continue
        if p.get("deadline") and _day(p["deadline"]) < today:
            continue
        hay = " ".join([p.get("title", ""), p.get("summary", ""), *p.get("tags", [])]).lower()
        if all(any(x in hay for x in (w, *ALIASES.get(w, ()))) for w in words):
            out.append(p)
    return sorted(out, key=_sort_key)


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def to_ics(items: list[dict], as_of: str) -> str:
    """마감이 있는 항목마다 종일 일정 하나. DTSTAMP를 as_of로 고정해 출력이 늘 같다."""
    stamp = as_of.replace("-", "") + "T000000Z"
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//find//ko", "CALSCALE:GREGORIAN"]
    for p in sorted(items, key=_sort_key):
        if not p.get("deadline"):
            continue
        d = _day(p["deadline"])
        at = f" {p['deadline'][11:16]}" if "T" in p["deadline"] else ""  # 종일 일정이라 마감 시각은 제목에
        lines += ["BEGIN:VEVENT", f"UID:{p['id']}@find", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"SUMMARY:{_esc(f'[마감{at}] ' + p.get('title', p['id']))}"]
        if p.get("url"):
            lines.append(f"URL:{p['url']}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
