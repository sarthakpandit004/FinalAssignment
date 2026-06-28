import argparse
import os
import sqlite3

import pandas as pd


def load_database(db_path, cleaned_dir, schema_path):
    if os.path.exists(db_path):
        os.remove(db_path)

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")

    with open(schema_path) as f:
        conn.executescript(f.read())

    tables = ["customers", "products", "orders", "order_items"]
    for table in tables:
        df = pd.read_csv(os.path.join(cleaned_dir, f"{table}.csv"))
        df.to_sql(table, conn, if_exists="append", index=False)

    conn.commit()

    violations = conn.execute("PRAGMA foreign_key_check").fetchall()
    if violations:
        conn.close()
        raise RuntimeError(f"foreign key violations detected: {violations}")

    counts = {}
    for table in tables:
        counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    conn.close()
    return counts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="ecommerce.db")
    parser.add_argument("--cleaned-dir", default="data/cleaned")
    parser.add_argument("--schema", default="sql/schema.sql")
    args = parser.parse_args()

    counts = load_database(args.db, args.cleaned_dir, args.schema)
    print(f"database created at {args.db}")
    for table, n in counts.items():
        print(f"  {table}: {n} rows")
    print("foreign key check: no violations")


if __name__ == "__main__":
    main()
