# 🗄️ 臺北市連鎖咖啡店展店評估系統 — DB Schema 設計圖

- **資料庫名稱**：`coffee_eval_db`（MySQL 8 / MariaDB `InnoDB`、`utf8mb4_unicode_ci`；本機另提供唯讀 SQLite 快照 `coffee_eval.db`）
- **架構模式**：以 **`district_master`** 為核心的 **星狀關聯設計（Star Schema）**，共 **7 張資料表 ＋ 1 個檢視表（View）**
- **線上互動網頁版**：[專案簡報](https://sadhoward0418.github.io/coffee_dashboard/) ｜ [DB Schema 設計圖網頁](https://sadhoward0418.github.io/coffee_dashboard/docs/db_schema.html) ｜ [Swagger API 文件](https://sadhoward0418.github.io/coffee_dashboard/docs/swagger.html) ｜ [線上儀表板](https://coffeedashboard-bdljnjwaz3fqqr7mhappuik.streamlit.app/)

---

## 1. 實體關聯圖（ER Diagram）

```mermaid
erDiagram
    district_master {
        varchar district PK "行政區名稱（中山區/大安區/信義區）"
        varchar district_code UK "行政區代碼（63000040等）"
        int total_pop_114 "114年總人口"
        int age_20_39_114 "114年20-39歲人口"
        decimal age_20_39_pct_114 "114年20-39歲佔比(%)"
        int age_40_59_114 "114年40-59歲人口"
        int age_60_plus_114 "114年60歲以上人口"
        int households_11510 "115年10月戶數"
        int total_pop_11510 "115年10月總人口"
        int male_pop_11510 "115年10月男性人口"
        int female_pop_11510 "115年10月女性人口"
        decimal avg_household_size_11510 "115年10月平均戶量"
        int mrt_line_stops "捷運路線停靠數"
        int mrt_unique_stations "捷運不重複站數"
        int bus_stops "公車站點數"
        int bus_unique_names "公車不重複站名數"
        int osm_85c "OSM 85度C店數"
        int osm_cama "OSM cama店數"
        int osm_ikari "OSM 怡客店數"
        int osm_starbucks "OSM 星巴克店數"
        int osm_louisa "OSM 路易莎店數"
        int osm_coffee_total "OSM 咖啡門市總數"
        int registry_active_total "商工營業中登記總數"
        int registry_active_unique_addr "商工營業中獨立地址數"
        decimal pop_per_coffee_store "每家OSM門市服務人口"
        decimal target_age_per_coffee_store "每家OSM門市20-39歲人口"
    }

    store_registry {
        varchar branch_no PK "分公司統一編號（保留前導零）"
        varchar brand "咖啡品牌（星巴克/路易莎等）"
        varchar head_office_no "總公司統一編號"
        varchar branch_name "分公司名稱"
        varchar address_raw "原始登記地址"
        varchar status_desc "營業狀態（核准設立/廢止/撤銷）"
        tinyint is_active "是否營業中（1=是, 0=否）"
        date est_date "核准設立日期（可為NULL）"
        varchar source "資料來源"
        varchar address_clean "清理後標準地址"
        varchar district FK "所屬行政區"
        tinyint is_same_address_multi_branch "同地址多分公司標記"
    }

    mrt_stations {
        varchar station_id PK "捷運站點代碼（如 BL15）"
        varchar station_name "捷運站名"
        varchar address "站點地址"
        decimal lat "緯度"
        decimal lon "經度"
        varchar district FK "所屬行政區"
        varchar line_code "路線代碼（BL/BR/R/G/O）"
        tinyint is_transfer_station "是否為轉乘站（1=是, 0=否）"
    }

    bus_stations {
        int stop_id PK "公車站點編號"
        varchar stop_name "公車站名"
        varchar address "站點地址"
        decimal lat "緯度"
        decimal lon "經度"
        varchar district FK "所屬行政區"
    }

    population_monthly {
        int stat_ym PK "統計年月（如 11510）"
        varchar district PK,FK "所屬行政區"
        int households "戶數"
        int total_pop "總人口"
        int male_pop "男性人口"
        int female_pop "女性人口"
        decimal avg_household_size "平均戶量"
        decimal sex_ratio "性比例（男/女×100）"
    }

    population_age_yearly {
        int roc_year PK "民國年（110-114）"
        varchar district PK,FK "所屬行政區"
        int ad_year "西元年（2021-2025）"
        varchar district_code "行政區代碼"
        int total_pop "總人口"
        int male_pop "男性人口"
        int female_pop "女性人口"
        int age_0_19 "0-19歲人口"
        int age_20_39 "20-39歲人口"
        int age_40_59 "40-59歲人口"
        int age_60_plus "60歲以上人口"
        decimal age_20_39_pct "20-39歲佔比(%)"
        decimal age_40_59_pct "40-59歲佔比(%)"
        decimal age_60_plus_pct "60歲以上佔比(%)"
    }

    store_brand_comparison {
        varchar brand PK "連鎖咖啡品牌名稱"
        int registry_active_count "商工營業中登記數"
        int osm_store_count "OSM 咖啡門市數"
        int count_diff "兩來源數量差異"
        varchar verification_status "跨源逐筆核對狀態"
        decimal registry_coverage_pct "商工登記覆蓋率(%)"
    }

    v_store_registry_active {
        varchar branch_no "VIEW: 僅篩選 is_active = 1"
        varchar brand "咖啡品牌"
        varchar branch_name "分公司名稱"
        varchar district "所屬行政區"
        varchar address_clean "標準化地址"
        tinyint is_same_address_multi_branch "同址多分公司標記"
    }

    district_master ||--o{ store_registry : "fk_store_district"
    district_master ||--o{ mrt_stations : "fk_mrt_district"
    district_master ||--o{ bus_stations : "fk_bus_district"
    district_master ||--o{ population_monthly : "fk_pop_monthly_district"
    district_master ||--o{ population_age_yearly : "fk_pop_age_district"
    store_registry ||..o{ v_store_registry_active : "WHERE is_active = 1"
    store_brand_comparison ||..o{ store_registry : "品牌彙總比對 (logical)"
```

---

## 2. 資料表總覽與筆數統計

| 類型 | 名稱 | 主鍵（PK） | 外鍵 / 索引 | 資料筆數 | 用途說明 |
| :---: | :--- | :--- | :--- | :---: | :--- |
| **Table** | `district_master` | `district` | `UK(district_code)` | **3** | 行政區核心主表，整合人口、交通、OSM 與商工彙總指標 |
| **Table** | `store_registry` | `branch_no` | `FK(district)`、`IDX(district, brand)`、`IDX(is_active)` | **115** | 經濟部商工分公司登記明細（含 66 筆營業中、49 筆廢止/撤銷） |
| **Table** | `mrt_stations` | `station_id` | `FK(district)`、`IDX(district)` | **27** | 捷運站點經緯度、路線代碼與轉乘站標記（22 不重複站） |
| **Table** | `bus_stations` | `stop_id` | `FK(district)`、`IDX(district)` | **722** | 臺北市公車站點經緯度與所屬行政區 |
| **Table** | `population_monthly` | `(stat_ym, district)` | `FK(district)` | **3** | 民國 115 年 10 月各區戶數、男女人口與性比例 |
| **Table** | `population_age_yearly` | `(roc_year, district)` | `FK(district)` | **15** | 民國 110～114 年（5 年）各區年齡結構歷年趨勢 |
| **Table** | `store_brand_comparison` | `brand` | — | **5** | 五大品牌商工登記 vs. OSM 覆蓋率與差異對照表 |
| **View** | `v_store_registry_active` | — | 篩選 `is_active = 1` | **66** | 營業中登記門市快速查詢檢視表 |

---

## 3. 設計重點與資料治理規範

1. **參照完整性（Referential Integrity）**：所有區域明細與時序資料表（`store_registry`、`mrt_stations`、`bus_stations`、`population_monthly`、`population_age_yearly`）皆設定 `FOREIGN KEY (district) REFERENCES district_master(district)`，確保行政區名稱一致且不會出現孤兒資料。
2. **保留前導零的主鍵設計**：`store_registry.branch_no` 與 `head_office_no` 採用 `VARCHAR(16)` 而非 `INT`，確保如 `00071471` 等統一編號的前導零不會遺失。
3. **雙資料源隔離不混加**：商工分公司登記（`store_registry`）與 OpenStreetMap（`district_master.osm_*`、`store_brand_comparison`）分開欄位與資料表儲存，並以 `verification_status` 明示逐筆比對進度。
4. **同地址多分公司標記**：`store_registry.is_same_address_multi_branch` 明確標記同地址多筆營業中分公司（如中山區民生西路 7 號星巴克 3 筆），避免直接將登記筆數誤當成實體門市數。
5. **查詢效能索引**：針對高頻 API 篩選條件建立複合索引 `idx_store_district_brand(district, brand)` 與狀態索引 `idx_store_active(is_active)`，並於交通站點表建立 `idx_mrt_district`、`idx_bus_district`。
