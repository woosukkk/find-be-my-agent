"""Claude 호출 한 곳. 실패·거절·잘림이면 None을 돌려주고, 부르는 쪽이 규칙으로 대신한다."""
from __future__ import annotations

import os

MODEL = "claude-opus-5-5"


def default_client():
    """자격 증명이 환경에 있을 때만 Claude 클라이언트를 만든다. 없으면 None(규칙으로 동작).
    FIND_OFFLINE이 있으면(빌더 배포) 키가 있어도 만들지 않는다 — 이용자 입력을 플랫폼 밖 모델로 보내지 않는다."""
    if os.environ.get("FIND_OFFLINE"):
        return None
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        return None
    import anthropic
    return anthropic.Anthropic()


def ask(client, system: str, messages: list[dict], effort: str = "low", max_tokens: int = 2048, schema: dict | None = None) -> str | None:
    output = {"effort": effort}
    if schema:
        output["format"] = {"type": "json_schema", "schema": schema}
    try:
        r = client.beta.messages.create(
            model=MODEL,
            max_tokens=max_tokens,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",  # 안전 분류기가 거절하면 서버가 다른 모델로 다시 돌린다
            system=system,
            messages=messages,
            output_config=output,
        )
    except Exception:  # 키 없음·네트워크·요청 오류 — 화면은 멈추지 않고 규칙으로 답한다
        return None
    if r.stop_reason in ("refusal", "max_tokens"):
        return None
    return next((b.text for b in r.content if b.type == "text"), None)
