"""판정 규칙. LLM 없이 같은 입력이면 항상 같은 결과를 낸다 (재실행 일관성).

각 규칙은 {"rule", "ok", "text"}를 낸다. ok: True 통과 / False 탈락 / None 정보 부족.
판정: 탈락이 하나라도 있으면 '불가', 아니면 정보 부족이 있으면 '확인 필요', 아니면 '가능'.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

BEFORE_BUSY_DAYS = 3  # 바쁜 기간 시작 며칠 전까지의 마감을 '직전 마감'으로 본다


def _verdict(reasons: list[dict]) -> dict:
    oks = [r["ok"] for r in reasons]
    verdict = "불가" if False in oks else "확인 필요" if None in oks else "가능"
    return {"verdict": verdict, "reasons": reasons}


def _r(rule: str, ok: bool | None, text: str) -> dict:
    return {"rule": rule, "ok": ok, "text": text}


def check_eligibility(profile: dict, posting: dict) -> dict:
    """지원서·공모전 자격 판정. posting['eligibility']에 있는 조건만 본다."""
    e = posting.get("eligibility") or {}
    out: list[dict] = []
    age = profile.get("age")

    if "min_age" in e or "max_age" in e:
        lo, hi = e.get("min_age"), e.get("max_age")
        rng = f"{lo}~{hi}세" if lo and hi else f"{lo}세 이상" if lo else f"{hi}세 이하"
        if age is None:
            out.append(_r("age", None, f"나이 조건 {rng} — 프로필에 나이가 없음"))
        else:
            ok = (lo is None or age >= lo) and (hi is None or age <= hi)
            out.append(_r("age", ok, f"나이 조건 {rng}, 내 나이 {age}세"))

    if e.get("students_only"):
        st = profile.get("student")
        if st is None:
            out.append(_r("student", None, "재학생만 참가 — 프로필에 재학 여부가 없음"))
        else:
            out.append(_r("student", st, "재학생만 참가, " + ("재학 중" if st else "재학생 아님")))

    if e.get("grades"):
        g = profile.get("grade")
        allowed = ", ".join(f"{x}학년" for x in e["grades"])
        if g is None:
            out.append(_r("grade", None, f"{allowed}만 — 프로필에 학년이 없음"))
        else:
            out.append(_r("grade", g in e["grades"], f"{allowed}만, 내 학년 {g}학년"))

    if e.get("majors"):
        m = profile.get("major")
        allowed = "·".join(e["majors"])
        if not m:
            out.append(_r("major", None, f"전공 {allowed} — 프로필에 전공이 없음"))
        else:
            out.append(_r("major", any(k in m for k in e["majors"]), f"전공 {allowed}, 내 전공 {m}"))

    if e.get("unemployed_only"):
        emp = profile.get("employed")
        if emp is None:
            out.append(_r("employed", None, "미취업자만 — 프로필에 취업 여부가 없음"))
        else:
            out.append(_r("employed", not emp, "미취업자만, " + ("재직 중이라 불가" if emp else "미취업")))

    if (levels := e.get("levels")) and (lv := profile.get("level")):  # 단계를 모르면 아래 원문 문장만 남긴다
        name = {"high": "고등학생", "univ": "대학생", "grad": "대학원생", "jobseeker": "졸업·취업 준비생", "worker": "직장인"}
        ok = lv in levels
        out.append(_r("level", ok, f"대상 {'·'.join(name.get(x, x) for x in levels)}, {name.get(lv, lv)}이라 {'가능' if ok else '불가'}"))

    if e.get("domestic_only") and profile.get("overseas"):  # 거주지를 모르면 아래 '직접 확인' 문장만 남긴다
        out.append(_r("residence", False, "국내 거주자만 참가, 해외 거주라 불가"))

    if e.get("open_to"):  # 원문에서 확인한 '누구나' 대상(예: 일반인 및 재학생)
        out.append(_r("target", True, f"참가 대상: {e['open_to']}"))
    elif not any(e.get(k) for k in ("min_age", "max_age", "students_only", "grades", "majors", "unemployed_only", "levels", "other")):
        # 대상 조건이 하나도 없으면 '누구나'가 아니라 데이터가 비어 있는 것 — 가능으로 단정하지 않는다
        out.append(_r("target", None, "참가 대상(나이·신분) 조건이 데이터에 없음 — 원문 확인"))

    if "team" in e:
        t, solo = e["team"], profile.get("solo")
        if t is None:
            out.append(_r("team", None, "팀 구성 조건이 공고에 없음 — 원문 확인"))
        elif t == "team_required":
            n = e.get("min_team")
            need = f"{n}인 이상 팀 필수" if n else "팀 필수"
            if solo is None:
                out.append(_r("team", None, f"{need} — 혼자 참가인지 프로필에 없음"))
            else:
                out.append(_r("team", not solo, need + (", 혼자 참가라 불가" if solo else "")))
        else:
            out.append(_r("team", True, "개인 참가 가능"))

    for cond in e.get("other") or []:  # 규칙으로 못 보는 조건은 사람이 확인
        out.append(_r("other", None, f"직접 확인: {cond}"))

    return _verdict(out)


def check_applicability(profile: dict, posting: dict) -> dict:
    """기술(도구·라이브러리) 적용 판정. posting['requirements']와 profile['env']를 비교."""
    q = posting.get("requirements") or {}
    env = profile.get("env") or {}
    out: list[dict] = []

    if q.get("os"):
        os_ = env.get("os")
        supported = ", ".join(q["os"])
        if not os_:
            out.append(_r("os", None, f"지원 OS {supported} — 내 OS가 프로필에 없음"))
        else:
            out.append(_r("os", os_ in q["os"], f"지원 OS {supported}, 내 OS {os_}"))

    if q.get("runtimes"):
        missing = [x for x in q["runtimes"] if x not in (env.get("runtimes") or [])]
        need = ", ".join(q["runtimes"])
        if missing:
            out.append(_r("runtime", None, f"필요 {need} — {', '.join(missing)} 설치 필요"))
        else:
            out.append(_r("runtime", True, f"필요 {need}, 이미 있음"))

    cost = q.get("cost")
    if cost is None:
        out.append(_r("cost", None, "비용 정보 없음 — 원문 확인"))
    elif cost == "paid" and env.get("free_only"):
        out.append(_r("cost", False, "유료 도구, 무료만 쓰기로 함"))
    else:
        out.append(_r("cost", True, {"free": "무료", "freemium": "무료 등급 있음", "paid": "유료"}.get(cost, cost)))

    lic = q.get("license")
    out.append(_r("license", None, "라이선스 정보 없음 — 원문 확인") if not lic else _r("license", True, f"라이선스 {lic}"))

    return _verdict(out)


# 이용자가 "없다·못 한다·안 쓴다"고 한 말 → 공고에서 찾을 말들. 목록에 없는 말은 그 말 그대로 찾는다.
CANNOT_ALIAS = {"claude-code": ("claude-code", "claude code"), "클로드코드": ("claude-code", "claude code"),
                "node": ("node",), "노드": ("node",), "python": ("python", "파이썬"), "파이썬": ("python", "파이썬"),
                "git": ("git",), "깃": ("git",), "mac": ("macos",), "맥": ("macos",), "macos": ("macos",),
                "windows": ("windows",), "윈도우": ("windows",), "linux": ("linux",), "리눅스": ("linux",),
                "영상": ("영상",), "video": ("영상",), "오프라인": ("오프라인",), "offline": ("오프라인",),
                "팀": ("팀 필수", "team_required"), "발표": ("발표회", "최종 발표")}


def check_cannot(profile: dict, posting: dict) -> list[dict]:
    """profile['cannot'](없다·못 한다고 한 것)이 공고가 요구하는 것과 겹치면 탈락 근거를 낸다.
    보는 곳: 기술의 실행 조건(OS·런타임), 공고 요약·제목, 참석해야 하는 일정, 자격 문구, 팀 필수 여부."""
    said = [str(x).strip() for x in [*(profile.get("cannot") or []), *((profile.get("env") or {}).get("missing") or [])] if str(x).strip()]
    if not said:
        return []
    q, e = posting.get("requirements") or {}, posting.get("eligibility") or {}
    need = [*(x.lower() for x in q.get("runtimes") or [])]
    if q.get("os") and len(q["os"]) == 1:  # 한 OS에서만 되는 것만 — 여러 OS 지원이면 '맥 없음'은 상관없다
        need.append(q["os"][0].lower())
    text = " ".join([posting.get("title") or "", posting.get("summary") or "", *(e.get("other") or []),
                     *(ev["name"] for ev in posting.get("events") or [] if ev.get("attend"))]).lower()
    if e.get("team") == "team_required":
        text += " team_required 팀 필수"
    out = []
    for w in dict.fromkeys(said):
        key = w.lower().replace(" ", "")
        words = CANNOT_ALIAS.get(key) or CANNOT_ALIAS.get(w.lower()) or (w.lower(),)
        if any(x in need for x in words) or any(x in text for x in words):
            out.append(_r("cannot", False, f"{w} 필요 — 없다·못 한다고 함"))
    return out


def _day(s: str) -> date:
    return datetime.fromisoformat(s).date() if "T" in s else date.fromisoformat(s)


def check_conflicts(profile: dict, postings: list[dict], as_of: str) -> list[dict]:
    """마감·필수 참석 일정이 지났거나 바쁜 기간과 겹치는지. 공고 순서대로 경고를 낸다."""
    today = _day(as_of)
    busy = [(b["name"], _day(b["start"]), _day(b["end"])) for b in profile.get("busy") or []]
    out: list[dict] = []

    def warn(p: dict, kind: str, text: str) -> None:
        out.append({"id": p["id"], "kind": kind, "text": f"{p.get('title', p['id'])}: {text}"})

    for p in postings:
        dl = _day(p["deadline"]) if p.get("deadline") else None
        if dl and dl < today:
            warn(p, "deadline_passed", f"마감 {dl:%m/%d} 지남")
            continue
        for name, start, end in busy:
            if dl and start <= dl <= end:
                warn(p, "deadline_in_busy", f"마감 {dl:%m/%d}이 {name}({start:%m/%d}~{end:%m/%d}) 중")
            elif dl and start - timedelta(days=BEFORE_BUSY_DAYS) <= dl < start:
                warn(p, "deadline_before_busy", f"마감 {dl:%m/%d}이 {name} 시작 직전")
            for ev in p.get("events") or []:
                d = _day(ev["date"])
                if ev.get("attend") and start <= d <= end:
                    warn(p, "event_in_busy", f"{ev['name']}({d:%m/%d}, 참석 필수)이 {name} 중")
    return out


# --- 막힘 → 점수 → 묶음 (같은 입력이면 같은 숫자) ---
PREP_DEFAULT = {"contest": 14, "job": 2}  # 공고에 prep이 없을 때 필요 준비일
GROUPS = ("높음", "보통", "낮음", "안 돼요")  # 가능성 묶음 + 확실히 안 되는 것


def free_days(profile: dict, deadline: str, as_of: str) -> int:
    """기준일~마감일(둘 다 포함) 중 바쁜 기간이 아닌 날 수."""
    today, dl = _day(as_of), _day(deadline)
    busy = [(_day(b["start"]), _day(b["end"])) for b in profile.get("busy") or [] if b.get("start") and b.get("end")]
    return sum(not any(s <= today + timedelta(d) <= e for s, e in busy) for d in range((dl - today).days + 1))


def score(profile: dict, posting: dict, judged: dict, conflicts: list[dict], as_of: str) -> dict:
    """1단계 막힘(자격 불가·마감이나 필수 일정이 바쁜 기간 중·준비할 날 0일) → 안 돼요.
    2단계 점수 100 = 여유 50 × min(1, 남은 준비일 ÷ 필요 준비일) + 확실성 (50 − 확인할 조건 수 × 25).
    80 이상 높음, 50~79 보통, 50 미만 낮음 — 확인할 게 하나라도 있으면 높음이 될 수 없다."""
    prep = posting.get("prep") or {}
    need = prep.get("days") or PREP_DEFAULT.get(posting.get("category"), 0)
    free = free_days(profile, posting["deadline"], as_of) if posting.get("deadline") else None
    out = {"need_days": need or None, "prep_kind": prep.get("kind") or ("기본값" if need else None), "free_days": free}

    block = next((r["text"] for r in judged["reasons"] if r["ok"] is False), None)
    block = block or next((c["text"].split(": ", 1)[-1] for c in conflicts if c["kind"] in ("deadline_in_busy", "event_in_busy")), None)
    if block is None and free == 0:
        block = "마감까지 바쁜 기간을 빼면 준비할 날이 0일"
    if block:
        return {**out, "blocked": block, "score": None, "group": GROUPS[3]}

    room = 50 if free is None or not need else round(50 * min(1, free / need))
    sure = max(0, 50 - 25 * sum(r["ok"] is None for r in judged["reasons"]))
    total = room + sure
    return {**out, "blocked": None, "score": total, "score_parts": {"여유": room, "확실성": sure},
            "group": GROUPS[0] if total >= 80 else GROUPS[1] if total >= 50 else GROUPS[2]}
