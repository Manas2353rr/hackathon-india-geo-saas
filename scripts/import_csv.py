"""Fast CSV import into NeonDB via HTTP API — 100k batch size."""
import csv, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.database import get_db

CSV_PATH = Path(__file__).resolve().parent.parent / "cleaned_villages.csv"
BATCH = 100000

def escape(v):
    return v.replace("'", "''")

def main():
    db = get_db()
    # Increase timeout for large batches
    db._client = __import__('httpx').Client(timeout=300)
    total = 0
    start = time.time()

    with open(CSV_PATH, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)
        batch = []
        for row in reader:
            vals = ", ".join(f"'{escape(v)}'" for v in row[:8])
            batch.append(f"({vals})")
            if len(batch) >= BATCH:
                q = ("INSERT INTO villages (state_code, state_name, district_code, "
                     "district_name, subdistrict_code, subdistrict_name, village_code, "
                     "area_name) VALUES " + ", ".join(batch) + ";")
                db.execute(q)
                total += len(batch)
                batch = []
                print(f"  {total:,} rows ({round(time.time()-start,1)}s)")
        if batch:
            q = ("INSERT INTO villages (state_code, state_name, district_code, "
                 "district_name, subdistrict_code, subdistrict_name, village_code, "
                 "area_name) VALUES " + ", ".join(batch) + ";")
            db.execute(q)
            total += len(batch)

    print(f"Done: {total:,} rows in {round(time.time()-start,1)}s")

if __name__ == "__main__":
    main()
