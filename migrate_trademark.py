
import sqlite3
from pathlib import Path

# ==========================================
# DATABASE LOCATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "instance" / "provenancegate.db"

if not DB_PATH.exists():
    raise FileNotFoundError(
        f"Database not found: {DB_PATH}"
    )

connection = sqlite3.connect(DB_PATH)
cursor = connection.cursor()

try:

    # ==========================================
    # CHECK EXISTING COLUMNS
    # ==========================================

    cursor.execute(
        "PRAGMA table_info(protected_materials)"
    )

    existing_columns = {
        column[1] for column in cursor.fetchall()
    }

    # ==========================================
    # ALL REQUIRED TRADEMARK + DISCOVERY COLUMNS
    # ==========================================

    new_columns = {
        "registered_terms": "TEXT",
        "category": "VARCHAR(100)",
        "reference_status": "VARCHAR(30) DEFAULT 'DEMO'",
        "description": "TEXT",
        "source_urls": "TEXT",
        "discovery_query": "VARCHAR(255)"
    }

    # ==========================================
    # ADD ONLY MISSING COLUMNS
    # ==========================================

    for column_name, column_type in new_columns.items():

        if column_name not in existing_columns:

            cursor.execute(
                f"ALTER TABLE protected_materials "
                f"ADD COLUMN {column_name} {column_type}"
            )

            print(f"Added column: {column_name}")

        else:

            print(f"Already exists: {column_name}")

    connection.commit()

    print("\nTrademark and brand discovery migration completed!")

except Exception:

    connection.rollback()
    raise

finally:

    connection.close()
