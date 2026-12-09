# 피니드 MCP 서버 — Be My Agent 빌더 배포용. /mcp(Streamable HTTP)를 8000번에서 연다.
# 비밀값은 이미지에 넣지 않고, 빌더 시크릿도 두지 않는다. /mcp는 인증이 없어서 SUPABASE_*·FIND_TOKEN을 넣으면
# 주소를 아는 누구나 my_cards·decide로 개인 카드를 읽고 바꿀 수 있다.
# FIND_OFFLINE=1: 외부 모델(api.anthropic.com)을 부르지 않는다(빌더 검수 요건). 모델이 필요한 답은 이미지에 넣은 저장본
# (data/discover·data/memo)으로, 그 밖은 규칙 코드로 답한다.
# 설치는 build 단계에서만 uv로 하고, 최종 이미지에는 .venv만 옮긴다(uv 바이너리 안 zip 라이브러리 CVE가 취약점 검사에 걸림)
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.10.9 /uv /bin/uv
WORKDIR /app
COPY find-mcp/pyproject.toml find-mcp/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM python:3.12-slim
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY find-mcp/find ./find
COPY find-mcp/data ./data
# 바깥 주소를 미리 모르니 호스트 검사는 끄고(*), 심사 기간에도 데모 기준일을 고정한다
ENV HOST=0.0.0.0 PORT=8000 FIND_ALLOWED_HOSTS=* FIND_AS_OF=2026-12-15 FIND_OFFLINE=1 PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["/app/.venv/bin/python", "-m", "find.server", "--http"]
