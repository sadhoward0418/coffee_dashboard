# Coffee API v1.0 — 正式資料植入版（Ian / B）

已植入組員提供的 coffee_eval_db.sql（原始檔完整保留），預設讀取由此 SQL 轉換的 coffee_eval.db SQLite 快照，不再使用五筆示範資料。無須先安裝 MySQL 即可啟動。這是離線資料快照，不會自動同步 MySQL 或雲端備援。
 
## 1. 在 Windows VS Code 啟動

將 ZIP 解壓縮到新資料夾，避免覆蓋舊版。VS Code 開啟內層 coffee_api 資料夾（能看到 main.py、coffee_eval.db）。先關閉舊版伺服器（Ctrl+C），再開啟 CMD 終端機。

若沿用原本已安裝套件的 Python（SCE 電腦）：

```cmd
"C:\Users\SCE\AppData\Local\Python\pythoncore-3.15-64\python.exe" -m pip install -r requirements.txt
"C:\Users\SCE\AppData\Local\Python\pythoncore-3.15-64\python.exe" -m uvicorn main:app --reload
```

其他電腦可改成 `py -m pip install -r requirements.txt` 與 `py -m uvicorn main:app --reload`。PowerShell 執行帶引號的完整路徑時，前面要加 &。

開啟 http://127.0.0.1:8000/docs
展開各 GET → Try it out → Execute。若 8000 被其他程式占用，可加 --port 8001 並換網址。
若曾設定 DATABASE_URL，請先關閉其設定（CMD: `set DATABASE_URL=`；PowerShell: `Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue`），再啟動快照模式。

## 2. API 規格
保留既有三支 GET 路徑（無其他業務 API）；openapi.json 為匯出的 Swagger 規格，供 Howard 開發。

| API | 來源／功能 |
| --- | --- |
| /stores | store_registry；可篩選 district、brand，limit、offset 分頁，active_only 預設 true |
| /districts | district_master + store_registry；行政區門市數、品牌數、OSM 門市、人口與交通 |
| /statistics | store_registry、district_master、store_brand_comparison；營業中登記總數、品牌分布、OSM 數量及比對 |

注意：id 改為字串（原 branch_no），前導零不能省略；原其餘 JSON 欄位保留，另新增資料欄位。/stores?active_only=false&limit=500 回傳所有 115 筆登記紀錄；預設回傳 66 筆標記營業中。登記分公司可能有同地址多分公司；不應將登記筆數當成唯一實體門市數量。OSM 106 筆是另一資料來源，勿相加；比對尚未完成。/districts 的 population 為民國 115 年 10 月人口；age_20_39 為民國 114 年人口。品牌統計 4 個為營業中登記品牌數，OSM 品牌比較含 5 個品牌。

## 3. 資料庫檔案
- coffee_eval_db.sql：原始 MySQL dump，未修改。
- coffee_eval.db：七張資料表及一個 View 的本機 SQLite 快照，查詢以唯讀方式開啟。
- coffee_eval_db_mysql.sql：MySQL/MariaDB 匯入用副本，將 MySQL 8 專用 collation 改為 utf8mb4_unicode_ci，View 去除特定 DEFINER 並改為 SQL SECURITY INVOKER；資料不變。
- build_snapshot.py：可由原始 dump 重新製作快照（先備份或改名舊快照；不會直接覆蓋）。

| 資料表 | 筆數 |
| --- | ---: |
| bus_stations | 722 |
| district_master | 3 |
| mrt_stations | 27 |
| population_age_yearly | 15 |
| population_monthly | 3 |
| store_brand_comparison | 5 |
| store_registry | 115 |

## 4. 正式 MySQL/MariaDB 串接（選用）
若組員已匯入正式 coffee_eval_db 並可提供唯讀連線帳號，只需設定 DATABASE_URL，不要重複匯入或覆寫正式資料庫。

若要在自己電腦的 MySQL 或 MariaDB 試匯入，先確認已安裝資料庫伺服器與客戶端，開啟 CMD（不是 PowerShell）。以下使用全新測試資料庫 coffee_eval_db_ian：
```cmd
mysql -u root -p -e "CREATE DATABASE coffee_eval_db_ian CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
mysql --default-character-set=utf8mb4 -u root -p coffee_eval_db_ian < coffee_eval_db_mysql.sql
```
只有第一行成功且確定是新資料庫才執行第二行。SQL dump 內含 DROP TABLE，不要對已有資料的資料庫直接執行。若使用 MariaDB 客戶端，可將 mysql 改為 mariadb。資料庫管理者應提供最低權限 SELECT 帳號。

CMD 設定連線（請換成實際資訊，密碼的 URL 特殊字元需百分比編碼）：
```cmd
set "DATABASE_URL=mysql+pymysql://readonly:YOUR_PASSWORD@127.0.0.1:3306/coffee_eval_db_ian"
"C:\Users\SCE\AppData\Local\Python\pythoncore-3.15-64\python.exe" -m uvicorn main:app --reload
```
不將密碼寫進程式碼或提交 Git。正式遠端環境若要求 TLS、權限控制、故障切換，須由組員確認設定；本版本尚未驗證遠端伺服器。未設定 DATABASE_URL 時讀取本機 SQLite；有設定時不會悄悄切回本機。

## 5. 驗收
```cmd
"C:\Users\SCE\AppData\Local\Python\pythoncore-3.15-64\python.exe" -m unittest -v
```
在快照模式下測試兩組案例（完整性檢查、三支 API、篩選、分頁、參數錯誤與 Swagger）。預期 2 tests OK。正式資料庫連線後需重新實測 API 與數量；若 Dashboard 為瀏覽器跨來源呼叫，需提供實際來源再設定 CORS；目前未驗證 Howard 的整合。
