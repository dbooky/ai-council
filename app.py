import streamlit as st
import pandas as pd
from openai import OpenAI
from google import genai
from google.genai import types

# 1. 페이지 기본 설정
st.set_page_config(page_title="대장님 AI 3자 토론실", page_icon="🤖", layout="wide")

# 2. 비밀번호 잠금 (Streamlit Secrets에 APP_PASSWORD가 있을 때만 작동)
if "APP_PASSWORD" in st.secrets:
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False

    if not st.session_state.authenticated:
        st.title("🔒 대장님 전용 AI 토론실")
        pwd = st.text_input("접속 비밀번호를 입력하세요", type="password")
        if st.button("입장하기", type="primary"):
            if pwd == st.secrets["APP_PASSWORD"]:
                st.session_state.authenticated = True
                st.rerun()
            else:
                st.error("비밀번호가 틀렸습니다.")
        st.stop()

# 3. 사이드바 설정
with st.sidebar:
    st.header("⚙️ 설정")

    default_gemini = st.secrets.get("GEMINI_API_KEY", "")
    default_pplx = st.secrets.get("PERPLEXITY_API_KEY", "")

    gemini_key = st.text_input("Gemini API Key", value=default_gemini, type="password")
    pplx_key = st.text_input("Perplexity API Key", value=default_pplx, type="password")

    st.divider()

    st.subheader("🧠 모델 & 비용 조절")
    gemini_model = st.selectbox(
        "Gemini 모델 (2·3단계)",
        ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.5-pro"],

        index=0,
        help="Flash: 빠름/추천 | Pro: 정밀 분석 | Flash-Lite: 초고속"
    )
    pplx_model = st.selectbox(
        "Perplexity 모델 (1단계 검색)",
        ["sonar", "sonar-pro"],
        index=0,
        help="sonar: 가성비 최고 | sonar-pro: 심층 검색"
    )
    search_size = st.radio(
        "Perplexity 검색 범위 (비용 조절)",
        ["low", "medium"],
        index=0,
        horizontal=True,
        help="low: 비용 절약/빠름 | medium: 더 깊은 웹 검색"
    )

    st.divider()

    preset = st.selectbox(
        "토론 목적 (프리셋)",
        [
            "일반 만능 리서치 & 결정",
            "가게 운영·매출 분석",
            "기술 사양·문서 검토 (리스크 & 질의사항)",
            "낚시·여행·쇼핑 비교"
        ]
    )

# 4. 메인 화면
st.title("🤖 AI 3자 토론 & 결론 도출실")
st.caption("1단계: Perplexity(최신 리서치) → 2단계: Gemini(낙관·비관·재무 3각 검토) → 3단계: Gemini(최종 결론 및 실행안)")

user_query = st.text_area(
    "토론할 주제나 질문을 입력해 주세요",
    height=130,
    placeholder="예시:\n- 첨부한 매출표 기준으로 다음 달 재고 발주 전략과 리스크 분석\n- 첨부한 밸브 사양서(PDF)에서 누락된 시험 조건이나 주의할 점 검토"
)

uploaded_files = st.file_uploader(
    "📎 자료 업로드 (선택) - 엑셀, CSV, PDF, 이미지 (무료인 Gemini만 읽어 Perplexity 비용을 아낍니다)",
    type=["xlsx", "xls", "csv", "pdf", "png", "jpg", "jpeg"],
    accept_multiple_files=True
)

# 프리셋별 시스템 지침
PRESET_GUIDE = {
    "일반 만능 리서치 & 결정": "실용적이고 객관적인 관점에서 핵심 장단점과 바로 실행할 행동을 정리하세요.",
    "가게 운영·매출 분석": "무인 매장/자영업 관점에서 수익성, 재고·발주, 계절성, 인건비/고정비 리스크 중심으로 분석하세요.",
    "기술 사양·문서 검토 (리스크 & 질의사항)": "엔지니어링 실무 관점에서 규격 요구사항, 누락/모호한 조건, 제작·시험 리스크, 고객사 질의사항(TQ)을 구분해 정리하세요.",
    "낚시·여행·쇼핑 비교": "예산, 이동 동선, 가성비, 기존 장비 호환성, 현장 변수(날씨·물때 등)를 중심으로 비교하세요."
}

# 5. 실행 버튼
if st.button("🚀 3자 토론 시작하기", type="primary", use_container_width=True):
    if not gemini_key or not pplx_key:
        st.error("왼쪽 사이드바에 Gemini API Key와 Perplexity API Key를 모두 입력해 주세요.")
        st.stop()
    if not user_query.strip():
        st.warning("토론할 주제를 입력해 주세요.")
        st.stop()

    # 업로드 파일 처리 (Gemini 전용)
    gemini_file_parts = []
    excel_text_summary = ""

    if uploaded_files:
        for f in uploaded_files:
            file_ext = f.name.split(".")[-1].lower()
            try:
                if file_ext in ["xlsx", "xls"]:
                    df = pd.read_excel(f)
                    excel_text_summary += f"\n\n[첨부 엑셀: {f.name} (상위 100행)]\n" + df.head(100).to_csv(index=False)
                elif file_ext == "csv":
                    df = pd.read_csv(f)
                    excel_text_summary += f"\n\n[첨부 CSV: {f.name} (상위 100행)]\n" + df.head(100).to_csv(index=False)
                elif file_ext == "pdf":
                    gemini_file_parts.append(
                        types.Part.from_bytes(data=f.getvalue(), mime_type="application/pdf")
                    )
                elif file_ext in ["png", "jpg", "jpeg"]:
                    gemini_file_parts.append(
                        types.Part.from_bytes(data=f.getvalue(), mime_type=f.type)
                    )
            except Exception as e:
                st.error(f"파일 처리 오류 ({f.name}): {e}")

    # --- 1단계: Perplexity 최신 리서치 ---
    with st.status("1단계: Perplexity가 최신 자료를 검색 중입니다...", expanded=True) as status:
        try:
            pplx_client = OpenAI(api_key=pplx_key, base_url="https://api.perplexity.ai")
            pplx_res = pplx_client.chat.completions.create(
                model=pplx_model,
                messages=[
                    {
                        "role": "system",
                        "content": f"당신은 최신 사실과 데이터를 조사하는 리서처입니다. {PRESET_GUIDE[preset]} 출처와 핵심 팩트 위주로 간결하게 한국어로 정리하세요."
                    },
                    {"role": "user", "content": user_query}
                ],
                extra_body={"web_search_options": {"search_context_size": search_size}}
            )
            step1_text = pplx_res.choices[0].message.content
            status.update(label="1단계 완료: Perplexity 최신 리서치", state="complete", expanded=False)
        except Exception as e:
            st.error(f"Perplexity 오류: {e}")
            st.stop()

    with st.expander("🔍 1단계: Perplexity 최신 리서치 결과 보기", expanded=False):
        st.markdown(step1_text)

    # --- 2단계: Gemini 3각 비판적 검토 ---
    gemini_client = genai.Client(api_key=gemini_key)

    with st.status(f"2단계: Gemini({gemini_model})가 3가지 관점으로 날카롭게 검토 중입니다...", expanded=True) as status:
        try:
            step2_prompt = f"""
            [사용자 질문]
            {user_query}

            [1단계 최신 리서치 결과]
            {step1_text}
            {excel_text_summary}

            [역할 및 지시사항]
            {PRESET_GUIDE[preset]}
            위 자료와 첨부 파일(있을 경우)을 바탕으로 아래 3명의 전문가 관점으로 나누어 날카롭게 토론하세요. 각 관점은 핵심만 3~4줄로 간결하게 작성하세요.
            1. 🟢 낙관·기회 전문가: 가장 큰 이점과 기회 요인
            2. 🔴 비관·현실 전문가: 숨겨진 허점, 실행 시 막힐 부분, 반론
            3. 💰 재무·리스크 전문가: 비용, 수익성, 법적/기술적 리스크
            """
            step2_contents = [step2_prompt] + gemini_file_parts
            step2_res = gemini_client.models.generate_content(
                model=gemini_model,
                contents=step2_contents
            )
            step2_text = step2_res.text
            status.update(label="2단계 완료: Gemini 3각 검토", state="complete", expanded=False)
        except Exception as e:
            st.error(f"Gemini 2단계 오류: {e}")
            st.stop()

    with st.expander("⚖️ 2단계: Gemini 3각 토론 (낙관 · 비관 · 리스크) 보기", expanded=False):
        st.markdown(step2_text)

    # --- 3단계: Gemini 최종 결론 및 실행안 ---
    with st.status("3단계: 최종 결론과 실행 계획을 정리 중입니다...", expanded=True) as status:
        try:
            step3_prompt = f"""
            당신은 최종 의사결정권자를 돕는 수석 참모입니다.
            아래 질문, 리서치, 3각 토론 내용과 첨부 자료를 종합하여 최종 결론을 내리세요.

            [사용자 질문]
            {user_query}

            [1단계 리서치]
            {step1_text}

            [2단계 3각 토론]
            {step2_text}

            [출력 형식]
            - **핵심 결론:** 2~3줄로 명확하게 단정
            - **주요 비교/체크포인트:** 필요 시 표로 깔끔하게 정리
            - **바로 할 일 (Next Steps):** 우선순위 1, 2, 3번으로 구체적 행동 제시
            """
            step3_contents = [step3_prompt] + gemini_file_parts
            step3_res = gemini_client.models.generate_content(
                model=gemini_model,
                contents=step3_contents
            )
            step3_text = step3_res.text
            status.update(label="3단계 완료: 최종 결론 도출!", state="complete", expanded=False)
        except Exception as e:
            st.error(f"Gemini 3단계 오류: {e}")
            st.stop()

    st.subheader("🎯 최종 결론 및 실행안")
    st.markdown(step3_text)
    # --- 💾 결과 다운로드 버튼 (추가 토큰 소모 없음) ---
    report_text = f"""# AI 3자 토론 결과 보고서

## 질문
{user_query}

---
## 1단계: Perplexity 최신 리서치
{step1_text}

---
## 2단계: Gemini 3각 토론 (낙관 · 비관 · 리스크)
{step2_text}

---
## 3단계: 최종 결론 및 실행안
{step3_text}
"""
    st.download_button(
        label="💾 전체 토론 결과 다운로드 (.txt)",
        data=report_text,
        file_name="AI_3자토론_결과.txt",
        mime="text/plain",
        use_container_width=True
    )
