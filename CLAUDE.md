# 프로젝트 규칙
- Streamlit 앱 "Ask Hyuny": Hyun의 포트폴리오에 대해 질문하면 근거 작품과 함께 답하는 챗봇.
- 실행: streamlit run app.py
- 파일 역할:
  app.py(화면), backend.py(데이터 처리: 포트폴리오 로드, 출처 처리),
  mock_ai.py(AI 응답), data/portfolio.toml(답변 근거 데이터)
- AI 응답은 반드시 mock_ai.ask() 만 호출한다. 외부 API 호출 금지.
- 대화 기록·상태는 st.session_state 에 저장한다.
- 요구사항은 REQUIREMENTS.md 를 따른다.
- 테스트: python -m pytest
- 코드에 한국어 주석을 단다.
- 챗봇은 Hyun을 3인칭으로 부르고, portfolio.toml에 없는 내용은 지어내지 않는다.
- portfolio.toml에는 사이트에서 확인한 사실만 넣는다. 추측한 값은 사용자에게 확인받는다.
- 코드가 아닌 문서(md 등)는 파일에 쓰기 전에 챗에 먼저 보여 주고 확인받는다.
