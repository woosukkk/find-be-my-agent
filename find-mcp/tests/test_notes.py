"""대화 정리: 대화를 요약해 주제별 텍스트 파일로. 이름은 규칙대로, 서버는 저장하지 않는다."""
import json
from types import SimpleNamespace as NS

from starlette.testclient import TestClient

from find import server
from find.notes import FILE_MAX, clean_name, organize

AS_OF = "2026-12-10"
CHAT = [{"role": "user", "content": "나 세종대 3학년이고 교환학생은 유럽 쪽이 좋아"},
        {"role": "assistant", "content": "세종대 기준으로 유럽 교환학생을 찾아볼게요."}]


class FakeClaude:
    def __init__(self, payload):
        self.payload, self.calls = payload, []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        return NS(content=[NS(type="text", text=json.dumps(self.payload, ensure_ascii=False))], stop_reason="end_turn")


def test_names_follow_the_rule():
    assert clean_name("관심 교환학생") == "관심-교환학생.md"
    assert clean_name("../x") == "x.md" and clean_name("") is None and clean_name("가" * 41) is None


def test_organizes_conversation_into_named_files():
    payload = {"summary": "학교와 교환학생 선호를 정리했어요",
               "files": [{"name": "나", "about": "기본 정보", "text": "- 세종대 3학년"},
                         {"name": "관심 교환학생", "about": "교환학생 조건", "text": "- 유럽 선호"},
                         {"name": "///", "about": "x", "text": "- 이름이 이상함"},
                         {"name": "긴파일", "about": "x", "text": "x" * (FILE_MAX + 1)}]}
    fake = FakeClaude(payload)
    out = organize(CHAT, [{"name": "나.md", "about": "기본", "text": "- 혼자 준비"}], AS_OF, fake)
    assert [f["name"] for f in out["files"]] == ["나.md", "관심-교환학생.md"]  # 규칙에 안 맞는 이름·너무 긴 파일은 뺀다
    assert out["summary"] == "학교와 교환학생 선호를 정리했어요"
    prompt = fake.calls[0]["messages"][0]["content"]
    assert "# 나.md\n> 기본\n- 혼자 준비" in prompt  # 지금 파일을 보고 고친다
    assert "사용자: 나 세종대 3학년" in prompt and "피니드: 세종대 기준으로" in prompt
    assert organize(CHAT, [], AS_OF, None) is None and organize([], [], AS_OF, fake) is None


def test_organize_api_validates_and_falls_back(monkeypatch):
    monkeypatch.setattr(server, "default_client", lambda: None)
    with TestClient(server.mcp.streamable_http_app(), base_url="http://127.0.0.1:8000") as c:
        ok = c.post("/api/organize", json={"messages": CHAT, "files": [], "as_of": AS_OF})
        bad = c.post("/api/organize", json={"messages": [], "as_of": AS_OF})
    assert ok.json() == {"fallback": True}
    assert bad.status_code == 400
