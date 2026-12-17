"""AI 응답: 키워드 규칙으로 만든 가짜 AI. 외부 API를 부르지 않는다.

app.py는 ask()만 호출한다. 나중에 진짜 AI로 바꿀 때도 ask()의 입력과 반환 형식은
그대로 두고 안쪽만 바꾸면 된다.

언어: ask(..., lang="en")처럼 언어를 주면 답변 문장을 그 언어로 만든다.
문장 틀은 data/lang/<lang>.toml의 [msg], 작품·질문 유형 번역도 같은 파일에 있다.
'출시했는지, 팀 리더였는지' 같은 판단은 언어와 상관없이 한국어 원본 데이터(flags)로 한다.
"""

import ast
import re
import zlib
from contextvars import ContextVar
from datetime import date, datetime, timedelta, timezone
from typing import Any, NotRequired, TypedDict

from backend import (
    DEFAULT_LANG,
    OVERVIEW_COUNT,
    load_intents,
    load_lang,
    localized_profile,
    localized_projects,
    profile_links,
    tool_usage,
)

# 한국 시간 (추가 설치 없이 쓰려고 고정 +9시간으로 둔다)
KST = timezone(timedelta(hours=9))

# 지금 답하는 언어. Streamlit은 사용자마다 따로 실행되므로 ContextVar로 서로 섞이지 않게 둔다.
_LANG: ContextVar[str] = ContextVar("lang", default=DEFAULT_LANG)

# 개인 정보·인사·채용 같은 질문 유형은 data/intents.toml에 모아 두었다.
# 아래 키워드는 한국어·영어·중국어·일본어를 함께 적는다 (어느 언어로 물어도 알아듣게).
# 사용 툴을 묻는 질문
TOOL_KEYWORDS = ("툴", "도구", "tool", "프로그램", "스킬", "skill", "software", "工具", "软件", "ツール", "ソフト")
# 전체 소개를 원하는 질문
OVERVIEW_KEYWORDS = ("대표", "소개", "프로젝트", "작품", "포트폴리오", "project", "portfolio", "introduce", "overview",
                     "项目", "介绍", "作品", "プロジェクト", "紹介", "ポートフォリオ")
# 연락 방법을 묻는 질문
CONTACT_KEYWORDS = ("연락", "이메일", "메일", "컨택", "인스타", "contact", "email", "e-mail", "reach", "get in touch",
                    "联系", "邮箱", "邮件", "連絡", "メール", "インスタ")
# 실제 출시 경험을 묻는 질문 (설명에 '출시'가 적힌 프로젝트)
LAUNCH_KEYWORDS = ("출시", "런칭", "launch", "released", "上线", "发布", "推出", "リリース", "ローンチ", "発売")
# 팀을 이끈 경험을 묻는 질문 (역할에 '팀 리더'가 적힌 프로젝트)
LEADER_KEYWORDS = ("리더", "이끈", "이끌", "팀장", "리딩", "leader", "领导", "带领", "组长", "队长", "リーダー", "率い")
# 혼자 한 작업을 묻는 질문
SOLO_KEYWORDS = ("혼자", "1인", "개인 작업", "솔로", "solo", "alone", "by herself", "by himself", "on their own",
                 "独立", "个人", "一个人", "一人", "ひとり", "個人")
# 지금 시각을 묻는 말 (없으면 날짜로 답한다)
TIME_WORDS = ("몇시", "시간", "시각", "time", "几点", "时间", "時間", "何時")


class Answer(TypedDict):
    answer: str  # 화면에 보여 줄 답변 (마크다운)
    sources: list[str]  # 근거 프로젝트 id (답변 본문에 나온 프로젝트와 똑같이)
    tools: NotRequired[list[str]]  # 툴 카드로 보여 줄 툴 이름 (툴 질문일 때만)
    more: NotRequired["More"]  # 답변 맨 아래에 붙일 안내 문장과 바로가기 버튼
    hard: NotRequired[bool]  # 어려운 질문: 화면에서 "고민하는 중" 표시를 보여 준다
    think: NotRequired[list[str]]  # 고민하는 중 표시에 차례로 보여 줄 문장


class Link(TypedDict):
    label: str  # 버튼 글자
    url: str
    icon: NotRequired[str]


class More(TypedDict):
    text: str  # 버튼 위에 보여 줄 안내 문장 (없으면 빈 문자열)
    links: list[Link]


# AI 작업을 묻는 질문 (TOPICS의 AI 주제와 같은 단어)
AI_KEYWORDS = ("ai", "인공지능", "생성형", "人工智能", "人工知能")


def _has(text: str, word: str) -> bool:
    """질문(text, 소문자)에 단어가 있는지.

    한국어·중국어·일본어는 글자가 들어 있기만 하면 된다 ("AI작업", "3D로").
    영어 단어는 낱말 단위로만 본다: "ai"가 "mainly"·"email" 안에서 잡히지 않게.
    대신 tools·launched처럼 끝이 붙은 형태(s, es, ed, d, ing)는 같은 단어로 본다.
    """
    if not word.isascii():
        return word in text
    pre = r"(?<![a-z0-9])" if word[0].isalnum() else ""
    post = r"(?:s|es|ed|d|ing)?(?![a-z0-9])" if word[-1].isalnum() else ""
    return re.search(pre + re.escape(word) + post, text) is not None


def _any(text: str, words: tuple[str, ...] | list[str]) -> bool:
    return any(_has(text, w) for w in words)


def T(key: str, **values: Any) -> Any:
    """지금 언어의 문장 틀(data/lang/<lang>.toml의 [msg])을 채워 돌려준다. 없으면 한국어 틀을 쓴다.
    목록(think 문장 등)은 그대로 돌려준다."""
    msg = load_lang(_LANG.get()).get("msg", {})
    template = msg.get(key, load_lang(DEFAULT_LANG).get("msg", {}).get(key, key))
    return template.format(**values) if isinstance(template, str) else list(template)


def _terms(project: dict[str, Any]) -> list[str]:
    """질문과 맞춰 볼 단어: 제목(전체와 ':' 앞뒤), 분야(쉼표로 나눔, 한국어·번역 모두), 도구, 키워드.

    역할 칸("1인 작업 (기여도 100%)")은 '작업' 같은 흔한 단어가 겹치므로 쓰지 않는다.
    """
    title = project.get("title", "")
    words = [title, *title.split(":")]
    for cat in f"{project.get('category', '')},{project.get('category_ko', '')}".split(","):
        words += [cat, *cat.split()]  # "시네마틱 영상"은 "영상"으로도 찾는다
    for tool in project.get("tools", []):
        words += [tool, tool.split()[0]]  # "Unreal Engine"은 "Unreal"로도 찾는다
    words += project.get("keywords", [])  # 상세 이미지에서 읽은 단어 (예: 한우, 텀블러, 로봇)
    return [w.strip().lower() for w in words if len(w.strip()) >= 2]


# 주제별 연관어: 질문에 왼쪽 단어가 나오면, 프로젝트 제목·분야·툴에 오른쪽 단어가 하나라도 있는 작품을 모두 찾는다.
# (예: "영상"을 물으면 분야에 '영상'이 없어도 Motion, Cinematic, After Effects로 만든 작업까지 나온다)
# 오른쪽 단어는 한국어 원본 분야(category_ko)와 제목·툴에서 찾으므로 한국어·영어로 둔다.
TOPICS: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
    (("영상", "비디오", "video", "필름", "film", "모션", "motion", "애니메이션", "animation",
      "视频", "影片", "动画", "映像", "動画", "アニメーション"),
     ("영상", "모션", "motion", "시네마틱", "cinematic", "film", "anamorphic", "아나모픽", "after effects")),
    (("3d", "쓰리디", "입체", "공간", "三维", "立体", "空间", "空間"),
     ("3d", "cinema 4d", "blender", "unreal", "공간", "spatial")),
    (("브랜딩", "브랜드", "branding", "brand", "아이덴티티", "identity", "로고", "logo", "品牌", "ブランド", "ブランディング"),
     ("브랜딩", "branding", "rebranding", "identity", "아이덴티티")),
    (("ai", "인공지능", "생성형", "人工智能", "人工知能"),
     ("ai", "midjourney", "comfyui", "suno")),
    (("ui", "ux", "앱", "웹", "web", "app", "화면", "서비스", "service",
      "服务", "应用", "网页", "界面", "サービス", "アプリ", "ウェブ", "画面"),
     ("ui/ux", "figma", "웹", "앱", "dashboard", "대시보드")),
    (("그래픽", "graphic", "일러스트", "illustration", "비주얼", "visual", "图形", "平面", "插画", "グラフィック", "イラスト"),
     ("그래픽", "graphic", "visual")),  # Illustrator는 UI 작업에도 써서 넣지 않는다
]

# 주제별 대표(추천) 작품 {TOPICS 오른쪽 연관어의 첫 단어: 작품 id}. 사용자 요청 (2026-12-17)
# 대표 작품은 근거 작품 맨 앞에 오고, 화면에서 Hyuny가 '추천! 콕콕!' 하고 짚어 준다. 나머지는 portfolio.toml 순서.
# "more"는 작품 대신 답변 아래 바로가기 버튼(AI → 인스타그램)을 짚는다.
TOPIC_LEAD: dict[str, str] = {
    "3d": "P4",     # 3D → Seasonal Space
    "ui/ux": "P9",  # 서비스 디자인 → RAP
    "영상": "P2",   # 영상 → Human Inside
    "ai": "more",   # AI → 인스타그램 버튼
}


def _text(project: dict[str, Any]) -> str:
    """연관어를 찾아볼 프로젝트 글: 제목, 분야(한국어 원본 포함), 툴을 소문자로 이어 붙인다."""
    parts = [project.get("title", ""), project.get("category", ""), project.get("category_ko", ""),
             *project.get("tools", [])]
    return " ".join(parts).lower()


def find_projects(question: str, projects: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """질문과 관련된 프로젝트를 모두 찾는다.

    1) 제목·분야·툴 단어가 질문에 그대로 나오거나
    2) 질문이 어떤 주제(영상, 3D, 브랜딩…)를 묻고, 프로젝트에 그 주제의 연관어가 있으면 찾는다.
    """
    q = question.lower()
    related = [words for triggers, words in TOPICS if _any(q, triggers)]
    found = []
    for p in projects.values():
        direct = _any(q, _terms(p))
        topical = any(w in _text(p) for words in related for w in words)
        if direct or topical:
            found.append(p)
    # 물어본 주제에 대표 작품이 정해져 있으면 그 작품을 맨 앞으로
    for words in related:
        lead = TOPIC_LEAD.get(words[0])
        hit = [p for p in found if p.get("id") == lead]
        if hit:
            found = hit + [p for p in found if p.get("id") != lead]
    return found


def _line(p: dict[str, Any]) -> str:
    """프로젝트 한 줄 요약: 제목, 역할, 설명 첫 줄."""
    role = p.get("role") or T("no_role")
    summary = p.get("summary", "").strip().splitlines()
    first = summary[0] if summary else ""
    return f"- **{p['title']}**: {role}. {first}".rstrip()


def _lines(found: list[dict[str, Any]]) -> str:
    return "\n".join(_line(p) for p in found)


# 앞 답변을 되묻는 말 (띄어쓰기 없이 비교한다)
FOLLOWUP_WORDS = ("무슨", "뭔데", "뭐야", "뭐예요", "뭐에요", "뭐지", "자세히", "설명", "어떤작업", "어떤작품",
                  "어떤거", "저게", "저거", "이게", "이거", "그게", "그거", "더알려", "구체적", "내용이",
                  "whatisit", "what'sthat", "whatisthat", "whatsthat", "tellmemore", "moredetail", "explain",
                  "whatkind", "什么", "详细", "具体", "介绍一下", "是哪", "詳しく", "説明", "どんな", "それって", "これって")


def _detail(p: dict[str, Any]) -> Answer:
    """작품 하나를 자세히: 한 줄 요약, 상세 이미지에서 읽은 내용, 역할·기간·툴."""
    lines = [l.strip() for l in p.get("summary", "").strip().splitlines() if l.strip()]
    info = " · ".join(x for x in (p.get("role"), p.get("period"), ", ".join(p.get("tools", []))) if x)
    parts = [f"**{p['title']}**", lines[0] if lines else "", "\n".join(f"- {l}" for l in lines[1:]), info]
    return {"answer": "\n\n".join(x for x in parts if x), "sources": [p["id"]]}


def _pick(options: list[str], question: str) -> str:
    """답변 후보 중 하나를 고른다. 같은 질문에는 늘 같은 답이 나오게 질문 글자로 정한다."""
    return options[zlib.crc32(question.encode("utf-8")) % len(options)]


def _now() -> datetime:
    """지금 한국 시각. (테스트에서 시각을 고정할 수 있게 함수로 둔다)"""
    return datetime.now(KST)


def _date_text(d: date) -> str:
    """언어에 맞는 날짜 글 (예: 2027년 4월 30일 / April 30, 2027)."""
    months = T("months")
    return T("date_fmt", y=d.year, m=d.month, d=d.day, month=months[d.month - 1])


def _dday_text(profile: dict[str, Any]) -> str:
    """업데이트 예정일까지 남은 날 문장. 예정일이 없으면 빈 문자열."""
    due = profile.get("update_due")
    if not isinstance(due, date):
        return ""
    days = (due - _now().date()).days
    if days > 0:
        return T("dday_left", date=_date_text(due), days=days)
    if days == 0:
        return T("dday_today")
    return T("dday_past", date=_date_text(due))


def _facts(portfolio: dict[str, Any], projects: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """intents.toml 답변의 {이름} 자리에 넣을 값. 모두 포트폴리오 데이터에서 계산한다."""
    profile = localized_profile(portfolio, _LANG.get())
    usage = tool_usage(portfolio)
    flags = [p["flags"] for p in projects.values()]
    return {
        "name": profile["name"],
        "contact": profile.get("contact", ""),
        "tagline": profile.get("tagline", ""),
        "headline": profile.get("headline", ""),
        "update_note": profile.get("update_note", T("update_note_default")),
        "dday": _dday_text(profile),
        "project_count": len(projects),
        "launch_count": sum(f["launched"] for f in flags),
        "leader_count": sum(f["leader"] for f in flags),
        "solo_count": sum(f["solo"] for f in flags),
        "tool_count": len(usage),
        "top_tools": ", ".join(list(usage)[:3]),
    }


# ---------- 계산해서 답하는 질문 (intents.toml의 handler) ----------
# 모두 (질문, 포트폴리오, 프로젝트) → 답변. 계산할 수 없으면 None을 돌려 다음 유형으로 넘긴다.

def _handle_today(question: str, portfolio: dict[str, Any], projects: dict[str, dict[str, Any]]) -> Answer | None:
    """오늘 날짜·요일·지금 시각 (컴퓨터 시계, 한국 시간)."""
    now = _now()
    q = question.lower().replace(" ", "")
    if any(w in q for w in TIME_WORDS):
        ampm = T("ampm")[0 if now.hour < 12 else 1]
        hour = now.hour % 12 or 12
        text = T("time", ampm=ampm, hour=hour, minute=now.minute, minute2=f"{now.minute:02d}")
    else:
        text = T("today", date=_date_text(now.date()), weekday=T("weekdays")[now.weekday()])
    return {"answer": text + T("today_tail", name=portfolio["profile"]["name"]), "sources": []}


def _handle_dday(question: str, portfolio: dict[str, Any], projects: dict[str, dict[str, Any]]) -> Answer | None:
    """새 작업물 업데이트까지 남은 날. 예정일이 없으면 최신 작업 안내(upcoming)로 넘긴다."""
    profile = localized_profile(portfolio, _LANG.get())
    dday = _dday_text(profile)
    if not dday:
        return None
    return {"answer": f"{profile.get('update_note', '')} {dday}".strip(), "sources": []}


def _handle_stats(question: str, portfolio: dict[str, Any], projects: dict[str, dict[str, Any]]) -> Answer | None:
    """'몇 개' 질문: 포트폴리오 데이터를 세어서 답한다."""
    q = question.lower()
    name = portfolio["profile"]["name"]

    def listing(intro: str, found: list[dict[str, Any]]) -> Answer:
        return {"answer": intro + "\n\n" + _lines(found), "sources": [p["id"] for p in found]}

    if _any(q, SOLO_KEYWORDS):
        found = [p for p in projects.values() if p["flags"]["solo"]]
        return listing(T("stats_solo", name=name, count=len(found)), found)
    if _any(q, LEADER_KEYWORDS):
        found = [p for p in projects.values() if p["flags"]["leader"]]
        return listing(T("stats_leader", name=name, count=len(found)), found)
    if _any(q, LAUNCH_KEYWORDS):
        found = [p for p in projects.values() if p["flags"]["launched"]]
        return listing(T("stats_launch", count=len(found)), found)
    matched = find_projects(question, projects)
    if matched:
        return listing(T("stats_related", count=len(matched)), matched)
    if _any(q, TOOL_KEYWORDS):
        usage = tool_usage(portfolio)
        top = ", ".join(list(usage)[:3])
        return {"answer": T("tools_short", name=name, count=len(usage), top=top), "sources": [], "tools": list(usage)}
    # 전체 작품 수 + 분야별 개수 (분야 칸의 첫 단어 기준)
    by_field: dict[str, int] = {}
    for p in projects.values():
        field = p.get("category", "").split(",")[0].strip() or T("etc")
        by_field[field] = by_field.get(field, 0) + 1
    detail = ", ".join(T("stats_field", field=f, n=n) for f, n in sorted(by_field.items(), key=lambda x: -x[1]))
    return {"answer": T("stats_total", count=len(projects), detail=detail), "sources": []}


# 계산에 허용하는 식 요소 (숫자와 사칙연산만. 그 밖의 코드는 절대 실행하지 않는다)
_CALC_NODES = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Add, ast.Sub, ast.Mult,
               ast.Div, ast.FloorDiv, ast.Mod, ast.USub, ast.UAdd)
_CALC_WORDS = {"더하기": "+", "빼기": "-", "곱하기": "*", "나누기": "/", "×": "*", "÷": "/",
               "plus": "+", "minus": "-", "times": "*", "divided by": "/", "x": "*"}


def _handle_calc(question: str, portfolio: dict[str, Any], projects: dict[str, dict[str, Any]]) -> Answer | None:
    """'3+5는?' 같은 간단한 계산. 식을 못 찾으면 None."""
    text = question.lower()
    for word, op in _CALC_WORDS.items():
        text = text.replace(word, op)
    match = re.search(r"[\d.(]+(?:\s*[-+*/%]{1,2}\s*[\d.()]+)+", text)
    if not match or len(match.group()) > 60:
        return None
    expr = match.group().strip()
    try:
        tree = ast.parse(expr, mode="eval")
        if not all(isinstance(n, _CALC_NODES) for n in ast.walk(tree)):
            return None
        value = eval(compile(tree, "<calc>", "eval"), {"__builtins__": {}})  # 숫자 식만 남은 것을 확인한 뒤 계산
    except ZeroDivisionError:
        return {"answer": T("calc_zero"), "sources": []}
    except (SyntaxError, ValueError, TypeError):
        return None
    if isinstance(value, float):
        value = int(value) if value.is_integer() else round(value, 6)
    shown = expr.replace("*", "×").replace("/", "÷")  # 마크다운에서 *가 기울임으로 바뀌지 않게
    return {"answer": T("calc", expr=shown, value=f"{value:,}", name=portfolio["profile"]["name"]), "sources": []}


def _handle_best(question: str, portfolio: dict[str, Any], projects: dict[str, dict[str, Any]],
                 context: list[str] | None = None) -> Answer | None:
    """'제일 잘한 건?': 순위를 지어내지 않고, 데이터 기준(출시 > 팀 리더 > 영상 > 기여도)으로 눈에 띄는 작품을 고른다."""
    name = portfolio["profile"]["name"]
    pool = [projects[i] for i in context or [] if i in projects]
    scope = T("best_scope_context") if pool else T("best_scope_all")
    pool = pool or list(projects.values())

    def reasons(p: dict[str, Any]) -> list[str]:
        f = p["flags"]
        out = []
        if f["launched"]:
            out.append(T("reason_launched"))
        if f["leader"]:
            out.append(T("reason_leader"))
        if p.get("video"):
            out.append(T("reason_video"))
        if f["contribution"]:
            out.append(T("reason_contrib", n=f["contribution"]))
        return out

    def score(p: dict[str, Any]) -> tuple[int, int]:
        f = p["flags"]
        return 3 * f["launched"] + 2 * f["leader"] + bool(p.get("video")), f["contribution"]

    picks = sorted(pool, key=score, reverse=True)[:3]
    lines = "\n".join(f"- **{p['title']}**: {' · '.join(reasons(p))}" for p in picks)
    return {"answer": T("best", name=name, scope=scope) + f"\n\n{lines}", "sources": [p["id"] for p in picks]}


HANDLERS = {"today": _handle_today, "dday": _handle_dday, "best": _handle_best,
            "stats": _handle_stats, "calc": _handle_calc}
# 앞 답변을 가리키는 말 ("여기서 젤 잘한 건?"): 이 말이 있으면 직전 답변의 작품 안에서 고른다
CONTEXT_WORDS = ("여기서", "여기 중", "이 중", "이중", "그중", "그 중", "이 작품들", "위에", "방금", "이거 중", "이것들",
                 "of these", "among these", "from these", "these", "这些", "其中", "这里", "この中", "ここで", "これらの")


def _intent_reply(stage: str, question: str, portfolio: dict[str, Any], projects: dict[str, dict[str, Any]],
                  context: list[str] | None = None) -> Answer | None:
    """intents.toml에서 질문 유형을 찾아 답한다. 맞는 유형이 없으면 None."""
    q = question.lower()
    compact = q.replace(" ", "")  # 띄어쓰기를 안 해도("너뭔데") 알아듣게 공백 없이도 비교한다
    for intent in load_intents(lang=_LANG.get()).get("intents", []):
        hit = any(_has(q, k) if k.isascii() else (k in q or k.replace(" ", "") in compact) for k in intent["keywords"])
        if intent.get("stage", "after") != stage or not hit:
            continue
        if handler := intent.get("handler"):
            if handler == "best":
                refers = any(w in compact for w in (c.replace(" ", "") for c in CONTEXT_WORDS))
                result = _handle_best(question, portfolio, projects, context if refers else None)
            else:
                result = HANDLERS[handler](question, portfolio, projects)
            if result is None:
                continue  # 계산할 수 없는 질문이면 다음 유형을 본다
        else:
            text = _pick(intent["answers"], question).format_map(_facts(portfolio, projects))
            # 뜬금없는 질문을 관련 작품으로 연결: 받아 주는 문장 뒤에 작품 목록을 붙인다
            linked = [projects[i] for i in intent.get("projects", []) if i in projects]
            if linked:
                text += "\n\n" + _lines(linked)
            # {dday}처럼 빈 값이 들어간 자리의 겹친 공백을 하나로 줄인다
            result = {"answer": re.sub(r" {2,}", " ", text).strip(), "sources": [p["id"] for p in linked]}
        links = profile_links(portfolio, T("site_label"))
        buttons = [links[label] for label in intent.get("links", []) if label in links]
        if buttons:
            result["more"] = {"text": "", "links": buttons}
        if intent.get("hard"):
            result["hard"] = True
            if intent.get("think"):
                result["think"] = list(intent["think"])
        return result
    return None


def ask(question: str, portfolio: dict[str, Any], context: list[str] | None = None,
        lang: str = DEFAULT_LANG) -> Answer:
    """질문에 답한다. 포트폴리오 데이터에 있는 내용만 근거로 쓴다.

    context: 직전 답변의 근거 작품 id. "여기서 젤 잘한 건?"처럼 앞 답변을 가리킬 때 쓴다.
    lang: 답변 언어 (ko, en, zh, ja). 없는 번역은 한국어로 답한다.
    """
    token = _LANG.set(lang)
    try:
        result = _answer(question, portfolio, context)
    finally:
        _LANG.reset(token)
    if pick := _recommend(question, result):
        result["pick"] = pick
    return result


def _recommend(question: str, result: Answer) -> str | None:
    """Hyuny가 '추천! 콕콕!' 하고 짚어 줄 대상.
    물어본 주제에 대표 작품(TOPIC_LEAD)이 있고 그 작품이 근거 작품 맨 앞이면 그 작품 id,
    AI 주제처럼 대표가 "more"면 아래 바로가기 버튼(인스타그램). 해당 없으면 None."""
    q = question.lower()
    leads = [TOPIC_LEAD[words[0]] for triggers, words in TOPICS if words[0] in TOPIC_LEAD and _any(q, triggers)]
    if "more" in leads and (result.get("more") or {}).get("links"):
        return "more"
    sources = result.get("sources") or []
    if sources and sources[0] in leads:
        return sources[0]
    return None


def _answer(question: str, portfolio: dict[str, Any], context: list[str] | None) -> Answer:
    """ask()의 본체. 언어는 _LANG에 들어 있다."""
    profile = localized_profile(portfolio, _LANG.get())
    name = profile["name"]
    no_info = T("no_info", name=name, contact=profile.get("contact", ""))
    projects = localized_projects(portfolio, _LANG.get())
    q = question.lower()

    def reply(text: str, sources: list[dict[str, Any]] | None = None) -> Answer:
        return {"answer": text, "sources": [p["id"] for p in sources or []]}

    # 1) 작품 찾기보다 먼저 볼 질문 유형: 챗봇 정체, 사이트 링크, 개인 정보, 채용 문의 (intents.toml)
    if found := _intent_reply("before", question, portfolio, projects, context):
        return found

    # 2) 연락 방법 질문: 연락처 글과 바로가기 버튼
    if _any(q, CONTACT_KEYWORDS):
        result = reply(T("contact", name=name, contact=profile.get("contact", "")))
        links = profile_links(portfolio, T("site_label"))
        buttons = [links[k] for k in ("Email", "Instagram", "Behance", "Pinterest") if k in links]
        if buttons:
            result["more"] = {"text": "", "links": buttons}
        return result

    # 3) 데이터가 아직 없을 때
    if not projects:
        return reply(T("no_data"))

    # 4) 출시 경험 / 팀 리더 경험: 해당하는 프로젝트를 모두 적고, 근거 작품도 모두 보여 준다
    special = [
        (LAUNCH_KEYWORDS, "launched", T("launch_intro")),
        (LEADER_KEYWORDS, "leader", T("leader_intro", name=name)),
    ]
    for keywords, flag, intro in special:
        if _any(q, keywords):
            found = [p for p in projects.values() if p["flags"][flag]]
            if not found:
                return reply(no_info)
            return reply(intro + "\n\n" + _lines(found), found)

    # 5) 제목·분야·툴이 질문에 나오면 해당 프로젝트로 답한다
    matched = find_projects(question, projects)
    if len(matched) == 1:
        result = _detail(matched[0])  # 작품 하나를 콕 집어 물으면 자세히 답한다
    elif matched:
        result = reply(T("found") + "\n\n" + _lines(matched), matched)
    if matched:
        # AI 작업 질문이면 마지막에 인스타그램(AI 작품 계정) 바로가기를 붙인다
        insta = profile_links(portfolio).get("Instagram")
        if insta and _any(q, AI_KEYWORDS):
            result["more"] = {"text": T("ai_more", name=name), "links": [{**insta, "label": T("ai_more_button")}]}
        return result

    # 6) 사용 툴 질문
    if _any(q, TOOL_KEYWORDS):
        usage = tool_usage(portfolio)  # 많이 쓴 툴부터
        if not usage:
            return reply(no_info)
        top = ", ".join(list(usage)[:3])
        return {"answer": T("tools", name=name, count=len(usage), top=top), "sources": [], "tools": list(usage)}

    # 6-1) 앞 답변을 되묻는 질문 ("무슨 작업인데?", "저게 뭐야?"): 직전 답변의 작품을 설명한다
    prev = [projects[i] for i in context or [] if i in projects]
    if prev and any(w in q.replace(" ", "") for w in FOLLOWUP_WORDS):
        result = _detail(prev[0]) if len(prev) == 1 else reply(
            T("followup_many", count=len(prev)) + "\n\n" + _lines(prev), prev)
        result["hard"] = True  # 앞 대화를 다시 생각하는 표시
        result["think"] = T("think_followup")
        return result

    # 7) 전체 소개 질문: 앞의 3개를 보여 준다
    if _any(q, OVERVIEW_KEYWORDS):
        picks = list(projects.values())[:OVERVIEW_COUNT]
        return reply(T("overview", name=name) + "\n\n" + _lines(picks), picks)

    # 8) 작품을 못 찾은 질문: 유형별로 답한다 (인사, 강점, 학력, 잡담… intents.toml)
    if found := _intent_reply("after", question, portfolio, projects):
        return found

    # 8-1) 뜬금 질문·스몰토크가 아닌데 알아듣지 못한 질문: 앞 대화와 이어서 생각한다
    #      (직전 답변의 작품을 다시 보여 주며 "이 작품들 얘기인가요?"라고 이어 간다)
    if prev:
        result = _detail(prev[0]) if len(prev) == 1 else reply(T("vague_context") + "\n\n" + _lines(prev), prev)
        result["hard"] = True
        result["think"] = T("think_vague")
        return result

    # 9) 어떤 유형에도 맞지 않는 질문: 지어내지 않고 다시 물어봐 달라고 한다
    fallback = load_intents(lang=_LANG.get()).get("fallback", {})
    options = fallback.get("answers") or [T("fallback_default")]
    short = question.strip()
    short = short if len(short) <= 20 else short[:20] + "…"  # 답변 안에 질문을 되짚을 때 너무 길지 않게
    result = reply(_pick(options, question).format_map({**_facts(portfolio, projects), "question": short}))
    result["hard"] = True  # 답하기 어려운 질문: 화면에서 고민하는 표시를 보여 준다
    if fallback.get("think"):
        result["think"] = list(fallback["think"])
    return result
