"""AI 응답: 키워드 규칙으로 만든 가짜 AI. 외부 API를 부르지 않는다.

app.py는 ask()만 호출한다. 나중에 진짜 AI로 바꿀 때도 ask()의 입력과 반환 형식은
그대로 두고 안쪽만 바꾸면 된다.
"""

import ast
import re
import zlib
from datetime import date, datetime, timedelta, timezone
from typing import Any, NotRequired, TypedDict

from backend import OVERVIEW_COUNT, filled_projects, load_intents, profile_links, tool_usage

# 한국 시간 (추가 설치 없이 쓰려고 고정 +9시간으로 둔다)
KST = timezone(timedelta(hours=9))
WEEKDAYS = "월화수목금토일"

# 개인 정보·인사·채용 같은 질문 유형은 data/intents.toml에 모아 두었다.
# 사용 툴을 묻는 질문
TOOL_KEYWORDS = ("툴", "도구", "tool", "프로그램", "스킬", "skill")
# 전체 소개를 원하는 질문
OVERVIEW_KEYWORDS = ("대표", "소개", "프로젝트", "작품", "포트폴리오")
# 연락 방법을 묻는 질문
CONTACT_KEYWORDS = ("연락", "이메일", "메일", "컨택", "인스타", "contact")
# 실제 출시 경험을 묻는 질문 (설명에 '출시'가 적힌 프로젝트)
LAUNCH_KEYWORDS = ("출시", "런칭", "launch")
# 팀을 이끈 경험을 묻는 질문 (역할에 '팀 리더'가 적힌 프로젝트)
LEADER_KEYWORDS = ("리더", "이끈", "이끌", "팀장", "리딩", "leader")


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
AI_KEYWORDS = ("ai", "인공지능", "생성형")


def _terms(project: dict[str, Any]) -> list[str]:
    """질문과 맞춰 볼 단어: 제목(전체와 ':' 앞뒤), 분야(쉼표로 나눔), 도구.

    역할 칸("1인 작업 (기여도 100%)")은 '작업' 같은 흔한 단어가 겹치므로 쓰지 않는다.
    """
    title = project.get("title", "")
    words = [title, *title.split(":")]
    for cat in project.get("category", "").split(","):
        words += [cat, *cat.split()]  # "시네마틱 영상"은 "영상"으로도 찾는다
    for tool in project.get("tools", []):
        words += [tool, tool.split()[0]]  # "Unreal Engine"은 "Unreal"로도 찾는다
    words += project.get("keywords", [])  # 상세 이미지에서 읽은 단어 (예: 한우, 텀블러, 로봇)
    return [w.strip().lower() for w in words if len(w.strip()) >= 2]


# 주제별 연관어: 질문에 왼쪽 단어가 나오면, 프로젝트 제목·분야·툴에 오른쪽 단어가 하나라도 있는 작품을 모두 찾는다.
# (예: "영상"을 물으면 분야에 '영상'이 없어도 Motion, Cinematic, After Effects로 만든 작업까지 나온다)
TOPICS: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
    (("영상", "비디오", "video", "필름", "film", "모션", "motion", "애니메이션"),
     ("영상", "모션", "motion", "시네마틱", "cinematic", "film", "anamorphic", "아나모픽", "after effects")),
    (("3d", "쓰리디", "입체", "공간"),
     ("3d", "cinema 4d", "blender", "unreal", "공간", "spatial")),
    (("브랜딩", "브랜드", "branding", "brand", "아이덴티티", "identity", "로고"),
     ("브랜딩", "branding", "rebranding", "identity", "아이덴티티")),
    (("ai", "인공지능", "생성형"),
     ("ai", "midjourney", "comfyui", "suno")),
    (("ui", "ux", "앱", "웹", "web", "app", "화면", "서비스"),
     ("ui/ux", "figma", "웹", "앱", "dashboard", "대시보드")),
    (("그래픽", "graphic", "일러스트", "비주얼", "visual"),
     ("그래픽", "graphic", "visual", "photoshop")),  # Illustrator는 UI 작업에도 써서 넣지 않는다
]


def _text(project: dict[str, Any]) -> str:
    """연관어를 찾아볼 프로젝트 글: 제목, 분야, 툴을 소문자로 이어 붙인다."""
    parts = [project.get("title", ""), project.get("category", ""), *project.get("tools", [])]
    return " ".join(parts).lower()


def find_projects(question: str, projects: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """질문과 관련된 프로젝트를 모두 찾는다.

    1) 제목·분야·툴 단어가 질문에 그대로 나오거나
    2) 질문이 어떤 주제(영상, 3D, 브랜딩…)를 묻고, 프로젝트에 그 주제의 연관어가 있으면 찾는다.
    """
    q = question.lower()
    related = [words for triggers, words in TOPICS if any(t in q for t in triggers)]
    found = []
    for p in projects.values():
        direct = any(t in q for t in _terms(p))
        topical = any(w in _text(p) for words in related for w in words)
        if direct or topical:
            found.append(p)
    return found


def _line(p: dict[str, Any]) -> str:
    """프로젝트 한 줄 요약: 제목, 역할, 설명 첫 줄."""
    role = p.get("role") or "역할 정보 없음"
    summary = p.get("summary", "").strip().splitlines()
    first = summary[0] if summary else ""
    return f"- **{p['title']}**: {role}. {first}".rstrip()


# 앞 답변을 되묻는 말 (띄어쓰기 없이 비교한다)
FOLLOWUP_WORDS = ("무슨", "뭔데", "뭐야", "뭐예요", "뭐에요", "뭐지", "자세히", "설명", "어떤작업", "어떤작품",
                  "어떤거", "저게", "저거", "이게", "이거", "그게", "그거", "더알려", "구체적", "내용이")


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


def _dday_text(profile: dict[str, Any]) -> str:
    """업데이트 예정일까지 남은 날 문장. 예정일이 없으면 빈 문자열."""
    due = profile.get("update_due")
    if not isinstance(due, date):
        return ""
    days = (due - _now().date()).days
    if days > 0:
        return f"예정일({due.year}년 {due.month}월 {due.day}일)까지 {days}일 남았어요!"
    if days == 0:
        return "바로 오늘이 업데이트 예정일이에요!"
    return f"예정일({due.year}년 {due.month}월 {due.day}일)이 지났어요. 포트폴리오 사이트를 확인해 보세요."


def _facts(portfolio: dict[str, Any], projects: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """intents.toml 답변의 {이름} 자리에 넣을 값. 모두 포트폴리오 데이터에서 계산한다."""
    profile = portfolio["profile"]
    usage = tool_usage(portfolio)
    roles = [p.get("role", "") for p in projects.values()]
    return {
        "name": profile["name"],
        "contact": profile.get("contact", ""),
        "tagline": profile.get("tagline", ""),
        "headline": profile.get("headline", ""),
        "update_note": profile.get("update_note", "새 작업물 업데이트 일정은 아직 정해지지 않았어요."),
        "dday": _dday_text(profile),
        "project_count": len(projects),
        "launch_count": sum("출시" in p.get("summary", "") for p in projects.values()),
        "leader_count": sum("팀 리더" in r for r in roles),
        "solo_count": sum("1인" in r for r in roles),
        "tool_count": len(usage),
        "top_tools": ", ".join(list(usage)[:3]),
    }


# ---------- 계산해서 답하는 질문 (intents.toml의 handler) ----------
# 모두 (질문, 포트폴리오, 프로젝트) → 답변. 계산할 수 없으면 None을 돌려 다음 유형으로 넘긴다.

def _handle_today(question: str, portfolio: dict[str, Any], projects: dict[str, dict[str, Any]]) -> Answer | None:
    """오늘 날짜·요일·지금 시각 (컴퓨터 시계, 한국 시간)."""
    now = _now()
    q = question.lower().replace(" ", "")
    if "몇시" in q or "시간" in q or "시각" in q:
        ampm = "오전" if now.hour < 12 else "오후"
        hour = now.hour % 12 or 12
        text = f"지금은 {ampm} {hour}시 {now.minute}분이에요 (한국 시간) 🕒"
    else:
        text = f"오늘은 {now.year}년 {now.month}월 {now.day}일 {WEEKDAYS[now.weekday()]}요일이에요 📅"
    return {"answer": text + f" {portfolio['profile']['name']}의 작품도 구경하고 가세요!", "sources": []}


def _handle_dday(question: str, portfolio: dict[str, Any], projects: dict[str, dict[str, Any]]) -> Answer | None:
    """새 작업물 업데이트까지 남은 날. 예정일이 없으면 최신 작업 안내(upcoming)로 넘긴다."""
    profile = portfolio["profile"]
    dday = _dday_text(profile)
    if not dday:
        return None
    return {"answer": f"{profile.get('update_note', '')} {dday}".strip(), "sources": []}


def _handle_stats(question: str, portfolio: dict[str, Any], projects: dict[str, dict[str, Any]]) -> Answer | None:
    """'몇 개' 질문: 포트폴리오 데이터를 세어서 답한다."""
    q = question.lower()
    name = portfolio["profile"]["name"]

    def listing(intro: str, found: list[dict[str, Any]]) -> Answer:
        return {"answer": intro + "\n\n" + "\n".join(_line(p) for p in found), "sources": [p["id"] for p in found]}

    if any(k in q for k in ("혼자", "1인", "개인 작업", "솔로")):
        found = [p for p in projects.values() if "1인" in p.get("role", "")]
        return listing(f"{name}이 혼자 한 1인 작업은 {len(found)}개예요.", found)
    if any(k in q for k in LEADER_KEYWORDS):
        found = [p for p in projects.values() if "팀 리더" in p.get("role", "")]
        return listing(f"{name}이 팀 리더를 맡은 프로젝트는 {len(found)}개예요.", found)
    if any(k in q for k in LAUNCH_KEYWORDS):
        found = [p for p in projects.values() if "출시" in p.get("summary", "")]
        return listing(f"실제로 출시된 프로젝트는 {len(found)}개예요.", found)
    matched = find_projects(question, projects)
    if matched:
        return listing(f"질문하신 내용과 관련된 작품은 {len(matched)}개예요.", matched)
    if any(k in q for k in TOOL_KEYWORDS):
        usage = tool_usage(portfolio)
        top = ", ".join(list(usage)[:3])
        return {"answer": f"{name}은 툴 {len(usage)}가지를 써요. 가장 많이 쓴 툴은 {top}예요.", "sources": [], "tools": list(usage)}
    # 전체 작품 수 + 분야별 개수 (분야 칸의 첫 단어 기준)
    by_field: dict[str, int] = {}
    for p in projects.values():
        field = p.get("category", "기타").split(",")[0].strip() or "기타"
        by_field[field] = by_field.get(field, 0) + 1
    detail = ", ".join(f"{f} {n}개" for f, n in sorted(by_field.items(), key=lambda x: -x[1]))
    return {"answer": f"포트폴리오에는 작품 {len(projects)}개가 있어요. 분야별로는 {detail}예요.", "sources": []}


# 계산에 허용하는 식 요소 (숫자와 사칙연산만. 그 밖의 코드는 절대 실행하지 않는다)
_CALC_NODES = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Add, ast.Sub, ast.Mult,
               ast.Div, ast.FloorDiv, ast.Mod, ast.USub, ast.UAdd)
_CALC_WORDS = {"더하기": "+", "빼기": "-", "곱하기": "*", "나누기": "/", "×": "*", "÷": "/", "x": "*"}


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
        return {"answer": "0으로는 나눌 수 없어요 😅", "sources": []}
    except (SyntaxError, ValueError, TypeError):
        return None
    if isinstance(value, float):
        value = int(value) if value.is_integer() else round(value, 6)
    name = portfolio["profile"]["name"]
    shown = expr.replace("*", "×").replace("/", "÷")  # 마크다운에서 *가 기울임으로 바뀌지 않게
    return {"answer": f"{shown} = **{value:,}** 이에요 🧮 계산도 좋지만 {name}의 작품 얘기도 해 볼까요?", "sources": []}


def _contribution(p: dict[str, Any]) -> int:
    """역할 칸의 '기여도 N%'에서 N을 꺼낸다. 없으면 0."""
    m = re.search(r"기여도\s*(\d+)%", p.get("role", ""))
    return int(m.group(1)) if m else 0


def _handle_best(question: str, portfolio: dict[str, Any], projects: dict[str, dict[str, Any]],
                 context: list[str] | None = None) -> Answer | None:
    """'제일 잘한 건?': 순위를 지어내지 않고, 데이터 기준(출시 > 팀 리더 > 영상 > 기여도)으로 눈에 띄는 작품을 고른다."""
    name = portfolio["profile"]["name"]
    pool = [projects[i] for i in context or [] if i in projects]
    scope = "방금 보신 작품 중에서" if pool else "전체 작품 중에서"
    pool = pool or list(projects.values())

    def reasons(p: dict[str, Any]) -> list[str]:
        out = []
        if "출시" in p.get("summary", ""):
            out.append("실제로 출시됨")
        if "팀 리더" in p.get("role", ""):
            out.append("팀 리더로 이끎")
        if p.get("video"):
            out.append("영상까지 완성")
        if _contribution(p):
            out.append(f"기여도 {_contribution(p)}%")
        return out

    def score(p: dict[str, Any]) -> tuple[int, int]:
        s = 3 * ("출시" in p.get("summary", "")) + 2 * ("팀 리더" in p.get("role", "")) + bool(p.get("video"))
        return s, _contribution(p)

    picks = sorted(pool, key=score, reverse=True)[:3]
    lines = "\n".join(f"- **{p['title']}**: {' · '.join(reasons(p))}" for p in picks)
    text = (f"'제일 잘한 작품'은 보는 사람마다 다르고, {name}만 답할 수 있어요. "
            f"대신 {scope} 데이터로 눈에 띄는 작품을 골라 봤어요 (출시 → 팀 리더 → 영상 → 기여도 순).\n\n{lines}")
    return {"answer": text, "sources": [p["id"] for p in picks]}


HANDLERS = {"today": _handle_today, "dday": _handle_dday, "best": _handle_best,
            "stats": _handle_stats, "calc": _handle_calc}
# 앞 답변을 가리키는 말 ("여기서 젤 잘한 건?"): 이 말이 있으면 직전 답변의 작품 안에서 고른다
CONTEXT_WORDS = ("여기서", "여기 중", "이 중", "이중", "그중", "그 중", "이 작품들", "위에", "방금", "이거 중", "이것들")


def _intent_reply(stage: str, question: str, portfolio: dict[str, Any], projects: dict[str, dict[str, Any]],
                  context: list[str] | None = None) -> Answer | None:
    """intents.toml에서 질문 유형을 찾아 답한다. 맞는 유형이 없으면 None."""
    q = question.lower()
    compact = q.replace(" ", "")  # 띄어쓰기를 안 해도("너뭔데") 알아듣게 공백 없이도 비교한다
    for intent in load_intents().get("intents", []):
        hit = any(k in q or k.replace(" ", "") in compact for k in intent["keywords"])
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
                text += "\n\n" + "\n".join(_line(p) for p in linked)
            # {dday}처럼 빈 값이 들어간 자리의 겹친 공백을 하나로 줄인다
            result = {"answer": re.sub(r" {2,}", " ", text).strip(), "sources": [p["id"] for p in linked]}
        links = profile_links(portfolio)
        buttons = [links[label] for label in intent.get("links", []) if label in links]
        if buttons:
            result["more"] = {"text": "", "links": buttons}
        if intent.get("hard"):
            result["hard"] = True
            if intent.get("think"):
                result["think"] = list(intent["think"])
        return result
    return None


def ask(question: str, portfolio: dict[str, Any], context: list[str] | None = None) -> Answer:
    """질문에 답한다. 포트폴리오 데이터에 있는 내용만 근거로 쓴다.

    context: 직전 답변의 근거 작품 id. "여기서 젤 잘한 건?"처럼 앞 답변을 가리킬 때 쓴다.
    """
    profile = portfolio["profile"]
    name = profile["name"]
    no_info = f"포트폴리오에는 없는 정보예요. {name}에게 직접 문의해 주세요: {profile.get('contact', '')}"
    projects = filled_projects(portfolio)
    q = question.lower()

    def reply(text: str, sources: list[dict[str, Any]] | None = None) -> Answer:
        return {"answer": text, "sources": [p["id"] for p in sources or []]}

    # 1) 작품 찾기보다 먼저 볼 질문 유형: 챗봇 정체, 사이트 링크, 개인 정보, 채용 문의 (intents.toml)
    if found := _intent_reply("before", question, portfolio, projects, context):
        return found

    # 2) 연락 방법 질문: 연락처 글과 바로가기 버튼
    if any(k in q for k in CONTACT_KEYWORDS):
        result = reply(f"{name}에게는 이렇게 연락할 수 있어요: {profile.get('contact', '')}")
        links = profile_links(portfolio)
        buttons = [links[k] for k in ("Email", "Instagram", "Behance", "Pinterest") if k in links]
        if buttons:
            result["more"] = {"text": "", "links": buttons}
        return result

    # 3) 데이터가 아직 없을 때
    if not projects:
        return reply("아직 포트폴리오 데이터가 준비되지 않았어요. 조금만 기다려 주세요!")

    # 4) 출시 경험 / 팀 리더 경험: 해당하는 프로젝트를 모두 적고, 근거 작품도 모두 보여 준다
    special = [
        (LAUNCH_KEYWORDS, lambda p: "출시" in p.get("summary", ""), "실제로 출시된 프로젝트예요."),
        (LEADER_KEYWORDS, lambda p: "팀 리더" in p.get("role", ""), f"{name}이 팀 리더로 참여한 프로젝트예요."),
    ]
    for keywords, condition, intro in special:
        if any(k in q for k in keywords):
            found = [p for p in projects.values() if condition(p)]
            if not found:
                return reply(no_info)
            return reply(intro + "\n\n" + "\n".join(_line(p) for p in found), found)

    # 5) 제목·분야·툴이 질문에 나오면 해당 프로젝트로 답한다
    matched = find_projects(question, projects)
    if len(matched) == 1:
        result = _detail(matched[0])  # 작품 하나를 콕 집어 물으면 자세히 답한다
    elif matched:
        result = reply("관련 프로젝트를 찾았어요.\n\n" + "\n".join(_line(p) for p in matched), matched)
    if matched:
        # AI 작업 질문이면 마지막에 인스타그램(AI 작품 계정) 바로가기를 붙인다
        insta = profile_links(portfolio).get("Instagram")
        if insta and any(k in q for k in AI_KEYWORDS):
            result["more"] = {
                "text": "AI 작품들이 더 보고 싶다면 인스타그램에 놀러 오세요!",
                "links": [{**insta, "label": "인스타그램 바로가기"}],
            }
        return result

    # 6) 사용 툴 질문
    if any(k in q for k in TOOL_KEYWORDS):
        usage = tool_usage(portfolio)  # 많이 쓴 툴부터
        if not usage:
            return reply(no_info)
        top = ", ".join(list(usage)[:3])
        text = f"{name}은 툴 {len(usage)}가지를 써요. 가장 많이 쓴 툴은 {top}예요. 많이 쓴 순서로 보여 드릴게요."
        return {"answer": text, "sources": [], "tools": list(usage)}

    # 6-1) 앞 답변을 되묻는 질문 ("무슨 작업인데?", "저게 뭐야?"): 직전 답변의 작품을 설명한다
    prev = [projects[i] for i in context or [] if i in projects]
    if prev and any(w in q.replace(" ", "") for w in FOLLOWUP_WORDS):
        result = _detail(prev[0]) if len(prev) == 1 else reply(
            f"방금 보신 작품 {len(prev)}개를 하나씩 소개할게요. 더 궁금한 작품은 이름으로 물어봐 주세요!\n\n"
            + "\n".join(_line(p) for p in prev), prev)
        result["hard"] = True  # 앞 대화를 다시 생각하는 표시
        result["think"] = ["앞 대화를 다시 살펴보는 중…", "방금 보신 작품을 정리하는 중…"]
        return result

    # 7) 전체 소개 질문: 앞의 3개를 보여 준다
    if any(k in q for k in OVERVIEW_KEYWORDS):
        picks = list(projects.values())[:OVERVIEW_COUNT]
        return reply(f"{name}의 대표 프로젝트를 소개할게요.\n\n" + "\n".join(_line(p) for p in picks), picks)

    # 8) 작품을 못 찾은 질문: 유형별로 답한다 (인사, 강점, 학력, 잡담… intents.toml)
    if found := _intent_reply("after", question, portfolio, projects):
        return found

    # 8-1) 뜬금 질문·스몰토크가 아닌데 알아듣지 못한 질문: 앞 대화와 이어서 생각한다
    #      (직전 답변의 작품을 다시 보여 주며 "이 작품들 얘기인가요?"라고 이어 간다)
    if prev:
        intro = (f"앞에서 본 작품 얘기로 이해했어요. 질문을 정확히 짚진 못했지만, 방금 보신 작품을 다시 정리해 드릴게요. "
                 f"궁금한 부분(역할, 툴, 과정 등)을 말씀해 주시면 더 자세히 알려 드릴게요.")
        result = _detail(prev[0]) if len(prev) == 1 else reply(intro + "\n\n" + "\n".join(_line(p) for p in prev), prev)
        result["hard"] = True
        result["think"] = ["앞 대화를 다시 살펴보는 중…", "방금 이야기한 작품과 이어지는 질문인지 생각하는 중…"]
        return result

    # 9) 어떤 유형에도 맞지 않는 질문: 지어내지 않고 다시 물어봐 달라고 한다
    fallback = load_intents().get("fallback", {})
    options = fallback.get("answers") or ["그 질문은 포트폴리오에서 찾지 못했어요."]
    short = question.strip()
    short = short if len(short) <= 20 else short[:20] + "…"  # 답변 안에 질문을 되짚을 때 너무 길지 않게
    result = reply(_pick(options, question).format_map({**_facts(portfolio, projects), "question": short}))
    result["hard"] = True  # 답하기 어려운 질문: 화면에서 고민하는 표시를 보여 준다
    if fallback.get("think"):
        result["think"] = list(fallback["think"])
    return result
