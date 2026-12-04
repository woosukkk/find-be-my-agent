"""배포용 HTTP 앱: MCP(/mcp) + 웹앱 API(/api/*) + 웹앱 화면(find-web/dist)을 주소 하나로 낸다.

같은 출처라 웹앱이 /api를 CORS 없이 부른다. 실행: python -m find.server --http
환경변수: HOST(기본 127.0.0.1), PORT(기본 8000), FIND_ALLOWED_HOSTS(공개 도메인, 쉼표로 — 없으면 localhost만 받음)
"""
from __future__ import annotations

import mimetypes
import os
import threading
from pathlib import Path

from mcp.server.transport_security import TransportSecuritySettings
from starlette.staticfiles import StaticFiles

from find.server import mcp

WEB_DIST = Path(__file__).resolve().parents[2] / "find-web" / "dist"


def http_options() -> tuple[str, int, TransportSecuritySettings | None]:
    hosts = [h.strip() for h in os.environ.get("FIND_ALLOWED_HOSTS", "").split(",") if h.strip()]
    security = None
    if hosts == ["*"]:  # 빌더 컨테이너처럼 바깥 주소를 미리 모를 때 — 호스트 검사를 끈다(인증은 각 도구·API가 따로)
        security = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    elif hosts:  # 공개 도메인으로 배포할 때만 — 기본은 MCP 서버의 localhost 보호 그대로
        origins = [f"https://{h.split(':')[0]}" for h in hosts] + [f"http://{h.split(':')[0]}" for h in hosts]
        security = TransportSecuritySettings(allowed_hosts=hosts, allowed_origins=origins)
    return os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8000")), security


def build_app(web_dist: Path = WEB_DIST):
    _, _, security = http_options()
    app = mcp.streamable_http_app(transport_security=security)
    # Windows는 .js 종류를 레지스트리에서 읽어 text/plain이 될 수 있다 — 그러면 브라우저가 앱 스크립트를 안 돌려 빈 화면
    mimetypes.add_type("text/javascript", ".js")
    if Path(web_dist).is_dir():  # 라우트(/mcp, /api) 뒤에 붙여 화면은 나머지 경로만 받는다
        app.mount("/", StaticFiles(directory=web_dist, html=True), name="web")
    return app


def warm_up() -> None:
    """Claude 구조화 출력은 스키마마다 첫 호출이 느리다(~45초). 서버가 켜질 때 백그라운드에서 한 번씩 불러 둔다."""
    from find.category import draft_category
    from find.classify import classify
    from find.llm import default_client
    from find.profile import extract_profile
    from find.refine import refine

    client = default_client()
    if client is None:
        return

    def run():
        for call in (lambda: classify("인턴 찾아 줘", client),
                     lambda: extract_profile("23살이야", "2026-12-10", client),
                     lambda: draft_category("장학금 관심 있어", client),
                     lambda: refine("[준비] 피니드 서버 예열용 공고\n마감 2026.12.31", "2026-12-10", client)):
            call()

    threading.Thread(target=run, daemon=True, name="claude-warm-up").start()


def serve() -> None:
    import uvicorn

    from find.auto import start_schedule

    host, port, _ = http_options()
    warm_up()
    if start_schedule():  # AUTO_COLLECT=1이면 매일 정해진 시각에 관심 분야를 찾아 둔다
        print("[auto] 매일 자동 수집 켜짐", flush=True)
    uvicorn.run(build_app(), host=host, port=port)
