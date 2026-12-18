import os
import sqlite3
import unittest
from fastapi.testclient import TestClient
from main import app, SNAPSHOT

@unittest.skipIf(bool(os.getenv("DATABASE_URL")), "Snapshot tests compare exact imported dump counts")
class CoffeeAPITests(unittest.TestCase):
    def test_database(self):
        with sqlite3.connect(SNAPSHOT) as conn:
            for name, n in {
                "bus_stations":722,"district_master":3,"mrt_stations":27,
                "population_age_yearly":15,"population_monthly":3,
                "store_brand_comparison":5,"store_registry":115,
            }.items():
                self.assertEqual(conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0], n)
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
    def test_endpoints(self):
        with TestClient(app) as c:
            for path in ("/stores","/districts","/statistics","/docs","/openapi.json"):
                self.assertEqual(c.get(path).status_code, 200, path)
            stores = c.get("/stores").json()
            self.assertEqual(len(stores), 66)
            self.assertTrue(all(x["is_active"] for x in stores))
            self.assertEqual(stores[0]["id"], "00071471")
            self.assertEqual(len(c.get("/stores", params={"active_only":False,"limit":500}).json()),115)
            self.assertEqual(len(c.get("/stores",params={"district":"大安區"}).json()),32)
            self.assertEqual(len(c.get("/stores",params={"brand":"星巴克"}).json()),33)
            self.assertEqual(len(c.get("/stores",params={"limit":1,"offset":1}).json()),1)
            self.assertEqual(c.get("/stores",params={"limit":0}).status_code,422)
            self.assertEqual(c.get("/stores",params={"brand":"' OR 1=1 --"}).json(),[])
            districts = c.get("/districts").json()
            self.assertEqual({d["district"]:d["store_count"] for d in districts},{"大安區":32,"中山區":20,"信義區":14})
            self.assertEqual(sum(d["osm_store_count"] for d in districts),106)
            totals = c.get("/statistics").json()
            self.assertEqual((totals["total_stores"],totals["total_brands"],totals["total_districts"],totals["total_registry_records"],totals["total_osm_stores"]),(66,4,3,115,106))
            self.assertEqual(sum(x["store_count"] for x in totals["by_brand"]),66)
            self.assertEqual(len(totals["brand_comparison"]),5)
            self.assertEqual(len(c.get("/openapi.json").json()["paths"]),3)

if __name__ == "__main__":
    unittest.main()
