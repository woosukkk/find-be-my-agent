import json
from types import SimpleNamespace as NS

from find.discover import discover, load_discovered

AS_OF = "2026-12-10"


def _posting(url, deadline="2026-12-20T23:59:00+09:00", title="2027-1 교환학생 모집"):
    return {"title": title, "org": "국제처", "category": "x", "deadline": deadline, "deadline_text": "12/20", "summary": "유럽 협정교",
            "tags": [], "url": url, "events": [],
            "eligibility": {"min_age": None, "max_age": None, "students_only": True, "grades": [2, 3], "majors": [],
                            "team": None, "min_team": None, "other": []}}


class FakeClaude:
    """①웹 검색 응답(텍스트 + 검색 결과 링크), ②추출 응답(JSON) 순서로 돌려준다."""

    def __init__(self, seen_urls, extracted, pause_first=False, found_sources=None):
        self.calls = []
        search = NS(type="web_search_tool_result", content=[NS(url=u) for u in seen_urls])
        web = [NS(content=[search, NS(type="text", text="찾은 공고 목록 ...")], stop_reason="end_turn")]
        if pause_first:
            web.insert(0, NS(content=[NS(type="text", text="검색 중")], stop_reason="pause_turn"))
        self.replies = web + [NS(content=[NS(type="text", text=json.dumps({"items": extracted, "sources": found_sources or []}))], stop_reason="end_turn")]
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        return self.replies.pop(0)


def test_keeps_only_seen_links_and_open_deadlines(tmp_path):
    ok, made_up, past = "https://oia.example.ac.kr/notice/1", "https://fake.example.com/x", "https://oia.example.ac.kr/notice/0"
    other_page = "https://oia.example.ac.kr/notice/2"  # 검색에서 본 사이트의 다른 글
    fake = FakeClaude([ok, past], [_posting(ok), _posting(made_up), _posting(past, deadline="2026-12-01T23:59:00+09:00"), _posting(ok), _posting(other_page)])
    snap = discover("해외 교환학생", AS_OF, client=fake, store_dir=tmp_path)
    assert [p["url"] for p in snap["items"]] == [ok, other_page]  # 지어낸 사이트·마감 지난 것·중복 제외
    item = snap["items"][0]
    assert item["id"].startswith("web-") and item["category"] == "해외 교환학생" and item["eligibility"]["students_only"]
    assert "team" not in item["eligibility"]
    assert load_discovered(AS_OF, tmp_path) == snap["items"]


def test_no_conditions_found_means_check_original(tmp_path):
    url = "https://oia.example.ac.kr/notice/9"
    row = _posting(url)
    row["eligibility"].update(students_only=False, grades=[])
    snap = discover("교환학생", AS_OF, client=FakeClaude([url], [row]), store_dir=tmp_path)
    assert snap["items"][0]["eligibility"] == {"other": ["지원 자격을 공고 원문에서 확인"]}


def test_same_search_same_day_reuses_snapshot(tmp_path):
    url = "https://oia.example.ac.kr/notice/1"
    first = discover("교환학생", AS_OF, client=FakeClaude([url], [_posting(url)]), store_dir=tmp_path)
    again = discover("교환학생", AS_OF, client=FakeClaude([], []), store_dir=tmp_path)
    assert again == first  # 두 번째 Claude 답과 상관없이 같은 결과(재실행 일관성)


def test_sources_limit_search_and_allow_links_on_that_site(tmp_path):
    src = "https://oia.example.ac.kr/board"
    inner = "https://oia.example.ac.kr/board/view/77"  # 게시판 안 글: 검색 결과엔 없지만 정해 준 사이트
    fake = FakeClaude([], [_posting(inner)], pause_first=True)
    snap = discover("교환학생", AS_OF, sources=[src], client=fake, store_dir=tmp_path)
    assert [p["url"] for p in snap["items"]] == [inner]
    tools = fake.calls[0]["tools"]
    assert tools[0]["allowed_domains"] == ["oia.example.ac.kr"] and tools[1]["type"] == "web_fetch_20260209"
    assert src in fake.calls[0]["messages"][0]["content"]
    assert fake.calls[1]["messages"][-1]["role"] == "assistant"  # pause_turn이면 이어서 부른다


def test_no_key_or_failure_does_not_store(tmp_path):
    assert discover("교환학생", AS_OF, client=None, store_dir=tmp_path)["items"] == []
    broken = NS(beta=NS(messages=NS(create=lambda **kw: (_ for _ in ()).throw(RuntimeError("network")))))
    assert discover("교환학생", AS_OF, client=broken, store_dir=tmp_path)["note"]
    empty = FakeClaude(["https://a.example.com/1"], [_posting("https://elsewhere.example.com/1")])
    assert discover("교환학생", AS_OF, client=empty, store_dir=tmp_path)["items"] == []
    assert load_discovered(AS_OF, tmp_path) == []  # 실패·빈 결과는 저장하지 않는다


def test_same_post_with_paging_query_gets_same_id(tmp_path):
    a = "https://www.sejong.ac.kr/notice.do?mode=view&articleNo=894136"
    b = a + "&article.offset=0&articleLimit=10"
    wp = "https://site.example.com/?page_id=7"  # page_id는 글 번호라 남긴다
    snap = discover("교환학생", AS_OF, client=FakeClaude([a, wp], [_posting(a), _posting(b), _posting(wp)]), store_dir=tmp_path)
    assert [p["url"] for p in snap["items"]] == [a, wp]
    other = discover("교환학생2", AS_OF, client=FakeClaude([b], [_posting(b)]), store_dir=tmp_path)
    assert other["items"][0]["id"] == snap["items"][0]["id"]  # 다른 날·다른 검색에서 쿼리만 달라도 같은 카드


def test_known_cards_are_listed_and_their_links_allowed(tmp_path):
    saved = "https://www.bisff.org/bbs/board.php?bo_table=notice&wr_id=541"  # 이번 검색에선 안 본 링크
    fake = FakeClaude(["https://other.example.com/x"], [_posting(saved, title="제44회 부산국제단편영화제 출품")])
    snap = discover("영화", AS_OF, client=fake, store_dir=tmp_path, known=[{"title": "부산국제단편영화제 출품", "url": saved}])
    asked = fake.calls[-1]["messages"][0]["content"]
    assert "이미 저장된 공고" in asked and saved in asked
    assert [p["url"] for p in snap["items"]] == [saved]  # 같은 공고면 저장된 링크(=같은 id)로 맞춘다


def test_uses_my_school_and_returns_official_pages(tmp_path):
    url, board, fake_board = "https://oia.example.ac.kr/notice/1", "https://oia.example.ac.kr/board", "https://made-up.example.com/b"
    fake = FakeClaude([url], [_posting(url)], found_sources=[board, fake_board])
    me = {"school": "세종대", "major": "소프트웨어학과", "grade": 3, "student": True, "age": 23, "busy": [{"name": "기말"}]}
    snap = discover("교환학생", AS_OF, client=fake, store_dir=tmp_path, context=me)
    asked = fake.calls[0]["messages"][0]["content"]
    assert "세종대 소프트웨어학과 3학년 재학 중" in asked and "23" not in asked and "기말" not in asked  # 나이·일정은 안 보낸다
    assert snap["found_sources"] == [board]  # 검색에서 본 적 없는 사이트는 뺀다
    other = FakeClaude([url], [])
    discover("교환학생", AS_OF, client=other, store_dir=tmp_path, context={"school": "서울대"})
    assert other.calls  # 다른 학교 사용자는 세종대 결과를 쓰지 않고 새로 찾는다


def test_official_first_aggregator_labeled_blog_and_no_deadline_dropped(tmp_path):
    off, agg, blog, nodl = ("https://oia.example.ac.kr/n/1", "https://linkareer.com/activity/1",
                            "https://blog.naver.com/someone/1", "https://oia.example.ac.kr/n/2")
    rows = [_posting(agg, deadline="2026-12-15T23:59:00+09:00"), _posting(blog), _posting(nodl, deadline=None), _posting(off)]
    snap = discover("교환학생", AS_OF, client=FakeClaude([off, agg, blog, nodl], rows), store_dir=tmp_path)
    assert [(p["url"], p["source_tier"]) for p in snap["items"]] == [(off, "공식"), (agg, "모음 사이트")]


def test_search_words_are_fixed_and_key_ignores_spacing(tmp_path):
    fake = FakeClaude(["https://oia.example.ac.kr/n/1"], [_posting("https://oia.example.ac.kr/n/1")])
    discover("교환  학생", AS_OF, client=fake, store_dir=tmp_path)
    assert "검색어: 교환 학생 2026 모집 공고 / 교환 학생 지원 자격 마감" in fake.calls[0]["messages"][0]["content"]
    again = FakeClaude([], [])
    discover("교환 학생", AS_OF, client=again, store_dir=tmp_path)
    assert not again.calls  # 띄어쓰기만 다르면 저장본을 다시 쓴다


def test_pinned_mode_same_list_for_reworded_query_and_other_profiles(tmp_path):
    url = "https://www.kosaf.go.kr/notice/1"
    first = discover("대학생 장학금", AS_OF, client=FakeClaude([url], [_posting(url, title="국가장학금")]), store_dir=tmp_path,
                     context={"major": "컴퓨터공학", "grade": 3}, pinned=True)
    for q, me in [("장학금", {"major": "컴공", "grade": 3}), ("2027 장학금 공고", None), ("장학금", {"major": "경영"}), ("장학금 웹에서 찾기", {"school": "세종대"})]:
        again = discover(q, AS_OF, client=FakeClaude([], []), store_dir=tmp_path, context=me, pinned=True)
        assert again == first  # 말·프로필이 달라도 주제어(장학금)가 같으면 저장본 그대로
    fresh = FakeClaude([url], [])
    discover("장학금", AS_OF, client=fresh, store_dir=tmp_path, context={"school": "서울대"})  # 앱(비고정)은 사람마다 따로 찾는다
    assert fresh.calls


def test_pinned_mode_finds_stored_topic_for_wider_or_narrower_query(tmp_path):
    day = tmp_path / AS_OF
    day.mkdir()
    (day / "x.json").write_text('{"query": "교환학생", "sources": [], "items": [{"id": "a"}]}', encoding="utf-8")
    assert discover("해외 교환학생 프로그램", AS_OF, store_dir=tmp_path, pinned=True)["items"] == [{"id": "a"}]
    assert discover("영화", AS_OF, store_dir=tmp_path, pinned=True)["items"] == []
