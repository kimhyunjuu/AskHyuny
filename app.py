"""화면: Ask Hyuny 챗봇 UI.

데이터 처리는 backend.py, AI 응답은 mock_ai.ask()가 맡는다. 이 파일은 화면만 그린다.
색과 글꼴은 .streamlit/config.toml(어두운 보라 테마)에서 정한다.
"""

import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote
from typing import Any

import streamlit as st

import backend
import mock_ai

# 추천 질문 (버튼 라벨 → 실제 질문). 위에 있을수록 앞에 나온다 (중요한 순서)
SUGGESTIONS = {
    ":material/view_in_ar: 3D 작업": "3D 작업 있어요?",
    ":material/devices: 서비스 디자인": "서비스 디자인 작업 보여 주세요.",
    ":material/auto_awesome: AI 작업물": "AI 작업물 보여 주세요.",
    ":material/movie: 영상 작업": "영상 작업 보여 주세요.",
    ":material/rocket_launch: 출시 경험": "실제로 출시된 프로젝트가 있나요?",
    ":material/groups: 팀 리더 경험": "팀을 이끈 경험이 있나요?",
    ":material/palette: 브랜딩 경험": "브랜딩 프로젝트 해 본 적 있어요?",
    ":material/handyman: 사용 툴": "주로 어떤 툴을 쓰나요?",
    ":material/mail: 연락 방법": "연락은 어떻게 하면 되나요?",
}

# 화면 꾸미기 CSS. key를 준 컨테이너가 만드는 .st-key-<key> 클래스만 겨냥한다.
# - hero: 첫 화면 큰 제목과 그 아래 설명 (가운데 정렬)
# - chips: 추천 질문 버튼 (어두운 둥근 칩, 가운데 정렬, 마우스를 올리면 보라 테두리)
# - detail_view: 상세 보기를 이미지 그 자체인 전체 화면 팝업으로
STYLE = """<style>
.st-key-hero h1 { font-size: 3.6rem; font-weight: 500; letter-spacing: -.02em; padding: 0; }
.st-key-hero p { color: #CFC8E3; font-size: 1.05rem; line-height: 1.7; }
.st-key-hero .st-key-hero_note p { color: #8E86A8; font-size: .8rem; line-height: 1.5; }
.st-key-chips div:has(> button) { justify-content: center; }
/* 사이드바 대화 목록: 버튼이 아니라 글처럼, 왼쪽 정렬, 마우스를 올리면 밝아진다 */
.st-key-history button {
  justify-content: flex-start !important; text-align: left !important;
  padding: .3rem .5rem !important; border-radius: 8px; color: #CFC8E3;
}
.st-key-history button > div, .st-key-history button [data-testid="stMarkdownContainer"] {
  justify-content: flex-start !important; text-align: left !important; width: 100%;
}
.st-key-history button p {
  text-align: left !important; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.st-key-history button:hover { background: #1C1630; color: #ECE8F7; }

@keyframes hyuny-fade { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: none; } }
.st-key-chips button {
  background: #1C1630 !important; border: 1px solid #2E2645 !important;
  border-radius: 999px !important; padding: .5rem 1.1rem !important;
  transition: background .15s ease, border-color .15s ease;
  animation: hyuny-fade .35s ease-out backwards;
}
.st-key-chips button:hover { background: #2A2245 !important; border-color: #7C3AED !important; }
@media (prefers-reduced-motion: reduce) { .st-key-chips button { animation: none; transition: none; } }

.stDialog:has(.st-key-detail_view) { padding: 0 !important; align-items: flex-start !important; }
.stDialog:has(.st-key-detail_view) > div {
  width: 100vw !important; max-width: 100vw !important; min-width: 100vw !important;
  min-height: 100vh !important; margin: 0 !important; border-radius: 0 !important;
  background: #000 !important; box-shadow: none !important;
}
.stDialog:has(.st-key-detail_view) [role="dialog"] > :not(button):not(:has(.st-key-detail_view)) {
  display: none !important;
}
.stDialog:has(.st-key-detail_view) [role="dialog"] > div:has(.st-key-detail_view) { padding: 0 !important; }
.stDialog:has(.st-key-detail_view) [role="dialog"] > button {
  position: fixed !important; top: 16px !important; right: 24px !important; z-index: 10;
  width: 40px; height: 40px; border-radius: 50% !important;
  background: rgba(0, 0, 0, .55) !important; color: #fff !important;
}
.stDialog:has(.st-key-detail_view) [role="dialog"] > button:hover { background: rgba(0, 0, 0, .8) !important; }
.st-key-detail_view img { border-radius: 0 !important; display: block; }

/* 1:1 문의 팝업: 화면 정가운데, 뒤 배경은 검정 60% */
.stDialog:has(.st-key-inquiry_view) {
  background: rgba(0, 0, 0, .6) !important; align-items: center !important; justify-content: center !important;
}
.stDialog:has(.st-key-inquiry_view) > div { margin: auto !important; }

/* 사이드바 맨 아래 작은 빨간 1:1 문의 버튼 */
.st-key-inquiry button {
  background: #DC2626 !important; border: 1px solid #DC2626 !important; color: #fff !important;
  border-radius: 999px !important; padding: .2rem .8rem !important; min-height: 0 !important;
}
.st-key-inquiry button p { font-size: .8rem !important; }
.st-key-inquiry button:hover { background: #B91C1C !important; border-color: #B91C1C !important; }

/* ---------- 캐릭터 Hyuny ---------- */
/* 첫 화면: 입력창 왼쪽에서 둥실둥실, 마우스를 올리면 통 튀어 오른다 */
@keyframes hyuny-bob { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-7px); } }
@keyframes hyuny-hop {
  0% { transform: translateY(0) scale(1, 1); }
  20% { transform: translateY(2px) scale(1.12, .88); }
  50% { transform: translateY(-16px) scale(.94, 1.08); }
  75% { transform: translateY(0) scale(1.06, .94); }
  100% { transform: translateY(0) scale(1, 1); }
}
@keyframes hyuny-twinkle { 0%, 100% { opacity: .25; transform: scale(.8); } 50% { opacity: 1; transform: scale(1.1); } }
/* 입력창 묶음 바깥 왼쪽에 띄운다 (자리를 차지하지 않아서 입력창 폭이 줄지 않는다) */
/* 위 설명(업데이트 안내)과 말풍선 사이를 좁게 */
.st-key-ask_col { position: relative; overflow: visible; margin-top: -12px; }
.st-key-mascot {
  position: absolute !important; left: -92px; top: 58px; width: 80px !important;
  padding-top: 24px; align-items: center; z-index: 1;
}
.st-key-mascot img { width: 80px !important; height: auto !important; }
/* 캐릭터 뒤 은은한 보라 빛 */
.st-key-mascot::before {
  content: ""; position: absolute; left: 50%; top: 60%; width: 110px; height: 110px;
  transform: translate(-50%, -50%); border-radius: 50%; pointer-events: none;
  background: radial-gradient(circle, rgba(124, 58, 237, .28) 0%, rgba(124, 58, 237, 0) 70%);
}
.st-key-mascot img {
  animation: hyuny-bob 3s ease-in-out infinite; transform-origin: 50% 100%;
  filter: drop-shadow(0 10px 18px rgba(124, 58, 237, .45)); cursor: pointer; position: relative;
}
.st-key-mascot:hover img { animation: hyuny-hop .6s ease-out; }
/* 머리 위 반짝이 ✦ (천천히 깜빡임) */
.st-key-mascot::after {
  content: "✦"; position: absolute; top: 0; left: 50%; margin-left: -.5rem;
  color: #E9DFFF; font-size: 1.1rem; pointer-events: none; z-index: 1;
  animation: hyuny-twinkle 2.4s ease-in-out infinite;
}
/* 말풍선: 입력창 왼쪽 선에 맞춰 바로 위에. 아래 왼쪽에 꼬리 */
.hyuny-bubble {
  position: relative; display: inline-block; background: #2A2245; border: 1px solid #6D4FC2;
  border-radius: 12px; padding: .5rem 1rem; color: #ECE8F7; font-size: .95rem; line-height: 1.4;
  white-space: nowrap; margin: 0 0 10px; animation: hyuny-fade .5s ease-out backwards .3s;
  box-shadow: 0 0 18px rgba(124, 58, 237, .25);
}
.hyuny-bubble::after {
  content: ""; position: absolute; left: 18px; bottom: -6px; width: 10px; height: 10px;
  background: #2A2245; border-right: 1px solid #6D4FC2; border-bottom: 1px solid #6D4FC2;
  transform: rotate(45deg);
}
.hyuny-bubble span { color: #A78BFA; }
/* 휴대폰용 말풍선(캐릭터 오른쪽 위)은 평소엔 숨긴다 */
.st-key-mascot [data-testid="stElementContainer"]:has(.hyuny-bubble-m) { display: none; }

/* 사이드바를 접었을 때만 보이는 떠 있는 버튼: 새 대화(위 왼쪽), 1:1 문의(아래 왼쪽) */
.st-key-fab_new, .st-key-fab_inquiry { display: none !important; }
body:has([data-testid="stExpandSidebarButton"]) .st-key-fab_new {
  display: flex !important; position: fixed; top: .6rem; left: 3.6rem; width: auto !important; z-index: 999991;
}
body:has([data-testid="stExpandSidebarButton"]) .st-key-fab_inquiry {
  display: flex !important; position: fixed; bottom: 1.25rem; left: 1.25rem; width: auto !important; z-index: 999991;
}
.st-key-fab_new button { padding: .25rem .8rem !important; min-height: 0 !important; }
.st-key-fab_inquiry button {
  background: #DC2626 !important; border: 1px solid #DC2626 !important; color: #fff !important;
  border-radius: 999px !important; padding: .2rem .8rem !important; min-height: 0 !important;
}
.st-key-fab_inquiry button p { font-size: .8rem !important; }

/* ---------- 반응형 ---------- */
/* 태블릿·좁은 창 (641~1279px): 캐릭터가 들어갈 왼쪽 칸을 비우고 그 안에 넣는다. 칩은 내용 크기로 */
@media (max-width: 1279px) {
  .st-key-ask_col { padding-left: 104px; }
  .st-key-mascot { left: 0; }
  .st-key-chips button { flex: 0 0 auto !important; }
  .st-key-chips div:has(> button) { justify-content: flex-start; }
}
/* 휴대폰 (640px 이하): 캐릭터 → 제목·설명 → 칩 순서로 가운데에 쌓고, 입력창은 화면 아래에 고정 */
@media (max-width: 640px) {
  .st-key-landing { padding-bottom: 96px; }
  .st-key-landing > div:first-child [data-testid="stSpace"] { height: 8px !important; }
  /* ask_col 상자를 풀어서 안의 캐릭터·칩·입력창 순서를 제목과 섞을 수 있게 */
  .st-key-landing > div:has(> .st-key-ask_col), .st-key-ask_col { display: contents; }
  .st-key-landing > div:first-child { order: -2; }
  .st-key-landing div:has(> .st-key-mascot) { order: -1; align-self: center; }
  .st-key-landing > div:has(> .st-key-hero) { order: 1; }
  .st-key-landing div:has(> .st-key-chips) { order: 2; }
  .st-key-mascot {
    position: relative !important; left: auto; top: auto; width: 124px !important; margin: 44px 0 0;
  }
  .st-key-mascot img { width: 124px !important; }
  .st-key-mascot::before { width: 170px; height: 170px; }
  .st-key-mascot::after { font-size: 1.3rem; margin-left: -.65rem; }
  .st-key-hero h1 { font-size: 3rem; }
  .st-key-hero p { font-size: .95rem; word-break: keep-all; }
  /* 말풍선: 입력창 위(데스크톱용)는 숨기고, 캐릭터 오른쪽 위에 */
  .st-key-ask_col > [data-testid="stElementContainer"]:has(.hyuny-bubble-d) { display: none; }
  .st-key-mascot [data-testid="stElementContainer"]:has(.hyuny-bubble-m) {
    display: block; position: absolute; left: 58px; top: -40px; width: auto !important; z-index: 2;
  }
  .hyuny-bubble { font-size: .85rem; }
  /* 입력창은 화면 맨 아래에 고정 */
  .st-key-ask_col > [data-testid="stElementContainer"]:has([data-testid="stChatInput"]) {
    position: fixed; left: 16px; right: 16px; bottom: 16px; width: auto !important; z-index: 100;
  }
  .st-key-chips div:has(> button) { justify-content: center; }
  /* 휴대폰에선 아래에 입력창이 있어서 떠 있는 문의 버튼은 숨긴다 (사이드바에 있음) */
  body:has([data-testid="stExpandSidebarButton"]) .st-key-fab_inquiry { display: none !important; }
}
/* ---------- 대화 프로필: Hyuny 아바타 ---------- */
/* Hyuny 답변의 아바타는 어두운 원 안에 넣는다 (링이 들어갈 자리 4px) */
.stChatMessage:has(> [aria-label="Chat message from assistant"]) > [data-testid="stChatMessageAvatarImage"] {
  border-radius: 50% !important; padding: 4px; background: #1C1630; object-fit: contain !important;
}
/* 생각 중(st.status 실행 중)일 때만: 아바타 테두리에 보라색 호가 천천히 돌고 은은하게 빛난다.
   --hyuny-ring 각도만 돌려서 유령 그림은 그대로 둔다 */
/* 꺾쇠(angle 타입 표기)를 그대로 쓰면 st.html의 HTML 안전 검사가 style 태그 전체를 지운다
   → CSS 문자 코드 \\3c, \\3e 로 적는다. 이 CSS 안에는 꺾쇠 뒤에 글자를 붙여 쓰지 말 것 */
@property --hyuny-ring { syntax: "\\3c angle\\3e"; inherits: false; initial-value: 0deg; }
@keyframes hyuny-spin { to { --hyuny-ring: 360deg; } }
.stChatMessage:has(.st-key-thinking) > [data-testid="stChatMessageAvatarImage"] {
  background:
    radial-gradient(closest-side, #1C1630 76%, transparent 79%),
    conic-gradient(from var(--hyuny-ring), #7C3AED 0deg 100deg, rgba(124, 58, 237, .12) 130deg 360deg);
  box-shadow: 0 0 12px rgba(124, 58, 237, .55);
  animation: hyuny-spin 1.6s linear infinite;
}

@media (prefers-reduced-motion: reduce) {
  .st-key-mascot img, .st-key-mascot:hover img, .st-key-mascot::before, .st-key-mascot::after,
  .hyuny-bubble { animation: none; }
  /* 회전 없이 은은한 보라 테두리 빛만 */
  .stChatMessage:has(.st-key-thinking) > [data-testid="stChatMessageAvatarImage"] {
    animation: none;
    background: radial-gradient(closest-side, #1C1630 76%, transparent 79%), rgba(124, 58, 237, .7);
  }
}
</style>"""

# 캐릭터 이미지 (배경을 지운 PNG). 첫 화면은 손 흔드는 Hyuny
ASSETS = Path(__file__).parent / "assets"
GHOST_WAVE = str(ASSETS / "hyuny_wave.png")
# 대화 프로필 사진: Hyuny는 유령 얼굴, 사용자는 후드티 곰
AVATAR_HYUNY = str(ASSETS / "avatar_hyuny.png")
AVATAR_USER = str(ASSETS / "avatar_user.png")

# 포트폴리오 사이트 버튼 잠금 (사이트 정리 중이라 눌러도 이동하지 않게). 열려면 False로
SITE_LOCKED = True

# 첫 화면 말풍선 (cls로 데스크톱용/휴대폰용을 나눈다)
BUBBLE = '<div class="hyuny-bubble {cls}">궁금한 점을 물어보세요! <span>✦</span></div>'
SITE_LABEL = "포트폴리오 사이트"

st.set_page_config(page_title="Ask Hyuny", page_icon=":material/forum:")


# ---------- 데이터 ----------


@st.cache_data
def load_portfolio(mtime: float) -> dict[str, Any]:
    """파일이 바뀌면(mtime이 달라지면) 다시 읽는다."""
    return backend.load_portfolio()


@st.cache_data
def load_tools(mtime: float) -> dict[str, dict[str, Any]]:
    """tools.toml이 바뀌면(mtime이 달라지면) 다시 읽는다."""
    return backend.load_tools()


# ---------- 화면 조각 ----------


def typing_effect(text: str) -> Iterator[str]:
    """답변을 한 단어씩 보여 줘서 AI가 말하는 느낌을 낸다."""
    for word in text.split(" "):
        yield word + " "
        time.sleep(0.02)


def is_hard(prompt: str, result: dict[str, Any]) -> bool:
    """생각 중 표시를 길게 보여 줄 '어려운 질문': 데이터가 hard로 표시했거나, 근거 작품이 많거나, 질문이 길 때."""
    return bool(result.get("hard")) or len(result["sources"]) >= 4 or len(prompt) >= 25


def think(prompt: str, result: dict[str, Any], project_count: int) -> float:
    """답하기 전 '생각 중' 표시. 어려운 질문은 단계를 보여 주며 길게, 쉬운 질문은 짧게. 걸린 초를 돌려준다."""
    slot = st.empty()
    if not is_hard(prompt, result):
        with slot, st.spinner("Hyuny가 답을 찾는 중…"):
            time.sleep(0.4)
        slot.empty()
        return 0.0
    found = len(result["sources"])
    if result.get("think"):
        # 주제에서 벗어난 질문·답하기 어려운 질문: 데이터에 적힌 '고민' 문장을 보여 준다
        steps = [*result["think"], f"관련 작품 {found}개를 찾았어요" if found else "답변을 정리하는 중…"]
        label = "Hyuny가 고민하는 중…"
    else:
        steps = [
            "질문을 이해하는 중…",
            f"포트폴리오 작품 {project_count}개를 살펴보는 중…",
            f"근거 작품 {found}개를 찾았어요" if found else "포트폴리오에 있는 내용만 골라 답변을 정리하는 중…",
        ]
        label = "Hyuny가 생각하는 중…"
    start = time.perf_counter()
    # key="thinking": 이 상자가 있는 동안만 프로필 아바타에 보라색 로딩 링이 돈다 (CSS)
    with slot.container(key="thinking"), st.status(label, expanded=True) as status:
        for step in steps:
            st.write(step)
            time.sleep(0.6)
        status.update(label="생각 완료", state="complete", expanded=False)
    slot.empty()  # 생각 과정 상자는 지우고, 걸린 시간만 아래 캡션으로 남긴다
    return round(time.perf_counter() - start, 1)


def show_thought(seconds: float | None) -> None:
    """어려운 질문에 답할 때 생각한 시간을 작게 보여 준다."""
    if seconds:
        st.caption(f":material/psychology: {seconds}초 동안 생각했어요")


def show_detail(project: dict[str, Any]) -> None:
    """전체 화면 팝업: 영상이 있는 작품은 유튜브 영상을 먼저, 그 아래 상세 이미지를 보여 준다.
    아래로 스크롤해서 보고, ✕나 Esc로 닫는다. (포트폴리오 사이트의 작품 팝업과 같은 순서)"""

    def body() -> None:
        with st.container(key="detail_view", gap=None):
            if project.get("video"):
                st.video(project["video"], width="stretch")
            st.image(project["detail_image"], width="stretch", alt=f"{project['title']} 상세 이미지")

    st.dialog(project["title"], width=4000)(body)()


def show_sources(ids: list[str], projects: dict[str, dict[str, Any]], msg_id: str) -> None:
    """근거 작품의 썸네일과 상세 보기 버튼을 보여 준다."""
    items = [projects[i] for i in ids if i in projects]
    if not items:
        return
    st.caption(f"근거 작품 {len(items)}개")
    # 3개씩 줄을 나눠 그린다. 줄마다 이미지 줄과 버튼 줄을 따로 그려서,
    # 이미지 높이가 달라도 버튼이 한 줄로 맞춰진다. 칸 수는 항상 3이라 작품 크기가 같다.
    per_row = 3
    for start in range(0, len(items), per_row):
        row = items[start : start + per_row]
        for col, p in zip(st.columns(per_row), row):
            col.image(p["image"], width="stretch", alt=p["title"])
        for col, p in zip(st.columns(per_row), row):
            has_video = bool(p.get("video"))
            if col.button(
                p["title"],
                icon=":material/play_circle:" if has_video else ":material/zoom_in:",
                type="tertiary",
                help="영상과 상세 이미지 보기" if has_video else "상세 이미지 크게 보기",
                key=f"detail_{msg_id}_{p['id']}",
            ):
                show_detail(p)


def show_more(more: dict[str, Any] | None) -> None:
    """답변 맨 아래 안내 문장과 바로가기 버튼 (인스타그램, 이메일, 사이트 등)."""
    if not more:
        return
    if more.get("text"):
        st.markdown(more["text"])
    links = more.get("links", [])
    if links:
        with st.container(horizontal=True, gap="small", wrap=True):
            for link in links:
                locked = SITE_LOCKED and link["label"] == SITE_LABEL
                st.link_button(
                    link["label"], link["url"], icon=link.get("icon"),
                    disabled=locked, help="지금은 막혀있어요" if locked else None,
                )


def avatar(role: str) -> str:
    """대화 프로필 사진: Hyuny 답변은 유령 얼굴, 사용자 질문은 곰."""
    return AVATAR_HYUNY if role == "assistant" else AVATAR_USER


@st.dialog("1:1 문의하기")
def inquiry_dialog(email: str) -> None:
    """이메일 문의 팝업: 제목·내용을 적으면 메일 앱이 그 내용으로 열린다. (외부 API 없이 mailto 링크만 쓴다)"""
    # key: 이 팝업만 화면 가운데 + 검은 60% 배경으로 꾸미는 CSS 표시
    with st.container(key="inquiry_view"):
        st.caption(f"{profile['name']}에게 이메일로 직접 문의할 수 있어요.")
        st.text_input("받는 사람", email, disabled=True)
        subject = st.text_input("제목", placeholder="예: 프로젝트 협업 문의")
        body = st.text_area("내용", placeholder="문의하실 내용을 적어 주세요.", height=140)
        url = f"mailto:{email}?subject={quote(subject or 'Ask Hyuny 문의')}&body={quote(body)}"
        st.link_button("메일 앱에서 보내기", url, icon=":material/send:", type="primary", width="stretch")


def tool_icon(name: str, info: dict[str, Any]) -> str:
    """앱 아이콘처럼 색 배경에 약자를 넣은 SVG를 만든다. (정보가 없는 툴은 회색)"""
    abbr = info.get("abbr", name[:2])
    bg, fg = info.get("bg", "#6B7280"), info.get("fg", "#FFFFFF")
    size = 22 if len(abbr) <= 2 else 16
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 48 48">'
        f'<rect x="0.5" y="0.5" width="47" height="47" rx="11" fill="{bg}" stroke="rgba(255,255,255,.12)"/>'
        f'<text x="24" y="25" font-family="Arial, Helvetica, sans-serif" font-size="{size}" '
        f'font-weight="700" fill="{fg}" text-anchor="middle" dominant-baseline="central">{abbr}</text>'
        "</svg>"
    )


def show_tools(names: list[str], usage: dict[str, list[str]], info: dict[str, dict[str, Any]]) -> None:
    """툴 카드: 아이콘, 이름, 분류, 한 줄 설명, 사용한 프로젝트 수. 한 줄에 2개씩."""
    for start in range(0, len(names), 2):
        for col, name in zip(st.columns(2), names[start : start + 2]):
            tool = info.get(name, {})
            titles = usage.get(name, [])
            with col, st.container(border=True, horizontal=True, vertical_alignment="center"):
                st.image(tool_icon(name, tool), width=48, alt=f"{name} 아이콘")
                with st.container(gap=None):
                    group = f" :violet-badge[{tool['group']}]" if tool.get("group") else ""
                    st.markdown(f"**{name}**{group}")
                    if tool.get("desc"):
                        st.caption(tool["desc"])
                    if titles:
                        more = " 외" if len(titles) > 2 else ""
                        st.caption(f"{len(titles)}개 프로젝트 · {', '.join(titles[:2])}{more}")


def suggestion_pills(options: list[str], key: str, width: str = "content") -> str | None:
    """추천 질문 칩. 고른 라벨을 돌려준다."""
    return st.pills("추천 질문", options, label_visibility="collapsed", key=key, width=width)


def reset_chat() -> None:
    """새 대화를 시작한다. 지금 대화는 사이드바 목록에 그대로 남는다.
    (추천 질문 선택이 남아 있으면 새 대화에서 바로 다시 질문되므로 지운다)"""
    if st.session_state.chats[st.session_state.current]["messages"]:
        new_id = uuid.uuid4().hex
        st.session_state.chats[new_id] = {"messages": []}
        st.session_state.current = new_id
    st.session_state.pop("suggest_start", None)


def open_chat(chat_id: str) -> None:
    """사이드바에서 고른 대화로 들어간다."""
    st.session_state.current = chat_id
    st.session_state.pop("suggest_start", None)


# 추천 질문 → 칩 이름 ("3D 작업 있어요?" → "3D 작업"). 대화 제목에 쓴다.
QUESTION_LABELS = {q: label.split(" ", 1)[1] for label, q in SUGGESTIONS.items()}


def chat_title(msgs: list[dict[str, Any]]) -> str:
    """대화 제목: 첫 질문이 추천 질문이면 칩 이름, 작품 하나를 물었으면 그 작품 이름,
    아니면 첫 질문을 짧게 다듬는다."""
    first_q = next((m["content"] for m in msgs if m["role"] == "user"), "새 대화")
    if first_q in QUESTION_LABELS:
        return QUESTION_LABELS[first_q]
    first_a = next((m for m in msgs if m["role"] == "assistant"), {})
    sources = first_a.get("sources", [])
    if len(sources) == 1 and sources[0] in projects:
        return projects[sources[0]]["title"].split(":")[0].strip() + " 이야기"
    text = first_q.strip().rstrip("?!.~ ")
    return text if len(text) <= 18 else text[:18].rstrip() + "…"


# ---------- 준비 ----------

portfolio = load_portfolio(backend.DATA_PATH.stat().st_mtime)
profile = portfolio["profile"]
projects = backend.filled_projects(portfolio)
tools_info = load_tools(backend.TOOLS_PATH.stat().st_mtime)
usage = backend.tool_usage(portfolio)

# 대화 기록은 session_state에 저장한다. 대화마다 {id: {"messages": [...]}}로 나눠 두고,
# current가 지금 보고 있는 대화다.
if "chats" not in st.session_state:
    first_id = uuid.uuid4().hex
    st.session_state.chats = {first_id: {"messages": []}}
    st.session_state.current = first_id
messages: list[dict[str, Any]] = st.session_state.chats[st.session_state.current]["messages"]
asked = [m["content"] for m in messages if m["role"] == "user"]

st.html(STYLE)

# ---------- 사이드바 ----------
with st.sidebar:
    st.button("새 대화", key="new_chat", icon=":material/edit_square:", width="stretch", on_click=reset_chat)

    st.caption("오늘")
    # 대화 하나당 한 줄. 최근 대화가 위로 온다. 누르면 그 대화로 들어간다.
    history = [(cid, c["messages"]) for cid, c in st.session_state.chats.items() if c["messages"]]
    if history:
        with st.container(key="history", gap="xsmall"):
            for cid, msgs in reversed(history):
                count = sum(m["role"] == "user" for m in msgs)
                current = cid == st.session_state.current
                title = chat_title(msgs)
                st.button(
                    f"**{title}**" if current else title,  # 지금 보는 대화는 굵게
                    key=f"chat_{cid}",
                    type="tertiary",  # 버튼 테두리 없이 글처럼 보이게 (누르면 그 대화로 들어간다)
                    width="stretch",
                    help=f"질문 {count}개",
                    on_click=open_chat,
                    args=(cid,),
                )
    else:
        st.caption("아직 대화가 없어요.")

    st.space("large")
    st.divider()
    st.markdown(f"**{profile['name']}**")
    st.caption(profile["headline"])
    st.link_button(
        SITE_LABEL, profile["site"], icon=":material/open_in_new:", width="stretch",
        disabled=SITE_LOCKED, help="지금은 막혀있어요" if SITE_LOCKED else None,
    )
    with st.container(horizontal=True, gap="xsmall"):
        for link in profile.get("links", []):
            st.link_button(link["label"], link["url"], icon=link.get("icon"), type="tertiary")

    # 맨 아래 작은 빨간 '1:1 문의하기' 버튼 → 이메일 문의 팝업
    email = next((l["url"].removeprefix("mailto:") for l in profile.get("links", []) if l["url"].startswith("mailto:")), "")
    if email:
        st.space("small")
        with st.container(key="inquiry", width="content"):
            if st.button("1:1 문의하기", key="inquiry_btn", icon=":material/support_agent:", type="secondary"):
                inquiry_dialog(email)

# 사이드바를 접었을 때(태블릿·휴대폰)만 보이는 떠 있는 버튼 (보이기/위치는 CSS)
with st.container(key="fab_new", width="content"):
    st.button("새 대화", key="new_chat_top", icon=":material/edit_square:", on_click=reset_chat)
if email:
    with st.container(key="fab_inquiry", width="content"):
        if st.button("1:1 문의하기", key="inquiry_btn_top", icon=":material/support_agent:"):
            inquiry_dialog(email)

if not projects:
    st.warning(
        "data/portfolio.toml에 프로젝트 내용을 채워야 Hyuny가 제대로 답할 수 있어요.",
        title="포트폴리오 데이터가 비어 있어요",
    )

prompt: str | None = None

if not messages:
    # ---------- 첫 화면: 가운데에 제목 | 설명, 그 아래 입력창과 추천 질문 ----------
    landing = st.empty()  # 질문이 들어오면 통째로 치운다
    with landing.container(key="landing"):  # key: 화면 크기별 배치를 바꾸는 CSS 표시
        st.space(110)  # 위쪽 여백: 제목·입력창·칩 묶음이 화면 가운데쯤 오도록
        # 제목 아래에 설명을 쌓고, 둘 다 가운데 정렬
        with st.container(key="hero", horizontal_alignment="center", gap=32):  # 제목과 설명 사이 간격 (px)
            # anchor=False: 제목 옆 링크 아이콘 자리를 없애서 설명과 정확히 가운데가 맞게
            st.title("Ask Hyuny", width="content", text_alignment="center", anchor=False)
            with st.container(horizontal_alignment="center", gap="small"):
                st.markdown(
                    f"{profile['name']}의 포트폴리오 어시스턴트 **Hyuny**예요.  \n"
                    "프로젝트, 역할, 사용 툴을 물어보면 실제 작품과 함께 알려 드려요.",
                    text_alignment="center",
                )
                # 아직 올라오지 않은 작업 안내 (portfolio.toml의 update_note): 설명 바로 밑에 작게
                if note := profile.get("update_note"):
                    with st.container(key="hero_note", width="content"):
                        st.markdown(f":material/schedule: {note}", text_alignment="center")
        # 말풍선 / 입력창 / 추천 칩을 위아래로 쌓고, Hyuny는 그 묶음 바깥 왼쪽에 띄운다
        # (CSS position:absolute라서 입력창·칩의 폭은 그대로다)
        with st.container(key="ask_col", gap="small"):
            with st.container(key="mascot", width="content"):
                st.image(GHOST_WAVE, width=80, alt="손을 흔드는 Hyuny")
                st.html(BUBBLE.format(cls="hyuny-bubble-m"))  # 휴대폰: 캐릭터 오른쪽 위 말풍선
            st.html(BUBBLE.format(cls="hyuny-bubble-d"))  # 데스크톱·태블릿: 입력창 위 말풍선
            prompt = st.chat_input(
                f"{profile['name']}에 대해 물어보세요", key="landing_input", submit_mode="disable"
            )
            # 칩이 많아도 잘리지 않게 폭을 꽉 채우고 줄바꿈한다
            with st.container(key="chips"):
                picked = suggestion_pills(list(SUGGESTIONS), "suggest_start", width="stretch")
    if picked and not prompt:
        prompt = SUGGESTIONS[picked]
    if prompt:
        landing.empty()
else:
    # ---------- 대화 화면: 지난 대화 + 아래쪽 입력창, 그 위에 아직 안 물어본 추천 질문 ----------
    for msg in messages:
        with st.chat_message(msg["role"], avatar=avatar(msg["role"])):
            if msg["role"] == "assistant":
                show_thought(msg.get("thought"))
            st.markdown(msg["content"])
            if msg["role"] == "assistant":
                show_tools(msg.get("tools", []), usage, tools_info)
                show_sources(msg.get("sources", []), projects, msg["id"])
                show_more(msg.get("more"))

    followup_slot = st.bottom.empty()  # 입력창 바로 위 자리 (입력창보다 먼저 만들어야 위에 놓인다)
    prompt = st.chat_input(
        f"{profile['name']}에 대해 물어보세요", key="chat_input", submit_mode="disable"
    )
    if not prompt:
        remaining = [label for label, q in SUGGESTIONS.items() if q not in asked]
        # 마지막 답변 id로 key를 만들어서, 새 답변이 오면 선택이 비워진 채로 다시 나온다
        key = f"suggest_{messages[-1]['id']}"
        if picked := st.session_state.get(key):
            prompt = SUGGESTIONS[picked]
        elif remaining:
            with followup_slot.container(key="chips"):
                suggestion_pills(remaining, key)

# ---------- 새 질문 처리 ----------
if prompt:
    # 직전 답변의 근거 작품 ("여기서 젤 잘한 건?"처럼 앞 답변을 가리키는 질문에 쓴다)
    context = next((m.get("sources", []) for m in reversed(messages) if m["role"] == "assistant"), [])
    messages.append({"id": uuid.uuid4().hex, "role": "user", "content": prompt})
    with st.chat_message("user", avatar=AVATAR_USER):
        st.markdown(prompt)

    result = mock_ai.ask(prompt, portfolio, context)  # AI 응답은 mock_ai.ask()만 호출한다
    msg_id = uuid.uuid4().hex
    with st.chat_message("assistant", avatar=AVATAR_HYUNY):
        thought = think(prompt, result, len(projects))  # 답하기 전 '생각 중' 표시
        show_thought(thought)
        st.write_stream(typing_effect(result["answer"]))
        show_tools(result.get("tools", []), usage, tools_info)
        show_sources(result["sources"], projects, msg_id)
        show_more(result.get("more"))

    messages.append(
        {
            "id": msg_id,
            "role": "assistant",
            "content": result["answer"],
            "sources": result["sources"],
            "tools": result.get("tools", []),
            "more": result.get("more"),
            "thought": thought,
        }
    )
    st.rerun()
