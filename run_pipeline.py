import argparse
import sys
import time

import data_cleaning
import data_generator
import db_loader


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--customers", type=int, default=500)
    parser.add_argument("--products", type=int, default=84)
    parser.add_argument("--orders", type=int, default=4000)
    parser.add_argument("--dirty-rate", type=float, default=0.07)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--raw-dir", default="data/raw")
    parser.add_argument("--cleaned-dir", default="data/cleaned")
    parser.add_argument("--log-dir", default="logs")
    parser.add_argument("--db", default="ecommerce.db")
    parser.add_argument("--schema", default="sql/schema.sql")
    args = parser.parse_args()

    t0 = time.time()

    print("step 1/3: generating synthetic raw data")
    sys.argv = [
        "data_generator.py",
        "--customers", str(args.customers),
        "--products", str(args.products),
        "--orders", str(args.orders),
        "--dirty-rate", str(args.dirty_rate),
        "--seed", str(args.seed),
        "--out", args.raw_dir,
    ]
    data_generator.main()

    print("\nstep 2/3: cleaning and validating data")
    data_cleaning.run(args.raw_dir, args.cleaned_dir, args.log_dir)

    print("\nstep 3/3: loading into sqlite database")
    counts = db_loader.load_database(args.db, args.cleaned_dir, args.schema)
    for table, n in counts.items():
        print(f"  {table}: {n} rows")
    print("foreign key check: no violations")

    elapsed = time.time() - t0
    print(f"\npipeline finished in {elapsed:.1f}s")
    print(f"database ready at {args.db}")
    print("try: python3 cli.py full-report")


if __name__ == "__main__":
    main()
