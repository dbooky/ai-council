import streamlit as st
import requests
from google import genai
from datetime import datetime

# 페이지 기본 설정
st.set_page_config(page_title="대장님 AI 3자 토론실", page_icon="🤖", layout="wide")

# Secrets 안전하게 불러오기 (로컬 테스트 시 에러 방지)
def get_secret(key, default=""):
    try:
        return st.secrets.get(key, default)
    except Exception:
        return default

# 1. 비밀번호 잠금 (웹 배포 시 APP_PASSWORD가 설정되어 있을 때만 작동)
app_password = get_secret("APP_PASSWORD", "")
if app_password:
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False
    if not st.session_state.authenticated:
        st.title("🔒 대장님 전용 AI 토론실")
        pwd = st.text_input("비밀번호를 입력하세요", type="password")
        if st.button("입장하기"):
            if pwd == app_password:
                st.session_state.authenticated = True
                st.rerun()
            else:
                st.error("비밀번호가 틀렸습니다.")
        st.stop()

# 2. 사이드바 설정 (API 키 및 모델 선택)
with st.sidebar:
    st.header("⚙️ 설정")
    
    default_gemini = get_secret("GEMINI_API_KEY", "")
    default_pplx = get_secret("PERPLEXITY_API_KEY", "")
    
    gemini_key = st.text_input("Gemini API Key", value=default_gemini, type="password", placeholder="AIza...")
    pplx_key = st.text_input("Perplexity API Key", value=default_pplx, type="password", placeholder="pplx-...")
    
    st.divider()
    pplx_model = st.selectbox(
        "Perplexity 모델 (비용 조절)",
        ["sonar", "sonar-pro"],
        index=0,
        help="sonar: 가성비 최고(회당 약 10~15원) / sonar-pro: 깊은 검색(회당 약 30~50원)"
    )
    
    mode = st.selectbox(
        "토론 목적 (프리셋)",
        ["일반 만능 리서치 & 결정", "가게 매출·운영 주간 분석", "프로그램 기획 & 코드 검증"]
    )

# 3. API 호출 함수
def call_perplexity(api_key, model, system_prompt, user_prompt):
    url = "https://api.perplexity.ai/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
    }
    res = requests.post(url, headers=headers, json=payload, timeout=90)
    if not res.ok:
        raise Exception(f"HTTP {res.status_code} 오류 상세: {res.text[:300]}")
    data = res.json()
    content = data["choices"][0]["message"]["content"]
    citations = data.get("citations", [])
    return content, citations


def call_gemini(api_key, prompt):
    client = genai.Client(api_key=api_key.strip())
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt
    )
    return response.text

# 4. 메인 화면 UI
st.title("🤖 AI 3자 토론 & 결론 도출실")
st.caption("Perplexity(최신 리서치) → Gemini(비판적 검토) → Gemini(최종 결론 및 실행안)")

topic = st.text_area(
    "토론할 주제나 데이터를 입력해 주세요",
    height=150,
    placeholder="예시:\n- 이번 주 가게 매출 데이터 붙여넣기 + 다음 주 날씨/운영 조언 요청\n- 특정 지역 낚시 포인트 최신 조황 및 채비 추천\n- 파이썬 자동화 스크립트 설계 및 최신 라이브러리 검증"
)

if st.button("🚀 3자 토론 시작하기", type="primary", use_container_width=True):
    if not gemini_key or not pplx_key:
        st.warning("왼쪽 사이드바에 Gemini와 Perplexity API 키를 모두 입력해 주세요.")
        st.stop()
    if not topic.strip():
        st.warning("토론할 주제를 입력해 주세요.")
        st.stop()

    # 목적별 맞춤 지시어
    mode_guide = {
        "일반 만능 리서치 & 결정": "최신 사실과 장단점을 객관적으로 비교해 실용적인 결정을 내려주세요.",
        "가게 매출·운영 주간 분석": "매출 데이터와 외부 변수(날씨, 상권, 트렌드)를 연결해 현실적인 발주·운영 개선안을 제시하세요.",
        "프로그램 기획 & 코드 검증": "최신 라이브러리/문법 기준으로 오류 가능성을 차단하고, 바로 실행 가능한 구조와 코드를 제시하세요."
    }[mode]

    try:
        # [1단계] Perplexity 리서치
        with st.status("1단계: Perplexity가 최신 정보와 팩트를 수집 중입니다...", expanded=True) as status:
            pplx_sys = f"당신은 팩트 중심의 전문 리서처입니다. 한국어로 답변하며, 최신 정보와 구체적인 근거를 정리하세요. 목적: {mode_guide}"
            research_result, citations = call_perplexity(pplx_key, pplx_model, pplx_sys, topic)
            status.update(label="✅ 1단계 완료: Perplexity 최신 리서치", state="complete", expanded=False)

        with st.expander("🔍 [1단계] Perplexity 리서치 결과 보기", expanded=False):
            st.markdown(research_result)
            if citations:
                st.markdown("**참고 출처:**")
                for i, cite in enumerate(citations, 1):
                    st.markdown(f"{i}. {cite}")

        # [2단계] Gemini 비평가
        with st.status("2단계: Gemini 비평가가 허점과 리스크를 검토 중입니다...", expanded=True) as status:
            critic_prompt = f"""
            당신은 날카로운 비판적 검토자입니다. 아래 [주제]와 [리서치 자료]를 읽고 다음을 한국어로 지적하세요.
            1. 자료에서 빠진 관점이나 숨은 리스크
            2. 현실적으로 실행할 때 부딪힐 문제점 또는 반론
            3. 반드시 추가 확인이 필요한 사항
            (목적: {mode_guide})

            [주제]
            {topic}

            [리서치 자료]
            {research_result}
            """
            critic_result = call_gemini(gemini_key, critic_prompt)
            status.update(label="✅ 2단계 완료: Gemini 비판적 검토", state="complete", expanded=False)

        with st.expander("⚖️ [2단계] Gemini 비평가 검토 보기", expanded=False):
            st.markdown(critic_result)

        # [3단계] Gemini 최종 의장
        with st.status("3단계: Gemini 의장이 최종 결론과 실행안을 정리 중입니다...", expanded=True) as status:
            chair_prompt = f"""
            당신은 최종 의사결정 의장입니다. [리서치 자료]와 [비판적 검토]를 종합하여 대장님께 보고할 최종 결론을 한국어로 작성하세요.
            반드시 아래 형식을 따르세요:
            1. 핵심 결론 (3줄 요약)
            2. 종합 분석 (리서치 장점 + 리스크 보완책)
            3. 바로 실행할 다음 할 일 (우선순위별 체크리스트)
            (목적: {mode_guide})

            [주제]
            {topic}

            [리서치 자료]
            {research_result}

            [비판적 검토]
            {critic_result}
            """
            final_result = call_gemini(gemini_key, chair_prompt)
            status.update(label="✅ 3단계 완료: 최종 결론 도출!", state="complete", expanded=False)

        st.divider()
        st.subheader("🏆 최종 결론 및 실행안")
        st.markdown(final_result)

        # 결과 파일 다운로드
        full_report = f"# AI 3자 토론 보고서 ({datetime.now().strftime('%Y-%m-%d %H:%M')})\n\n"
        full_report += f"## 주제\n{topic}\n\n"
        full_report += f"## 🏆 최종 결론\n{final_result}\n\n---\n"
        full_report += f"## 🔍 1단계: Perplexity 리서치\n{research_result}\n\n"
        full_report += f"## ⚖️ 2단계: Gemini 비판적 검토\n{critic_result}\n"

        st.download_button(
            label="💾 전체 보고서 저장 (.md)",
            data=full_report,
            file_name=f"AI_토론결과_{datetime.now().strftime('%Y%m%d_%H%M')}.md",
            mime="text/markdown"
        )

    except Exception as e:
        st.error(f"실행 중 오류가 발생했습니다: {e}")
