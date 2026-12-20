"""
Create the bank database, its tables and the sample data.

    python scripts/init_db.py            # schema + seed
    python scripts/init_db.py --reset    # drop the bank database first
"""
import argparse
import os
import pathlib
import time

import psycopg

ROOT = pathlib.Path(__file__).resolve().parent.parent
ADMIN_DSN = os.getenv(
    "ADMIN_DATABASE_URL",
    "postgresql://root@localhost:26257/defaultdb?sslmode=disable&connect_timeout=3",
)


def connect_with_wait(dsn, timeout=60):
    deadline = time.time() + timeout
    while True:
        try:
            return psycopg.connect(dsn, autocommit=True)
        except psycopg.OperationalError:
            if time.time() > deadline:
                raise
            print("waiting for the cluster...")
            time.sleep(2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="drop the bank database first")
    args = parser.parse_args()

    with connect_with_wait(ADMIN_DSN) as conn:
        if args.reset:
            conn.execute("DROP DATABASE IF EXISTS bank CASCADE")
            print("dropped database bank")
        for name in ("schema.sql", "seed.sql"):
            conn.execute((ROOT / "db" / name).read_text())
            print(f"applied db/{name}")
        accounts, total = conn.execute(
            "SELECT count(*), sum(balance) FROM bank.accounts").fetchone()
        print(f"bank ready: {accounts} accounts, total balance {total}")


if __name__ == "__main__":
    main()
