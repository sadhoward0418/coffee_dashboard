import os
import sqlite3
from pathlib import Path
from urllib.parse import unquote, urlsplit

import folium
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st
from dotenv import load_dotenv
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

# 載入本機 .env（雲端部署時改讀 Streamlit Secrets）
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR / "coffee_api" / ".env")


def get_config(key: str, default: str = "") -> str:
    """優先讀取 Streamlit Cloud Secrets，其次讀取環境變數。"""
    try:
        if key in st.secrets:
            val = st.secrets[key]
            return str(val).strip()
    except Exception:
        pass
    return os.getenv(key, default).strip()


def mask_db_url(db_url: str) -> str:
    """僅顯示主機、埠號與資料庫名稱，隱藏帳號與密碼。"""
    if not db_url:
        return "未設定"
    try:
        url = urlsplit(db_url)
        return f"{url.hostname}:{url.port or 3306}/{url.path.lstrip('/')}"
    except Exception:
        return "格式異常"


# ========================
# 資料讀取層：支援 FastAPI 與雲端直連資料庫（GCP MySQL / SQLite 快照）
# ========================
@st.cache_data(ttl=60)
def fetch_api_bundle(base: str):
    timeout = 1.5 if ("127.0.0.1" in base or "localhost" in base) else 5.0
    try:
        r_d = requests.get(f"{base}/districts", timeout=timeout)
        r_d.raise_for_status()
        r_s = requests.get(f"{base}/statistics", timeout=timeout)
        r_s.raise_for_status()
        r_st = requests.get(f"{base}/stores?limit=500", timeout=timeout)
        r_st.raise_for_status()
        db_source = r_d.headers.get("X-DB-Source", "unknown")
        db_host = r_d.headers.get("X-DB-Host", "")
        return {
            "districts": r_d.json(),
            "statistics": r_s.json(),
            "stores": r_st.json(),
            "db_source": db_source,
            "db_host": db_host,
        }, None
    except Exception as e:
        return None, str(e)


def _open_mysql(db_url: str):
    import pymysql

    url = urlsplit(db_url)
    if url.scheme not in ("mysql", "mysql+pymysql", "mariadb", "mariadb+pymysql") or not url.hostname or not url.path.strip("/"):
        raise ValueError("DATABASE_URL 必須為包含主機與資料庫名稱的 MySQL/MariaDB URL")
    return pymysql.connect(
        host=url.hostname,
        port=url.port or 3306,
        user=unquote(url.username or ""),
        password=unquote(url.password or ""),
        database=unquote(url.path.lstrip("/")),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=5,
        read_timeout=10,
        write_timeout=10,
        autocommit=False,
    )


def _query_rows(conn, sql: str) -> list[dict]:
    cur = conn.cursor()
    try:
        cur.execute(sql)
        return [dict(row) for row in cur.fetchall()]
    finally:
        cur.close()


def _load_bundle_from_conn(conn) -> dict:
    districts = _query_rows(conn, """
        SELECT d.district, COALESCE(s.store_count, 0) AS store_count,
               COALESCE(s.brand_count, 0) AS brand_count, d.osm_coffee_total AS osm_store_count,
               d.total_pop_11510 AS population, d.age_20_39_114 AS age_20_39,
               d.mrt_unique_stations, d.bus_stops
        FROM district_master d
        LEFT JOIN (
            SELECT district, COUNT(*) AS store_count, COUNT(DISTINCT brand) AS brand_count
            FROM store_registry WHERE is_active = 1 GROUP BY district
        ) s ON d.district = s.district
        ORDER BY store_count DESC, d.district
    """)
    totals = _query_rows(conn, """
        SELECT COUNT(*) AS total_stores, COUNT(DISTINCT brand) AS total_brands,
               COUNT(DISTINCT district) AS total_districts
        FROM store_registry WHERE is_active = 1
    """)[0]
    totals["total_registry_records"] = _query_rows(conn, "SELECT COUNT(*) AS n FROM store_registry")[0]["n"]
    totals["total_osm_stores"] = _query_rows(conn, "SELECT COALESCE(SUM(osm_coffee_total), 0) AS n FROM district_master")[0]["n"]
    totals["by_brand"] = _query_rows(conn, """
        SELECT brand, COUNT(*) AS store_count FROM store_registry WHERE is_active = 1
        GROUP BY brand ORDER BY store_count DESC, brand
    """)
    totals["brand_comparison"] = _query_rows(conn, """
        SELECT brand, registry_active_count, osm_store_count, count_diff,
               verification_status, registry_coverage_pct
        FROM store_brand_comparison ORDER BY brand
    """)
    stores = _query_rows(conn, """
        SELECT branch_no AS id, branch_no, brand, branch_name AS name, district,
               address_clean AS address, is_active, status_desc, source,
               is_same_address_multi_branch
        FROM store_registry WHERE is_active = 1
        ORDER BY branch_no LIMIT 500
    """)
    for row in stores:
        row["is_active"] = bool(row["is_active"])
        row["is_same_address_multi_branch"] = bool(row["is_same_address_multi_branch"])
    return {"districts": districts, "statistics": totals, "stores": stores}


@st.cache_data(ttl=60)
def fetch_direct_db_bundle(db_url: str):
    """直接連線 GCP MySQL，若未設定或連線失敗則回退至內建 SQLite 快照。"""
    gcp_error = None
    if db_url:
        try:
            conn = _open_mysql(db_url)
            try:
                bundle = _load_bundle_from_conn(conn)
            finally:
                conn.close()
            bundle["db_source"] = "mysql"
            bundle["db_host"] = mask_db_url(db_url)
            return bundle, None, None
        except Exception as e:
            gcp_error = str(e)

    if not DB_PATH.exists():
        return None, gcp_error, f"找不到內建資料庫檔案：{DB_PATH}"

    try:
        conn = sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            bundle = _load_bundle_from_conn(conn)
        finally:
            conn.close()
        bundle["db_source"] = "sqlite"
        bundle["db_host"] = "coffee_eval.db"
        return bundle, gcp_error, None
    except Exception as e:
        return None, gcp_error, str(e)


ALLOWED_MAP_TABLES = {"population_monthly", "mrt_stations", "bus_stations"}


@st.cache_data(ttl=300)
def load_map_table(table_name: str, db_url: str, prefer_mysql: bool):
    if table_name not in ALLOWED_MAP_TABLES:
        return None
    if prefer_mysql and db_url:
        try:
            conn = _open_mysql(db_url)
            try:
                rows = _query_rows(conn, f"SELECT * FROM {table_name}")
            finally:
                conn.close()
            return pd.DataFrame(rows)
        except Exception:
            pass
    if not DB_PATH.exists():
        return None
    try:
        conn = sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True)
        df = pd.read_sql_query(f"SELECT * FROM {table_name}", conn)
        conn.close()
        return df
    except Exception:
        return None


# ========================
# 側邊欄：連線模式、GCP 狀態與篩選
# ========================
st.sidebar.title("☕ 控制面板")

default_api_base = get_config("API_BASE_URL", "http://127.0.0.1:8000")
configured_db_url = get_config("DATABASE_URL", "")

conn_mode = st.sidebar.radio(
    "資料連線模式",
    ["自動（優先 API／雲端直連）", "FastAPI 模式", "直接讀取資料庫"],
    index=0,
    help="本機啟動 start_all.ps1 時自動連 FastAPI；部署至 Streamlit Cloud 時自動切換為直連資料庫模式。",
)

api_base = st.sidebar.text_input(
    "FastAPI 位址",
    value=default_api_base,
    help="開發時連本機 127.0.0.1:8000；Demo 故障切換時可指向 GCP。",
    disabled=(conn_mode == "直接讀取資料庫"),
).rstrip("/")

bundle = None
active_mode_label = ""
gcp_err_detail = None
api_err_detail = None

if conn_mode == "FastAPI 模式":
    bundle, api_err_detail = fetch_api_bundle(api_base)
    if api_err_detail:
        st.sidebar.error("🔴 API 連線失敗，請確認 FastAPI 是否已啟動")
        st.error(f"無法連線至 `{api_base}`。\n錯誤細節：{api_err_detail}")
        st.stop()
    active_mode_label = "FastAPI"
elif conn_mode == "直接讀取資料庫":
    bundle, gcp_err_detail, fatal_err = fetch_direct_db_bundle(configured_db_url)
    if fatal_err:
        st.sidebar.error("🔴 資料庫讀取失敗")
        st.error(f"無法載入資料：{fatal_err}")
        st.stop()
    active_mode_label = "直接讀取資料庫"
else:
    bundle, api_err_detail = fetch_api_bundle(api_base)
    if bundle is not None:
        active_mode_label = "FastAPI"
    else:
        bundle, gcp_err_detail, fatal_err = fetch_direct_db_bundle(configured_db_url)
        if fatal_err:
            st.sidebar.error("🔴 無法連線至 API 或資料庫")
            st.error(f"API 錯誤：{api_err_detail}\n資料庫錯誤：{fatal_err}")
            st.stop()
        active_mode_label = "雲端直連模式"

db_source = bundle.get("db_source", "unknown")
db_host = bundle.get("db_host", "")

if active_mode_label == "FastAPI":
    if db_source == "mysql":
        st.sidebar.success("🟢 FastAPI 正常｜已連線 GCP MySQL")
    else:
        st.sidebar.success("🟢 FastAPI 正常｜本機 SQLite 快照")
else:
    if db_source == "mysql":
        st.sidebar.success("🟢 雲端直連正常｜已連線 GCP MySQL")
    elif gcp_err_detail:
        st.sidebar.warning("🟡 GCP 連線失敗｜已降級 SQLite 快照")
    else:
        st.sidebar.info("☁️ 雲端獨立模式｜內建 SQLite 快照")

with st.sidebar.expander("🔌 連線與 GCP 狀態檢視", expanded=bool(gcp_err_detail)):
    st.caption(f"**目前模式**：{active_mode_label}")
    st.caption(f"**實際資料源**：{'MySQL / MariaDB (GCP)' if db_source == 'mysql' else 'SQLite 離線快照'}")
    if db_host:
        st.caption(f"**連線目標**：`{db_host}`")
    st.caption(f"**前端 DATABASE_URL**：`{mask_db_url(configured_db_url)}`")
    if gcp_err_detail:
        st.error(f"GCP MySQL 連線錯誤：\n{gcp_err_detail}")
    if st.button("🔄 重新測試連線", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

districts_data = bundle["districts"]
stats_data = bundle["statistics"]
stores_data = bundle["stores"]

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
prefer_mysql_for_map = (db_source == "mysql" and bool(configured_db_url))

# ========================
# 第一列：互動地圖 + 圖表 2（品牌堆疊）
# ========================
col_map, col_c1 = st.columns([1.25, 1])

with col_map:
    st.subheader("🗺️ 1. 商圈、大眾運輸與人口分布地圖")
    m = folium.Map(location=[25.0418, 121.5480], zoom_start=13, tiles="OpenStreetMap")

    if show_pop_layer:
        df_pop_m = load_map_table("population_monthly", configured_db_url, prefer_mysql_for_map)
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
        df_mrt = load_map_table("mrt_stations", configured_db_url, prefer_mysql_for_map)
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
        df_bus = load_map_table("bus_stations", configured_db_url, prefer_mysql_for_map)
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
