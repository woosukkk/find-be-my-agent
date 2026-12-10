"""피니드(finid) MCP 서버 — 공고·소식 조회, 내 조건 판정, 캘린더 내보내기.

실행: python -m find.server            (stdio, Claude 데스크톱·Claude Code 등)
      python -m find.server --http     (Streamable HTTP, 원격 연결·빌더용)
프로필은 호출 인자로만 받고 저장하지 않는다.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import threading
from concurrent.futures import Future, ThreadPoolExecutor, TimeoutError as FutureTimeout
from datetime import date, datetime, timedelta

import anyio
from mcp.server.mcpserver import MCPServer
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from find.account import SupabaseStore, decide as _decide, my_cards as _my_cards, signed_in
from find.agent import run_agent
from find.notes import organize
from find.assist import assist as _assist
from find.catalog import load_snapshot, search as _search, to_ics
from find.category import draft_category as _draft_category, refine_criteria as _refine_criteria
from find.classify import classify as _classify
from find.discover import DISCOVER_DIR, _topic, discover as _discover, load_discovered
from find.llm import default_client
from find.profile import extract_profile as _extract_profile
from find.refine import refine
from find.rules import GROUPS, _verdict, check_applicability, check_cannot, check_conflicts, check_eligibility, score

mcp = MCPServer(
    "find",
    instructions=(
        "피니드는 관심 분야(공모전·인턴·장학금·교환학생·대외활동 등 사람마다 다름)의 기회를 사용자 조건으로 판정한다. "
        "저장 데이터의 분야는 recommend, 그 밖의 분야는 discover, 어떤 분야든 붙여 넣은 공고 본문은 analyze_posting — 판정 규칙은 모두 같다. "
        "as_of(YYYY-MM-DD)가 같으면 결과도 같다(비우면 서버 기준일). 판정(check) 전에는 사용할 프로필을 사용자에게 "
        "'이 정보로 판정할게요'로 확인받고, 빠진 항목만 물어본다. 프로필은 서버에 저장되지 않는다."
    ),
)

CATEGORIES = [
    {"id": "job", "label": "지원서", "judge": "eligibility", "about": "인턴·채용 공고"},
    {"id": "contest", "label": "공모전", "judge": "eligibility", "about": "공모전·해커톤·대외활동"},
    {"id": "tech", "label": "기술", "judge": "applicability", "about": "개발 도구·플러그인·라이브러리 소식"},
]
_JUDGE = {c["id"]: c["judge"] for c in CATEGORIES}
_BRIEF = ("id", "category", "title", "org", "deadline", "deadline_text", "summary", "url", "events")  # events: 발표·시상식 등 세부 질문 답


def _day(as_of: str = "") -> str:
    """기준일. FIND_AS_OF가 있으면 그것이 이긴다 — 심사 중 날짜가 흘러도 데모 공고(마감 12/11 등)가 안 사라지게."""
    return os.environ.get("FIND_AS_OF") or as_of or date.today().isoformat()


@mcp.tool()
def list_categories() -> list[dict]:
    """피니드가 다루는 카테고리 목록과 각 카테고리의 판정 방식."""
    return CATEGORIES


@mcp.tool()
def search(as_of: str = "", category: str | None = None, query: str | None = None) -> list[dict]:
    """as_of 날짜 기준으로 마감이 안 지난 항목을 마감순으로 찾는다.

    category: job | contest | tech (없으면 전체). query: 공백으로 나눈 단어가 모두 들어간 항목만.
    """
    as_of = _day(as_of)
    items = load_snapshot(as_of)["items"]
    return [{k: p.get(k) for k in _BRIEF} for p in _search(items, as_of, category, query)]


@mcp.tool()
def check(profile: dict | None = None, ids: list[str] | None = None, as_of: str = "") -> list[dict]:
    """항목들을 내 조건으로 판정한다. 지원서·공모전은 자격, 기술은 적용 가능 여부, 그리고 일정 충돌.

    profile 예: {"age": 23, "student": true, "grade": 3, "major": "소프트웨어학과", "solo": true,
                 "busy": [{"name": "기말고사", "start": "2026-12-15", "end": "2026-12-21"}],
                 "env": {"os": "windows", "runtimes": ["python", "node"], "free_only": true}}
    verdict: 가능 / 확인 필요 / 불가, reasons마다 근거 문장(text).
    """
    as_of = _day(as_of)
    by_id = {p["id"]: p for p in load_snapshot(as_of)["items"] + load_discovered(as_of)}
    return [_judge(profile or {}, by_id[i], as_of) if i in by_id else {"id": i, "error": f"{as_of} 스냅샷에 없는 항목"} for i in ids or []]


_ORDER = {"가능": 0, "확인 필요": 1, "불가": 2}


@mcp.tool()
def recommend(profile: dict | None = None, category: str | None = None, query: str | None = None, as_of: str = "",
              sort: str = "deadline", desc: bool = False, due: str = "") -> dict:
    """찾기와 판정을 한 번에. 마감이 안 지난 항목을 찾아 내 조건으로 판정하고, sort 순서로 돌려준다(기본: 마감 가까운 순).

    "내가 낼 수 있는 공모전", "지원 가능한 인턴", "쓸 만한 개발 도구 소식"처럼 찾고 따지는 질문은 이 도구 하나로 끝난다.
    profile은 check와 같은 모양이고 모르는 칸은 빼면 된다(그 조건은 '확인 필요').
    category: job | contest | tech (없으면 전체). 여러 분야는 쉼표로(예: "contest,job").
    query: 공고 이름의 핵심 단어(별칭 포함). 공고 여러 개는 쉼표로(예: "AI 불씨, 생성형 AI"). 맞는 항목이 없으면 query 없이 그 분야 전체를 돌려주고 query_matched=false.
    due: 마감 기간으로 거르기 — today | tomorrow | this_week(이번 주 일요일까지) | this_month | 숫자(오늘부터 N일 안). 마감일 없는 항목은 빠진다.
    sort: deadline(마감) | group(가능성 묶음 → 점수) | score(점수) | free_days(남은 준비일) | need_days(필요 준비일) | title(이름).
    데이터에 없는 기준(예: 상금)은 그 말 그대로 넣으면 brief 첫 줄에 '정렬할 수 없어서 마감순' 안내가 붙는다.
    as_of: 이용자가 다른 기준 날짜를 말할 때만 YYYY-MM-DD로(기준일이 고정이면 brief 첫 줄에 안내가 붙는다).
    profile.level: 학교·신분 단계 high(고등학생) | univ(대학생) | grad(대학원생) | jobseeker(졸업·취준생) | worker(직장인).
    profile.cannot: 이용자가 없다·못 한다·안 쓴다고 한 것(예: ["claude-code"], ["영상"], ["오프라인"]) — 공고가 요구하면 '안 돼요'.
    desc: true면 반대로(마감 먼 순, 점수 낮은 순 …). deadline·need_days·title은 기본이 작은 것부터, score·free_days는 큰 것부터.
    항목마다 group(가능성 높음·보통·낮음, 확실히 안 되면 '안 돼요')·score(100점, 막히면 null)·blocked(막힌 이유)·free_days(남은 준비일)·need_days(필요 준비일).
    결과: {as_of(기준일), query_matched, counts(묶음별), sort, brief(답 뼈대 — 그대로 옮긴다), items(각각 line = 답에 쓰는 한 줄, summary·events = 세부 질문의 근거)}.
    """
    asked, as_of = as_of.strip(), _day(as_of)
    cats = [c.strip() for c in (category or "").split(",") if c.strip()] or [None]
    parts = [q.strip() for q in (query or "").split(",") if q.strip()] or [None]
    look = lambda qs: list({p["id"]: p for q in qs for c in cats for p in search(as_of, c, q)}.values())  # noqa: E731
    found = look(parts)
    matched = bool(found) or not query
    if not found and query:
        found = look([None])
    cut = _cutoff(as_of, due)
    if cut:
        found = [p for p in found if p.get("deadline") and p["deadline"][:10] <= cut]
    note = []  # 정해진 안내 문장도 서버가 — 모델이 조건을 보고 붙이지 않게
    if asked and asked[:10] != as_of:  # 심사용 고정 기준일이면 다른 날짜로는 못 따진다
        d = date.fromisoformat(as_of)
        note.append(f"피니는 {d.month}/{d.day}({_WEEK[d.weekday()]}) 기준 공고로만 따질 수 있어서, 그날 기준으로 보여 드릴게요.")
    if not matched:
        note.append(f"저장된 데이터에는 {query} 공고가 없어요. 대신 지금 따져 본 같은 분야 공고예요.")
    if sort not in _SORT:
        note.append(f"{sort} 기준으로는 정렬할 수 없어서 마감 가까운 순으로 보여 드릴게요." if str(sort).strip() else "")
        sort = "deadline"
    items = _rank(check(profile or {}, [p["id"] for p in found], as_of), sort, desc)
    label = "·".join(_KIND.get(c or "", "항목") for c in cats)
    if cut:
        label = f"{int(cut[5:7])}/{int(cut[8:])}까지 마감인 {label}"
    b = _brief(as_of, label, items, sort, desc)
    b["brief"] = "\n".join([*(n for n in note if n), b["brief"]])
    return {"as_of": as_of, "query_matched": matched, "sort": sort, **b, "items": items}


def _cutoff(as_of: str, due: str) -> str:
    """due → 마감 상한 날짜(YYYY-MM-DD). 모르는 값이면 ''(거르지 않음). 요일·말일 계산을 모델에 맡기지 않는다."""
    d, due = date.fromisoformat(as_of[:10]), str(due or "").strip().lower()
    if due.isdigit():
        return (d + timedelta(days=int(due))).isoformat()
    if due == "this_month":
        nxt = date(d.year + d.month // 12, d.month % 12 + 1, 1)
        return (nxt - timedelta(days=1)).isoformat()
    days = {"today": 0, "tomorrow": 1, "this_week": 6 - d.weekday()}.get(due)
    return (d + timedelta(days=days)).isoformat() if days is not None else ""


# 정렬 이름(답 첫 줄에 쓰는 말: 기본 방향, 반대 방향)과 열쇠. 값이 없는 항목은 방향과 상관없이 맨 뒤.
_SORT = {"deadline": ("마감 가까운", "마감 먼"), "group": ("가능성 높은", "가능성 낮은"), "score": ("점수 높은", "점수 낮은"),
         "free_days": ("준비일 넉넉한", "준비일 빠듯한"), "need_days": ("준비 기간 짧은", "준비 기간 긴"), "title": ("이름", "이름 역")}


def _sort_value(c: dict, sort: str):
    if sort == "group":
        return (GROUPS.index(c["group"]) if c.get("group") in GROUPS else 3, -(c.get("score") or 0))
    if sort == "deadline":
        return c.get("deadline")
    if sort == "title":
        return c.get("title") or c.get("id")
    v = c.get(sort)
    return None if v is None else -v if sort in ("score", "free_days") else v


def _rank(items: list[dict], sort: str = "deadline", desc: bool = False) -> list[dict]:
    """sort 순(값 없는 항목은 맨 뒤). 안정 정렬이라 같은 값이면 원래(마감·id) 순서."""
    have = [c for c in items if _sort_value(c, sort) is not None]
    return sorted(have, key=lambda c: _sort_value(c, sort), reverse=desc) + [c for c in items if _sort_value(c, sort) is None]


_WEEK = "월화수목금토일"


def _deadline_label(p: dict) -> str:
    """답에 그대로 쓰는 마감 표기. 요일 계산을 모델에 맡기지 않는다."""
    if not p.get("deadline"):
        return p.get("deadline_text") or ""
    d = datetime.fromisoformat(p["deadline"])
    unsure = any(w in (p.get("deadline_text") or "") for w in ("시각 확인", "미확인"))
    return f"{d.month}/{d.day}({_WEEK[d.weekday()]}) {d:%H:%M}" + (" (원문 확인 필요)" if unsure else "")


def _d_day(p: dict, as_of: str) -> str:
    """기준일에서 마감까지 남은 날. 기준일이 고정이라 같은 질문이면 늘 같다."""
    if not p.get("deadline"):
        return ""
    n = (datetime.fromisoformat(p["deadline"]).date() - date.fromisoformat(as_of[:10])).days
    return "D-day" if n == 0 else f"D-{n}" if n > 0 else "마감 지남"


# 에이전트가 같은 말을 다르게 넘겨도 판정이 같도록 — 공고의 전공 조건은 부분 일치라 정식 이름을 덧붙인다
_MAJOR_ALIAS = {"컴공": "컴퓨터공학", "컴과": "컴퓨터공학", "전산": "컴퓨터공학", "소웨": "소프트웨어", "인공지능": "인공지능",
                "cs": "컴퓨터공학", "computer": "컴퓨터공학", "software": "소프트웨어", "sw": "소프트웨어", "ai": "인공지능"}
_YES, _NO = {"true", "yes", "y", "1", "예", "네", "응", "재학", "재학생", "혼자", "개인"}, {"false", "no", "n", "0", "아니", "아니요", "졸업", "졸업생", "팀"}


def _num(v):
    if isinstance(v, bool) or v is None:
        return v
    if isinstance(v, (int, float)):
        return int(v)
    digits = "".join(ch for ch in str(v) if ch.isdigit())
    return int(digits) if digits else None


def _flag(v):
    if v is None or isinstance(v, bool):
        return v
    t = str(v).strip().lower()
    return True if t in _YES else False if t in _NO else None


_LEVEL_ALIAS = {"고등": "high", "고딩": "high", "high": "high", "대학원": "grad", "석사": "grad", "박사": "grad", "grad": "grad",
                "대학": "univ", "대딩": "univ", "학부": "univ", "univ": "univ", "졸업": "jobseeker", "취준": "jobseeker",
                "취업 준비": "jobseeker", "jobseeker": "jobseeker", "직장": "worker", "재직": "worker", "회사": "worker", "worker": "worker"}


def _profile(profile: dict | None) -> dict:
    """나이·학년은 숫자로, 재학·혼자·재직은 참/거짓으로, 전공 줄임말은 정식 이름을 덧붙여 — 판정 전에 한 번만."""
    me = dict(profile or {})
    for k in ("age", "grade"):
        if k in me:
            me[k] = _num(me[k])
    if isinstance(me.get("level"), str):  # 한국어로 와도 같은 값으로
        lv = me["level"].strip().lower()
        me["level"] = next((v for k, v in _LEVEL_ALIAS.items() if k in lv), lv)
    for k in ("student", "solo", "employed", "overseas"):
        if k in me:
            me[k] = _flag(me[k])
    if isinstance(me.get("major"), str):
        m, words = me["major"], me["major"].lower().replace("/", " ").split()
        extra = [full for short, full in _MAJOR_ALIAS.items()
                 if full not in m and (short in words if short.isascii() else short in m)]
        me["major"] = " ".join([m, *dict.fromkeys(extra)])
    return {k: v for k, v in me.items() if v is not None}


def _line(c: dict) -> str:
    """답에 그대로 옮기는 항목 한 줄(지시문의 칸 순서). 숫자·표기는 위에서 계산한 값 그대로."""
    due = f"마감 {c['deadline_label']}" + (f" ({c['d_day']})" if c.get("d_day") else "") if c.get("deadline_label") else ""
    if c.get("group") == GROUPS[3]:
        parts = [due, c.get("blocked") or ""]
    else:
        unsure = [r["text"].removeprefix("직접 확인: ") for r in c.get("reasons", []) if r.get("ok") is None]
        parts = [due, f"{c['score']}점" if c.get("score") is not None else "",
                 f"준비일 {c['free_days']}일(필요 {c['need_days']}일)" if c.get("free_days") is not None and c.get("need_days") else "",
                 "확인: " + ", ".join(unsure) if unsure else "",
                 *(x["text"].split(": ", 1)[-1] for x in c.get("conflicts", []))]
        if c.get("group") in GROUPS[:2] and c.get("url"):
            parts.append(c["url"])
    return f"- {c.get('title') or c.get('id')}: " + " · ".join(x for x in parts if x)


def _judge(profile: dict, p: dict, as_of: str) -> dict:
    profile = _profile(profile)
    judge = check_applicability if _JUDGE.get(p["category"]) == "applicability" else check_eligibility
    judged, conflicts = judge(profile, p), check_conflicts(profile, [p], as_of)
    if no := check_cannot(profile, p):  # 없다·못 한다고 한 것 — 분야와 상관없이 같은 규칙
        judged = _verdict(judged["reasons"] + no)
    c = {**{k: p.get(k) for k in _BRIEF}, "deadline_label": _deadline_label(p), "d_day": _d_day(p, as_of),
         **judged, "conflicts": conflicts,
         **score(profile, p, judged, conflicts, as_of)}
    return {**c, "line": _line(c)}


_TITLE = {"높음": "◎ 가능성 높음", "보통": "○ 가능성 보통", "낮음": "△ 가능성 낮음", "안 돼요": "✕ 안 돼요"}
_KIND = {"contest": "공모전", "job": "인턴·채용 공고", "tech": "개발 도구 소식"}


_ASK = {"age": "나이", "student": "재학 여부", "grade": "학년", "major": "전공", "employed": "취업 여부",
        "team": "혼자인지 팀인지", "os": "쓰는 OS"}


def _eul(word: str) -> str:
    last = word[-1]
    return "을" if "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 else "를"


def _closing(items: list[dict]) -> str:
    """끝 줄도 서버가 — 더 알려 주면 정확해지는 것(프로필에 없어서 '확인 필요'가 된 칸) + 이어서 할 일 하나."""
    need = list(dict.fromkeys(_ASK[r["rule"]] for c in items for r in c.get("reasons", [])
                              if c.get("group") != GROUPS[3]  # 이미 안 되는 항목 때문에 더 묻지 않는다
                              and r.get("ok") is None and r.get("rule") in _ASK and "프로필에" in r.get("text", "")))
    first = f"{'·'.join(need)}{_eul(need[-1])} 알려 주시면 더 정확하게 따져 드릴게요. " if need else ""
    ok = any(c.get("group") in GROUPS[:3] for c in items)
    return first + ("마음에 드는 걸 골라 주시면 준비 체크리스트를 만들어 드릴게요." if ok else "조건이 바뀌면 다시 따져 드릴게요.")


def _brief(as_of: str, label: str, items: list[dict], sort: str = "deadline", desc: bool = False) -> dict:
    """답 전체(첫 줄 + 항목 줄 + 끝 줄). 에이전트는 이걸 글자 그대로 옮긴다 — 같은 질문이면 같은 답.
    sort=group이면 묶음 제목 아래로 나누고, 그 밖에는 한 목록에 묶음 기호(◎○△✕)를 앞에 붙인다."""
    counts = {g: sum(c.get("group") == g for c in items) for g in GROUPS}
    d = date.fromisoformat(as_of[:10])
    grouped = sort == "group"
    no_dates = sort == "deadline" and not any(c.get("deadline") for c in items)  # 개발 도구 소식처럼 마감이 없으면 순서 말을 뺀다
    order = "" if grouped or no_dates or len(items) < 2 else f" {_SORT[sort][desc]} 순으로"
    head = f"{d.month}/{d.day}({_WEEK[d.weekday()]}) 기준으로 {label} {len(items)}개를{order} 따져 봤어요."
    if not items:
        last = label[-1]
        ga = "이" if "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 else "가"
        return {"counts": counts, "brief": f"{d.month}/{d.day}({_WEEK[d.weekday()]}) 기준으로 {label}{ga} 없어요. 기간이나 조건을 바꿔 다시 물어봐 주세요."}
    mark = lambda g: "" if grouped else _TITLE[g].split()[0] + " "  # noqa: E731
    tally = [f"{mark(g)}{'가능성 ' if not i else ''}{g} {counts[g]}개" for i, g in enumerate(g for g in GROUPS[:3] if counts.get(g))]
    tail = ", ".join(tally) + (", " if tally else "") + (f"{mark(GROUPS[3])}안 되는 건 {counts[GROUPS[3]]}개" if counts.get(GROUPS[3]) else "")
    lines = [head + (f" {tail.rstrip(', ')}예요." if tail else "")]
    if not grouped:
        shown = [f"- {mark(c['group'])}{c['line'][2:]}" if c.get("group") in GROUPS else c["line"] for c in items[:10]]
        lines += ["", *shown] + ([f"외 {len(items) - 10}개"] if len(items) > 10 else [])
    for g in GROUPS if grouped else ():
        group = [c for c in items if c.get("group") == g]
        if group:
            lines += ["", _TITLE[g], *(c["line"] for c in group[:5])] + ([f"외 {len(group) - 5}개"] if len(group) > 5 else [])
    return {"counts": counts, "brief": "\n".join([*lines, "", _closing(items)])}


MEMO_DIR = DISCOVER_DIR.parent / "memo"


def _memo(kind: str, key: list, make, keep):
    """심사 모드(FIND_AS_OF)에서만: Claude가 만든 결과를 파일로 남겨 같은 요청이면 같은 글을 바로 준다(재시작해도).
    keep(out)이 거짓인 결과(규칙 대체 등)는 남기지 않는다."""
    if not os.environ.get("FIND_AS_OF"):
        return make()
    digest = hashlib.sha1(json.dumps(key, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:12]
    path = MEMO_DIR / _day() / f"{kind}-{digest}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    out = make()
    if keep(out):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


@mcp.tool()
# profile은 dict | None으로 둔다: 빌더(Langflow) 어댑터가 필수 object 인자는 키를 버리고 빈 {}로 넘긴다(2026-12-09 확인).
def analyze_posting(text: str, profile: dict | None = None, as_of: str = "") -> dict:
    """붙여 넣은 공고 본문(어떤 분야든, 또는 링크가 든 글)을 고정 스키마로 추출해 바로 판정한다. 결과 모양은 check와 같고, brief(답 전체 — 그대로 옮긴다)가 붙는다.

    개발 환경에서 모델이 있으면 모델로, 운영(외부 모델 없음)에서는 정규식 규칙으로 추출(source로 구분). 같은 본문이면 같은 결과.
    """
    as_of = _day(as_of)
    rest = re.sub(r"https?://\S+", "", text).strip()
    if "http" in text and len(rest) < 30 and not re.search(r"\d", rest):  # 링크만 왔다 — 내용 없이 판정하지 않는다
        return {"brief": "링크만으로는 공고 내용을 열어 볼 수 없어요. 공고 본문(마감·참가 자격 부분)을 복사해 붙여 주시면 바로 따져 드릴게요.",
                "items": []}
    p = _memo("posting", [text.strip(), as_of], lambda: refine(text, as_of, client=default_client()), lambda p: p["source"] == "llm")
    c = _judge(profile or {}, p, as_of)
    return {**c, "source": p["source"], **_brief(as_of, "붙여 넣은 공고", [c])}


@mcp.tool()
def classify(text: str) -> dict:
    """사용자의 말을 {category: job|contest|tech|none, intent: search|todo|paste|add_category|other, query}로 나눈다.

    Claude 자격 증명이 있으면 Claude로, 없으면 규칙으로(source로 구분).
    """
    return _classify(text, client=default_client())


@mcp.tool()
def assist(card: dict | None = None, kind: str = "checklist", message: str = "", history: list[dict] | None = None,
           me: dict | None = None, id: str = "") -> dict:
    """진행하기로 한 항목에 대해 돕는다. kind: checklist | ideas | chat.

    id: recommend·discover 결과 items의 id만 넘기면 된다(카드 전체를 옮겨 적지 않는다). 서버가 me의 바쁜 기간으로 다시 판정해 쓴다.
    card: id 대신 카드(check 결과 하나)를 그대로 넘겨도 된다.

    ideas는 공모전이면 아이디어 5개(개선 1·참신 2·그 밖 2), 지원서면 작성 방향 A/B, 기술이면 적용안 3개.
    chat은 message와 history([{role, content}])로 이어지는 대화. Claude가 없으면 규칙 체크리스트로 답한다.
    me는 그때만 쓰는 나의 제약·기준 {busy, facts, notes, criteria} — 바쁜 기간은 피해서 짠다. 저장하지 않는다.
    """
    if id:  # 모델이 큰 카드를 옮기다 줄이거나 빠뜨려도 같은 카드로 판정되게, 서버가 id로 다시 만든다
        card = check({"busy": (me or {}).get("busy") or []}, [id], _day())[0]
    card = card or {}
    make = lambda: _assist(card, kind, message=message, history=history or (), client=default_client(), me=me, today=_day())
    if kind == "chat":
        return make()
    busy = sorted((b.get("start"), b.get("end")) for b in (me or {}).get("busy") or [] if isinstance(b, dict))
    return _memo(kind, [card.get("id") or card.get("title"), kind, busy], make, lambda out: out.get("source") == "llm")


@mcp.tool()
def discover(query: str, as_of: str = "", sources: list[str] | None = None, profile: dict | None = None, about: str = "",
             known: list[dict] | None = None) -> dict:
    """저장 데이터 밖의 관심 분야(예: 장학금·교환학생·대외활동)의 공고를 웹 결과에서 찾는다.

    profile의 학교·전공·학년으로 그 사람이 지원할 수 있는 것 위주로 찾고(나이·일정은 쓰지 않음),
    about은 그 분야 기준('무엇: …'·'왜: …'·'조건: …'·'빼기: …' 줄) — 있으면 그 기준에 맞는 것만. sources(링크)를 주면 그 사이트 위주로. found_sources는 그 분야의 공식 공지 페이지 — 저장해 두고 다음에 sources로 넘긴다.
    같은 (query, sources, 학교·전공·학년, as_of)면 저장된 결과를 그대로 돌려준다. profile을 주면 판정까지 해서 brief(답 전체)를 붙인다.
    known은 이 분야에 이미 있는 카드 [{title, url}] — 같은 공고를 다른 링크로 찾으면 그 링크로 맞춰 중복 카드를 막는다.
    운영(FIND_OFFLINE=1)에서는 기준일에 찾아 저장해 둔 결과만 돌려주고, 없으면 공고 본문을 붙여 달라고 안내한다.
    개발 환경에서 새로 찾을 때는 1~2분 걸린다. 25초 안에 못 끝나면 status="searching"을 돌려주니 같은 인자로 다시 부르면 이어서 결과를 받는다.
    """
    day = _day(as_of)
    pinned = bool(os.environ.get("FIND_AS_OF"))  # 심사 모드: 주제어만으로 저장·조회 — 같은 질문이면 늘 같은 공고 목록
    key = json.dumps([_topic(query), day, sources] if pinned else [query, day, sources, profile, about, known],
                     ensure_ascii=False, sort_keys=True, default=str)
    with _JOBS_LOCK:
        job = _JOBS.get(key)
        if job is None or (job.done() and job.exception() is not None):  # 실패한 찾기는 다음 호출에서 다시
            job = _JOBS[key] = _POOL.submit(_discover, query, day, sources, client=default_client(), context=profile,
                                             about=about, known=known, pinned=pinned)
    try:
        found = job.result(timeout=DISCOVER_WAIT)
    except FutureTimeout:
        return {"query": query, "as_of": day, "status": "searching", "items": [],
                "note": "웹에서 아직 찾는 중이에요(1~2분). 같은 인자로 discover를 한 번 더 부르면 이어서 결과를 받아요."}
    if not found.get("items") or profile is None:
        return found
    items = _rank(check(profile, [p["id"] for p in found["items"]], day))  # 판정까지 한 번에 — check를 따로 부르지 않아도 된다
    return {**found, "items": items, **_brief(day, f"웹에서 찾은 {_topic(query) if pinned else query}", items)}


# 빌더(MCP 호출 제한 30초) 안에 답하려고 웹 찾기는 뒤에서 돌리고 25초만 기다린다.
# shortcut: 끝난 결과는 이 프로세스 메모리에만 남는다(재시작 시 사라짐) — 인스턴스가 여럿이면 공유 저장소로
DISCOVER_WAIT = 25
_POOL = ThreadPoolExecutor(max_workers=2)
_JOBS: dict[str, Future] = {}
_JOBS_LOCK = threading.Lock()


@mcp.tool()
def draft_category(text: str) -> dict:
    """새 관심 분야를 말하면 카테고리 초안 {key, label, judge, about}을 만든다. 저장은 사용자가 확인한 뒤 앱이 한다."""
    return _draft_category(text, client=default_client())


@mcp.tool()
def extract_profile(text: str, as_of: str = "") -> dict:
    """사용자가 자기 정보를 말하면 판정용 프로필의 바뀐 칸만 뽑는다 {changes, source}. 서버는 저장하지 않는다."""
    return _extract_profile(text, _day(as_of), client=default_client())


@mcp.tool()
def my_cards(decision: str | None = None, token: str = "") -> dict:
    """내 피니드 카드(앱 데스크와 같은 것)를 마감순으로. decision으로 거를 수 있다(진행·나중에·빼기).

    token: 피니드 앱 데스크에서 발급한 MCP 토큰. 비우면 FIND_TOKEN 환경변수를 쓴다.
    """
    return _my_cards(SupabaseStore.from_env(), token, decision)


@mcp.tool()
def decide(item_id: str, decision: str | None, token: str = "") -> dict:
    """내 카드 하나를 진행·나중에·빼기로 결정한다(null이면 되돌리기). 진행이면 앱 대화 탭에 그 항목 세션이 생긴다.

    item_id는 my_cards 결과의 item_id. token은 my_cards와 같다.
    """
    return _decide(SupabaseStore.from_env(), token, item_id, decision)


@mcp.tool()
def export_ics(ids: list[str], as_of: str = "") -> str:
    """고른 항목들의 마감을 캘린더(.ics) 텍스트로. 마감이 없는 항목은 빠진다."""
    wanted, as_of = set(ids), _day(as_of)
    return to_ics([p for p in load_snapshot(as_of)["items"] if p["id"] in wanted], as_of)


# --- 웹앱용 HTTP API: MCP 도구와 같은 함수. 사용자 데이터는 받기만 하고 저장하지 않는다 ---

def _off(fn):
    """Claude·웹을 부르는 느린 함수는 이벤트 루프 밖(스레드)에서 — 웹 찾기 1분 동안 다른 요청이 줄 서지 않게."""
    return anyio.to_thread.run_sync(fn)


def _api(fn, public: bool = False):
    async def handler(request: Request) -> Response:
        # 로그인한 앱 사용자만 — 주소만 알면 누구나 Claude 키를 쓰는 걸 막는다
        if not public and not await _off(lambda: signed_in(request.headers.get("authorization", ""))):
            return JSONResponse({"error": "로그인이 필요해요. 다시 로그인해 주세요."}, status_code=401)
        try:
            out = await fn(request)
            return out if isinstance(out, Response) else JSONResponse(out)
        except (LookupError, TypeError, ValueError) as e:  # 잘못된 요청·없는 스냅샷
            return JSONResponse({"error": str(e)}, status_code=400)
    return handler


async def _search_api(request: Request) -> list[dict]:
    q = request.query_params
    if not q.get("as_of"):
        raise ValueError("as_of(YYYY-MM-DD)가 필요합니다")
    return search(as_of=q["as_of"], category=q.get("category"), query=q.get("query"))


async def _check_api(request: Request) -> list[dict]:
    body = await request.json()
    if not isinstance(body.get("profile"), dict) or not isinstance(body.get("ids"), list) or not body.get("as_of"):
        raise ValueError("profile(객체), ids(목록), as_of가 필요합니다")
    return check(profile=body["profile"], ids=body["ids"], as_of=body["as_of"])


async def _classify_api(request: Request) -> dict:
    text = (await request.json()).get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text가 필요합니다")
    return await _off(lambda: classify(text))


async def _assist_api(request: Request) -> dict:
    body = await request.json()
    if not isinstance(body.get("card"), dict):
        raise ValueError("card(객체)가 필요합니다")
    history = body.get("history") or []
    if not isinstance(history, list):
        raise ValueError("history는 목록이어야 합니다")
    me = body.get("me") if isinstance(body.get("me"), dict) else None
    return await _off(lambda: assist(body["card"], body.get("kind", ""), message=str(body.get("message", "")), history=history, me=me))


async def _analyze_api(request: Request) -> dict:
    body = await request.json()
    if not isinstance(body.get("text"), str) or not body["text"].strip() or not body.get("as_of"):
        raise ValueError("text와 as_of가 필요합니다")
    return await _off(lambda: analyze_posting(body["text"], body.get("profile") or {}, body["as_of"]))


async def _category_api(request: Request) -> dict:
    text = (await request.json()).get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text가 필요합니다")
    return await _off(lambda: draft_category(text))


async def _criteria_api(request: Request) -> dict:
    """관심 분야 기준 '말로 정하기': {label, about, text} → {about, missing}. 저장은 앱이 한다."""
    body = await request.json()
    if not isinstance(body.get("text"), str) or not body["text"].strip() or not isinstance(body.get("label"), str):
        raise ValueError("label과 text가 필요합니다")
    return await _off(lambda: _refine_criteria(body["label"], str(body.get("about") or ""), body["text"].strip()[:500], client=default_client()))


async def _profile_api(request: Request) -> dict:
    body = await request.json()
    if not isinstance(body.get("text"), str) or not body["text"].strip() or not body.get("as_of"):
        raise ValueError("text와 as_of가 필요합니다")
    return await _off(lambda: extract_profile(body["text"], body["as_of"]))


async def _agent_api(request: Request) -> dict:
    body = await request.json()
    msgs, ctx = body.get("messages"), body.get("context") or {}
    ok = isinstance(msgs, list) and msgs and all(
        isinstance(m, dict) and m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str) for m in msgs)
    if not ok or not isinstance(ctx, dict) or not body.get("as_of"):
        raise ValueError("messages(role·content 목록), context(객체), as_of가 필요합니다")
    # 무거운 Claude 호출은 이벤트 루프 밖에서 — 그동안 다른 요청이 막히지 않게
    out = await anyio.to_thread.run_sync(lambda: run_agent(msgs[-30:], ctx, body["as_of"], default_client()))
    return out or {"fallback": True}


async def _organize_api(request: Request) -> dict:
    """대화를 요약해 주제별 텍스트 파일로 정리. 고칠 파일만 돌려주고 저장하지 않는다(파일은 사용자 기기에)."""
    body = await request.json()
    msgs, files = body.get("messages"), body.get("files") or []
    ok = isinstance(msgs, list) and msgs and all(
        isinstance(m, dict) and m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str) for m in msgs)
    if not ok or not isinstance(files, list) or not body.get("as_of"):
        raise ValueError("messages(role·content 목록), files(목록), as_of가 필요합니다")
    out = await anyio.to_thread.run_sync(lambda: organize(msgs[-80:], files[:30], body["as_of"], default_client()))
    return out or {"fallback": True}


async def _discover_api(request: Request) -> dict:
    body = await request.json()
    if not isinstance(body.get("query"), str) or not body["query"].strip() or not body.get("as_of"):
        raise ValueError("query와 as_of가 필요합니다")
    sources = body.get("sources") or []
    if not isinstance(sources, list) or not all(isinstance(u, str) and u.startswith(("http://", "https://")) for u in sources):
        raise ValueError("sources는 http(s) 링크 목록이어야 합니다")
    profile = body.get("profile") if isinstance(body.get("profile"), dict) else None
    known = [k for k in body.get("known") or [] if isinstance(k, dict)] if isinstance(body.get("known"), list) else []
    return await _off(lambda: discover(body["query"].strip(), body["as_of"], sources[:10], profile, str(body.get("about") or ""), known))


async def _ics_api(request: Request) -> Response:
    """앱의 카드(붙여 넣은 공고 포함)로 캘린더를 만든다. 카드는 스냅샷에 없을 수 있어 항목을 그대로 받는다."""
    body = await request.json()
    items = body.get("items")
    if not isinstance(items, list) or not body.get("as_of"):
        return JSONResponse({"error": "items(목록)와 as_of가 필요합니다"}, status_code=400)
    clean = [{k: i.get(k) for k in ("id", "title", "deadline", "url")} for i in items if isinstance(i, dict) and i.get("id")]
    return Response(to_ics(clean, body["as_of"]), media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="find-deadlines.ics"'})


mcp.custom_route("/api/ics", methods=["POST"])(_api(_ics_api))
mcp.custom_route("/api/search", methods=["GET"])(_api(_search_api))
mcp.custom_route("/api/profile-extract", methods=["POST"])(_api(_profile_api))
mcp.custom_route("/api/category-draft", methods=["POST"])(_api(_category_api))
mcp.custom_route("/api/analyze", methods=["POST"])(_api(_analyze_api))
mcp.custom_route("/api/assist", methods=["POST"])(_api(_assist_api))
mcp.custom_route("/api/classify", methods=["POST"])(_api(_classify_api))
mcp.custom_route("/api/discover", methods=["POST"])(_api(_discover_api))
mcp.custom_route("/api/agent", methods=["POST"])(_api(_agent_api))
mcp.custom_route("/api/organize", methods=["POST"])(_api(_organize_api))
mcp.custom_route("/api/check", methods=["POST"])(_api(_check_api))
mcp.custom_route("/api/criteria", methods=["POST"])(_api(_criteria_api))


async def _auto_api(request: Request) -> dict:
    from find.auto import enabled

    return {"enabled": enabled(), "hour": int(os.environ.get("AUTO_HOUR", "8"))}


# 앱이 '서버가 매일 찾아 주는지' 알고, 그러면 열 때 하는 하루 한 번 찾기를 건너뛴다(같은 일을 두 번 하지 않게)
mcp.custom_route("/api/auto", methods=["GET"])(_api(_auto_api, public=True))  # 켜짐 여부만 — Claude를 안 쓴다


if __name__ == "__main__":
    from find.dotenv import load_dotenv

    load_dotenv()  # find-mcp/.env의 ANTHROPIC_API_KEY 등 (이미 있는 환경변수가 우선)
    if not os.environ.get("SUPABASE_URL"):  # 계정 연결이 없는 배포(빌더)에선 계정 도구를 목록에서도 뺀다
        import find.server as served  # -m 실행이면 이 파일은 __main__ — app.serve가 쓰는 find.server 쪽에서 빼야 한다

        for name in ("my_cards", "decide"):
            served.mcp.remove_tool(name)
    if "--http" in sys.argv:
        from find.app import serve

        serve()  # /mcp + /api + 웹앱 화면, Claude 예열
    else:
        mcp.run("stdio")
