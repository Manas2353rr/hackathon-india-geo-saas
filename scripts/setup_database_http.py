"""
Database Setup Script using Neon HTTP SQL API.
Creates villages table and imports cleaned_villages.csv.
"""

import csv
import sys
import time
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = PROJECT_ROOT / "cleaned_villages.csv"

NEON_HOST = "ep-fragrant-voice-aqfognb7-pooler.c-8.us-east-1.aws.neon.tech"
NEON_CONN_STRING = f"postgresql://neondb_owner:npg_x5pq9tJaowUj@{NEON_HOST}/neondb?sslmode=require"
SQL_URL = f"https://{NEON_HOST}/sql"

BATCH_SIZE = 500


def execute_sql(query: str, params: list = None) -> dict:
    payload = {"query": query, "params": params or []}
    headers = {
        "Content-Type": "application/json",
        "Neon-Connection-String": NEON_CONN_STRING,
    }
    r = httpx.post(SQL_URL, json=payload, headers=headers, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"SQL error ({r.status_code}): {r.text[:300]}")
    return r.json()


def create_table():
    print("[...] Creating table...")
    execute_sql("DROP TABLE IF EXISTS villages CASCADE;")
    execute_sql("""
        CREATE TABLE villages (
            id SERIAL PRIMARY KEY,
            state_code VARCHAR(10) NOT NULL,
            state_name VARCHAR(100) NOT NULL,
            district_code VARCHAR(10) NOT NULL,
            district_name VARCHAR(100) NOT NULL,
            subdistrict_code VARCHAR(10) NOT NULL,
            subdistrict_name VARCHAR(100) NOT NULL,
            village_code VARCHAR(10) NOT NULL,
            area_name VARCHAR(200) NOT NULL,
            pincode VARCHAR(6),
            latitude FLOAT,
            longitude FLOAT
        );
    """)
    execute_sql("CREATE INDEX idx_villages_state_name ON villages (state_name);")
    execute_sql("CREATE INDEX idx_villages_district_name ON villages (district_name);")
    execute_sql("CREATE INDEX idx_villages_pincode ON villages (pincode);")
    execute_sql("CREATE INDEX idx_villages_village_code ON villages (village_code);")
    execute_sql("CREATE INDEX idx_villages_state_district ON villages (state_name, district_name);")
    execute_sql("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
    execute_sql("CREATE INDEX idx_villages_area_name_trgm ON villages USING gin (area_name gin_trgm_ops);")
    print("[OK] Table + indexes created.")


def escape_sql(val: str) -> str:
    """Escape single quotes for SQL string literals."""
    return val.replace("'", "''")


def import_csv():
    if not CSV_PATH.exists():
        print(f"[ERROR] CSV not found: {CSV_PATH}")
        sys.exit(1)

    start = time.time()
    total = 0

    print(f"[...] Importing in batches of {BATCH_SIZE}...")

    with open(CSV_PATH, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)

        batch = []
        for row in reader:
            batch.append(row[:8])
            if len(batch) >= BATCH_SIZE:
                _insert_batch(batch)
                total += len(batch)
                batch = []
                if total % 10000 == 0:
                    elapsed = round(time.time() - start, 1)
                    print(f"    {total:,} rows ({elapsed}s)")

        if batch:
            _insert_batch(batch)
            total += len(batch)

    elapsed = round(time.time() - start, 2)
    print(f"[OK] Imported {total:,} rows in {elapsed}s.")


def _insert_batch(batch):
    """Build a multi-row INSERT with inline escaped values."""
    values_parts = []
    for row in batch:
        vals = ", ".join(f"'{escape_sql(v)}'" for v in row)
        values_parts.append(f"({vals})")

    query = (
        "INSERT INTO villages (state_code, state_name, district_code, district_name, "
        "subdistrict_code, subdistrict_name, village_code, area_name) VALUES "
        + ", ".join(values_parts) + ";"
    )
    execute_sql(query)


def verify():
    result = execute_sql("SELECT COUNT(*) AS cnt FROM villages;")
    count = result["rows"][0]["cnt"]
    print(f"[OK] {count:,} rows in DB.")

    result = execute_sql(
        "SELECT area_name, similarity(area_name, 'Pangi') AS sim "
        "FROM villages WHERE similarity(area_name, 'Pangi') > 0.3 "
        "ORDER BY sim DESC LIMIT 3;"
    )
    print(f"[OK] Fuzzy test: {result['rows']}")


def main():
    print("=" * 50)
    print("  NeonDB Setup")
    print("=" * 50)
    execute_sql("SELECT 1 AS ok;")
    print("[OK] Connected.")
    create_table()
    import_csv()
    verify()
    print("\n[DONE] Database ready!")


if __name__ == "__main__":
    main()
