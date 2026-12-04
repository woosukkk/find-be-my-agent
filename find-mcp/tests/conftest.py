import pytest

from find import server


@pytest.fixture(autouse=True)
def _signed_in(monkeypatch):
    """API 테스트는 로그인한 사용자로 부른다. 로그인 확인 자체는 test_login.py에서 본다."""
    monkeypatch.setattr(server, "signed_in", lambda authorization: True)
