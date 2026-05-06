"""
Database Setup Script — Creates the villages table and imports cleaned_villages.csv.

Usage:
    python scripts/setup_database.py <neon_connection_string>

Example:
    python scripts/setup_database.py "postgresql://user:pass@ep-xxx.us-east-2.aws.neon.tech/neondb?sslmode=require"
"""

import csv
import sys
import time
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_values

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = PROJECT_ROOT / "cleaned_villages.csv"

BATCH_SIZE = 5000  # Insert in batches for performance


def create_table(conn):
    """Create the villages table with indexes."""
    cur = conn.cursor()

    cur.execute("DROP TABLE IF EXISTS villages CASCADE;")

    cur.execute("""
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

    # Create indexes for fast lookups
    cur.execute("CREATE INDEX idx_villages_state_name ON villages (state_name);")
    cur.execute("CREATE INDEX idx_villages_district_name ON villages (district_name);")
    cur.execute("CREATE INDEX idx_villages_pincode ON villages (pincode);")
    cur.execute("CREATE INDEX idx_villages_village_code ON villages (village_code);")
    cur.execute("CREATE INDEX idx_villages_subdistrict_name ON villages (subdistrict_name);")
    cur.execute("CREATE INDEX idx_villages_state_district ON villages (state_name, district_name);")

    # Enable pg_trgm extension for fuzzy search
    cur.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
    cur.execute("CREATE INDEX idx_villages_area_name_trgm ON villages USING gin (area_name gin_trgm_ops);")

    conn.commit()
    cur.close()
    print("[OK] Table 'villages' created with indexes and pg_trgm extension.")


def import_csv(conn):
    """Import cleaned_villages.csv into the villages table."""
    if not CSV_PATH.exists():
        print(f"[ERROR] CSV file not found: {CSV_PATH}")
        sys.exit(1)

    cur = conn.cursor()
    total = 0
    batch = []

    print(f"[...] Importing from {CSV_PATH} (batch size: {BATCH_SIZE})...")
    start = time.time()

    with open(CSV_PATH, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)  # skip header

        for row in reader:
            # CSV columns: state_code, state_name, district_code, district_name,
            #              subdistrict_code, subdistrict_name, village_code, area_name
            batch.append((
                row[0],  # state_code
                row[1],  # state_name
                row[2],  # district_code
                row[3],  # district_name
                row[4],  # subdistrict_code
                row[5],  # subdistrict_name
                row[6],  # village_code
                row[7],  # area_name
            ))

            if len(batch) >= BATCH_SIZE:
                _insert_batch(cur, batch)
                total += len(batch)
                batch = []
                if total % 50000 == 0:
                    print(f"    ... {total:,} rows inserted")

        # Insert remaining rows
        if batch:
            _insert_batch(cur, batch)
            total += len(batch)

    conn.commit()
    cur.close()

    elapsed = round(time.time() - start, 2)
    print(f"[OK] Imported {total:,} rows in {elapsed}s.")


def _insert_batch(cur, batch):
    """Insert a batch of rows using execute_values for performance."""
    execute_values(
        cur,
        """
        INSERT INTO villages (state_code, state_name, district_code, district_name,
                              subdistrict_code, subdistrict_name, village_code, area_name)
        VALUES %s
        """,
        batch,
        page_size=BATCH_SIZE,
    )


def verify_data(conn):
    """Run a quick verification query."""
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM villages;")
    count = cur.fetchone()[0]
    print(f"[OK] Verification: {count:,} rows in villages table.")

    cur.execute("SELECT DISTINCT state_name FROM villages ORDER BY state_name LIMIT 5;")
    states = [r[0] for r in cur.fetchall()]
    print(f"[OK] Sample states: {states}")

    # Test fuzzy search
    cur.execute("SELECT area_name, similarity(area_name, 'Pangi') AS sim FROM villages WHERE similarity(area_name, 'Pangi') > 0.3 ORDER BY sim DESC LIMIT 3;")
    fuzzy = cur.fetchall()
    print(f"[OK] Fuzzy search test ('Pangi'): {fuzzy}")

    cur.close()


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/setup_database.py <connection_string>")
        print('Example: python scripts/setup_database.py "postgresql://user:pass@host/db?sslmode=require"')
        sys.exit(1)

    connection_string = sys.argv[1]

    # Remove channel_binding if present (not supported by all psycopg2 versions)
    connection_string = connection_string.replace("&channel_binding=require", "")
    connection_string = connection_string.replace("?channel_binding=require&", "?")
    connection_string = connection_string.replace("?channel_binding=require", "")

    print(f"[...] Connecting to database...")
    try:
        conn = psycopg2.connect(connection_string, connect_timeout=15)
        conn.autocommit = False
        print("[OK] Connected successfully.")
    except Exception as e:
        print(f"[ERROR] Connection failed: {e}")
        sys.exit(1)

    try:
        create_table(conn)
        import_csv(conn)
        verify_data(conn)
        print("\n[DONE] Database setup complete!")
    except Exception as e:
        conn.rollback()
        print(f"[ERROR] Setup failed: {e}")
        sys.exit(1)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
