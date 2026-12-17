"""화면: Ask Hyuny 챗봇 UI.

데이터 처리는 backend.py, AI 응답은 mock_ai.ask()가 맡는다. 이 파일은 화면만 그린다.
색과 글꼴은 .streamlit/config.toml(어두운 보라 테마)에서 정한다.
"""

import base64
import html
import json
import time
import uuid
from collections.abc import Iterator
from contextlib import nullcontext
from pathlib import Path
from urllib.parse import quote
from typing import Any

import streamlit as st

import backend
import mock_ai

# 추천 질문 칩 아이콘. 글자와 질문은 언어별로 data/lang/<lang>.toml의 [ui.chips]에 있다 (순서도 그 파일 순서).
CHIP_ICONS = {
    "c3d": ":material/view_in_ar:",
    "service": ":material/devices:",
    "ai": ":material/auto_awesome:",
    "video": ":material/movie:",
    "launch": ":material/rocket_launch:",
    "leader": ":material/groups:",
    "branding": ":material/palette:",
    "tools": ":material/handyman:",
    "contact": ":material/mail:",
}

# 화면 꾸미기 CSS. key를 준 컨테이너가 만드는 .st-key-<key> 클래스만 겨냥한다.
# - hero: 첫 화면 큰 제목과 그 아래 설명 (가운데 정렬)
# - chips: 추천 질문 버튼 (어두운 둥근 칩, 가운데 정렬, 마우스를 올리면 보라 테두리)
# - detail_view: 상세 보기를 이미지 그 자체인 전체 화면 팝업으로
STYLE = """<style>
/* 오른쪽 위 언어 토글: 작게 */
/* 언어 토글: 대화가 길어져 스크롤해도 우측 상단에 고정 */
.st-key-lang_switch { position: fixed; top: 3.6rem; right: 1.5rem; width: auto !important; z-index: 999991; }
.st-key-lang_switch [data-testid="stButtonGroup"] { background: #120E1E; border-radius: .6rem; box-shadow: 0 4px 16px rgba(0,0,0,.45); }
.st-key-lang_switch button { padding: .15rem .7rem !important; min-height: 0 !important; }
.st-key-lang_switch button p { font-size: .8rem !important; }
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
/* 캐릭터 = 360° 회전 스프라이트(24컷 가로 한 줄). 보이는 컷은 MASCOT_JS가 background-position으로 고른다 */
.hyuny-sprite {
  width: 80px; aspect-ratio: 312 / 360; background: url(app/static/hyuny_spin.webp) 0 0 / 2400% 100% no-repeat;
  touch-action: none; user-select: none; -webkit-user-select: none;
}
/* 캐릭터 뒤 은은한 보라 빛 */
.st-key-mascot::before {
  content: ""; position: absolute; left: 50%; top: 60%; width: 110px; height: 110px;
  transform: translate(-50%, -50%); border-radius: 50%; pointer-events: none;
  background: radial-gradient(circle, rgba(124, 58, 237, .28) 0%, rgba(124, 58, 237, 0) 70%);
}
.st-key-mascot .hyuny-sprite {
  animation: hyuny-bob 3s ease-in-out infinite; transform-origin: 50% 100%;
  filter: drop-shadow(0 10px 18px rgba(124, 58, 237, .45)); cursor: pointer; position: relative;
}
.st-key-mascot:hover .hyuny-sprite { animation: hyuny-hop .6s ease-out; }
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
.st-key-mascot [data-testid="stElementContainer"]:has(.hyuny-js) { display: none !important; }

/* ---------- 캐릭터 확대 무대 (MASCOT_JS가 만든다) ---------- */
/* 뒤 화면을 어둡게 가리지 않는 투명한 판: 바깥을 누르면 닫힌다 */
.hyuny-stage { position: fixed; inset: 0; z-index: 1000000; cursor: zoom-out; }
.hyuny-big { position: absolute; will-change: transform; }
.hyuny-big-glow {
  position: absolute; left: 50%; top: 52%; width: 150%; aspect-ratio: 1; transform: translate(-50%, -50%);
  border-radius: 50%; pointer-events: none;
  background: radial-gradient(circle, rgba(124, 58, 237, .38) 0%, rgba(124, 58, 237, 0) 68%);
  animation: hyuny-pulse 2.4s ease-in-out infinite;
}
/* 바닥 그림자: 높이 뜨면 작고 옅어진다 (JS) */
.hyuny-big-shadow {
  position: absolute; left: 20%; width: 60%; bottom: -5%; height: 9%; border-radius: 50%; pointer-events: none;
  background: radial-gradient(closest-side, rgba(8, 5, 16, .75), rgba(8, 5, 16, 0));
}
/* 몸: 점프·찌그러짐·기울기를 JS 물리로 움직인다. 발밑을 기준으로 */
.hyuny-body { position: relative; transform-origin: 50% 100%; will-change: transform; }
.hyuny-big .hyuny-sprite {
  width: 100%; cursor: grab; filter: drop-shadow(0 18px 32px rgba(124, 58, 237, .5));
}
.hyuny-big .hyuny-sprite.grabbing { cursor: grabbing; }
/* 캐릭터 머리 위 말풍선 */
.hyuny-say {
  position: absolute; left: 50%; bottom: 100%; transform: translate(-50%, 0); margin-bottom: 6px;
  background: #2A2245; border: 1px solid #6D4FC2; border-radius: 12px; padding: .45rem .95rem;
  color: #ECE8F7; font-size: 1rem; white-space: nowrap; pointer-events: none;
  box-shadow: 0 0 18px rgba(124, 58, 237, .3); opacity: 0; transition: opacity .2s, transform .2s;
}
.hyuny-say.on { opacity: 1; transform: translate(-50%, -6px); }
.hyuny-hint {
  position: absolute; left: 50%; top: calc(100% + 1.6rem); transform: translateX(-50%); color: #B5ADCC;
  font-size: .8rem; white-space: nowrap; pointer-events: none; animation: hyuny-fade .4s ease-out backwards .5s;
  background: rgba(18, 14, 30, .85); border-radius: 999px; padding: .25rem .8rem;
}
/* 확대된 동안 원래 자리의 빛·반짝이는 숨긴다 */
.st-key-mascot.hyuny-away::before, .st-key-mascot.hyuny-away::after { visibility: hidden; }
.hyuny-spark { position: absolute; left: 50%; top: 50%; pointer-events: none; font-size: 1.2rem; color: #E9DFFF; }
@keyframes hyuny-pulse { 0%, 100% { opacity: .75; } 50% { opacity: 1; } }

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
  .st-key-mascot .hyuny-sprite { width: 124px; }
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
/* ---------- 근거 작품 썸네일: 전체화면 아이콘 없이, 누르면 작품 상세 팝업 ---------- */
[class*="st-key-thumb_"] { overflow: visible; }
[class*="st-key-thumb_"] [data-testid="stElementToolbar"] { display: none !important; }
[class*="st-key-thumb_"] [data-testid="stImage"] img { cursor: pointer; transition: filter .2s, transform .2s; }
[class*="st-key-thumb_"]:hover [data-testid="stImage"] img { filter: brightness(1.12); transform: translateY(-2px); }
/* 썸네일 클릭 스크립트가 든 html 칸은 자리를 차지하지 않게 */
[data-testid="stElementContainer"]:has(.hyuny-thumb-js) { display: none !important; }

/* ---------- 추천 짚기: 답변의 추천 1순위 카드(또는 인스타그램 버튼) 위로 Hyuny가 빼꼼 + 콕콕 ---------- */
/* key가 "pick_답변id"인 컨테이너 = 추천 대상. 캐릭터·말풍선이 잘리지 않게 넘침을 허용하고 위에 자리를 띄운다 */
[data-testid="stHorizontalBlock"]:has([class*="st-key-pick_"]) { margin-top: 42px; overflow: visible; }
[data-testid="stColumn"]:has([class*="st-key-pick_"]) { overflow: visible; }
[class*="st-key-pick_"] { position: relative; overflow: visible !important; }
[class*="st-key-pick_"]:has(a) { margin-top: 34px; }
/* 대상 강조: 얇은 보라 라인 + 은은한 외곽 빛 */
[class*="st-key-pick_"] [data-testid="stImage"] img {
  border-radius: 12px;
  box-shadow: 0 0 0 2px #8B5CF6, 0 0 0 4px rgba(167, 139, 250, .25), 0 0 26px rgba(124, 58, 237, .45);
}
[class*="st-key-pick_"] a { border-color: #8B5CF6 !important; box-shadow: 0 0 18px rgba(124, 58, 237, .45); }
/* 캐릭터가 든 html 칸은 자리를 차지하지 않고 대상 위에 겹친다 */
[class*="st-key-pick_"] [data-testid="stElementContainer"]:has(.hyuny-peek) {
  position: absolute; inset: 0; width: auto !important; pointer-events: none; z-index: 2;
}
/* 몸통 아래 평평한 선(그림 높이의 84%)을 대상 윗변에 맞춘다 → 양손이 윗변에 얹힌 모양 */
.hyuny-peek {
  position: absolute; top: 0; right: 9%; width: 72px; transform: translateY(-84%);
  transition: transform .45s cubic-bezier(.34, 1.56, .64, 1);
}
[class*="st-key-pick_"]:has(a) .hyuny-peek { width: 54px; right: 8px; }
/* 마우스를 올리면 스르륵 더 올라와 반긴다 */
[class*="st-key-pick_"]:hover .hyuny-peek { transform: translateY(calc(-84% - 5px)); }
.hyuny-peek img {
  display: block; width: 100%; filter: drop-shadow(0 4px 10px rgba(124, 58, 237, .45));
  animation: hyuny-poke 3.5s ease-in-out infinite;
}
/* 오른손이 닿는 윗변 지점에서 퍼지는 보라 파동 */
.hyuny-peek-ripple {
  position: absolute; left: 86%; top: 84%; width: 16px; height: 16px; margin: -8px 0 0 -8px;
  border-radius: 50%; border: 2px solid #A78BFA; opacity: 0; animation: hyuny-ripple 3.5s ease-out infinite;
}
/* 캐릭터 오른쪽 위 작은 말풍선 (꼬리는 왼쪽 아래) */
.hyuny-peek-say {
  position: absolute; left: 100%; bottom: 64%; margin-left: 4px; white-space: nowrap;
  background: #2A2245; border: 1px solid #6D4FC2; border-radius: 10px; padding: .22rem .65rem;
  color: #ECE8F7; font-size: .8rem; line-height: 1.4; box-shadow: 0 0 14px rgba(124, 58, 237, .3);
}
.hyuny-peek-say::after {
  content: ""; position: absolute; left: 8px; bottom: -5px; width: 8px; height: 8px; background: #2A2245;
  border-right: 1px solid #6D4FC2; border-bottom: 1px solid #6D4FC2; transform: rotate(45deg);
}
.hyuny-peek-say span { color: #A78BFA; }
/* 3.5초마다 아래로 살짝 두 번 콕콕 (2~3px) */
@keyframes hyuny-poke {
  0%, 62%, 100% { transform: translateY(0); } 68% { transform: translateY(3px); } 74% { transform: translateY(0); }
  80% { transform: translateY(3px); } 86% { transform: translateY(0); }
}
/* 첫 번째 콕에 맞춰 한 번 퍼졌다 사라짐 */
@keyframes hyuny-ripple {
  0%, 66% { opacity: 0; transform: scale(.3); } 68% { opacity: .9; transform: scale(.4); }
  92%, 100% { opacity: 0; transform: scale(2.6); }
}
/* 좁은 화면(카드가 한 줄에 하나): 말풍선을 캐릭터 왼쪽 위로 옮겨 화면 밖으로 안 나가게 */
@media (max-width: 640px) {
  [class*="st-key-pick_"]:not(:has(a)) .hyuny-peek-say { left: auto; right: 100%; margin: 0 4px 0 0; }
  [class*="st-key-pick_"]:not(:has(a)) .hyuny-peek-say::after { left: auto; right: 8px; }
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
  .st-key-mascot .hyuny-sprite, .st-key-mascot:hover .hyuny-sprite, .st-key-mascot::before, .st-key-mascot::after,
  .hyuny-bubble, .hyuny-big-glow, .hyuny-hint, .hyuny-peek img { animation: none !important; }
  /* 추천 짚기: 움직임·파동 없이 멈춘 상태로 */
  .hyuny-peek-ripple { display: none; }
  .hyuny-peek, [class*="st-key-pick_"]:hover .hyuny-peek { transition: none; transform: translateY(-84%); }
  /* 회전 없이 은은한 보라 테두리 빛만 */
  .stChatMessage:has(.st-key-thinking) > [data-testid="stChatMessageAvatarImage"] {
    animation: none;
    background: radial-gradient(closest-side, #1C1630 76%, transparent 79%), rgba(124, 58, 237, .7);
  }
}
</style>"""

# 첫 화면 캐릭터: 360° 회전 스프라이트 static/hyuny_spin.webp (24컷, 0번이 정면).
# 회전 시트에서 tools/make_sprite.py로 만든다. 주소는 config.toml의 enableStaticServing으로 열린다
MASCOT = '<div class="hyuny-sprite" role="img" aria-label="{alt}"{style}></div>'
SPRITE_FILE = Path(__file__).parent / "static" / "hyuny_spin.webp"

# 근거 작품 썸네일 클릭 → 같은 작품의 상세 버튼(key "detail_답변id_작품id")을 눌러 팝업을 연다.
# 썸네일 칸 key는 "thumb_답변id_작품id"라 끝부분이 같다. document에 한 번만 연결한다.
# 주의: 이 스크립트에는 꺾쇠(작다 기호)를 쓰지 않는다 (HTML 안전 검사에 걸리지 않게)
THUMB_JS = """<div class="hyuny-thumb-js"></div><script>
(() => {
  if (window.__hyunyThumbs) return;
  window.__hyunyThumbs = true;
  document.addEventListener("click", (e) => {
    const img = e.target.closest && e.target.closest('[class*="st-key-thumb_"] [data-testid="stImage"] img');
    if (!img) return;
    const box = img.closest('[class*="st-key-thumb_"]');
    const cls = [...box.classList].find((c) => c.startsWith("st-key-thumb_"));
    const btn = cls && document.querySelector(".st-key-detail_" + cls.slice("st-key-thumb_".length) + " button");
    if (btn) { e.preventDefault(); btn.click(); }
  });
})();
</script>"""

# 추천 짚기: 카드 뒤에서 빼꼼 내민 Hyuny (assets/hyuny_peek.png, tools/make_peek.py로 배경 제거)
PEEK = (
    '<div class="hyuny-peek"><img src="{src}" alt=""><span class="hyuny-peek-ripple"></span>'
    '<div class="hyuny-peek-say">{text} <span>✦</span></div></div>'
)


@st.cache_resource
def peek_src() -> str:
    """빼꼼 캐릭터를 글 속 이미지(data URI)로. 화면 폭 72px의 2배(144px)로 줄여 WebP로 가볍게."""
    from io import BytesIO

    from PIL import Image

    img = Image.open(Path(__file__).parent / "assets" / "hyuny_peek.png")
    img = img.resize((144, round(img.height * 144 / img.width)), Image.LANCZOS)
    buf = BytesIO()
    img.save(buf, "WEBP", quality=90)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


def peek() -> None:
    """추천 대상 위에 빼꼼 캐릭터 + 말풍선 (지금 언어로). pick_ 컨테이너 안에서 부른다."""
    st.html(PEEK.format(src=peek_src(), text=html.escape(t("pick_say"))))


@st.cache_resource
def sprite_style() -> str:
    """정적 파일 주소가 꺼져 있으면(설정 바꾸기 전에 켠 서버 등) 이미지를 글 속에 직접 넣는다.
    켜져 있으면 CSS의 app/static 주소를 그대로 쓴다 (빈 문자열)."""
    if st.get_option("server.enableStaticServing"):
        return ""
    data = base64.b64encode(SPRITE_FILE.read_bytes()).decode()
    return f' style="background-image: url(data:image/webp;base64,{data})"'
ASSETS = Path(__file__).parent / "assets"
# 대화 프로필 사진: Hyuny는 유령 얼굴, 사용자는 후드티 곰
AVATAR_HYUNY = str(ASSETS / "avatar_hyuny.png")
AVATAR_USER = str(ASSETS / "avatar_user.png")

# 포트폴리오 사이트 버튼 잠금 (사이트 정리 중이라 눌러도 이동하지 않게). 열려면 False로
SITE_LOCKED = True

# 첫 화면 말풍선 (cls로 데스크톱용/휴대폰용을 나눈다)
BUBBLE = '<div class="hyuny-bubble {cls}">{text} <span>✦</span></div>'

# 캐릭터 움직임 (st.html 스크립트, 한 번만 연결되고 화면이 다시 그려져도 중복 없음. 대사는 매번 그 언어로 갱신)
# - 작은 캐릭터: 마우스 쪽으로 고개를 돌린다(360° 스프라이트 컷을 바꿈). 마우스가 없으면 가끔 두리번
# - 누르면: 제자리에서 화면 가운데로 커지며 나온다 (뒤 화면은 가리지 않음). 바깥·Esc로 돌아간다
# - 큰 캐릭터: 좌우로 끌면 돌아가고 놓으면 관성으로 돌다 멈춘다. 가만히 두면 다시 사용자 쪽을 본다
# - 탭하면: 빙글 돌기·점프·두 번 점프·흔들기·부끄러워 돌아서기·말랑 눌림 중 하나 + 반짝이 + 말풍선
# - 점프는 중력, 착지 찌그러짐·기울기는 스프링으로 계산해서 자연스럽게 출렁인다. 바닥 그림자는 높이에 따라
# 주의: 이 스크립트에는 꺾쇠(작다 기호)를 쓰지 않는다 (HTML 안전 검사에 걸리지 않게)
MASCOT_JS = """<div class="hyuny-js"></div><script>
(() => {
  window.__hyunyLines = __LINES__;
  window.__hyunyHint = __HINT__;
  if (window.__hyunyBound) return;
  window.__hyunyBound = true;
  const doc = document;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const N = 24;            // 스프라이트 컷 수 (0 = 정면, 한 컷 = 15도)
  const PX = 9;            // 드래그 9px마다 한 컷
  const SPARKS = ["✦", "★", "♥", "✧", "✨"];
  const ACTS = ["spin", "hop", "double", "wiggle", "shy", "squish"];
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const wrap = (a) => ((Math.round(a) % N) + N) % N;
  const show = (el, a) => { el.style.backgroundPosition = (wrap(a) * 100 / (N - 1)) + "% 0"; };
  // 목표 각도를 지금 각도에서 가장 가까운 바퀴로 맞춘다 (한 바퀴 빙 돌아가지 않게)
  const near = (t, a) => t + N * Math.round((a - t) / N);
  const pick = (n, last) => { let i = Math.floor(Math.random() * n); if (n > 1 && i === last) i = (i + 1) % n; return i; };

  // 마우스 위치 (마우스가 없는 휴대폰이면 null)
  let mx = null, lastMove = 0;
  doc.addEventListener("pointermove", (e) => {
    if (e.pointerType === "mouse") { mx = e.clientX; lastMove = performance.now(); }
  }, { passive: true });
  // 캐릭터 중심보다 마우스가 왼쪽이면 + (캐릭터가 왼쪽을 봄), 오른쪽이면 -. 최대 5컷(75도)
  const look = (rect, range) => mx === null ? 0 : clamp((rect.left + rect.width / 2 - mx) / range, -1, 1) * 5;

  // ---------- 작은 캐릭터 ----------
  let sa = 0, glance = 0, nextGlance = 0;
  function tickSmall(now) {
    const el = doc.querySelector(".st-key-mascot .hyuny-sprite");
    if (!el || B) return;
    if (now - lastMove > 4000) {   // 마우스가 멈춰 있으면 가끔 두리번
      if (now > nextGlance) { glance = Math.random() > 0.45 ? 0 : (Math.random() * 6 - 3); nextGlance = now + 2200 + Math.random() * 3000; }
    } else glance = look(el.getBoundingClientRect(), 420);
    sa += (near(glance, sa) - sa) * (reduce ? 1 : 0.07);
    show(el, sa);
  }

  // ---------- 큰 캐릭터 ----------
  let B = null, lastAct = -1, lastLine = -1, sayTimer = 0;

  // 작은 캐릭터 자리 → 가운데 큰 자리로 옮길 때의 변환값 (FLIP)
  function fromSmall(big, small) {
    const r = small.getBoundingClientRect(), b = big.getBoundingClientRect();
    const dx = (r.left + r.width / 2) - (b.left + b.width / 2);
    const dy = (r.top + r.height / 2) - (b.top + b.height / 2);
    return "translate(" + dx + "px," + dy + "px) scale(" + (r.width / b.width) + ")";
  }
  const mk = (cls, parent) => { const d = doc.createElement("div"); d.className = cls; if (parent) parent.append(d); return d; };

  function open(small) {
    if (B) return;
    const W = Math.min(300, window.innerWidth * 0.62), H = W * 360 / 312;
    const stage = mk("hyuny-stage");
    const big = mk("hyuny-big", stage);
    big.style.width = W + "px";
    big.style.left = (window.innerWidth - W) / 2 + "px";
    big.style.top = (window.innerHeight - H) / 2 - 10 + "px";
    mk("hyuny-big-glow", big);
    const shadow = mk("hyuny-big-shadow", big);
    const body = mk("hyuny-body", big);
    const el = mk("hyuny-sprite", body);
    el.setAttribute("role", "img"); el.setAttribute("aria-label", small.getAttribute("aria-label") || "Hyuny");
    el.style.backgroundImage = getComputedStyle(small).backgroundImage;   // 작은 캐릭터와 같은 이미지 (글 속 이미지일 때도)
    const say = mk("hyuny-say", body);
    mk("hyuny-hint", big).textContent = window.__hyunyHint;
    doc.body.append(stage);
    B = { stage, big, shadow, body, el, say, small, a: sa, va: 0, drag: null, dragV: 0,
          y: 0, vy: 0, hops: 0, sq: 0, sqv: 0, rz: 0, rzv: 0, pose: null, touched: performance.now() };
    show(el, B.a);
    small.style.visibility = "hidden";
    const home = small.closest(".st-key-mascot");
    if (home) home.classList.add("hyuny-away");
    // 작은 자리에서 출발해 통통 튀며 가운데로
    big.style.transform = fromSmall(big, small);
    big.getBoundingClientRect();
    big.style.transition = reduce ? "none" : "transform .6s cubic-bezier(.34,1.56,.64,1)";
    big.style.transform = "none";
    setTimeout(() => { if (B) { talk(); if (!reduce) { B.vy = -9; B.sqv += 0.06; } } }, reduce ? 0 : 480);

    el.addEventListener("pointerdown", (e) => {
      e.preventDefault(); e.stopPropagation();
      try { el.setPointerCapture(e.pointerId); } catch (err) { /* 캡처가 안 되는 환경이어도 계속 */ }
      B.drag = { x: e.clientX, last: e.clientX, a0: B.a, moved: 0 };
      B.dragV = 0; B.va = 0; B.pose = null;
      el.classList.add("grabbing");
    });
    el.addEventListener("pointermove", (e) => {
      if (!B || !B.drag) return;
      const dx = e.clientX - B.drag.x;
      B.drag.moved = Math.max(B.drag.moved, Math.abs(dx));
      B.a = B.drag.a0 - dx / PX;    // 오른쪽으로 끌면 캐릭터 기준 왼쪽으로 돈다
      B.dragV = B.dragV * 0.5 + (e.clientX - B.drag.last) * 0.5;
      B.drag.last = e.clientX;
    });
    const up = () => {
      if (!B || !B.drag) return;
      const moved = B.drag.moved;
      B.drag = null; el.classList.remove("grabbing");
      B.touched = performance.now();
      if (6 > moved) play(); else B.va = clamp(-B.dragV / PX, -2.5, 2.5);   // 놓은 속도 그대로 관성 회전
    };
    el.addEventListener("pointerup", up);
    el.addEventListener("pointercancel", up);
    el.addEventListener("click", (e) => e.stopPropagation());
    stage.addEventListener("click", close);
  }

  function close() {
    if (!B) return;
    const { stage, big, small } = B;
    B = null;
    const hint = stage.querySelector(".hyuny-hint"); if (hint) hint.remove();
    const done = () => {
      stage.remove(); small.style.visibility = "";
      const home = small.closest(".st-key-mascot");
      if (home) home.classList.remove("hyuny-away");
    };
    if (reduce || !small.isConnected) return done();
    big.style.transition = "transform .4s cubic-bezier(.5,0,.75,0)";
    big.style.transform = fromSmall(big, small);
    setTimeout(done, 400);
  }

  // 탭: 매번 다른 동작 + 반짝이 + 말풍선
  function play() {
    talk();
    if (reduce) return;
    burst();
    const act = ACTS[lastAct = pick(ACTS.length, lastAct)];
    const dir = Math.random() > 0.5 ? 1 : -1;
    if (act === "spin") { B.va = dir * 1.25; B.vy = -7; }                // 한 바퀴 빙글 (마찰로 멈춤)
    else if (act === "hop") { B.vy = -16; B.sqv += 0.1; }                // 높이 점프
    else if (act === "double") { B.vy = -11; B.hops = 1; B.sqv += 0.08; } // 콩콩 두 번
    else if (act === "wiggle") { B.rzv += dir * 7; }                     // 좌우로 흔들
    else if (act === "shy") { B.pose = { a: near(12, B.a), until: performance.now() + 1300 }; B.vy = -5; }  // 부끄러워 뒤돌기
    else { B.sqv -= 0.17; }                                              // 말랑하게 눌림
  }

  function talk() {
    const lines = window.__hyunyLines || [];
    if (!B || !lines.length) return;
    B.say.textContent = lines[lastLine = pick(lines.length, lastLine)];
    B.say.classList.add("on");
    clearTimeout(sayTimer);
    const say = B.say;
    sayTimer = setTimeout(() => say.classList.remove("on"), 3200);
  }

  function burst() {
    for (let i = 0; i !== 10; i++) {
      const s = doc.createElement("span"); s.className = "hyuny-spark";
      s.textContent = SPARKS[i % SPARKS.length];
      s.style.color = ["#E9DFFF", "#A78BFA", "#F0ABFC", "#C4B5FD"][i % 4];
      B.body.append(s);
      const ang = (Math.PI * 2 * i) / 10 + Math.random() * 0.5, dist = 90 + Math.random() * 70;
      s.animate([
        { transform: "translate(-50%,-50%) scale(.4)", opacity: 1 },
        { transform: "translate(calc(-50% + " + Math.cos(ang) * dist + "px), calc(-50% + " + Math.sin(ang) * dist + "px)) scale(1.1) rotate(" + (Math.random() * 180) + "deg)", opacity: 0 }
      ], { duration: 700 + Math.random() * 300, easing: "cubic-bezier(.2,.8,.3,1)" }).onfinish = () => s.remove();
    }
  }

  function tickBig(now) {
    if (!B) return;
    // 회전: 끄는 중이 아니면 관성 → 멈추면 사용자(마우스) 쪽으로 천천히 돌아본다
    if (!B.drag) {
      if (B.pose && now > B.pose.until) { B.pose = null; B.touched = now; }
      if (B.pose) B.a += (B.pose.a - B.a) * 0.12;
      else {
        B.a += B.va; B.va *= 0.955;
        if (Math.abs(B.va) * 20 > 1) B.touched = now; else B.va = 0;
        if (now - B.touched > 900) B.a += (near(look(B.big.getBoundingClientRect(), 360), B.a) - B.a) * 0.05;
      }
    }
    // 점프: 중력. 착지하면 속도만큼 찌그러지고, 두 번 점프면 한 번 더
    if (B.y !== 0 || B.vy !== 0) {
      B.vy += 0.9; B.y += B.vy;
      if (B.y >= 0) {
        B.sqv -= Math.min(B.vy * 0.016, 0.28); B.y = 0; B.vy = 0;
        if (B.hops) { B.hops--; B.vy = -11; B.sqv += 0.06; }
      }
    }
    // 스프링: 찌그러짐(sq), 기울기(rz). 끌거나 돌 때는 그 방향으로 몸이 기운다
    B.sqv += -B.sq * 0.22; B.sqv *= 0.8; B.sq += B.sqv;
    const lean = B.drag ? clamp(B.dragV * 1.4, -14, 14) : clamp(-B.va * 7, -12, 12);
    B.rzv += (lean - B.rz) * 0.12; B.rzv *= 0.8; B.rz += B.rzv;
    const bob = reduce ? 0 : Math.sin(now / 480) * 7;
    B.body.style.transform = "translateY(" + (B.y + bob) + "px) rotate(" + B.rz + "deg) scale(" + (1 - B.sq * 0.6) + "," + (1 + B.sq) + ")";
    const h = clamp(-(B.y + bob) / 150, 0, 1);   // 바닥에서 뜬 높이 (0~1)
    B.shadow.style.transform = "scale(" + (1 - h * 0.5) + ")";
    B.shadow.style.opacity = 1 - h * 0.6;
    show(B.el, B.a);
  }

  function tick(now) { tickSmall(now); tickBig(now); requestAnimationFrame(tick); }
  requestAnimationFrame(tick);

  doc.addEventListener("click", (e) => {
    const el = e.target.closest && e.target.closest(".st-key-mascot .hyuny-sprite");
    if (el) { e.preventDefault(); e.stopPropagation(); open(el); }
  }, true);
  doc.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
})();
</script>"""

st.set_page_config(page_title="Ask Hyuny", page_icon=":material/forum:")

# ---------- 언어 ----------
# 오른쪽 위 토글로 고른 언어. session_state에 두어 화면이 다시 그려져도 유지된다 (기본 한국어).
if "lang" not in st.session_state:
    st.session_state.lang = backend.DEFAULT_LANG
    st.session_state.lang_last = backend.DEFAULT_LANG
lang: str = st.session_state.lang or st.session_state.lang_last


def keep_lang() -> None:
    """언어 토글에서 지금 언어를 다시 눌러 선택이 풀리면 원래 언어로 되돌린다."""
    if st.session_state.lang is None:
        st.session_state.lang = st.session_state.lang_last
    st.session_state.lang_last = st.session_state.lang


def t(key: str, **values: Any) -> str:
    """지금 언어의 화면 글자 (data/lang/<lang>.toml의 [ui]). 없으면 한국어."""
    ui = backend.load_lang(lang).get("ui", {})
    text = ui.get(key, backend.load_lang(backend.DEFAULT_LANG)["ui"].get(key, key))
    return text.format(**values) if values else text


def chips(language: str) -> dict[str, str]:
    """추천 질문 칩 {아이콘+라벨: 질문} (그 언어로)."""
    table = backend.load_lang(language).get("ui", {}).get("chips", {})
    return {f"{CHIP_ICONS.get(k, '')} {c['label']}": c["q"] for k, c in table.items()}


SUGGESTIONS = chips(lang)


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
    """답변을 조금씩 보여 줘서 AI가 말하는 느낌을 낸다.
    띄어쓰기가 있는 언어는 한 단어씩, 중국어·일본어는 세 글자씩."""
    if lang in ("zh", "ja"):
        for i in range(0, len(text), 3):
            yield text[i : i + 3]
            time.sleep(0.02)
        return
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
        with slot, st.spinner(t("searching")):
            time.sleep(0.4)
        slot.empty()
        return 0.0
    found = len(result["sources"])
    if result.get("think"):
        # 주제에서 벗어난 질문·답하기 어려운 질문: 데이터에 적힌 '고민' 문장을 보여 준다
        steps = [*result["think"], t("step_related", n=found) if found else t("step_arrange")]
        label = t("pondering")
    else:
        steps = [
            t("step_understand"),
            t("step_scan", n=project_count),
            t("step_found", n=found) if found else t("step_compose"),
        ]
        label = t("thinking")
    start = time.perf_counter()
    # key="thinking": 이 상자가 있는 동안만 프로필 아바타에 보라색 로딩 링이 돈다 (CSS)
    with slot.container(key="thinking"), st.status(label, expanded=True) as status:
        for step in steps:
            st.write(step)
            time.sleep(0.6)
        status.update(label=t("think_done"), state="complete", expanded=False)
    slot.empty()  # 생각 과정 상자는 지우고, 걸린 시간만 아래 캡션으로 남긴다
    return round(time.perf_counter() - start, 1)


def show_thought(seconds: float | None) -> None:
    """어려운 질문에 답할 때 생각한 시간을 작게 보여 준다."""
    if seconds:
        st.caption(f":material/psychology: {t('thought', s=seconds)}")


def show_detail(project: dict[str, Any]) -> None:
    """전체 화면 팝업: 영상이 있는 작품은 유튜브 영상을 먼저, 그 아래 상세 이미지를 보여 준다.
    아래로 스크롤해서 보고, ✕나 Esc로 닫는다. (포트폴리오 사이트의 작품 팝업과 같은 순서)"""

    def body() -> None:
        with st.container(key="detail_view", gap=None):
            if project.get("video"):
                st.video(project["video"], width="stretch")
            st.image(project["detail_image"], width="stretch", alt=t("detail_alt", title=project["title"]))

    st.dialog(project["title"], width=4000)(body)()


def show_sources(ids: list[str], projects: dict[str, dict[str, Any]], msg_id: str, pick: str | None = None) -> None:
    """근거 작품의 썸네일과 상세 보기 버튼을 보여 준다.
    pick: 추천 작품 id. 그 카드는 보라 테두리로 강조하고 Hyuny가 위에서 빼꼼 짚어 준다."""
    items = [projects[i] for i in ids if i in projects]
    if not items:
        return
    st.caption(t("sources", n=len(items)))
    # 3개씩 줄을 나눠 그린다. 줄마다 이미지 줄과 버튼 줄을 따로 그려서,
    # 이미지 높이가 달라도 버튼이 한 줄로 맞춰진다. 칸 수는 항상 3이라 작품 크기가 같다.
    per_row = 3
    for start in range(0, len(items), per_row):
        row = items[start : start + per_row]
        for col, p in zip(st.columns(per_row), row):
            # 썸네일을 누르면 아래 같은 작품의 상세 버튼을 대신 눌러 준다 (THUMB_JS, key 끝부분이 같다)
            with col.container(key=f"thumb_{msg_id}_{p['id']}"):
                if p["id"] == pick:
                    with st.container(key=f"pick_{msg_id}"):
                        st.image(p["image"], width="stretch", alt=p["title"])
                        peek()
                else:
                    st.image(p["image"], width="stretch", alt=p["title"])
        for col, p in zip(st.columns(per_row), row):
            has_video = bool(p.get("video"))
            if col.button(
                p["title"],
                icon=":material/play_circle:" if has_video else ":material/zoom_in:",
                type="tertiary",  # 마우스를 올려도 설명 풍선은 띄우지 않는다 (사용자 요청)
                key=f"detail_{msg_id}_{p['id']}",
            ):
                show_detail(p)


def show_more(more: dict[str, Any] | None, msg_id: str = "", pick: str | None = None) -> None:
    """답변 맨 아래 안내 문장과 바로가기 버튼 (인스타그램, 이메일, 사이트 등).
    pick이 "more"면 첫 번째 버튼(AI 답변의 인스타그램)을 Hyuny가 짚어 준다."""
    if not more:
        return
    if more.get("text"):
        st.markdown(more["text"])
    links = more.get("links", [])
    if links:
        with st.container(horizontal=True, gap="small", wrap=True):
            for i, link in enumerate(links):
                locked = SITE_LOCKED and link["url"] == profile.get("site")
                picked = pick == "more" and i == 0
                with st.container(key=f"pick_{msg_id}", width="content") if picked else nullcontext():
                    st.link_button(
                        link["label"], link["url"], icon=link.get("icon"),
                        disabled=locked, help=t("site_locked") if locked else None,
                    )
                    if picked:
                        peek()


def avatar(role: str) -> str:
    """대화 프로필 사진: Hyuny 답변은 유령 얼굴, 사용자 질문은 곰."""
    return AVATAR_HYUNY if role == "assistant" else AVATAR_USER


def inquiry_dialog(email: str) -> None:
    """이메일 문의 팝업: 제목·내용을 적으면 메일 앱이 그 내용으로 열린다. (외부 API 없이 mailto 링크만 쓴다)
    팝업 제목도 언어를 따라가도록 열 때마다 만든다."""

    def body_fn() -> None:
        # key: 이 팝업만 화면 가운데 + 검은 60% 배경으로 꾸미는 CSS 표시
        with st.container(key="inquiry_view"):
            st.caption(t("inquiry_caption", name=profile["name"]))
            st.text_input(t("inquiry_to"), email, disabled=True)
            subject = st.text_input(t("inquiry_subject"), placeholder=t("inquiry_subject_ph"))
            body = st.text_area(t("inquiry_body"), placeholder=t("inquiry_body_ph"), height=140)
            url = f"mailto:{email}?subject={quote(subject or t('inquiry_default_subject'))}&body={quote(body)}"
            st.link_button(t("inquiry_send"), url, icon=":material/send:", type="primary", width="stretch")

    st.dialog(t("inquiry"))(body_fn)()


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
                st.image(tool_icon(name, tool), width=48, alt=t("tool_alt", name=name))
                with st.container(gap=None):
                    group = f" :violet-badge[{tool['group']}]" if tool.get("group") else ""
                    st.markdown(f"**{name}**{group}")
                    if tool.get("desc"):
                        st.caption(tool["desc"])
                    if titles:
                        more = t("tool_more") if len(titles) > 2 else ""
                        st.caption(t("tool_projects", n=len(titles), titles=", ".join(titles[:2]) + more))


def suggestion_pills(options: list[str], key: str, width: str = "content") -> str | None:
    """추천 질문 칩. 고른 라벨을 돌려준다."""
    return st.pills(t("suggest_label"), options, label_visibility="collapsed", key=key, width=width)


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
# 지금 언어의 칩 이름으로 보이게, 모든 언어의 질문을 지금 언어의 라벨로 잇는다.
_chip_keys = list(backend.load_lang(backend.DEFAULT_LANG)["ui"]["chips"])
_here = backend.load_lang(lang).get("ui", {}).get("chips", {})
QUESTION_LABELS = {
    c["q"]: _here.get(k, c)["label"]
    for language in backend.LANGS
    for k, c in backend.load_lang(language).get("ui", {}).get("chips", {}).items()
    if k in _chip_keys
}


def chat_title(msgs: list[dict[str, Any]]) -> str:
    """대화 제목: 첫 질문이 추천 질문이면 칩 이름, 작품 하나를 물었으면 그 작품 이름,
    아니면 첫 질문을 짧게 다듬는다."""
    first_q = next((m["content"] for m in msgs if m["role"] == "user"), t("new_chat"))
    if first_q in QUESTION_LABELS:
        return QUESTION_LABELS[first_q]
    first_a = next((m for m in msgs if m["role"] == "assistant"), {})
    sources = first_a.get("sources", [])
    if len(sources) == 1 and sources[0] in projects:
        return t("chat_about", title=projects[sources[0]]["title"].split(":")[0].strip())
    text = first_q.strip().rstrip("?!.~ ")
    return text if len(text) <= 18 else text[:18].rstrip() + "…"


# ---------- 준비 ----------

portfolio = load_portfolio(backend.DATA_PATH.stat().st_mtime)
profile = backend.localized_profile(portfolio, lang)  # 업데이트 안내 등을 지금 언어로
projects = backend.filled_projects(portfolio)
tools_info = backend.localized_tools(load_tools(backend.TOOLS_PATH.stat().st_mtime), lang)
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
st.html(THUMB_JS, unsafe_allow_javascript=True)  # 썸네일 클릭 → 작품 상세 팝업

# ---------- 사이드바 ----------
with st.sidebar:
    st.button(t("new_chat"), key="new_chat", icon=":material/edit_square:", width="stretch", on_click=reset_chat)

    st.caption(t("today"))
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
                    help=t("question_count", n=count),
                    on_click=open_chat,
                    args=(cid,),
                )
    else:
        st.caption(t("no_chats"))

    st.space("large")
    st.divider()
    st.markdown(f"**{profile['name']}**")
    st.caption(profile["headline"])
    st.link_button(
        t("site_button"), profile["site"], icon=":material/open_in_new:", width="stretch",
        disabled=SITE_LOCKED, help=t("site_locked") if SITE_LOCKED else None,
    )
    with st.container(horizontal=True, gap="xsmall"):
        for link in profile.get("links", []):
            st.link_button(link["label"], link["url"], icon=link.get("icon"), type="tertiary")

    # 맨 아래 작은 빨간 '1:1 문의하기' 버튼 → 이메일 문의 팝업
    email = next((l["url"].removeprefix("mailto:") for l in profile.get("links", []) if l["url"].startswith("mailto:")), "")
    if email:
        st.space("small")
        with st.container(key="inquiry", width="content"):
            if st.button(t("inquiry"), key="inquiry_btn", icon=":material/support_agent:", type="secondary"):
                inquiry_dialog(email)

# 오른쪽 위 언어 토글 (한국어 / English / 中文 / 日本語)
with st.container(key="lang_switch", horizontal=True, horizontal_alignment="right"):
    st.segmented_control(
        t("lang_label"), list(backend.LANGS), format_func=backend.LANGS.get, key="lang",
        label_visibility="collapsed", on_change=keep_lang,
    )

# 사이드바를 접었을 때(태블릿·휴대폰)만 보이는 떠 있는 버튼 (보이기/위치는 CSS)
with st.container(key="fab_new", width="content"):
    st.button(t("new_chat"), key="new_chat_top", icon=":material/edit_square:", on_click=reset_chat)
if email:
    with st.container(key="fab_inquiry", width="content"):
        if st.button(t("inquiry"), key="inquiry_btn_top", icon=":material/support_agent:"):
            inquiry_dialog(email)

if not projects:
    st.warning(t("empty_body"), title=t("empty_title"))

prompt: str | None = None

if not messages:
    # ---------- 첫 화면: 가운데에 제목 | 설명, 그 아래 입력창과 추천 질문 ----------
    landing = st.empty()  # 질문이 들어오면 통째로 치운다
    with landing.container(key="landing"):  # key: 화면 크기별 배치를 바꾸는 CSS 표시
        st.space(70)  # 위쪽 여백: 제목·입력창·칩 묶음이 화면 가운데쯤 오도록 (언어 토글 줄 높이만큼 줄임)
        # 제목 아래에 설명을 쌓고, 둘 다 가운데 정렬
        with st.container(key="hero", horizontal_alignment="center", gap=32):  # 제목과 설명 사이 간격 (px)
            # anchor=False: 제목 옆 링크 아이콘 자리를 없애서 설명과 정확히 가운데가 맞게
            st.title("Ask Hyuny", width="content", text_alignment="center", anchor=False)
            with st.container(horizontal_alignment="center", gap="small"):
                st.markdown(t("hero_desc", name=profile["name"]), text_alignment="center")
                # 아직 올라오지 않은 작업 안내 (portfolio.toml의 update_note): 설명 바로 밑에 작게
                if note := profile.get("update_note"):
                    with st.container(key="hero_note", width="content"):
                        st.markdown(f":material/schedule: {note}", text_alignment="center")
        # 말풍선 / 입력창 / 추천 칩을 위아래로 쌓고, Hyuny는 그 묶음 바깥 왼쪽에 띄운다
        # (CSS position:absolute라서 입력창·칩의 폭은 그대로다)
        with st.container(key="ask_col", gap="small"):
            with st.container(key="mascot", width="content"):
                # 360° 회전 스프라이트 (크기는 CSS .hyuny-sprite, 보이는 각도는 MASCOT_JS가 정한다)
                st.html(MASCOT.format(alt=html.escape(t("mascot_alt")), style=sprite_style()))
                st.html(BUBBLE.format(cls="hyuny-bubble-m", text=t("bubble")))  # 휴대폰: 캐릭터 오른쪽 위 말풍선
                # 캐릭터 클릭 → 가운데로 커지고 누를 때마다 다른 동작 (대사는 지금 언어로)
                st.html(
                    MASCOT_JS.replace("__LINES__", json.dumps(t("mascot_lines"), ensure_ascii=False)).replace(
                        "__HINT__", json.dumps(t("mascot_hint"), ensure_ascii=False)
                    ),
                    unsafe_allow_javascript=True,
                )
            st.html(BUBBLE.format(cls="hyuny-bubble-d", text=t("bubble")))  # 데스크톱·태블릿: 입력창 위 말풍선
            prompt = st.chat_input(
                t("placeholder", name=profile["name"]), key="landing_input", submit_mode="disable"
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
                show_sources(msg.get("sources", []), projects, msg["id"], msg.get("pick"))
                show_more(msg.get("more"), msg["id"], msg.get("pick"))

    followup_slot = st.bottom.empty()  # 입력창 바로 위 자리 (입력창보다 먼저 만들어야 위에 놓인다)
    prompt = st.chat_input(t("placeholder", name=profile["name"]), key="chat_input", submit_mode="disable")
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

    result = mock_ai.ask(prompt, portfolio, context, lang)  # AI 응답은 mock_ai.ask()만 호출한다 (지금 언어로)
    msg_id = uuid.uuid4().hex
    with st.chat_message("assistant", avatar=AVATAR_HYUNY):
        thought = think(prompt, result, len(projects))  # 답하기 전 '생각 중' 표시
        show_thought(thought)
        st.write_stream(typing_effect(result["answer"]))
        show_tools(result.get("tools", []), usage, tools_info)
        show_sources(result["sources"], projects, msg_id, result.get("pick"))
        show_more(result.get("more"), msg_id, result.get("pick"))

    messages.append(
        {
            "id": msg_id,
            "role": "assistant",
            "content": result["answer"],
            "sources": result["sources"],
            "tools": result.get("tools", []),
            "more": result.get("more"),
            "pick": result.get("pick"),  # 추천 짚기 대상 (작품 id 또는 "more")
            "thought": thought,
        }
    )
    st.rerun()
