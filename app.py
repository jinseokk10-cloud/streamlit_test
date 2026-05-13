import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime

st.set_page_config(
    page_title="국내 주식 대시보드",
    page_icon="📈",
    layout="wide",
)

STOCKS = {
    "삼성전자": "005930.KS",
    "SK하이닉스": "000660.KS",
    "NAVER": "035420.KS",
    "카카오": "035720.KS",
    "현대차": "005380.KS",
    "LG전자": "066570.KS",
    "POSCO홀딩스": "005490.KS",
    "셀트리온": "068270.KS",
    "KB금융": "105560.KS",
    "삼성바이오로직스": "207940.KS",
    "삼성SDI": "006400.KS",
    "LG화학": "051910.KS",
    "기아": "000270.KS",
    "신한지주": "055550.KS",
    "하나금융지주": "086790.KS",
    "SK텔레콤": "017670.KS",
    "KT": "030200.KS",
    "현대모비스": "012330.KS",
    "삼성물산": "028260.KS",
    "한국전력": "015760.KS",
}

PERIOD_MAP = {
    "1개월": "1mo",
    "3개월": "3mo",
    "6개월": "6mo",
    "1년": "1y",
    "2년": "2y",
}

st.title("📈 국내 주식 대시보드")
st.caption(f"데이터 제공: Yahoo Finance | 업데이트: {datetime.now().strftime('%Y-%m-%d %H:%M')}")


@st.cache_data(ttl=300)
def load_stock_data(ticker: str, period: str) -> pd.DataFrame:
    df = yf.download(ticker, period=period, auto_adjust=True, progress=False)
    # 최신 yfinance는 단일 종목도 MultiIndex 컬럼으로 반환 → 첫 번째 레벨만 사용
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df


@st.cache_data(ttl=300)
def load_info(ticker: str) -> dict:
    try:
        return yf.Ticker(ticker).info
    except Exception:
        return {}


def fmt_price(v) -> str:
    try:
        return f"{float(v):,.0f}원"
    except Exception:
        return "N/A"


def fmt_pct(v) -> str:
    try:
        sign = "+" if v >= 0 else ""
        return f"{sign}{float(v):.2f}%"
    except Exception:
        return "N/A"


def get_change(df: pd.DataFrame):
    try:
        close = df["Close"]
        latest = float(close.iloc[-1])
        prev = float(close.iloc[-2])
        change = latest - prev
        pct = change / prev * 100
        return latest, change, pct
    except Exception:
        return None, None, None


# ── 사이드바 ─────────────────────────────────────────────
with st.sidebar:
    st.header("⚙️ 설정")
    period_label = st.selectbox("기간", list(PERIOD_MAP.keys()), index=2)
    period = PERIOD_MAP[period_label]

    selected_stocks = st.multiselect(
        "종목 선택",
        list(STOCKS.keys()),
        default=list(STOCKS.keys()),
    )

    chart_type = st.radio("차트 유형", ["캔들차트", "라인차트"], horizontal=True)

    if st.button("🔄 데이터 새로고침"):
        st.cache_data.clear()
        st.rerun()

if not selected_stocks:
    st.warning("사이드바에서 종목을 하나 이상 선택하세요.")
    st.stop()

# ── 요약 카드 ─────────────────────────────────────────────
st.subheader("📊 종목 요약")

with st.spinner("데이터 불러오는 중..."):
    summary_rows = []
    stock_data: dict[str, pd.DataFrame] = {}

    for name in selected_stocks:
        ticker = STOCKS[name]
        df = load_stock_data(ticker, period)
        stock_data[name] = df
        if df.empty:
            continue
        latest, change, pct = get_change(df)
        volume = int(df["Volume"].iloc[-1]) if latest else 0
        high52 = float(df["High"].max())
        low52 = float(df["Low"].min())
        summary_rows.append({
            "종목": name,
            "현재가": latest,
            "전일대비": change,
            "등락률(%)": pct,
            "거래량": volume,
            "기간최고": high52,
            "기간최저": low52,
        })

cols = st.columns(min(len(selected_stocks), 5))
for i, row in enumerate(summary_rows):
    with cols[i % 5]:
        color = "normal" if row["전일대비"] is None else ("inverse" if row["전일대비"] < 0 else "normal")
        delta_str = None
        if row["전일대비"] is not None:
            sign = "+" if row["전일대비"] >= 0 else ""
            delta_str = f"{sign}{row['전일대비']:,.0f} ({fmt_pct(row['등락률(%)'])})"
        st.metric(
            label=row["종목"],
            value=fmt_price(row["현재가"]),
            delta=delta_str,
        )

# ── 비교 테이블 ───────────────────────────────────────────
st.divider()
st.subheader("📋 종목 비교")

if summary_rows:
    display_df = pd.DataFrame(summary_rows).set_index("종목")
    display_df["현재가"] = display_df["현재가"].apply(lambda x: f"{x:,.0f}" if x else "N/A")
    display_df["전일대비"] = display_df["전일대비"].apply(
        lambda x: f"+{x:,.0f}" if x and x >= 0 else f"{x:,.0f}" if x else "N/A"
    )
    display_df["등락률(%)"] = display_df["등락률(%)"].apply(fmt_pct)
    display_df["거래량"] = display_df["거래량"].apply(lambda x: f"{x:,}")
    display_df["기간최고"] = display_df["기간최고"].apply(lambda x: f"{x:,.0f}")
    display_df["기간최저"] = display_df["기간최저"].apply(lambda x: f"{x:,.0f}")
    st.dataframe(display_df, use_container_width=True)

# ── 수익률 비교 차트 ──────────────────────────────────────
st.divider()
st.subheader("📉 수익률 비교 (기간 기준 정규화)")

norm_fig = go.Figure()
for name in selected_stocks:
    df = stock_data.get(name)
    if df is None or df.empty:
        continue
    close = df["Close"].squeeze()
    normalized = (close / float(close.iloc[0]) - 1) * 100
    norm_fig.add_trace(go.Scatter(
        x=normalized.index,
        y=normalized.values,
        name=name,
        mode="lines",
    ))

norm_fig.update_layout(
    yaxis_title="수익률 (%)",
    xaxis_title="날짜",
    hovermode="x unified",
    height=400,
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
)
norm_fig.add_hline(y=0, line_dash="dash", line_color="gray", opacity=0.5)
st.plotly_chart(norm_fig, use_container_width=True)

# ── 개별 종목 차트 ────────────────────────────────────────
st.divider()
st.subheader("🕯️ 개별 종목 차트")

selected_for_chart = st.selectbox("차트 볼 종목 선택", selected_stocks)
df_chart = stock_data.get(selected_for_chart)

if df_chart is not None and not df_chart.empty:
    fig = go.Figure()

    if chart_type == "캔들차트":
        fig.add_trace(go.Candlestick(
            x=df_chart.index,
            open=df_chart["Open"].squeeze(),
            high=df_chart["High"].squeeze(),
            close=df_chart["Close"].squeeze(),
            low=df_chart["Low"].squeeze(),
            name=selected_for_chart,
            increasing_line_color="#EF5350",
            decreasing_line_color="#1976D2",
        ))
    else:
        fig.add_trace(go.Scatter(
            x=df_chart.index,
            y=df_chart["Close"].squeeze(),
            name="종가",
            line=dict(color="#EF5350", width=2),
            fill="tozeroy",
            fillcolor="rgba(239,83,80,0.08)",
        ))

    # 20일 이동평균
    ma20 = df_chart["Close"].squeeze().rolling(20).mean()
    fig.add_trace(go.Scatter(
        x=df_chart.index, y=ma20,
        name="MA20", line=dict(color="orange", width=1.5, dash="dot"),
    ))

    # 거래량 서브플롯
    colors = ["#EF5350" if float(c) >= float(o) else "#1976D2"
              for c, o in zip(df_chart["Close"].squeeze(), df_chart["Open"].squeeze())]

    from plotly.subplots import make_subplots
    fig2 = make_subplots(rows=2, cols=1, shared_xaxes=True,
                         row_heights=[0.75, 0.25], vertical_spacing=0.03)

    for trace in fig.data:
        fig2.add_trace(trace, row=1, col=1)

    fig2.add_trace(go.Bar(
        x=df_chart.index,
        y=df_chart["Volume"].squeeze(),
        name="거래량",
        marker_color=colors,
        opacity=0.7,
    ), row=2, col=1)

    fig2.update_layout(
        title=f"{selected_for_chart} ({STOCKS[selected_for_chart]}) — {period_label}",
        xaxis_rangeslider_visible=False,
        height=550,
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    fig2.update_yaxes(title_text="가격 (원)", row=1, col=1)
    fig2.update_yaxes(title_text="거래량", row=2, col=1)
    st.plotly_chart(fig2, use_container_width=True)

# ── 원시 데이터 ───────────────────────────────────────────
with st.expander("📄 원시 데이터 보기"):
    raw_name = st.selectbox("종목", selected_stocks, key="raw_select")
    raw_df = stock_data.get(raw_name)
    if raw_df is not None and not raw_df.empty:
        st.dataframe(raw_df.tail(60).sort_index(ascending=False), use_container_width=True)
        csv = raw_df.to_csv().encode("utf-8-sig")
        st.download_button(
            "CSV 다운로드",
            data=csv,
            file_name=f"{raw_name}_{period}.csv",
            mime="text/csv",
        )

st.caption("※ 주가 데이터는 최대 15분 지연될 수 있습니다.")
