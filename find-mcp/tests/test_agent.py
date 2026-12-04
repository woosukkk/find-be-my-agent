"""메인 대화 에이전트: Claude가 도구를 고르고, 바꾸는 일은 제안(actions)으로만 돌려준다."""
import json
from types import SimpleNamespace as NS

from starlette.testclient import TestClient

from find import server
from find.agent import TOOLS, run_agent

AS_OF = "2026-12-10"
ME = {"age": 23, "student": True, "grade": 3, "major": "소프트웨어학과", "solo": True, "busy": []}
JOB = "counterpoint-backend-data-intern"


def use(name, args, id_="t1"):
    return NS(type="tool_use", id=id_, name=name, input=args)


def text(t):
    return NS(type="text", text=t)


class FakeClaude:
    """정해 둔 응답을 차례로 돌려주고, 받은 요청을 기록한다."""

    def __init__(self, *turns):
        self.turns, self.calls = list(turns), []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kw):
        self.calls.append(json.loads(json.dumps(kw, default=lambda o: o.__dict__)))
        content = self.turns.pop(0)
        stop = "tool_use" if any(b.type == "tool_use" for b in content) else "end_turn"
        return NS(content=content, stop_reason=stop)


def test_searches_judges_and_proposes_without_changing_anything():
    fake = FakeClaude(
        [use("search_catalog", {"category": "job", "query": None})],
        [use("judge", {"ids": [JOB]})],
        [use("propose_save", {"ids": [JOB], "folder": None}, "t3"),
         use("write_file", {"name": "관심 인턴", "about": "인턴 관심사", "text": "- 백엔드 인턴 관심", "mode": "append"}, "t4")],
        [text("카운터포인트 인턴은 확인 필요예요. 확인을 누르면 데스크에 넣을게요.")],
    )
    out = run_agent([{"role": "user", "content": "인턴 뭐 있어? 되는 거면 넣어 줘"}], {"profile": ME}, AS_OF, fake)
    assert out["reply"].startswith("카운터포인트")
    assert out["actions"] == [{"type": "save_cards", "ids": [JOB], "folder": None}]  # 실행이 아니라 제안
    assert out["files"] == [{"name": "관심-인턴.md", "about": "인턴 관심사", "text": "- 백엔드 인턴 관심"}]  # 이름은 규칙대로
    judged = next(i for i in out["items"] if i["id"] == JOB)
    assert judged["verdict"] == server.check(ME, [JOB], AS_OF)[0]["verdict"]  # 판정은 규칙 판정 그대로
    sent = fake.calls[2]["messages"][-1]["content"][0]
    assert sent["tool_use_id"] == "t1"  # 도구 결과가 Claude에게 돌아갔다


def test_morning_time_change_is_a_checked_proposal():
    fake = FakeClaude([use("propose_morning_time", {"time": "7시"}), use("propose_morning_time", {"time": "07:00"}, "t2")],
                      [text("확인 누르면 7시로 바꿀게요.")])
    out = run_agent([{"role": "user", "content": "아침 보고 7시에 해 줘"}], {"profile": ME}, AS_OF, fake)
    assert out["actions"] == [{"type": "set_morning", "time": "07:00"}]  # 형식이 틀린 '7시'는 거절, 바른 것만 제안
    assert "HH:MM" in fake.calls[1]["messages"][-1]["content"][0]["content"]


def test_morning_report_sees_report_time_and_new_cards():
    fake = FakeClaude([text("좋은 아침이에요!")])
    ctx = {"profile": ME, "morning": "08:30", "fresh": [{"title": "부산국제단편영화제 출품", "category": "영화", "deadline_text": "1/11", "verdict": "가능"}]}
    run_agent([{"role": "user", "content": "[아침 보고] 처음"}], ctx, AS_OF, fake)
    live = fake.calls[0]["system"][-1]["text"]
    assert "[아침 보고] 매일 08:30" in live
    assert "[새로 찾은 카드] - 부산국제단편영화제 출품 · 분야 영화 · 마감 1/11 · 가능" in live


def test_knows_me_and_keeps_conversation():
    fake = FakeClaude([text("세종대 기준으로 찾아볼게요.")])
    ctx = {"profile": {"school": "세종대", **ME},
           "files": [{"name": "나.md", "about": "기본", "text": "- 혼자 준비"},
                     {"name": "관심-교환학생.md", "about": "교환학생 조건", "text": "- 유럽 선호"}],
           "interests": [{"key": "교환학생", "label": "교환학생", "sources": ["https://a.example.ac.kr"]}],
           "cards": [{"item_id": "x1", "title": "어떤 공모전", "deadline_text": "12/11", "verdict": "가능", "decision": "진행"}]}
    history = [{"role": "user", "content": "교환학생 찾아 줘"}, {"role": "assistant", "content": "학교가 어디예요?"},
               {"role": "user", "content": "아니 세종대"}]
    run_agent(history, ctx, AS_OF, fake)
    req = fake.calls[0]
    about, live = req["system"][1]["text"], req["system"][2]["text"]
    assert "세종대" in about and "[나.md]\n- 혼자 준비" in about  # 나.md는 본문까지
    assert "[너의 이름] 피니" in about  # 이름을 안 지었으면 기본 이름
    assert "- 관심-교환학생.md — 교환학생 조건 (7자)" in about and "유럽 선호" not in about  # 다른 파일은 목록만
    assert "교환학생(key=교환학생, 출처 1개)" in live and "[x1] 어떤 공모전" in live
    assert [m["content"] for m in req["messages"]] == ["교환학생 찾아 줘", "학교가 어디예요?", "아니 세종대"]  # 대화가 이어진다
    # 고정 지침과 '나에 대한 것'은 캐시, 자주 바뀌는 카드 목록은 캐시 밖
    assert [b.get("cache_control") for b in req["system"]] == [{"type": "ephemeral"}, {"type": "ephemeral"}, None]


def test_profile_proposal_keeps_only_mentioned_fields():
    empty = {k: None for k in ("age", "student", "school", "grade", "major", "solo")}
    args = {**empty, "school": "세종대", "grade": 2, "busy": [], "env": {"os": None, "runtimes": [], "free_only": None}}
    fake = FakeClaude([use("propose_profile", args)], [text("확인을 누르면 저장할게요.")])
    out = run_agent([{"role": "user", "content": "나 세종대 2학년이야"}], {}, AS_OF, fake)
    assert out["actions"] == [{"type": "update_profile", "changes": {"school": "세종대", "grade": 2}}]


def test_judge_without_profile_asks_first_and_failures_fall_back():
    fake = FakeClaude([use("judge", {"ids": [JOB]})], [text("나이와 학년을 알려 주세요.")])
    out = run_agent([{"role": "user", "content": "이거 판정해 줘"}], {}, AS_OF, fake)
    assert "프로필이 없어" in fake.calls[1]["messages"][-1]["content"][0]["content"] and out["items"] == []
    assert run_agent([{"role": "user", "content": "안녕"}], {}, AS_OF, None) is None  # 키 없음 → 앱이 규칙 대화로
    broken = NS(beta=NS(messages=NS(create=lambda **kw: (_ for _ in ()).throw(RuntimeError("network")))))
    assert run_agent([{"role": "user", "content": "안녕"}], {}, AS_OF, broken) is None


def test_tools_are_strict_and_api_falls_back_without_key(monkeypatch):
    assert all(t["strict"] and t["input_schema"]["additionalProperties"] is False for t in TOOLS)
    monkeypatch.setattr(server, "default_client", lambda: None)
    with TestClient(server.mcp.streamable_http_app(), base_url="http://127.0.0.1:8000") as c:
        ok = c.post("/api/agent", json={"messages": [{"role": "user", "content": "안녕"}], "context": {}, "as_of": AS_OF})
        bad = c.post("/api/agent", json={"messages": [{"role": "system", "content": "x"}], "as_of": AS_OF})
    assert ok.json() == {"fallback": True}
    assert bad.status_code == 400


def test_reads_a_file_only_when_needed():
    files = [{"name": "관심-교환학생.md", "about": "교환학생 조건", "text": "- 유럽 선호\n- 토익 850"}]
    fake = FakeClaude([use("read_file", {"name": "관심 교환학생"})], [use("read_file", {"name": "없는파일"}, "t2")], [text("유럽 위주로 볼게요.")])
    out = run_agent([{"role": "user", "content": "교환학생 조건 기억나?"}], {"files": files}, AS_OF, fake)
    first = fake.calls[1]["messages"][-1]["content"][0]["content"]
    assert "토익 850" in first  # 이름 규칙대로 찾아 본문을 돌려줬다
    assert "파일이 없어요" in fake.calls[2]["messages"][-1]["content"][0]["content"]
    assert out["files"] == [] and "관심-교환학생.md 읽기" in out["steps"]


def test_interest_limit_is_five():
    five = [{"key": f"k{i}", "label": f"분야{i}", "sources": []} for i in range(5)]
    fake = FakeClaude([use("propose_interest", {"label": "어학연수", "what": "x", "why": "y", "conditions": "", "exclude": ""})], [text("하나를 지워야 해요.")])
    out = run_agent([{"role": "user", "content": "어학연수도 관심 있어"}], {"interests": five}, AS_OF, fake)
    assert out["actions"] == [] and "최대" in fake.calls[1]["messages"][-1]["content"][0]["content"]
    assert "[관심 분야 5/5]" in fake.calls[0]["system"][2]["text"]
    again = FakeClaude([use("propose_interest", {"label": "분야1", "what": "x", "why": "y", "conditions": "", "exclude": ""})], [text("이미 있어요.")])
    assert run_agent([{"role": "user", "content": "분야1"}], {"interests": five}, AS_OF, again)["actions"][0]["label"] == "분야1"  # 이미 있는 건 막지 않는다
