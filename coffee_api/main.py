"""B / Ian — Coffee evaluation API, backed by the supplied database."""
import logging
import os
import re
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from urllib.parse import urlsplit, unquote
from dotenv import load_dotenv

from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel

BASE = Path(__file__).resolve().parent
# 指定載入 coffee_api/.env（避免從專案根目錄啟動 uvicorn 時找不到 .env），必須在讀取 DATABASE_URL 之前執行
load_dotenv(BASE / ".env")
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
SNAPSHOT = BASE / "coffee_eval.db"
log = logging.getLogger("coffee_api")
MYSQL = bool(DATABASE_URL)

@contextmanager
def connect():
    if MYSQL:
        import pymysql
        url = urlsplit(DATABASE_URL)
        if url.scheme not in ("mysql", "mysql+pymysql", "mariadb", "mariadb+pymysql") or not url.hostname or not url.path.strip("/"):
            raise ValueError("DATABASE_URL must be a MySQL/MariaDB URL containing a hostname and database name")
        conn = pymysql.connect(
            host=url.hostname, port=url.port or 3306,
            user=unquote(url.username or ""), password=unquote(url.password or ""),
            database=unquote(url.path.lstrip("/")), charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor, connect_timeout=5,
            read_timeout=10, write_timeout=10, autocommit=False,
        )
    else:
        conn = sqlite3.connect(SNAPSHOT.as_uri() + "?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

def query(conn, sql, params=None):
    if MYSQL:
        sql = re.sub(r":([a-zA-Z_]\w*)", r"%(\1)s", sql)
    cursor = conn.cursor()
    try:
        cursor.execute(sql, params or {})
        return [dict(row) for row in cursor.fetchall()]
    finally:
        cursor.close()

def fetch(sql, params=None):
    try:
        with connect() as conn:
            return query(conn, sql, params)
    except Exception:
        log.exception("Database query failed")
        raise HTTPException(status_code=503, detail="資料庫暫時無法查詢")

@asynccontextmanager
async def lifespan(app):
    # Fail at startup for missing/incompatible databases instead of substituting fake data.
    with connect() as conn:
        query(conn, "SELECT branch_no, brand, branch_name, district, address_clean, is_active FROM store_registry LIMIT 1")
        query(conn, "SELECT district, osm_coffee_total, total_pop_11510, age_20_39_114, mrt_unique_stations, bus_stops FROM district_master LIMIT 1")
        query(conn, "SELECT brand, registry_active_count, osm_store_count, count_diff, verification_status, registry_coverage_pct FROM store_brand_comparison LIMIT 1")
    log.info("Database source: %s", "MySQL/MariaDB" if MYSQL else "coffee_eval.db (snapshot)")
    yield

app = FastAPI(
    title="咖啡商圈分析 API", version="1.0.0",
    description="讀取 coffee_eval_db.sql 的資料。預設使用隨附的 SQLite 快照；可切換正式 MySQL/MariaDB。門市統計預設僅統計營業中登記分公司，與 OSM 店數分開。",
    lifespan=lifespan,
)


@app.middleware("http")
async def add_db_source_header(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-DB-Source"] = "mysql" if MYSQL else "sqlite"
    if MYSQL:
        url = urlsplit(DATABASE_URL)
        response.headers["X-DB-Host"] = f"{url.hostname}:{url.port or 3306}/{url.path.lstrip('/')}"
    return response

class Store(BaseModel):
    id: str
    branch_no: str
    brand: str
    name: str
    district: str
    address: str
    is_active: bool
    status_desc: str
    source: str
    is_same_address_multi_branch: bool

class District(BaseModel):
    district: str
    store_count: int
    brand_count: int
    osm_store_count: int
    population: int
    age_20_39: int
    mrt_unique_stations: int
    bus_stops: int

class BrandCount(BaseModel):
    brand: str
    store_count: int

class BrandComparison(BaseModel):
    brand: str
    registry_active_count: int
    osm_store_count: int
    count_diff: int
    verification_status: str
    registry_coverage_pct: float

class Statistics(BaseModel):
    total_stores: int
    total_brands: int
    total_districts: int
    total_registry_records: int
    total_osm_stores: int
    by_brand: list[BrandCount]
    brand_comparison: list[BrandComparison]

@app.get("/stores", response_model=list[Store], tags=["門市"], summary="查詢咖啡門市（登記資料）")
def stores(
    district: str | None = Query(None, max_length=10),
    brand: str | None = Query(None, max_length=30),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    active_only: bool = Query(True, description="只查詢營業中登記資料；false 包含所有狀態"),
):
    conditions, params = [], {"limit": limit, "offset": offset}
    if active_only:
        conditions.append("is_active = 1")
    for key, value in (("district", district), ("brand", brand)):
        if value is not None:
            conditions.append(f"{key} = :{key}")
            params[key] = value
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    return fetch(
        "SELECT branch_no AS id, branch_no, brand, branch_name AS name, district, address_clean AS address, "
        "is_active, status_desc, source, is_same_address_multi_branch FROM store_registry" + where +
        " ORDER BY branch_no LIMIT :limit OFFSET :offset", params,
    )

@app.get("/districts", response_model=list[District], tags=["商圈"], summary="各行政區人口、交通與門市統計")
def districts():
    return fetch("""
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

@app.get("/statistics", response_model=Statistics, tags=["統計"], summary="整體門市、品牌與 OSM 比對")
def statistics():
    try:
        with connect() as conn:
            if not MYSQL:
                conn.execute("BEGIN")
            totals = query(conn, """SELECT COUNT(*) AS total_stores, COUNT(DISTINCT brand) AS total_brands,
                COUNT(DISTINCT district) AS total_districts FROM store_registry WHERE is_active=1""")[0]
            totals["total_registry_records"] = query(conn, "SELECT COUNT(*) AS n FROM store_registry")[0]["n"]
            totals["total_osm_stores"] = query(conn, "SELECT COALESCE(SUM(osm_coffee_total),0) AS n FROM district_master")[0]["n"]
            totals["by_brand"] = query(conn, """SELECT brand, COUNT(*) AS store_count FROM store_registry WHERE is_active=1
                GROUP BY brand ORDER BY store_count DESC, brand""")
            totals["brand_comparison"] = query(conn, """SELECT brand, registry_active_count, osm_store_count, count_diff,
                verification_status, registry_coverage_pct FROM store_brand_comparison ORDER BY brand""")
            return totals
    except Exception:
        log.exception("Statistics query failed")
        raise HTTPException(status_code=503, detail="資料庫暫時無法查詢")
