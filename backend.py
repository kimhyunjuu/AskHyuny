"""데이터 처리: 포트폴리오 데이터를 읽고 정리한다.

화면(Streamlit) 코드와 AI 응답 코드는 넣지 않는다. 그래서 테스트에서 그대로 불러 쓸 수 있다.
"""

import re
import tomllib
from functools import lru_cache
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
# 언어별 번역 데이터 위치 (data/lang/en.toml 등). 한국어 내용은 위의 원본 파일에 있다.
LANG_DIR = Path(__file__).parent / "data" / "lang"
# 화면 오른쪽 위 언어 토글에 보여 줄 언어 (기본 한국어)
LANGS = {"ko": "한국어", "en": "English", "zh": "中文", "ja": "日本語"}
DEFAULT_LANG = "ko"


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


@lru_cache(maxsize=16)
def _read_toml(path: str, mtime: float) -> dict[str, Any]:
    """TOML을 읽는다. 파일이 바뀌면(mtime) 다시 읽고, 아니면 읽어 둔 것을 쓴다."""
    with open(path, "rb") as f:
        return tomllib.load(f)


def load_lang(lang: str) -> dict[str, Any]:
    """data/lang/<lang>.toml (화면 글자 ui, 답변 문장 틀 msg, 작품·툴·질문 유형 번역). 없으면 빈 딕셔너리."""
    path = LANG_DIR / f"{lang}.toml"
    if not path.exists():
        return {}
    return _read_toml(str(path), path.stat().st_mtime)


def load_intents(path: Path = INTENTS_PATH, lang: str = DEFAULT_LANG) -> dict[str, Any]:
    """intents.toml을 읽는다. {"intents": [...], "fallback": {"answers": [...]}}

    다른 언어면 data/lang/<lang>.toml의 [intents.<id>]로 답변·고민 문장을 그 언어로 바꾸고,
    그 언어로 된 키워드를 더한다 (한국어 키워드도 그대로 알아듣는다).
    """
    base = _read_toml(str(path), path.stat().st_mtime)
    if lang == DEFAULT_LANG:
        return base
    tr = load_lang(lang)
    intents = []
    for intent in base.get("intents", []):
        over = tr.get("intents", {}).get(intent["id"], {})
        merged = {**intent, "keywords": [*intent["keywords"], *over.get("keywords", [])]}
        for field in ("answers", "think"):
            if field in over:
                merged[field] = over[field]
        intents.append(merged)
    fallback = {**base.get("fallback", {}), **tr.get("fallback", {})}
    return {"intents": intents, "fallback": fallback}


def project_flags(project: dict[str, Any]) -> dict[str, Any]:
    """한국어 원본 데이터에서 읽는 사실 (번역과 상관없이 같다): 출시, 팀 리더, 1인 작업, 기여도."""
    m = re.search(r"기여도\s*(\d+)%", project.get("role", ""))
    return {
        "launched": "출시" in project.get("summary", ""),
        "leader": "팀 리더" in project.get("role", ""),
        "solo": "1인" in project.get("role", ""),
        "contribution": int(m.group(1)) if m else 0,
    }


def localized_projects(portfolio: dict[str, Any], lang: str = DEFAULT_LANG) -> dict[str, dict[str, Any]]:
    """{id: 프로젝트}. 화면에 보일 글(분야·역할·설명)은 그 언어로 바꾸고, 판단은 flags로 한다.

    질문 찾기용 단어(keywords, category_ko)는 한국어와 그 언어를 모두 남겨서 어느 말로 물어도 찾는다.
    """
    over = load_lang(lang).get("projects", {}) if lang != DEFAULT_LANG else {}
    out = {}
    for pid, p in filled_projects(portfolio).items():
        tr = over.get(pid, {})
        out[pid] = {
            **p,
            **{k: tr[k] for k in ("category", "role", "summary") if k in tr},
            "keywords": [*p.get("keywords", []), *tr.get("keywords", [])],
            "category_ko": p.get("category", ""),
            "flags": project_flags(p),
        }
    return out


def localized_profile(portfolio: dict[str, Any], lang: str = DEFAULT_LANG) -> dict[str, Any]:
    """프로필 (연락처 글, 업데이트 안내 등)을 그 언어로."""
    profile = portfolio["profile"]
    if lang == DEFAULT_LANG:
        return profile
    return {**profile, **load_lang(lang).get("profile", {})}


def localized_tools(tools: dict[str, dict[str, Any]], lang: str = DEFAULT_LANG) -> dict[str, dict[str, Any]]:
    """툴 카드의 분류(group)·설명(desc)을 그 언어로."""
    if lang == DEFAULT_LANG:
        return tools
    over = load_lang(lang).get("tools", {})
    return {name: {**info, **over.get(name, {})} for name, info in tools.items()}


def profile_links(portfolio: dict[str, Any], site_label: str = "포트폴리오 사이트") -> dict[str, dict[str, str]]:
    """바로가기 버튼 정보 {라벨: {label, url, icon}}. 포트폴리오 사이트는 'Site'로 넣는다."""
    profile = portfolio["profile"]
    links = {l["label"]: dict(l) for l in profile.get("links", [])}
    if profile.get("site"):
        links["Site"] = {"label": site_label, "url": profile["site"], "icon": ":material/language:"}
    return links


def tool_usage(portfolio: dict[str, Any]) -> dict[str, list[str]]:
    """{툴 이름: 그 툴을 쓴 프로젝트 제목 목록}. 많이 쓴 툴부터 정렬한다."""
    usage: dict[str, list[str]] = {t: [] for t in portfolio["profile"].get("skills", [])}
    for p in filled_projects(portfolio).values():
        for tool in p.get("tools", []):
            usage.setdefault(tool, []).append(p["title"])
    return dict(sorted(usage.items(), key=lambda item: -len(item[1])))
