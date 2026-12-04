"""배포용 앱: 환경변수로 호스트·포트·허용 호스트를 정하고, 웹앱 빌드가 있으면 같은 주소에서 함께 내준다."""
from starlette.testclient import TestClient

from find.app import build_app, http_options


def test_defaults_are_local(monkeypatch):
    for k in ("HOST", "PORT", "FIND_ALLOWED_HOSTS"):
        monkeypatch.delenv(k, raising=False)
    host, port, security = http_options()
    assert (host, port, security) == ("127.0.0.1", 8000, None)


def test_env_sets_public_host_and_allowed_hosts(monkeypatch):
    monkeypatch.setenv("HOST", "0.0.0.0")
    monkeypatch.setenv("PORT", "9000")
    monkeypatch.setenv("FIND_ALLOWED_HOSTS", "find.example.com, localhost:*")
    host, port, security = http_options()
    assert (host, port) == ("0.0.0.0", 9000)
    assert security.allowed_hosts == ["find.example.com", "localhost:*"]
    assert "https://find.example.com" in security.allowed_origins


def test_serves_web_build_and_keeps_api(tmp_path, monkeypatch):
    monkeypatch.delenv("FIND_ALLOWED_HOSTS", raising=False)
    (tmp_path / "index.html").write_text("<title>피니드</title>", encoding="utf-8")
    (tmp_path / "app.js").write_text("export {}", encoding="utf-8")
    with TestClient(build_app(web_dist=tmp_path), base_url="http://127.0.0.1:8000") as c:
        assert "피니드" in c.get("/").text
        assert "javascript" in c.get("/app.js").headers["content-type"]  # text/plain이면 화면이 빈다(Windows)
        assert c.get("/api/search", params={"as_of": "2026-12-10", "category": "tech"}).status_code == 200


def test_without_web_build_api_still_works(tmp_path):
    with TestClient(build_app(web_dist=tmp_path / "missing"), base_url="http://127.0.0.1:8000") as c:
        assert c.get("/api/search", params={"as_of": "2026-12-10"}).status_code == 200


def test_star_allows_any_host(monkeypatch):
    monkeypatch.setenv("FIND_ALLOWED_HOSTS", "*")
    _, _, security = http_options()
    assert security.enable_dns_rebinding_protection is False
