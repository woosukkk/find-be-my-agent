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

    if not any(e.get(k) for k in ("min_age", "max_age", "students_only", "grades", "majors", "unemployed_only", "other")):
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
