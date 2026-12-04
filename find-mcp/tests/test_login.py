"""웹앱 API는 Supabase에 로그인한 사용자만 부를 수 있다(주소만 알면 Claude 키를 쓰는 걸 막는다)."""
import urllib.error
from types import SimpleNamespace as NS

from starlette.testclient import TestClient

from find import account, server


def _client():
    return TestClient(server.mcp.streamable_http_app(), base_url="http://127.0.0.1:8000")


def test_api_refuses_without_login_but_auto_status_is_open(monkeypatch):
    monkeypatch.setattr(server, "signed_in", account.signed_in)  # conftest의 '로그인함'을 풀고 진짜 확인으로
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    with _client() as c:
        no = c.post("/api/agent", json={"messages": [{"role": "user", "content": "안녕"}], "context": {}, "as_of": "2026-12-10"})
        ics = c.post("/api/ics", json={"items": [], "as_of": "2026-12-10"})
        auto = c.get("/api/auto")
    assert no.status_code == 401 and "로그인" in no.json()["error"]
    assert ics.status_code == 401
    assert auto.status_code == 200  # 켜짐 여부만 알려 주는 건 열어 둔다


def test_token_is_checked_with_supabase_and_remembered(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "server-key")
    monkeypatch.setattr(account, "_SEEN", {})
    asked = []

    class Ok:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout):
        asked.append((req.full_url, req.get_header("Authorization")))
        if req.get_header("Authorization") == "Bearer good":
            return Ok()
        raise urllib.error.HTTPError(req.full_url, 401, "bad", None, None)

    monkeypatch.setattr(account.urllib.request, "urlopen", fake_urlopen)
    assert account.signed_in("Bearer good") and account.signed_in("Bearer good")
    assert asked == [("https://x.supabase.co/auth/v1/user", "Bearer good")]  # 두 번째는 기억한 걸로
    assert not account.signed_in("Bearer fake")
    assert not account.signed_in("good")  # Bearer가 아니면 묻지도 않는다
    assert len(asked) == 2
