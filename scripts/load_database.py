"""Load database/cip_app_design.sql into a cloud PostgreSQL database (Neon, Supabase, ...).

The SQL file is used exactly as it is. Its first 4 lines are psql commands
(\\c postgres, DROP DATABASE cipapp, CREATE DATABASE cipapp, \\c cipapp) that a hosted
database usually doesn't allow, so this script skips them and runs the rest - the
CREATE TABLE statements and the sample data - in the database of DATABASE_URL.

Usage (PowerShell):
    $env:DATABASE_URL = "postgresql://...?sslmode=require"
    python scripts/load_database.py

Locally you can simply use psql instead:
    psql -v ON_ERROR_STOP=1 -f database/cip_app_design.sql -U postgres
"""
import os
import sys
from pathlib import Path

import psycopg

SQL_FILE = Path(__file__).resolve().parent.parent / "database" / "cip_app_design.sql"


def main():
    url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    if not url:
        sys.exit("Set DATABASE_URL first.")
    lines = SQL_FILE.read_text(encoding="utf-8").splitlines()
    body = "\n".join(line for line in lines
                     if not line.lstrip().startswith("\\")
                     and not line.upper().startswith(("DROP DATABASE", "CREATE DATABASE")))
    with psycopg.connect(url) as conn:
        exists = conn.execute("SELECT to_regclass('public.student') IS NOT NULL").fetchone()[0]
        if exists and "--force" not in sys.argv:
            sys.exit("The tables already exist. Run with --force to drop them and load again.")
        if exists:
            conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        conn.execute(body)
        n = conn.execute("SELECT COUNT(*) FROM student").fetchone()[0]
    print(f"Database loaded: {n} students.")


if __name__ == "__main__":
    main()
