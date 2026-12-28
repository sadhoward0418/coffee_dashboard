# ☕ 臺北市連鎖咖啡店展店評估系統（Coffee Dashboard）

整合 **商工登記、OpenStreetMap（OSM）、人口結構與大眾運輸站點** 的互動式商業選址評估儀表板，聚焦臺北市 **中山區、大安區、信義區** 三大核心商圈與五大連鎖咖啡品牌（星巴克、路易莎、cama、怡客、85度C）。

## 🚀 線上即時體驗與文件連結

| 項目 | 公開連結 | 說明 |
| :--- | :--- | :--- |
| **📊 線上儀表板** | [Streamlit Cloud 線上儀表板](https://coffeedashboard-bdljnjwaz3fqqr7mhappuik.streamlit.app/) | 即時串接 GCP MySQL，免安裝點開即用 |
| **🎞️ 專案簡報** | [GitHub Pages 專案簡報](https://sadhoward0418.github.io/coffee_dashboard/) | 完整專題簡報網頁（根目錄 `index.html`） |
| **📘 API 文件（Swagger）** | [Swagger UI 線上文件](https://sadhoward0418.github.io/coffee_dashboard/docs/swagger.html) | OpenAPI 3.1.0 規格＋實際 JSON 回傳範例 |
| **🗄️ DB Schema 設計圖** | [ER Diagram 互動設計圖](https://sadhoward0418.github.io/coffee_dashboard/docs/db_schema.html)（[Markdown 版](https://github.com/sadhoward0418/coffee_dashboard/blob/main/docs/db_schema.md)） | 7 表＋1 View 星狀關聯圖、外鍵約束與 SVG 匯出 |

- 儀表板託管於 **Streamlit Community Cloud**，即時串接 **GCP MySQL** 雲端資料庫（若雲端資料庫暫時無法連線，將自動降級為內建 SQLite 快照，確保展示不中斷）。
- 免費方案若多日無人瀏覽會自動休眠，點開頁面後按下 `Yes, get this app back up!` 約 30 秒即可喚醒。

---

## 🏗️ 系統架構

本專案同時支援 **雲端公開展示** 與 **本機前後端分離開發** 兩種執行模式：

```mermaid
flowchart LR
    User["使用者瀏覽器"] --> ST["Streamlit 互動儀表板<br/>(dashboard/dashboard_app.py)"]
    ST -- "本機模式（start_all.ps1）" --> API["FastAPI 後端服務<br/>(coffee_api/main.py)<br/>/stores · /districts · /statistics"]
    ST -- "雲端模式（Streamlit Cloud）" --> GCP["GCP MySQL 雲端資料庫<br/>(coffee_eval_db)"]
    API --> GCP
    API -. "無 DATABASE_URL 時唯讀快照" .-> SQLite["SQLite 快照<br/>(coffee_api/coffee_eval.db)"]
    ST -. "連線失敗時自動降級備援" .-> SQLite
```

- **資料庫層**：包含 7 張資料表（`district_master`、`store_registry`、`store_brand_comparison`、`population_monthly`、`population_age_yearly`、`mrt_stations`、`bus_stations`）與 1 個檢視表（`v_store_registry_active`）。
- **後端 API 層（FastAPI）**：提供 3 支標準化 GET API（`/stores`、`/districts`、`/statistics`）與 Swagger 文件（`/docs`），並透過 HTTP Response Header（`X-DB-Source`、`X-DB-Host`）回報實際資料來源。
- **前端視覺化層（Streamlit + Plotly + Folium）**：單頁式寬版介面，內建快取與即時篩選，左側附有 GCP 連線狀態檢視與權重模擬滑桿。

---

## 📊 Dashboard 功能與分析區塊講解

### 🎛️ 左側控制面板
- **資料連線模式與 GCP 狀態檢視**：預設「自動（優先 API／雲端直連）」，展開 `🔌 連線與 GCP 狀態檢視` 可確認目前實際資料源（GCP MySQL 或 SQLite 快照）、連線目標（自動遮罩帳密）並可一鍵重新測試連線。
- **多維篩選器**：支援「行政區」與「品牌」複選，即時連動 KPI、地圖、圖表與明細表。
- **地圖圖層開關**：自由開關「捷運站」、「公車站點（取樣）」、「行政區人口與性別氣泡」。
- **展店評分權重滑桿**：即時調整「人口與客群（預設 40%）」、「大眾運輸可及性（預設 35%）」、「低競爭度藍海（預設 25%）」三項權重，動態重算排行榜與雷達圖。

---

### 📌 頂部 4 張總覽 KPI（全選基準）

| 指標 | 數值 | 資料口徑與說明 |
| :--- | :---: | :--- |
| **營業中登記門市** | **66 家** | 自經濟部商工登記 115 筆紀錄中自動過濾已廢止（46）與撤銷（3）紀錄 |
| **OSM 咖啡門市總數** | **106 家** | OpenStreetMap 獨立比對來源，**刻意不與商工登記相加**，避免重複計算 |
| **區域總人口** | **689,048 人** | 民國 115 年 10 月總人口；核心客群 20–39 歲（114 年）共 **143,594 人** |
| **大眾運輸節點總數** | **744 處** | 捷運 **22** 個不重複站點（27 路線停靠）＋ 公車 **722** 處站點 |

---

### 🗺️ 1. 商圈、大眾運輸與人口分布地圖（Folium）
- **藍色人口氣泡**：半徑依各區總人口比例縮放，點擊氣泡可檢視總人口、20–39 歲人數、營業中登記店數與**性別比**。
  - 三區皆呈「女多於男」（女性佔比 **53.2%～54.4%**），其中 **中山區女性比例最高（54.4%）且平均戶量最低（2.03 人）**，單身與小家庭密集。
- **紅色捷運站點**：大安區擁有 **10 站（含忠孝復興、忠孝新生、大安、東門 4 座雙線轉乘站）**；中山區 6 站（含松江南京轉乘站）；信義區 6 站（無區內雙線轉乘站）。
- **綠色公車站點**：中山區高達 **275 處**居三區之冠（大安 247 處、信義 200 處），地面接駁密度極強。

### 🏪 2. 各行政區品牌門市分布（堆疊長條圖）
- 商工登記營業中 66 家門市呈現明顯的「**雙雄寡占**」：**星巴克（33 家，50.0%）** 與 **路易莎（28 家，42.4%）** 合計佔 **92.4%**。
- **大安區（32 家，48.5%）** 為一級紅海戰區，四個登記品牌全數進駐；**中山區（20 家）** 居次；**信義區（14 家）** 最少，且是三區中唯一由 **路易莎（9 家）反超星巴克（4 家）** 的區域。

### 🔍 3. 商工登記 vs. OSM 門市覆蓋率對照（分組長條圖）
揭示「**直營 vs. 加盟體制**」在官方登記資料上的結構性差異：

| 品牌 | 商工登記（營業中） | OSM 門市數 | 商工覆蓋率 | 商業解讀 |
| :--- | :---: | :---: | :---: | :--- |
| **路易莎** | 28 | 36 | **77.8%** | 大量設立分公司，官方登記掌握度最高 |
| **星巴克** | 33 | 43 | **76.7%** | 直營體系為主，分公司名冊完整 |
| **怡客** | 2 | 6 | 33.3% | 老牌連鎖，歷年撤廢 10 筆、核心區收縮 |
| **cama** | 3 | 16 | **18.8%** | 加盟比例高，僅看商工分公司會嚴重低估 |
| **85度C** | 0 | 5 | **0.0%** | 高度採加盟／獨立商號，須靠 OSM 補足 |

### 👥 4. 人口結構與 20–39 歲客群比較（分組長條圖）
- **大安區贏在絕對總量**：總人口 **279,535 人**、20–39 歲 **53,497 人**皆為第一，但因高齡與家庭人口多，年輕佔比為 **18.95%**（三區最低）。
- **信義區與中山區贏在客群比例**：20–39 歲佔比分別達 **22.17%** 與 **21.42%**，單位人口中的咖啡主力客群含金量更高。

### 🏆 5. 展店綜合評分模擬（橫向排行＋三維雷達圖）
將三大指標以 Min-Max 正規化至 **40～100 分**（避免三個頂級行政區在雷達圖上因 0 分塌陷失真）：
- **人口客群力**：`總人口 × 0.5 + 20–39歲人口 × 0.5`
- **大眾運輸力**：`捷運不重複站數 × 10 + 公車站點數`
- **低競爭藍海力**：`每家營業中登記門市服務人口數 = 總人口 / 營業中門市數`

| 權重情境（人口 / 交通 / 藍海） | 大安區 | 中山區 | 信義區 | 推薦策略解讀 |
| :--- | :---: | :---: | :---: | :--- |
| **預設穩健模式（40 / 35 / 25）** | **85.0 分 (#1)** | 66.2 分 (#2) | 55.0 分 (#3) | 大安憑人口與交通雙滿分奪冠，適合旗艦曝光店 |
| **藍海避戰模式（20 / 20 / 60）** | 64.0 分 (#2) | 63.7 分 (#3) | **76.0 分 (#1)** | 信義每店服務逾 1.4 萬人，逆轉居冠，適合新進品牌 |
| **通勤外帶模式（20 / 60 / 20）** | **88.0 分 (#1)** | 76.5 分 (#2) | 52.0 分 (#3) | 大安與中山憑捷運轉乘與高密公車大幅領先 |

### 📋 6. 營業中登記門市明細表（折疊展開）
- 支援依門市名稱與地址關鍵字即時搜尋、排序。
- 特別標記 **`同地址多分公司`** 欄位（例如中山區民生西路 7 號同時存在星巴克第 46、47、48 三筆營業中分公司登記），協助團隊在實地勘查前排除同址重複計算。

---

## 💻 本機開發與啟動指南（Windows PowerShell）

### 1. 建立與啟用虛擬環境
在專案根目錄以 **dot-sourcing**（前面加上 `. `）執行：
```powershell
. .\setup_env.ps1
```

### 2. 設定 GCP MySQL 連線（選用）
若要在開發環境連上 GCP MySQL，請複製範本建立 `coffee_api/.env`（此檔案已加入 `.gitignore`，不會上傳 GitHub）：
```powershell
Copy-Item coffee_api/.env.example coffee_api/.env
```
編輯 `coffee_api/.env` 並填入實際連線字串：
```env
DATABASE_URL=mysql+pymysql://USER:PASSWORD@YOUR_GCP_IP:3306/coffee_eval_db?charset=utf8mb4
```
> 若未設定 `coffee_api/.env`，系統將自動讀取隨附的 SQLite 唯讀快照 `coffee_api/coffee_eval.db`。

### 3. 一鍵啟動 FastAPI 與 Streamlit
```powershell
.\start_all.ps1
```
- FastAPI Swagger 文件：`http://127.0.0.1:8000/docs`
- Streamlit 儀表板：`http://localhost:8501`

### 4. 執行後端單元測試
```powershell
.\coffee_dash\Scripts\python.exe -m unittest discover -s coffee_api -v
```

---

## 📁 專案結構

```text
coffee_dashboard/
├── dashboard/
│   └── dashboard_app.py              # Streamlit 單頁互動儀表板（支援 FastAPI 與雲端直連雙模式）
├── coffee_api/
│   ├── main.py                       # FastAPI 後端服務（/stores, /districts, /statistics）
│   ├── coffee_eval.db                # 本機 SQLite 唯讀快照（7 表 1 View）
│   ├── coffee_eval_db.sql            # 原始資料庫匯出檔
│   ├── test_main.py                  # API 與資料庫完整性單元測試
│   ├── .env.example                  # GCP MySQL 連線設定範本
│   └── README.md                     # 後端 API 規格與資料庫說明
├── dashboard_presentation_script.md  # 10～15 分鐘專題發表完整口說講稿與 Q&A 題庫
├── requirements.txt                  # Streamlit Cloud 與前端相依套件（UTF-8）
├── setup_env.ps1                     # Windows 虛擬環境一鍵建置腳本
└── start_all.ps1                     # 本機一鍵雙開 FastAPI + Streamlit 腳本
```

---

## 🔭 研究限制與後續擴充方向

- **目前限制**：人口指標採「戶籍人口」、交通指標採「站點數量」，尚未涵蓋白天商辦流動人口（如信義計畫區日間通勤與觀光人流）、捷運各站日均旅運量與實價登錄租金成本；商工登記與 OSM 亦尚未完成人工逐筆地址對齊。
- **未來規劃**：串接台北捷運單站進出人次、電信信令日間人流與店面租金資料，將分析尺度從行政區推進至「捷運站 500 公尺商圈微選址」。
