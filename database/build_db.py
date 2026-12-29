"""Crée et alimente la base SQLite à partir de schema.sql et seed.sql.

Usage : python database/build_db.py
"""

import sqlite3
from pathlib import Path

SQL_DIR = Path(__file__).resolve().parent
DB_PATH = SQL_DIR / "tourisme.db"


def build_database(db_path: Path = DB_PATH) -> Path:
    connection = sqlite3.connect(db_path)
    try:
        for script in ("schema.sql", "seed.sql"):
            connection.executescript((SQL_DIR / script).read_text(encoding="utf-8"))
        violations = connection.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise ValueError(f"Clés étrangères invalides : {violations}")
        connection.commit()
    finally:
        connection.close()
    return db_path


if __name__ == "__main__":
    print(f"Base créée : {build_database()}")
