"""언어 파일(data/lang/*.toml)과 언어별 답변을 검사한다. 외부 API 없이 돌아간다."""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import backend  # noqa: E402
import mock_ai  # noqa: E402

OTHER_LANGS = [lang for lang in backend.LANGS if lang != backend.DEFAULT_LANG]

# 추천 질문 칩마다 기대하는 근거 작품 (언어가 바뀌어도 같아야 한다)
CHIP_SOURCES = {
    "c3d": ["P4", "P2", "P3", "P6", "P1"],
    "service": ["P9", "P8", "P11", "P13", "P14"],
    "ai": ["P7", "P10"],
    "video": ["P2", "P3", "P4", "P7", "P10", "P1"],
    "launch": ["P8", "P9", "P11"],
    "leader": ["P2", "P3", "P4", "P10", "P14"],
    "branding": ["P5", "P7", "P12"],
}

# 답변이 그 언어로 나왔는지 보는 글자 (한글이 섞이면 번역이 빠진 것)
HANGUL = re.compile(r"[가-힣]")
KANA = re.compile(r"[ぁ-んァ-ン]")


def test_every_language_has_same_ui_and_msg_keys():
    """모든 언어 파일이 한국어와 같은 ui·msg·칩 키를 가진다."""
    ko = backend.load_lang("ko")
    for lang in OTHER_LANGS:
        data = backend.load_lang(lang)
        assert set(data["ui"]) == set(ko["ui"]), lang
        assert set(data["ui"]["chips"]) == set(ko["ui"]["chips"]), lang
        assert set(data["msg"]) == set(ko["msg"]), lang


def test_every_project_and_tool_is_translated():
    """작품·도구·질문 유형마다 번역이 있다."""
    real = backend.load_portfolio()
    tools = backend.load_tools()
    intents = backend.load_intents()
    for lang in OTHER_LANGS:
        data = backend.load_lang(lang)
        for p in real["projects"]:
            if p.get("title"):
                over = data["projects"][p["id"]]
                assert over["role"] and over["summary"], (lang, p["id"])
        assert set(data["tools"]) == set(tools), lang
        missing = [i["id"] for i in intents["intents"] if i["id"] not in data["intents"]]
        assert not missing, (lang, missing)


def test_chip_questions_find_same_projects_in_every_language():
    """언어를 바꿔도 추천 질문 칩이 같은 근거 작품을 찾는다."""
    real = backend.load_portfolio()
    for lang in backend.LANGS:
        chips = backend.load_lang(lang)["ui"]["chips"]
        for key, sources in CHIP_SOURCES.items():
            result = mock_ai.ask(chips[key]["q"], real, lang=lang)
            assert result["sources"] == sources, (lang, key)
        tools = mock_ai.ask(chips["tools"]["q"], real, lang=lang)
        assert len(tools["tools"]) == 12, lang
        contact = mock_ai.ask(chips["contact"]["q"], real, lang=lang)
        assert "cccat980@gmail.com" in contact["answer"], lang


# 칩 답변에서 Hyuny가 '추천! 콕콕!' 짚어 줄 대상 (사용자 지정). 없는 칩은 짚지 않는다
CHIP_PICKS = {"c3d": "P4", "service": "P9", "ai": "more", "video": "P2",
              "launch": None, "leader": None, "branding": None, "tools": None, "contact": None}


def test_chip_answers_pick_recommended_item_in_every_language():
    """3D→Seasonal Space, 서비스→RAP, AI→인스타그램 버튼, 영상→Human Inside. 추천 작품은 근거 맨 앞이다."""
    real = backend.load_portfolio()
    for lang in backend.LANGS:
        chips = backend.load_lang(lang)["ui"]["chips"]
        for key, pick in CHIP_PICKS.items():
            result = mock_ai.ask(chips[key]["q"], real, lang=lang)
            assert result.get("pick") == pick, (lang, key)
            if pick and pick != "more":
                assert result["sources"][0] == pick, (lang, key)
            if pick == "more":
                assert "instagram" in result["more"]["links"][0]["url"], lang


def test_answers_come_in_selected_language():
    """다른 언어를 고르면 답변에 한국어가 섞이지 않는다."""
    real = backend.load_portfolio()
    for lang in OTHER_LANGS:
        chips = backend.load_lang(lang)["ui"]["chips"]
        for key in ("c3d", "service", "launch", "leader", "tools"):
            answer = mock_ai.ask(chips[key]["q"], real, lang=lang)["answer"]
            # 도구 이름 '바이브 코딩'은 고유 이름이라 빼고 본다
            assert not HANGUL.search(answer.replace("바이브 코딩", "")), (lang, key)
    ja = mock_ai.ask("3D 作品はありますか？", real, lang="ja")["answer"]
    assert KANA.search(ja)
