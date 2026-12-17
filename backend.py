"""데이터 처리: 포트폴리오 데이터를 읽고 정리한다.

화면(Streamlit) 코드와 AI 응답 코드는 넣지 않는다. 그래서 테스트에서 그대로 불러 쓸 수 있다.
"""

import tomllib
from pathlib import Path
from typing import Any

# 포트폴리오 데이터 파일 위치
DATA_PATH = Path(__file__).parent / "data" / "portfolio.toml"
# 툴 카드 정보(약자, 색, 한 줄 설명) 파일 위치
TOOLS_PATH = Path(__file__).parent / "data" / "tools.toml"
# 작품을 못 찾은 질문의 유형별 답변 데이터 위치
INTENTS_PATH = Path(__file__).parent / "data" / "intents.toml"
# "대표 프로젝트 소개" 질문에 보여 줄 프로젝트 수
OVERVIEW_COUNT = 3


def load_portfolio(path: Path = DATA_PATH) -> dict[str, Any]:
    """portfolio.toml을 읽어 딕셔너리로 돌려준다."""
    with path.open("rb") as f:
        return tomllib.load(f)


def is_filled(project: dict[str, Any]) -> bool:
    """제목이 채워진 프로젝트만 답변 근거로 쓴다."""
    title = project.get("title", "").strip()
    return bool(title) and not title.startswith("[")


def filled_projects(portfolio: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """작성된 프로젝트만 {id: 프로젝트} 형태로 돌려준다."""
    return {p["id"]: p for p in portfolio.get("projects", []) if is_filled(p)}


def load_tools(path: Path = TOOLS_PATH) -> dict[str, dict[str, Any]]:
    """tools.toml을 읽어 {툴 이름: 정보} 형태로 돌려준다."""
    with path.open("rb") as f:
        return {t["name"]: t for t in tomllib.load(f).get("tools", [])}


def load_intents(path: Path = INTENTS_PATH) -> dict[str, Any]:
    """intents.toml을 읽는다. {"intents": [...], "fallback": {"answers": [...]}}"""
    with path.open("rb") as f:
        return tomllib.load(f)


def profile_links(portfolio: dict[str, Any]) -> dict[str, dict[str, str]]:
    """바로가기 버튼 정보 {라벨: {label, url, icon}}. 포트폴리오 사이트는 'Site'로 넣는다."""
    profile = portfolio["profile"]
    links = {l["label"]: dict(l) for l in profile.get("links", [])}
    if profile.get("site"):
        links["Site"] = {"label": "포트폴리오 사이트", "url": profile["site"], "icon": ":material/language:"}
    return links


def tool_usage(portfolio: dict[str, Any]) -> dict[str, list[str]]:
    """{툴 이름: 그 툴을 쓴 프로젝트 제목 목록}. 많이 쓴 툴부터 정렬한다."""
    usage: dict[str, list[str]] = {t: [] for t in portfolio["profile"].get("skills", [])}
    for p in filled_projects(portfolio).values():
        for tool in p.get("tools", []):
            usage.setdefault(tool, []).append(p["title"])
    return dict(sorted(usage.items(), key=lambda item: -len(item[1])))
