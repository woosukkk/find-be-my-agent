"""서버용 .env 읽기: 주석·따옴표를 처리하고, 이미 있는 환경변수는 덮지 않는다."""
import os

from find.dotenv import load_dotenv


def test_reads_keys_skips_comments_and_keeps_existing(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text('# 주석\nA_KEY=sk-123\nB_KEY="quoted value"\n\nEXISTING=from-file\nBROKEN LINE\n', encoding="utf-8")
    monkeypatch.delenv("A_KEY", raising=False)
    monkeypatch.delenv("B_KEY", raising=False)
    monkeypatch.setenv("EXISTING", "from-env")
    load_dotenv(f)
    assert os.environ["A_KEY"] == "sk-123"
    assert os.environ["B_KEY"] == "quoted value"
    assert os.environ["EXISTING"] == "from-env"


def test_missing_file_is_fine(tmp_path):
    load_dotenv(tmp_path / "none.env")
