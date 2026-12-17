"""mock_ai.ask()를 검사한다. 외부 API 없이 돌아간다."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import backend  # noqa: E402
import mock_ai  # noqa: E402

# 테스트용 작은 포트폴리오 (실제 파일과 상관없이 결과가 정해진다)
SAMPLE = {
    "profile": {
        "name": "Hyun",
        "headline": "UX Strategist & Visual Designer",
        "skills": ["Figma"],
        "contact": "hello@example.com",
        "site": "https://example.com",
    },
    "projects": [
        {
            "id": "P1",
            "title": "카페 브랜드 리뉴얼",
            "category": "브랜딩",
            "role": "1인 작업 (기여도 100%)",
            "tools": ["Illustrator"],
            "summary": "로고와 패키지를 새로 만들었다.",
            "image": "https://example.com/1.jpg",
            "detail_image": "https://example.com/d1.jpg",
        },
        {
            "id": "P2",
            "title": "온라인 스토어 UX 개선",
            "category": "UI/UX, 온라인 스토어",
            "role": "팀 리더 (기여도 70%)",
            "tools": ["Figma"],
            "summary": "구매 흐름을 단순하게 바꿨다.",
            "image": "https://example.com/2.jpg",
            "detail_image": "https://example.com/d2.jpg",
        },
        {"id": "P3", "title": "", "image": "", "detail_image": ""},  # 미작성 프로젝트
    ],
}


def test_branding_question_returns_branding_project():
    result = mock_ai.ask("브랜딩 프로젝트 해 본 적 있어요?", SAMPLE)
    assert result["sources"] == ["P1"]
    assert "카페 브랜드 리뉴얼" in result["answer"]


def test_out_of_scope_question_does_not_make_things_up():
    result = mock_ai.ask("희망 연봉이 얼마예요?", SAMPLE)
    assert result["sources"] == []
    assert "포트폴리오에는 없는 정보" in result["answer"]
    assert "hello@example.com" in result["answer"]


def test_tool_question_lists_tools():
    result = mock_ai.ask("주로 어떤 툴을 쓰나요?", SAMPLE)
    # Figma는 skills와 P2 두 곳에 있지만 한 번만 나오고, 가장 많이 쓴 툴로 맨 앞에 온다
    assert result["tools"] == ["Figma", "Illustrator"]
    assert "2가지" in result["answer"]


def test_every_real_tool_has_card_info():
    """portfolio.toml에 나오는 툴은 모두 tools.toml에 카드 정보가 있어야 한다."""
    real = backend.load_portfolio()
    assert set(backend.tool_usage(real)) <= set(backend.load_tools())


def test_overview_skips_unfilled_projects():
    result = mock_ai.ask("대표 프로젝트 소개해 주세요", SAMPLE)
    assert result["sources"] == ["P1", "P2"]


def test_common_word_does_not_match_role():
    """'작업' 같은 흔한 단어가 역할 칸과 겹쳐 엉뚱한 프로젝트가 나오면 안 된다."""
    result = mock_ai.ask("작업 기간이 궁금해요", SAMPLE)
    assert result["sources"] == []


def test_empty_portfolio():
    empty = {**SAMPLE, "projects": []}
    result = mock_ai.ask("대표 프로젝트 알려 주세요", empty)
    assert result["sources"] == []
    assert "준비되지 않았어요" in result["answer"]


def test_sources_match_projects_in_answer():
    """답변 본문에 적힌 프로젝트와 근거 작품 이미지가 똑같아야 한다. (본문 5개인데 이미지 3개 같은 어긋남 방지)"""
    real = backend.load_portfolio()
    projects = backend.filled_projects(real)
    for q in ["대표 프로젝트 소개해 주세요", "Figma 쓴 작업은?", "3D 작업 있어요?", "팀을 이끈 경험이 있나요?"]:
        result = mock_ai.ask(q, real)
        # 본문에 나온 순서대로 (대표 작품이 맨 앞으로 오는 경우도 있어서 파일 순서가 아니라 본문 순서로 비교)
        pos = {pid: result["answer"].find(f"**{p['title']}**") for pid, p in projects.items()}
        in_answer = sorted((pid for pid, at in pos.items() if at >= 0), key=pos.get)
        assert result["sources"] == in_answer, q


def test_suggestion_questions_on_real_portfolio():
    """첫 화면 추천 질문마다 기대한 근거 작품이 나오는지 확인한다."""
    real = backend.load_portfolio()
    expected = {
        "브랜딩 프로젝트 해 본 적 있어요?": ["P5", "P7", "P12"],
        "서비스 디자인 작업 보여 주세요.": ["P8", "P9", "P11", "P13", "P14"],
        "UI/UX 작업 보여 주세요.": ["P8", "P9", "P11", "P13", "P14"],
        # Seasonal Space(P4)가 맨 앞 (사용자 요청), 신발(P1)은 맨 끝
        "3D 작업 있어요?": ["P4", "P2", "P3", "P6", "P1"],
        "AI 작업물 보여 주세요.": ["P7", "P10"],
        # 분야에 '영상'이 없어도 Motion, Anamorphic, After Effects 작업까지 찾는다
        "영상 작업 보여 주세요.": ["P2", "P3", "P4", "P7", "P10", "P1"],
        "실제로 출시된 프로젝트가 있나요?": ["P8", "P9", "P11"],
        "팀을 이끈 경험이 있나요?": ["P2", "P3", "P4", "P10", "P14"],
        # Illustrator만 쓴 UI/UX 작업은 그래픽으로 치지 않는다
        "그래픽 작업도 했어?": ["P5", "P12"],
    }
    for question, sources in expected.items():
        assert mock_ai.ask(question, real)["sources"] == sources, question
    contact = mock_ai.ask("연락은 어떻게 하면 되나요?", real)["answer"]
    assert "cccat980@gmail.com" in contact


def test_ai_question_links_instagram():
    """AI 작업 질문에만 인스타그램 바로가기가 붙는다."""
    real = backend.load_portfolio()
    more = mock_ai.ask("AI 작업물 보여 주세요.", real)["more"]
    assert more["links"][0]["url"] == "https://www.instagram.com/hun.its.ai"
    assert "more" not in mock_ai.ask("3D 작업 있어요?", real)


def test_unknown_questions_by_type():
    """작품이 아닌 질문은 유형별로 답하고, 데이터에 없는 사실은 지어내지 않는다."""
    real = backend.load_portfolio()
    cases = {
        # 질문: (답변에 꼭 있어야 할 말, 바로가기 버튼 라벨)
        "너 AI야?": ("Hyuny", []),  # AI 작품으로 잘못 가지 않는다
        "너 뭔데": ("Hyuny", []),
        "너뭔데": ("Hyuny", []),  # 띄어쓰기 없이도 알아듣는다
        "Hyun이 누구야?": ("UX Strategist", ["포트폴리오 사이트"]),  # 챗봇이 아니라 Hyun 소개
        "안녕하세요!": ("Hyun", []),
        "희망 연봉이 얼마예요?": ("포트폴리오에는 없는 정보", ["Email", "Instagram"]),
        "프리랜서로 외주 가능해요?": ("Hyun", ["Email", "Instagram"]),
        "포트폴리오 사이트 주소 알려 줘": ("Hyun", ["포트폴리오 사이트", "Behance", "Pinterest"]),
        "어느 대학 나왔어요?": ("Hyun", ["Email"]),
        "뉴스 알려 줘": ("Hyun", []),
        "2026년 작업은 없어요?": ("2027년 4월", []),  # 아직 어디에도 없으니 링크로 보내지 않는다
        "최신 작업 보여 줘": ("2027년 4월", []),
    }
    for question, (word, labels) in cases.items():
        result = mock_ai.ask(question, real)
        assert result["sources"] == [], question
        assert word in result["answer"], question
        assert [l["label"] for l in result.get("more", {}).get("links", [])] == labels, question


def test_strength_answer_uses_real_numbers():
    """강점 질문은 칭찬을 지어내지 않고 데이터에서 센 숫자로 답한다."""
    result = mock_ai.ask("Hyun의 강점이 뭐예요?", backend.load_portfolio())
    assert result.get("hard") is True
    assert "{" not in result["answer"]  # 빈 자리 없이 값이 다 채워졌다
    assert any(n in result["answer"] for n in ("14개", "3개", "5개", "10가지"))


def test_offtopic_questions_bridge_to_real_projects():
    """뜬금없는 질문은 받아 주고, 제목·분야가 이어지는 실제 작품으로 연결한다. 고민 표시도 붙는다."""
    real = backend.load_portfolio()
    expected = {
        "오늘 날씨는": ["P4", "P10"],
        "점심 뭐 먹지": ["P12"],
        "우주는 왜 생겼어": ["P5"],
        "주식 사도 돼?": ["P13", "P14"],
        "노래 추천해 줘": ["P7", "P10"],
        "너무 피곤해": ["P3", "P10"],
    }
    projects = backend.filled_projects(real)
    for question, sources in expected.items():
        result = mock_ai.ask(question, real)
        assert result["sources"] == sources, question
        assert all(f"**{projects[i]['title']}**" in result["answer"] for i in sources), question
        assert result["hard"] and result["think"], question


def test_fallback_shows_thinking():
    result = mock_ai.ask("양자역학 설명해 줘", backend.load_portfolio())
    assert result["sources"] == [] and result["hard"] and result["think"]


def test_date_time_and_dday(monkeypatch):
    """컴퓨터 시계로 답하는 질문. 시각을 2026-12-17 15:20(한국)으로 고정한다."""
    fixed = mock_ai.datetime(2026, 12, 17, 15, 20, tzinfo=mock_ai.KST)
    monkeypatch.setattr(mock_ai, "_now", lambda: fixed)
    real = backend.load_portfolio()
    assert "2026년 12월 17일 목요일" in mock_ai.ask("오늘 며칠이야?", real)["answer"]
    assert "오후 3시 20분" in mock_ai.ask("지금 몇 시야?", real)["answer"]
    # 2027-04-30까지 134일
    assert "134일 남았어요" in mock_ai.ask("새 작업 언제 나와?", real)["answer"]
    assert "2027년 4월" in mock_ai.ask("2026년 작업 있어요?", real)["answer"]


def test_stats_counts_from_data():
    real = backend.load_portfolio()
    assert "작품 14개" in mock_ai.ask("작품 총 몇 개야?", real)["answer"]
    figma = mock_ai.ask("Figma로 몇 개 했어?", real)
    assert len(figma["sources"]) == 5 and "5개" in figma["answer"]
    solo = mock_ai.ask("혼자 한 작업은 몇 개?", real)
    assert len(solo["sources"]) == 7 and "7개" in solo["answer"]
    assert "12가지" in mock_ai.ask("툴 몇 가지 써?", real)["answer"]  # 작품 툴 9 + Rhino, VS Code, 바이브 코딩


def test_calculator_only_runs_numbers():
    real = backend.load_portfolio()
    assert "**8**" in mock_ai.ask("3+5는?", real)["answer"]
    assert "**12**" in mock_ai.ask("3 곱하기 4", real)["answer"]
    assert "0으로는" in mock_ai.ask("1/0", real)["answer"]
    # 숫자 식이 아니면 계산하지 않고 원래 답(UI/UX 작품)으로 간다
    assert mock_ai.ask("UI/UX 작업 보여 주세요.", real)["sources"] == ["P8", "P9", "P11", "P13", "P14"]


def test_best_uses_previous_answer_and_data_criteria():
    """'여기서 젤 잘한 건?'은 직전 답변(3D 작품) 안에서, 데이터 기준으로 고른다. 순위를 지어내지 않는다."""
    real = backend.load_portfolio()
    three_d = mock_ai.ask("3D 작업 있어요?", real)["sources"]
    best = mock_ai.ask("여기서 젤 잘한건 뭐야", real, three_d)
    assert best["sources"] and set(best["sources"]) <= set(three_d)
    assert "방금 보신 작품 중에서" in best["answer"] and best["hard"]
    # 앞 답변을 가리키지 않으면 전체에서 고르고, 출시된 작품이 먼저 나온다
    overall = mock_ai.ask("제일 잘한 작품 하나만 추천해 줘", real, three_d)
    assert overall["sources"][0] in {"P8", "P9", "P11"}


def test_followup_question_explains_previous_answer():
    """'무슨 작업인데' 같은 되묻는 질문은 직전 답변의 작품을 설명한다."""
    real = backend.load_portfolio()
    three_d = mock_ai.ask("3D 작업 있어요?", real)["sources"]
    many = mock_ai.ask("무슨 작업인데", real, three_d)
    assert many["sources"] == three_d and "방금 보신 작품 5개" in many["answer"]
    one = mock_ai.ask("저게 뭐야?", real, ["P14"])
    assert one["sources"] == ["P14"] and "한우" in one["answer"]
    # 앞 답변이 없으면 지어내지 않고 기본 답으로 간다
    assert mock_ai.ask("무슨 작업인데", real)["sources"] == []
    # 알아듣지 못한 질문도 앞 대화가 있으면 이어서 생각한다 (고민 표시와 함께)
    vague = mock_ai.ask("음 그럼 그건 어떻게 됐어", real, three_d)
    assert vague["sources"] == three_d and vague["hard"]
    # 뜬금 질문·스몰토크는 앞 대화와 상관없이 그 자체로 답한다
    assert mock_ai.ask("점심 뭐 먹지", real, three_d)["sources"] == ["P12"]
    assert mock_ai.ask("밥 먹었어?", real, three_d)["sources"] == []


def test_small_talk():
    real = backend.load_portfolio()
    for q in ["잘 지내?", "밥 먹었어?", "농담 하나 해 줘", "심심해", "사랑해", "너는 뭘 좋아해?"]:
        result = mock_ai.ask(q, real)
        assert "찾지 못했" not in result["answer"] and "어려워요" not in result["answer"], q


def test_every_intent_answer_fills_in():
    """intents.toml의 모든 답변 후보가 (모든 언어에서) 빈 자리 없이 채워진다."""
    for lang in backend.LANGS:
        token = mock_ai._LANG.set(lang)
        try:
            facts = mock_ai._facts(SAMPLE, backend.localized_projects(SAMPLE, lang))
        finally:
            mock_ai._LANG.reset(token)
        data = backend.load_intents(lang=lang)
        for intent in data["intents"]:
            for text in intent.get("answers", []):  # handler 유형은 문장 대신 계산으로 답한다
                assert "{" not in text.format_map(facts), (lang, intent["id"])
        for text in data["fallback"]["answers"]:
            assert "{" not in text.format_map({**facts, "question": "질문"}), (lang, "fallback")


def test_real_portfolio_matches_by_category_and_tool():
    """실제 data/portfolio.toml로 확인한다."""
    real = backend.load_portfolio()
    projects = backend.filled_projects(real)
    assert set(mock_ai.ask("브랜딩 프로젝트 해 본 적 있어요?", real)["sources"]) == {"P5", "P7", "P12"}
    uiux = mock_ai.ask("UI/UX 작업 보여줘", real)["sources"]
    assert uiux and all("UI/UX" in projects[i]["category"] for i in uiux)
    assert mock_ai.ask("Unreal 써 봤어?", real)["sources"] == ["P2", "P3"]
