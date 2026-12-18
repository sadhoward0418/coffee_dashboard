import os
import sqlite3
from pathlib import Path
import requests
import pandas as pd
import numpy as np
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
import folium
from streamlit_folium import st_folium

# ========================
# 頁面設定（寬版單頁式）
# ========================
st.set_page_config(
    page_title="臺北市連鎖咖啡店展店評估系統",
    page_icon="☕",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
    <style>
        .block-container { padding-top: 1.5rem; padding-bottom: 2rem; }
        div[data-testid="stMetricValue"] { font-size: 1.8rem; }
    </style>
""", unsafe_allow_html=True)

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "coffee_api" / "coffee_eval.db"

# ========================
# 側邊欄：API 連線與篩選
# ========================
st.sidebar.title("☕ 控制面板")

api_base = st.sidebar.text_input(
    "FastAPI 位址",
    value=os.getenv("API_BASE_URL", "http://127.0.0.1:8000"),
    help="開發時連本機 127.0.0.1:8000；Demo 故障切換時可指向 GCP。",
).rstrip("/")

@st.cache_data(ttl=60)
def fetch_api(endpoint: str, base: str):
    try:
        r = requests.get(f"{base}{endpoint}", timeout=5)
        r.raise_for_status()
        return r.json(), None
    except Exception as e:
        return None, str(e)

districts_data, err_d = fetch_api("/districts", api_base)
stats_data, err_s = fetch_api("/statistics", api_base)
stores_data, err_st = fetch_api("/stores?limit=500", api_base)

if err_d or err_s or err_st:
    st.sidebar.error("🔴 API 連線失敗，請確認 FastAPI 是否已啟動")
    st.error(f"無法連線至 `{api_base}`。\n錯誤細節：{err_d or err_s or err_st}")
    st.stop()
else:
    st.sidebar.success("🟢 FastAPI 連線正常")

df_districts = pd.DataFrame(districts_data)
df_stores = pd.DataFrame(stores_data)

all_districts = sorted(df_districts["district"].unique().tolist())
all_brands = sorted(df_stores["brand"].unique().tolist())

sel_districts = st.sidebar.multiselect("行政區篩選", all_districts, default=all_districts)
sel_brands = st.sidebar.multiselect("品牌篩選（影響門市統計）", all_brands, default=all_brands)

st.sidebar.divider()
st.sidebar.subheader("🗺️ 地圖圖層開關")
show_mrt = st.sidebar.checkbox("顯示捷運站分布", value=True)
show_bus = st.sidebar.checkbox("顯示公車站點分布（取樣）", value=False)
show_pop_layer = st.sidebar.checkbox("顯示行政區人口與性別氣泡", value=True)

st.sidebar.divider()
st.sidebar.subheader("⚖️ 展店評分權重設定")
w_pop = st.sidebar.slider("人口與客群權重", 0.0, 1.0, 0.40, 0.05)
w_transit = st.sidebar.slider("大眾運輸可及性權重", 0.0, 1.0, 0.35, 0.05)
w_comp = st.sidebar.slider("低競爭度（藍海）權重", 0.0, 1.0, 0.25, 0.05)

df_d_filt = df_districts[df_districts["district"].isin(sel_districts)].copy()
df_s_filt = df_stores[
    df_stores["district"].isin(sel_districts) & df_stores["brand"].isin(sel_brands)
].copy()

# ========================
# 標題與頂部 KPI 列
# ========================
st.title("臺北市連鎖咖啡店展店評估系統")
st.caption("聚焦中山區、大安區、信義區｜整合商工登記、OSM、人口結構與大眾運輸指標（單頁總覽）")

k1, k2, k3, k4 = st.columns(4)
k1.metric("營業中登記門市（篩選後）", f"{len(df_s_filt)} 家", f"總登記 {stats_data['total_registry_records']} 筆")
k2.metric("OSM 咖啡門市總數", f"{int(df_d_filt['osm_store_count'].sum())} 家", "獨立比對來源")
k3.metric("區域總人口（115年10月）", f"{int(df_d_filt['population'].sum()):,} 人", f"20-39歲: {int(df_d_filt['age_20_39'].sum()):,}")
k4.metric("大眾運輸節點總數", f"{int(df_d_filt['mrt_unique_stations'].sum() + df_d_filt['bus_stops'].sum()):,} 處", f"捷運 {int(df_d_filt['mrt_unique_stations'].sum())} / 公車 {int(df_d_filt['bus_stops'].sum())}")

st.divider()

# ========================
# 輔助函式：唯讀開啟 coffee_eval.db 讀取地圖圖層
# ========================
@st.cache_data(ttl=300)
def load_table_sqlite(table_name: str):
    if not DB_PATH.exists():
        return None
    try:
        conn = sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True)
        df = pd.read_sql_query(f"SELECT * FROM {table_name}", conn)
        conn.close()
        return df
    except Exception:
        return None

def find_col(df: pd.DataFrame, candidates: list[str]):
    for c in candidates:
        for col in df.columns:
            if c.lower() in col.lower():
                return col
    return None

DISTRICT_CENTERS = {
    "中山區": (25.0645, 121.5335),
    "大安區": (25.0268, 121.5435),
    "信義區": (25.0330, 121.5685),
}

# ========================
# 第一列：互動地圖 + 圖表 2（品牌堆疊）
# ========================
col_map, col_c1 = st.columns([1.25, 1])

with col_map:
    st.subheader("🗺️ 1. 商圈、大眾運輸與人口分布地圖")
    m = folium.Map(location=[25.0418, 121.5480], zoom_start=13, tiles="CartoDB positron")

    if show_pop_layer:
        df_pop_m = load_table_sqlite("population_monthly")
        pop_lookup = {}
        if df_pop_m is not None:
            d_col = find_col(df_pop_m, ["district", "行政區", "區域"])
            m_col = find_col(df_pop_m, ["male", "男"])
            f_col = find_col(df_pop_m, ["female", "女"])
            if d_col and m_col and f_col:
                for _, row in df_pop_m.iterrows():
                    pop_lookup[str(row[d_col])] = (int(row[m_col]), int(row[f_col]))

        for _, row in df_d_filt.iterrows():
            dist = row["district"]
            lat, lon = DISTRICT_CENTERS.get(dist, (25.04, 121.55))
            pop = int(row["population"])
            if dist in pop_lookup:
                male, female = pop_lookup[dist]
                m_pct = male / max(male + female, 1) * 100
                f_pct = female / max(male + female, 1) * 100
                gender_html = f"<br>👨 男：{male:,} ({m_pct:.1f}%)<br>👩 女：{female:,} ({f_pct:.1f}%)"
            else:
                gender_html = ""

            popup_txt = f"<b>{dist}</b><br>總人口：{pop:,} 人<br>20-39歲：{int(row['age_20_39']):,} 人{gender_html}<br>營業中登記店數：{int(row['store_count'])} 家"
            folium.Circle(
                location=[lat, lon],
                radius=max(pop / 280, 450),
                color="#2E86AB",
                fill=True,
                fill_color="#2E86AB",
                fill_opacity=0.18,
                popup=folium.Popup(popup_txt, max_width=260),
                tooltip=f"{dist}：{pop:,} 人（點擊看男女比）",
            ).add_to(m)

    if show_mrt:
        df_mrt = load_table_sqlite("mrt_stations")
        if df_mrt is not None:
            lat_c = find_col(df_mrt, ["lat", "緯度"])
            lon_c = find_col(df_mrt, ["lon", "lng", "經度"])
            name_c = find_col(df_mrt, ["station_name", "name", "站名"])
            dist_c = find_col(df_mrt, ["district", "行政區"])
            if lat_c and lon_c:
                for _, r in df_mrt.dropna(subset=[lat_c, lon_c]).iterrows():
                    if dist_c and str(r[dist_c]) not in sel_districts:
                        continue
                    sname = r[name_c] if name_c else "捷運站"
                    folium.CircleMarker(
                        location=[float(r[lat_c]), float(r[lon_c])],
                        radius=6,
                        color="#D9534F",
                        fill=True,
                        fill_color="#D9534F",
                        fill_opacity=0.9,
                        tooltip=f"🚇 {sname}",
                    ).add_to(m)

    if show_bus:
        df_bus = load_table_sqlite("bus_stations")
        if df_bus is not None:
            lat_c = find_col(df_bus, ["lat", "緯度"])
            lon_c = find_col(df_bus, ["lon", "lng", "經度"])
            name_c = find_col(df_bus, ["stop_name", "name", "站名"])
            dist_c = find_col(df_bus, ["district", "行政區"])
            if lat_c and lon_c:
                sub_bus = df_bus.dropna(subset=[lat_c, lon_c])
                if dist_c:
                    sub_bus = sub_bus[sub_bus[dist_c].astype(str).isin(sel_districts)]
                for _, r in sub_bus.head(250).iterrows():
                    bname = r[name_c] if name_c else "公車站"
                    folium.CircleMarker(
                        location=[float(r[lat_c]), float(r[lon_c])],
                        radius=2.5,
                        color="#5CB85C",
                        fill=True,
                        fill_opacity=0.6,
                        tooltip=f"🚌 {bname}",
                    ).add_to(m)

    st_folium(m, height=380, use_container_width=True, returned_objects=[])
    st.caption("圖例：🔵 行政區人口氣泡（點擊看男女比）｜🔴 捷運站｜🟢 公車站")

with col_c1:
    st.subheader("🏪 2. 各行政區品牌門市分布")
    if len(df_s_filt) > 0:
        df_grp = df_s_filt.groupby(["district", "brand"]).size().reset_index(name="store_count")
        fig1 = px.bar(
            df_grp, x="district", y="store_count", color="brand",
            barmode="stack", text_auto=True,
            labels={"district": "行政區", "store_count": "營業中登記門市數", "brand": "品牌"},
            height=380,
        )
        fig1.update_layout(margin=dict(t=20, b=20, l=20, r=20), legend=dict(orientation="h", y=-0.22))
        st.plotly_chart(fig1, use_container_width=True)
    else:
        st.info("目前篩選條件下無門市資料。")

# ========================
# 第二列：圖表 3（登記 vs OSM）+ 圖表 4（人口與目標客群）
# ========================
col_c2, col_c3 = st.columns(2)

with col_c2:
    st.subheader("🔍 3. 商工登記 vs. OSM 門市覆蓋率對照")
    df_comp = pd.DataFrame(stats_data["brand_comparison"])
    fig2 = go.Figure()
    fig2.add_trace(go.Bar(name="商工登記（營業中）", x=df_comp["brand"], y=df_comp["registry_active_count"], marker_color="#2E86AB"))
    fig2.add_trace(go.Bar(name="OSM 咖啡門市", x=df_comp["brand"], y=df_comp["osm_store_count"], marker_color="#F6AE2D"))
    fig2.update_layout(
        barmode="group", height=320,
        margin=dict(t=20, b=20, l=20, r=20),
        legend=dict(orientation="h", y=-0.22),
        yaxis_title="門市數量",
    )
    st.plotly_chart(fig2, use_container_width=True)

with col_c3:
    st.subheader("👥 4. 人口結構與 20–39 歲客群比較")
    fig3 = go.Figure()
    fig3.add_trace(go.Bar(name="總人口（115年10月）", x=df_d_filt["district"], y=df_d_filt["population"], marker_color="#4C78A8"))
    fig3.add_trace(go.Bar(name="20–39歲客群（114年）", x=df_d_filt["district"], y=df_d_filt["age_20_39"], marker_color="#72B7B2"))
    fig3.update_layout(
        barmode="group", height=320,
        margin=dict(t=20, b=20, l=20, r=20),
        legend=dict(orientation="h", y=-0.22),
        yaxis_title="人數",
    )
    st.plotly_chart(fig3, use_container_width=True)

# ========================
# 第三列：圖表 5（展店綜合評分排行榜）+ 雷達圖
# ========================
st.subheader("🏆 5. 展店綜合評分模擬（依左側權重即時計算）")

if len(df_d_filt) > 0:
    score_df = df_d_filt.copy()
    def minmax(s):
        if s.max() == s.min():
            return pd.Series(np.full(len(s), 80.0), index=s.index)
        return (s - s.min()) / (s.max() - s.min()) * 60 + 40

    score_df["pop_score"] = minmax(score_df["population"] * 0.5 + score_df["age_20_39"] * 0.5)
    score_df["transit_score"] = minmax(score_df["mrt_unique_stations"] * 10 + score_df["bus_stops"])
    score_df["pop_per_store"] = score_df["population"] / score_df["store_count"].replace(0, 1)
    score_df["comp_score"] = minmax(score_df["pop_per_store"])

    w_sum = max(w_pop + w_transit + w_comp, 0.01)
    score_df["total_score"] = (
        score_df["pop_score"] * w_pop
        + score_df["transit_score"] * w_transit
        + score_df["comp_score"] * w_comp
    ) / w_sum
    score_df = score_df.sort_values("total_score", ascending=False).reset_index(drop=True)

    c_bar, c_radar = st.columns([1.1, 1])
    with c_bar:
        fig_rank = px.bar(
            score_df, x="total_score", y="district", orientation="h",
            text=score_df["total_score"].map(lambda x: f"{x:.1f} 分"),
            color="total_score", color_continuous_scale="Teal",
            labels={"total_score": "綜合評分", "district": "行政區"},
            height=290,
        )
        fig_rank.update_layout(
            yaxis=dict(autorange="reversed"),
            margin=dict(t=15, b=20, l=20, r=20),
            coloraxis_showscale=False,
        )
        st.plotly_chart(fig_rank, use_container_width=True)

    with c_radar:
        fig_radar = go.Figure()
        categories = ["人口客群力", "大眾運輸力", "低競爭藍海力"]
        for _, row in score_df.iterrows():
            fig_radar.add_trace(go.Scatterpolar(
                r=[row["pop_score"], row["transit_score"], row["comp_score"]],
                theta=categories, fill="toself", name=row["district"]
            ))
        fig_radar.update_layout(
            polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
            height=290,
            margin=dict(t=20, b=20, l=30, r=30),
            legend=dict(orientation="h", y=-0.18),
        )
        st.plotly_chart(fig_radar, use_container_width=True)

# ========================
# 底部折疊明細表
# ========================
with st.expander("📋 展開營業中登記門市明細表（支援搜尋與排序）"):
    kw = st.text_input("關鍵字搜尋（門市名稱 / 地址）", "")
    view_df = df_s_filt[["brand", "name", "district", "address", "is_same_address_multi_branch"]].copy()
    if kw:
        mask = view_df["name"].str.contains(kw, na=False) | view_df["address"].str.contains(kw, na=False)
        view_df = view_df[mask]
    view_df.columns = ["品牌", "門市名稱", "行政區", "登記地址", "同地址多分公司"]
    st.dataframe(view_df, use_container_width=True, hide_index=True)