
import io
import re
from dataclasses import dataclass
from typing import List, Tuple

import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="코인 손익 리포트",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ---------- Style ----------
st.markdown("""
<style>
    .block-container {max-width: 1120px; padding-top: 2rem; padding-bottom: 4rem;}
    [data-testid="stHeader"] {background: transparent;}
    .hero {
        padding: 26px 30px;
        border-radius: 22px;
        background: linear-gradient(135deg, #0f172a 0%, #1e293b 70%, #334155 100%);
        color: white;
        margin-bottom: 22px;
    }
    .hero h1 {font-size: 2rem; margin: 0 0 8px 0;}
    .hero p {color: #cbd5e1; margin: 0; font-size: 1rem;}
    .section-title {font-size: 1.15rem; font-weight: 750; margin-top: 18px;}
    .small-note {color: #64748b; font-size: .9rem;}
    .result-card {
        background: white;
        border: 1px solid #e2e8f0;
        border-radius: 18px;
        padding: 18px 20px;
        min-height: 112px;
        box-shadow: 0 5px 20px rgba(15,23,42,.04);
    }
    .result-label {color: #64748b; font-size: .9rem; margin-bottom: 8px;}
    .result-value {color: #0f172a; font-size: 1.55rem; font-weight: 800;}
    .profit {color: #15803d;}
    .loss {color: #dc2626;}
    .stFileUploader section {
        border-radius: 18px;
        border: 1.5px dashed #94a3b8;
        padding: 12px;
        background: #f8fafc;
    }
    div[data-testid="stNumberInput"] input {
        border-radius: 12px;
    }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="hero">
    <h1>내 빗썸 투자 손익 확인하기</h1>
    <p>거래내역 파일을 올리면 입금·출금·수수료를 정리해 실제 투자 결과를 계산합니다.</p>
</div>
""", unsafe_allow_html=True)

REQUIRED = ["거래일시", "자산", "거래구분", "거래수량", "체결가격", "거래금액", "수수료", "정산금액"]

def extract_number(value) -> float:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return 0.0
    text = str(value).replace(",", "").strip()
    match = re.search(r"[-+]?\d+(?:\.\d+)?", text)
    return float(match.group()) if match else 0.0

def read_bithumb_file(uploaded) -> pd.DataFrame:
    raw = uploaded.getvalue()
    name = uploaded.name.lower()

    if name.endswith(".csv"):
        errors = []
        for enc in ("utf-8-sig", "cp949", "euc-kr", "utf-8"):
            try:
                df = pd.read_csv(io.BytesIO(raw), encoding=enc, header=None)
                break
            except Exception as exc:
                errors.append(str(exc))
        else:
            raise ValueError("CSV 파일을 읽지 못했습니다.")
    else:
        engine = "openpyxl" if name.endswith(".xlsx") else "xlrd"
        df = pd.read_excel(io.BytesIO(raw), header=None, engine=engine)

    header_row = None
    for idx in range(min(len(df), 20)):
        row_values = [str(x).strip() for x in df.iloc[idx].tolist()]
        if "거래일시" in row_values and "거래구분" in row_values:
            header_row = idx
            break

    if header_row is None:
        raise ValueError("빗썸 거래내역 머리글을 찾지 못했습니다.")

    headers = [str(x).strip() for x in df.iloc[header_row].tolist()]
    data = df.iloc[header_row + 1:].copy()
    data.columns = headers
    data = data.dropna(how="all")

    missing = [c for c in REQUIRED if c not in data.columns]
    if missing:
        raise ValueError("필수 항목이 없습니다: " + ", ".join(missing))

    return data[REQUIRED].copy()

def normalize(df: pd.DataFrame, source: str) -> pd.DataFrame:
    out = df.copy()
    out["파일"] = source
    out["거래일시"] = pd.to_datetime(out["거래일시"], errors="coerce")
    for src, target in [
        ("거래수량", "거래수량_숫자"),
        ("체결가격", "체결가격_숫자"),
        ("거래금액", "거래금액_숫자"),
        ("수수료", "수수료_숫자"),
        ("정산금액", "정산금액_숫자"),
    ]:
        out[target] = out[src].map(extract_number)
    out["수수료_숫자"] = out["수수료_숫자"].abs()
    return out

def won(v: float) -> str:
    return f"{v:,.0f}원"

def result_card(label: str, value: str, css_class: str = ""):
    st.markdown(
        f'<div class="result-card"><div class="result-label">{label}</div>'
        f'<div class="result-value {css_class}">{value}</div></div>',
        unsafe_allow_html=True,
    )

st.markdown('<div class="section-title">1. 거래내역 파일 올리기</div>', unsafe_allow_html=True)
uploaded_files = st.file_uploader(
    "빗썸에서 내려받은 xlsx, xls 또는 csv 파일을 선택하세요.",
    type=["xlsx", "xls", "csv"],
    accept_multiple_files=True,
    label_visibility="collapsed",
)
st.markdown(
    '<div class="small-note">여러 기간 파일을 한 번에 선택할 수 있습니다. 이 MVP는 별도 저장 기능 없이 현재 세션에서만 처리합니다.</div>',
    unsafe_allow_html=True,
)

if not uploaded_files:
    st.info("샘플 파일 또는 본인의 빗썸 거래내역 파일을 올리면 분석이 시작됩니다.")
    st.stop()

frames: List[pd.DataFrame] = []
issues: List[str] = []

for file in uploaded_files:
    try:
        frames.append(normalize(read_bithumb_file(file), file.name))
    except Exception as exc:
        issues.append(f"{file.name}: {exc}")

if issues:
    st.error("\n".join(issues))

if not frames:
    st.stop()

tx = pd.concat(frames, ignore_index=True)
before = len(tx)
dedupe_columns = ["거래일시", "자산", "거래구분", "거래수량", "거래금액", "정산금액"]
tx = tx.drop_duplicates(subset=dedupe_columns).copy()
duplicates = before - len(tx)

# Period
valid_dates = tx["거래일시"].dropna()
period_text = "날짜 확인 불가"
if not valid_dates.empty:
    period_text = f"{valid_dates.min():%Y-%m-%d} ~ {valid_dates.max():%Y-%m-%d}"

# Totals
krw = tx["자산"].astype(str).str.strip().eq("원화")
deposit = tx.loc[krw & tx["거래구분"].eq("입금"), "정산금액_숫자"].sum()
withdraw = -tx.loc[krw & tx["거래구분"].eq("출금"), "정산금액_숫자"].sum()
buy = tx.loc[tx["거래구분"].eq("매수"), "거래금액_숫자"].sum()
sell = tx.loc[tx["거래구분"].eq("매도"), "거래금액_숫자"].sum()
fee = tx["수수료_숫자"].sum()
interest = tx.loc[tx["거래구분"].eq("예치금 이용료"), "정산금액_숫자"].sum()
external_in = int(tx["거래구분"].eq("외부입금").sum())
external_out = int(tx["거래구분"].eq("외부출금").sum())

st.success(f"{len(uploaded_files)}개 파일 · {len(tx):,}건 분석 완료 · 거래기간 {period_text}")

st.markdown('<div class="section-title">2. 현재 남은 자산 입력</div>', unsafe_allow_html=True)
c1, c2 = st.columns(2)
with c1:
    current_asset = st.number_input(
        "현재 빗썸 총 평가액",
        min_value=0,
        value=0,
        step=10000,
        help="원화 잔액과 현재 보유 코인의 평가금액을 합쳐 입력합니다.",
    )
with c2:
    external_asset = st.number_input(
        "외부 거래소·지갑에 남은 코인 평가액",
        min_value=0,
        value=0,
        step=10000,
        help="빗썸 밖으로 옮겼지만 아직 보유 중인 코인만 입력합니다.",
    )

net_invested = deposit - withdraw
current_total = float(current_asset + external_asset)
total_pnl = current_total + withdraw - deposit
return_rate = (total_pnl / deposit * 100) if deposit > 0 else 0.0
pnl_class = "profit" if total_pnl >= 0 else "loss"

st.markdown('<div class="section-title">3. 투자 결과</div>', unsafe_allow_html=True)
r1, r2, r3, r4 = st.columns(4)
with r1:
    result_card("총 원화 입금", won(deposit))
with r2:
    result_card("총 원화 출금", won(withdraw))
with r3:
    result_card("순투자금", won(net_invested))
with r4:
    result_card("누적 수수료", won(fee))

r5, r6, r7 = st.columns(3)
with r5:
    result_card("현재·외부 자산", won(current_total))
with r6:
    result_card("총손익", won(total_pnl), pnl_class)
with r7:
    result_card("총수익률", f"{return_rate:,.2f}%", pnl_class)

st.divider()
left, right = st.columns([1, 1])

with left:
    st.subheader("거래 요약")
    summary = pd.DataFrame({
        "항목": ["총 매수액", "총 매도액", "예치금 이용료", "외부입금 건수", "외부출금 건수", "중복 제거"],
        "결과": [won(buy), won(sell), won(interest), f"{external_in:,}건", f"{external_out:,}건", f"{duplicates:,}건"],
    })
    st.dataframe(summary, hide_index=True, use_container_width=True)

with right:
    st.subheader("거래 유형")
    kind_summary = (
        tx.groupby("거래구분", dropna=False)
        .size()
        .sort_values(ascending=False)
        .rename("건수")
        .reset_index()
    )
    st.bar_chart(kind_summary.set_index("거래구분"))

with st.expander("분석된 거래내역 확인"):
    show_cols = [
        "거래일시", "자산", "거래구분",
        "거래수량", "거래금액", "수수료", "정산금액", "파일"
    ]
    st.dataframe(
        tx[show_cols].sort_values("거래일시", ascending=False),
        use_container_width=True,
        hide_index=True,
        height=430,
    )

csv_bytes = tx.to_csv(index=False).encode("utf-8-sig")
st.download_button(
    "분석 결과 CSV 내려받기",
    data=csv_bytes,
    file_name="bithumb_pnl_analysis.csv",
    mime="text/csv",
)

st.warning(
    "현재 버전의 총손익은 원화 입출금과 현재 자산을 기준으로 계산합니다. "
    "전체 거래기간이 빠졌거나, 외부로 옮긴 코인의 현재 가치가 누락되면 실제 누적 손익과 차이가 생길 수 있습니다."
)
