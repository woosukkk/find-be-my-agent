"""세션 도우미: 진행하기로 한 카드 하나에 대해 체크리스트·아이디어·자유 대화로 돕는다.

Claude가 있으면 Claude로, 없거나 실패·거절이면 규칙 체크리스트로 답한다.
"""
from __future__ import annotations

from find.llm import ask

KINDS = ("checklist", "ideas", "chat")

_ROLE = {
    "contest": "공모전·해커톤",
    "job": "인턴·채용 지원",
    "tech": "개발 도구·라이브러리 적용",
}
_IDEAS = {
    "contest": "이 대회에 낼 아이디어를 정확히 5개 제안한다: 기존 서비스·사례를 더 편하게 바꾸는 개선형 1개(참고한 사례를 밝힘), "
               "생성형 AI라서 가능한 참신형 2개, 그 밖 2개. 안마다 분류, 한 줄 컨셉, 쓸 데이터·API, MVP 범위, 1인 예상 소요 시간, 심사에서 유리한 점을 쓴다. "
               "마지막에 추천 안과 이유를 한 줄로.",
    "job": "지원서 작성 방향을 A·B 두 가지로 제안한다(각각 강조할 경험, 문항별 핵심 메시지, 피할 점). 마지막에 추천과 이유를 한 줄로.",
    "tech": "이 도구를 적용하는 방법을 3가지 제안한다(각각 어디에 쓰는지, 설치·조건, 기대 효과, 위험). 마지막에 추천과 이유를 한 줄로.",
}


def checklist(card: dict) -> list[str]:
    """카드의 판정 결과로 만든 할 일 목록. 같은 카드면 늘 같다."""
    dl = card.get('deadline_label') or card.get('deadline_text') or '표기 없음 — 원문 확인'
    out = [f"마감: {dl}" + (f" ({card['d_day']})" if card.get('d_day') else "")]
    if card.get("free_days") is not None and card.get("need_days"):  # recommend가 계산해 준 준비일
        kind = f" — {card['prep_kind']}" if card.get("prep_kind") else ""
        out.append(f"준비: 바쁜 기간을 빼고 준비할 수 있는 날 {card['free_days']}일, 필요 {card['need_days']}일{kind}")
    out += [f"일정: {c['text']}" for c in card.get("conflicts") or []]
    reasons = card.get("reasons") or []
    out += [f"주의: {r['text']}" for r in reasons if r.get("ok") is False]
    out += [f"확인: {r['text'].removeprefix('직접 확인: ')}" for r in reasons if r.get("ok") is None]
    if card.get("url"):
        out.append(f"원문 확인: {card['url']}")
    return out


def _card_text(card: dict) -> str:
    lines = [f"제목: {card.get('title')}", f"요약: {card.get('summary') or ''}", *checklist(card)]
    return "\n".join(lines)


def _rules(card: dict, kind: str) -> dict:
    items = "\n".join(f"- {x}" for x in checklist(card))
    if kind == "checklist":
        return {"text": f"할 일 체크리스트\n{items}", "source": "rules"}
    # 서버가 모델을 부르지 않을 때(빌더 배포): 사실만 주고, 문장은 부른 쪽(에이전트의 플랫폼 모델)이 쓴다.
    task = _IDEAS.get(card.get("category"), _IDEAS["contest"]) if kind == "ideas" else "사용자의 말에 답한다."
    return {"text": f"이 항목에서 챙길 것\n{items}", "source": "rules", "facts": _card_text(card),
            "write": task + " facts에 있는 사실(날짜·조건·링크)만 근거로 쓰고, 없는 것은 원문 확인이 필요하다고 쓴다."}


def _me_text(me: dict | None) -> str:
    """앱이 그때만 보내는 나의 제약·기준(저장하지 않는다) → 지침에 붙일 글."""
    me = me or {}
    busy = [f"{b.get('name') or '바쁨'} {b.get('start')}~{b.get('end')}" for b in me.get("busy") or [] if isinstance(b, dict) and b.get("start")]
    facts = [f"{f.get('label')}: {f.get('value')}" for f in me.get("facts") or [] if isinstance(f, dict) and f.get("value")]
    parts = [("바쁜 기간", ", ".join(busy)), ("나에 대해", " / ".join(facts)),
             ("기억해 둔 것(나.md)", str(me.get("notes") or "")[:1500]), ("이 관심 분야의 기준", str(me.get("criteria") or "")[:600])]
    return "\n".join(f"[{k}]\n{v}" for k, v in parts if v.strip())


def assist(card: dict, kind: str, message: str = "", history=(), client=None, me: dict | None = None, today: str = "") -> dict:
    if kind not in KINDS:
        raise ValueError(f"kind는 {', '.join(KINDS)} 중 하나")
    if client is None:
        return _rules(card, kind)
    role = _ROLE.get(card.get("category"), "관심 분야")
    mine = _me_text(me) + (f"\n[오늘]\n{today} — 이 날짜보다 앞선 날에는 할 일을 넣지 않는다" if today else "")
    system = (
        f"너는 '피니드'의 {role} 도우미다. 사용자는 아래 항목을 진행하기로 했다(학생이라고 가정하지 않는다). "
        "판정 결과(가능·확인 필요·불가)와 일정 경고는 이미 규칙으로 계산된 사실이니 바꾸지 말고 그대로 근거로 쓴다. "
        "사용자의 제약(바쁜 기간·쓸 수 있는 시간 등)과 관심 분야 기준이 있으면 반드시 맞춘다. "
        "모르는 것은 추측하지 말고 원문 확인이 필요하다고 말한다. 한국어로, 간결하게 답한다.\n\n"
        f"[항목]\n{_card_text(card)}" + (f"\n\n{mine}" if mine else "")
    )
    if kind == "ideas":
        system += "\n\n[할 일]\n" + _IDEAS.get(card.get("category"), _IDEAS["contest"])
        messages = [{"role": "user", "content": "제안해 줘"}]
    elif kind == "checklist":
        system += ("\n\n[할 일]\n이 항목을 마감까지 끝내기 위한 체크리스트를 날짜순으로 만든다. 위 체크리스트 항목은 모두 포함한다. "
                   "바쁜 기간에는 할 일을 넣지 말고 그 앞뒤로 옮기며, 옮긴 경우 이유를 한 줄로 적는다. 바쁜 기간 때문에 마감 전에 끝내기 어려우면 그렇다고 먼저 말한다.")
        messages = [{"role": "user", "content": "체크리스트 만들어 줘"}]
    else:
        messages = [*({"role": m["role"], "content": m["content"]} for m in history), {"role": "user", "content": message}]
    text = ask(client, system, messages, effort="medium", max_tokens=8000)
    return {"text": text, "source": "llm"} if text else _rules(card, kind)
