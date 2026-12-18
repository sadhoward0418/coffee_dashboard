"""Convert the supplied MySQL dump's tables/data to a local SQLite snapshot.
The converter is intentionally limited to this dump's syntax; it does not run MySQL-specific statements.
"""
from pathlib import Path
import re
import sqlite3
BASE = Path(__file__).resolve().parent
SOURCE = BASE / "coffee_eval_db.sql"
TARGET = BASE / "coffee_eval.db"

def build(source=SOURCE, target=TARGET):
    source, target = Path(source), Path(target)
    if target.exists():
        raise FileExistsError(f"{target} already exists; back up or rename it before rebuilding")
    dump = source.read_text(encoding="utf-8-sig")
    tables = re.findall(r"CREATE TABLE `(\w+)` \(\n(.*?)\n\) ENGINE=.*?;", dump, re.S)
    inserts = re.findall(r"^INSERT INTO `(\w+)` VALUES (.*);$", dump, re.M)
    if len(tables) != 7 or {t for t,_ in tables} != {t for t,_ in inserts}:
        raise ValueError("Unexpected dump schema")
    try:
        with sqlite3.connect(target) as con:
            for name, ddl in tables:
                fields, indexes = [], []
                for line in ddl.splitlines():
                    line = line.strip().rstrip(",")
                    index = re.match(r"(UNIQUE )?KEY `(\w+)` \((.*)\)", line)
                    if index:
                        unique, iname, cols = index.groups()
                        indexes.append(f"CREATE {'UNIQUE ' if unique else ''}INDEX `{name}_{iname}` ON `{name}` ({cols})")
                        continue
                    line = re.sub(r" COLLATE utf8mb4_unicode_ci", "", line)
                    fields.append(line)
                con.execute(f"CREATE TABLE `{name}` (" + ", ".join(fields) + ")")
                for statement in indexes:
                    con.execute(statement)
            for name, values in inserts:
                # The supplied dump has no MySQL backslash escape sequences in its INSERT data.
                if "\\" in values:
                    raise ValueError("Unsupported escape sequence in dump")
                con.execute(f"INSERT INTO `{name}` VALUES {values}")
            con.execute("CREATE VIEW v_store_registry_active AS SELECT * FROM store_registry WHERE is_active = 1")
            violations = con.execute("PRAGMA foreign_key_check").fetchall()
            if violations:
                raise ValueError(f"Foreign key violations: {violations}")
            print({name: con.execute(f"SELECT COUNT(*) FROM `{name}`").fetchone()[0] for name,_ in tables})
    except Exception:
        target.unlink(missing_ok=True)
        raise

if __name__ == "__main__":
    build()
