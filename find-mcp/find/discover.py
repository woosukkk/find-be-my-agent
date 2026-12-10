"""관심 분야 찾기: 정해진 출처가 없는 분야(교환학생 등)의 공고를 Claude 웹 검색으로 모은다.

- 사용자 정보(학교·전공·학년)로 그 사람이 실제로 지원할 수 있는 것 위주로 찾는다(교환학생이면 그 학교 공고).
- 그 분야 공고가 올라오는 공식 페이지(학교 국제처 공지 등)도 찾아 found_sources로 돌려준다 — 앱이 저장해 다음부터 거기를 먼저 본다.
- 출처(sources)가 있으면 그 페이지를 먼저 읽고, 검색도 그 사이트 안에서만 한다.
- 결과는 data/discover/<as_of>/<키>.json 스냅샷으로 남기고 덮어쓰지 않는다 — 같은 날 같은 검색은 늘 같은 결과(재실행 일관성).
- 검색 결과·출처 사이트에 없던 링크는 버린다(지어낸 링크 방지).

두 번 부른다: ①웹 검색(인용이 붙는 글) ②구조화 추출(JSON). 구조화 출력은 인용과 함께 쓸 수 없어서 나눈다.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from find.llm import MODEL, ask
from find.refine import SCHEMA as POSTING, _clean
from find.rules import _day

DISCOVER_DIR = Path(__file__).resolve().parent.parent / "data" / "discover"
MAX_CONTINUE = 3  # 서버 도구 반복 한도(pause_turn)에서 이어 가는 횟수

_ITEM = copy.deepcopy(POSTING)
_ITEM["properties"]["category"] = {"type": "string"}  # 분야는 사용자 것이라 고정 목록이 아니다
LIST_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": _ITEM}, "sources": {"type": "array", "items": {"type": "string"}}},
    "required": ["items", "sources"],
    "additionalProperties": False,
}

SEARCH_SYSTEM = """너는 '피니드'의 공고 찾기 담당이다. 사용자 관심 분야에서 지금 지원·신청할 수 있는 공고·모집을 찾는다.
- 기준일 이후에 마감되는 것만. 이미 끝난 것은 빼라.
- 각 공고마다: 제목, 주최, 공고 원문 링크, 마감 일시, 지원 자격(나이·학년·전공·재학·팀 조건), 참석해야 하는 일정.
- '찾는 기준'(무엇·왜·조건·빼기)이 있으면 그 기준에 맞는 것만 찾고, '빼기'에 해당하는 것은 넣지 않는다.
- 사용자 정보가 있으면 그 사람이 실제로 지원할 수 있는 것 위주로. 교환학생·교내 장학처럼 학교마다 따로 뽑는 분야는 그 학교 공지만.
- 원문에서 확인한 사실만 쓰고, 확인 못 한 항목은 '확인 못 함'이라고 쓴다.
- 검색은 사용자 글의 '검색어' 줄에 적힌 검색어만, 적힌 순서대로 쓴다. 검색어를 새로 만들지 않는다.
- 링크는 주최 기관의 공식 공고(기관·학교·정부 사이트, 공식 공지 게시판)를 먼저, 없으면 공모전·채용·장학 모음 사이트. 블로그·카페·SNS·커뮤니티·GitHub 글은 원문을 찾는 실마리로만 쓰고 링크로 내지 않는다.
- 마감 날짜는 공식 원문에서 먼저 찾는다. 공식 원문에 없으면 같은 공고를 옮겨 적은 다른 학교 공지·모음 사이트·실마리 글의 날짜를 써도 된다(링크는 공식 안내 페이지나 모음 사이트로). 어디에서도 마감 날짜를 못 찾은 공고만 뺀다.
- 최대 10건. 끝에 '공식 출처' 제목으로, 이 분야 공고가 정기적으로 올라오는 공식 페이지(예: 그 학교 국제처 공지 게시판) 링크를 1~3개 적는다."""

EXTRACT_SYSTEM = """아래는 웹에서 찾은 공고 목록이다. 각 공고를 JSON 항목으로 옮긴다.
- 글에 없는 것은 추측하지 말고 null·빈 목록으로 둔다. 링크는 글에 나온 것만 그대로.
- deadline: ISO 8601(+09:00). 시각이 없으면 23:59. category는 사용자가 준 분야 이름을 그대로.
- eligibility.team: 개인 참가가 되면 solo_ok, 팀만 되면 team_required, 언급 없으면 null. 판정하기 어려운 조건은 other에 원문 그대로.
- sources: 글의 '공식 출처'에 나온 페이지 링크만 그대로.
- 같은 공고(링크만 다른 같은 행사·같은 모집)는 한 번만 넣는다. '이미 저장된 공고'와 같은 공고면 url에 그 저장된 링크를 그대로 쓴다."""


CONTEXT_KEYS = ("school", "major", "grade", "student", "facts")  # 검색에 쓰는 내 정보는 이것만(나이·일정·사는 곳은 보내지 않는다)


def _who(c: dict) -> str:
    parts = [c.get("school"), c.get("major"), f"{c['grade']}학년" if c.get("grade") else None,
             {True: "재학 중", False: "재학 아님"}.get(c.get("student"))]
    parts += [f.get("value") for f in c.get("facts") or [] if f.get("label") in ("상태", "소속")]
    return " ".join(p for p in parts if p)


def _norm(query: str) -> str:
    return " ".join(query.lower().split())


# 주제어가 아닌 말 — "대학생 장학금"·"장학금 공고"·"2027 장학금"이 모두 "장학금" 하나로 저장·조회되게
GENERIC = {"대학생", "대학", "학부생", "재학생", "학생", "프로그램", "공고", "모집", "모집공고", "지원", "신청", "찾기", "정보",
           "관련", "웹", "웹에서", "지금", "국내", "2026", "2027", "2026년", "2027년"}


def _topic(query: str) -> str:
    """검색어에서 주제어만. 전부 일반어면 원래 검색어 그대로."""
    words = [w for w in _norm(query).split() if w not in GENERIC]
    return " ".join(words) or _norm(query)


def _key(query: str, sources: list[str], who: str = "", about: str = "") -> str:
    """같은 날 (분야, 출처, 내 정보, 기준)이 같으면 같은 결과. 띄어쓰기·대소문자 차이는 같은 것으로 본다.
    기준은 키에 남긴다 — 사용자가 기준을 바꾸면 그날이라도 새로 찾아야 하니까."""
    raw = _norm(query) + "|" + "|".join(sorted(sources)) + "|" + who + ("|" + _norm(about) if about.strip() else "")
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").removeprefix("www.")


# 출처 등급: 1 공식(기관·학교·정부, 정해 준 출처) / 2 모음 사이트 / 3 블로그·커뮤니티(링크로 내지 않음)
# shortcut: 도메인 목록으로만 가른다 — 목록에 없는 개인 사이트는 1등급으로 들어오니, 새로 보이면 목록에 더한다.
AGGREGATORS = ("linkareer.com", "contestkorea.com", "wevity.com", "thinkcontest.com", "detizen.com", "campuspick.com",
               "gonghunt.com", "allforyoung.com", "jobkorea.co.kr", "saramin.co.kr", "wanted.co.kr", "zighang.com",
               "jasoseol.com", "catch.co.kr", "jobplanet.co.kr", "incruit.com")
COMMUNITIES = ("blog.naver.com", "cafe.naver.com", "post.naver.com", "tistory.com", "brunch.co.kr", "velog.io", "medium.com",
               "instagram.com", "facebook.com", "youtube.com", "x.com", "twitter.com", "threads.net", "reddit.com",
               "dcinside.com", "everytime.kr", "blog.daum.net", "cafe.daum.net", "github.com", "github.io")
TIER_LABEL = {1: "공식", 2: "모음 사이트"}


def _tier(url: str, sources: list[str]) -> int:
    h = _host(url)

    def under(names):
        return any(h == n or h.endswith("." + n) for n in names)

    if h in {_host(s) for s in sources}:
        return 1
    return 3 if under(COMMUNITIES) else 2 if under(AGGREGATORS) else 1


def _search_words(query: str, as_of: str, sources: list[str]) -> list[str]:
    """검색어 틀 — 모델이 검색어를 지어내지 않게 고정한다."""
    q, year = _norm(query), as_of[:4]
    return [f"site:{h} {q}" for h in sorted({_host(u) for u in sources if _host(u)})] + [f"{q} {year} 모집 공고", f"{q} 지원 자격 마감"]


_NOISE = re.compile(r"utm_.*|.*offset|.*limit|page(index|no|_no|num)?|currentpage", re.I)  # page_id(글 번호)는 남긴다


def _canon(url: str) -> str:
    """같은 글을 같은 id로: 목록 위치·추적용 쿼리(article.offset, articleLimit, page, utm_…)와 끝 '/'를 뺀다."""
    u = urlparse(url)
    query = urlencode([(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) if not _NOISE.fullmatch(k)])
    return urlunparse(u._replace(query=query, fragment="", path=u.path.rstrip("/")))


def _web(client, query: str, as_of: str, sources: list[str], who: str = "", about: str = "") -> tuple[str, set[str]]:
    """①웹 검색. (찾은 글, 실제로 본 링크들)을 돌려준다. 실패하면 ("", set())."""
    search = {"type": "web_search_20260209", "name": "web_search", "max_uses": 5}
    tools = [search]
    ask_text = f"관심 분야: {query}\n기준일: {as_of}" + (f"\n사용자: {who}" if who else "") + (f"\n찾는 기준:\n{about.strip()}" if about.strip() else "")
    ask_text += "\n검색어: " +" / ".join(_search_words(query, as_of, sources))
    if sources:
        search["allowed_domains"] = sorted({_host(u) for u in sources if _host(u)})
        tools.append({"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": len(sources) + 5})
        ask_text += "\n먼저 아래 페이지를 읽고, 그 안의 공고 위주로 찾아라:\n" + "\n".join(sources)
    messages = [{"role": "user", "content": ask_text}]
    text, seen = [], set()
    try:
        for _ in range(MAX_CONTINUE + 1):
            r = client.beta.messages.create(
                model=MODEL, max_tokens=16000, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                system=SEARCH_SYSTEM, messages=messages, tools=tools, output_config={"effort": "medium"},
            )
            for b in r.content:
                if b.type == "text":
                    text.append(b.text)
                elif b.type == "web_search_tool_result" and isinstance(b.content, list):  # 오류면 list가 아니라 객체
                    seen.update(x.url for x in b.content if getattr(x, "url", None))
                elif b.type == "web_fetch_tool_result" and getattr(b.content, "url", None):
                    seen.add(b.content.url)
            if r.stop_reason != "pause_turn":
                break
            messages = [messages[0], {"role": "assistant", "content": r.content}]  # 서버가 이어서 한다
        if r.stop_reason in ("refusal", "max_tokens"):
            return "", set()
    except Exception:  # 키·네트워크·요청 오류 — 화면은 '못 찾음'으로 답한다
        return "", set()
    return "\n".join(text), seen


def _allowed(url: str | None, seen: set[str], sources: list[str]) -> bool:
    if not url or not url.startswith(("http://", "https://")):
        return False
    # 검색·읽기에서 실제로 본 사이트, 또는 정해 준 사이트 안의 글(게시판 글 링크 등)만 — 지어낸 주소는 버린다
    return _host(url) in {_host(u) for u in seen} | {_host(s) for s in sources}


def _items(raw: str, query: str, as_of: str, seen: set[str], sources: list[str]) -> list[dict]:
    """②추출 결과를 판정 규칙이 읽는 공고 모양으로. 링크 검증·마감 지난 것 제외·중복 제거."""
    try:
        rows = json.loads(raw)["items"]
    except (ValueError, KeyError, TypeError):
        return []
    out, urls = [], set()
    for row in rows:
        if not _allowed(row.get("url"), seen, sources) or _canon(row["url"]) in urls or _tier(row["url"], sources) == 3:
            continue
        row["category"] = "contest"  # _clean의 형식 검사용 — 아래에서 분야로 바꾼다
        p = _clean(row, row["url"])
        if p is None or not p["deadline"] or _day(p["deadline"]) < _day(as_of):  # 마감 날짜를 못 읽은 공고는 버린다
            continue
        urls.add(_canon(row["url"]))
        if p["eligibility"].get("team") is None:  # 팀 조건이 안 나온 분야(교환학생 등)에 '팀 확인 필요'를 붙이지 않는다
            p["eligibility"].pop("team", None)
        if not p["eligibility"]:  # 자격을 하나도 못 읽었으면 '가능'이 아니라 '확인 필요'로
            p["eligibility"]["other"] = ["지원 자격을 공고 원문에서 확인"]
        p.update(id="web-" + hashlib.sha1(_canon(row["url"]).encode("utf-8")).hexdigest()[:10], category=query, source="web",
                 source_tier=TIER_LABEL[_tier(row["url"], sources)])
        out.append(p)
    return sorted(out, key=lambda p: (_tier(p["url"], sources), p["deadline"]))[:10]  # 공식 먼저, 그다음 마감 가까운 순


def _found_sources(raw: str, seen: set[str], sources: list[str]) -> list[str]:
    """찾은 공식 페이지 중 실제로 본 사이트의 것만, 이미 아는 출처는 빼고 최대 3개."""
    try:
        urls = json.loads(raw).get("sources") or []
    except (ValueError, AttributeError):
        return []
    known = {u.rstrip("/") for u in sources}
    out = [u for u in dict.fromkeys(urls) if isinstance(u, str) and _allowed(u, seen, sources) and u.rstrip("/") not in known
           and _tier(u, sources) == 1]  # 다음에 먼저 볼 출처는 공식 페이지만
    return out[:3]


def discover(query: str, as_of: str, sources: list[str] | None = None, client=None, store_dir: Path = DISCOVER_DIR,
             context: dict | None = None, about: str = "", known: list[dict] | None = None, pinned: bool = False) -> dict:
    """관심 분야 공고 찾기. 같은 (분야, 출처, 내 정보, 기준일)이면 저장된 결과를 그대로 돌려준다.
    known: 이 분야에 이미 있는 카드 [{title, url}] — 같은 공고를 다른 링크로 찾으면 그 링크(=같은 id)로 맞춰 카드가 2장 되지 않게.
    pinned(심사 모드): 주제어만으로 저장·조회한다 — 에이전트가 검색어·프로필을 조금 다르게 넘겨도 같은 공고 목록.
    목록은 사람과 무관하고, 사람마다 다른 판정은 check가 규칙으로 한다."""
    sources = [s.strip() for s in (sources or []) if s.strip()]
    known = [k for k in (known or []) if isinstance(k.get("url"), str) and k["url"].startswith(("http://", "https://"))][:50]
    who = _who({k: v for k, v in (context or {}).items() if k in CONTEXT_KEYS})
    about = (about or "")[:600]
    # 검색은 원래 문장으로(주제어만 넣으면 덜 찾는다), 저장 키만 주제어로
    path = store_dir / as_of / f"{_key(_topic(query), sources) if pinned else _key(query, sources, who, about)}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    if pinned:  # "해외 교환학생"·"교환학생" — 한쪽 주제어가 다른 쪽에 다 들어 있으면 같은 분야로 본다
        want = set(_topic(query).split())
        for f in sorted((store_dir / as_of).glob("*.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            have = set(_topic(d.get("query", "")).split())
            if d.get("items") and sorted(d.get("sources") or []) == sorted(sources) and (want <= have or have <= want):
                return d
    if client is None:
        return {"query": query, "sources": sources, "as_of": as_of, "items": [], "note": "이 분야는 기준일에 미리 찾아 둔 공고가 없어서 웹 결과를 드릴 수 없어요. 관심 있는 공고의 본문을 붙여 넣어 주시면 같은 규칙으로 바로 따져 드릴게요."}
    found, seen = _web(client, query, as_of, sources, who, about)
    seen |= {k["url"] for k in known}  # 저장된 카드 링크는 예전에 실제로 본 것
    listed = found + ("\n\n이미 저장된 공고:\n" + "\n".join(f"- {str(k.get('title') or '')[:80]} | {k['url']}" for k in known) if known else "")
    raw = ask(client, f"{EXTRACT_SYSTEM}\n분야: {query}\n기준일: {as_of}", [{"role": "user", "content": listed}],
              effort="low", max_tokens=16000, schema=LIST_SCHEMA) if found else None
    if raw is None:  # 실패는 저장하지 않는다 — 다시 시도할 수 있게
        return {"query": query, "sources": sources, "as_of": as_of, "items": [], "note": "웹에서 찾지 못했어요. 잠시 뒤 다시 시도해 주세요"}
    snap = {"query": query, "sources": sources, "as_of": as_of, "items": _items(raw, query, as_of, seen, sources),
            "found_sources": _found_sources(raw, seen, sources)}
    if not snap["items"]:  # 빈 결과는 남기지 않는다 — 하루 종일 '없음'으로 굳지 않게
        return {**snap, "note": "지금 지원할 수 있는 공고를 찾지 못했어요"}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    return snap


def load_discovered(as_of: str, store_dir: Path = DISCOVER_DIR) -> list[dict]:
    """그날 찾아 둔 공고 전부 — 판정(check)이 id로 찾을 때 쓴다."""
    folder = store_dir / as_of
    if not folder.is_dir():
        return []
    return [p for f in sorted(folder.glob("*.json")) for p in json.loads(f.read_text(encoding="utf-8"))["items"]]
