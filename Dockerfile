# 피니드 MCP 서버 — Be My Agent 빌더 배포용. /mcp(Streamable HTTP)를 8000번에서 연다.
# 비밀값(ANTHROPIC_API_KEY, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, FIND_TOKEN)은 이미지에 넣지 않고 빌더의 시크릿으로 준다.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.10.9 /uv /bin/uv
WORKDIR /app
COPY find-mcp/pyproject.toml find-mcp/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY find-mcp/find ./find
COPY find-mcp/data ./data
# 바깥 주소를 미리 모르니 호스트 검사는 끄고(*), 심사 기간에도 데모 기준일을 고정한다
ENV HOST=0.0.0.0 PORT=8000 FIND_ALLOWED_HOSTS=* FIND_AS_OF=2026-12-10 PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["/app/.venv/bin/python", "-m", "find.server", "--http"]
