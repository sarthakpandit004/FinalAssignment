import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime

import pandas as pd

import analytics as a

pd.set_option("display.max_columns", None)
pd.set_option("display.width", 140)


def require_db(db_path):
    if not os.path.exists(db_path):
        print(f"error: database not found at '{db_path}'")
        print("run the pipeline first: python3 run_pipeline.py")
        sys.exit(1)


def valid_date(s):
    try:
        datetime.strptime(s, "%Y-%m-%d")
        return s
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{s}' is not a valid date, expected YYYY-MM-DD")


def positive_int(s):
    value = int(s)
    if value <= 0:
        raise argparse.ArgumentTypeError("value must be a positive integer")
    return value


def print_df(df, title):
    print(f"\n{title}")
    print("-" * len(title))
    if df is None or df.empty:
        print("no data available for this report")
        return
    print(df.to_string(index=False))


def maybe_export(df, export_path):
    if export_path is None or df is None or df.empty:
        return
    out_dir = os.path.dirname(export_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    df.to_csv(export_path, index=False)
    print(f"\nsaved to {export_path}")


def cmd_revenue(args, conn):
    df = a.revenue_trend(conn, start=args.start, end=args.end)
    print_df(df, "monthly revenue trend")
    maybe_export(df, args.export)


def cmd_products(args, conn):
    df = a.top_products(conn, top_n=args.top, category=args.category)
    title = f"top {args.top} products" + (f" in {args.category}" if args.category else " by category")
    print_df(df, title)
    maybe_export(df, args.export)


def cmd_segments(args, conn):
    df = a.customer_segmentation(conn)
    print_df(df.head(args.top) if args.top else df, "customer rfm segmentation")
    maybe_export(df, args.export)


def cmd_segment_summary(args, conn):
    df = a.segment_summary(conn)
    print_df(df, "segment summary")
    maybe_export(df, args.export)


def cmd_cohort(args, conn):
    raw, matrix = a.cohort_retention(conn)
    if matrix.empty:
        print("\ncohort retention matrix")
        print("no data available for this report")
        return
    print(f"\ncohort retention matrix (% of cohort active, month_index 0..{matrix.shape[1] - 1})")
    print("-" * 60)
    print(matrix.to_string(float_format=lambda x: f"{x:6.2f}" if pd.notna(x) else "  -  "))
    maybe_export(raw, args.export)


def cmd_ltv(args, conn):
    df = a.customer_ltv(conn, top_n=args.top)
    print_df(df, f"top {args.top} customers by lifetime value")
    maybe_export(df, args.export)


def cmd_repeat_rate(args, conn):
    df = a.repeat_purchase_rate(conn)
    print_df(df, "repeat purchase rate")
    maybe_export(df, args.export)


def cmd_validate(args, conn):
    report_path = args.log
    if not os.path.exists(report_path):
        print(f"no cleaning report found at '{report_path}'")
        return
    with open(report_path) as f:
        log = json.load(f)
    print("\ndata quality report")
    print("-" * 40)
    for key, value in log.items():
        print(f"{key:45s} {value}")


def cmd_full(args, conn):
    os.makedirs(args.outdir, exist_ok=True)
    cmd_revenue(args, conn)
    maybe_export(a.revenue_trend(conn), os.path.join(args.outdir, "revenue_trend.csv"))
    cmd_segment_summary(args, conn)
    maybe_export(a.segment_summary(conn), os.path.join(args.outdir, "segment_summary.csv"))
    cmd_repeat_rate(args, conn)
    top_products_df = a.top_products(conn, top_n=5)
    print_df(top_products_df, "top 5 products by category")
    maybe_export(top_products_df, os.path.join(args.outdir, "top_products.csv"))
    ltv_df = a.customer_ltv(conn, top_n=10)
    print_df(ltv_df, "top 10 customers by lifetime value")
    maybe_export(ltv_df, os.path.join(args.outdir, "customer_ltv.csv"))
    raw, matrix = a.cohort_retention(conn)
    if not matrix.empty:
        print("\ncohort retention matrix")
        print("-" * 40)
        print(matrix.to_string(float_format=lambda x: f"{x:6.2f}" if pd.notna(x) else "  -  "))
        maybe_export(raw, os.path.join(args.outdir, "cohort_retention.csv"))
    print(f"\nfull report exported to {args.outdir}")


def build_parser():
    parser = argparse.ArgumentParser(prog="cli.py", description="e-commerce analytics reporting tool")
    parser.add_argument("--db", default="ecommerce.db", help="path to sqlite database (must precede the subcommand)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("revenue", help="monthly revenue trend")
    p.add_argument("--start", type=valid_date, default=None)
    p.add_argument("--end", type=valid_date, default=None)
    p.add_argument("--export", default=None)
    p.set_defaults(func=cmd_revenue)

    p = sub.add_parser("products", help="top products by revenue")
    p.add_argument("--top", type=positive_int, default=10)
    p.add_argument("--category", default=None)
    p.add_argument("--export", default=None)
    p.set_defaults(func=cmd_products)

    p = sub.add_parser("segments", help="rfm customer segmentation")
    p.add_argument("--top", type=positive_int, default=None)
    p.add_argument("--export", default=None)
    p.set_defaults(func=cmd_segments)

    p = sub.add_parser("segment-summary", help="aggregated segment statistics")
    p.add_argument("--export", default=None)
    p.set_defaults(func=cmd_segment_summary)

    p = sub.add_parser("cohort", help="monthly cohort retention matrix")
    p.add_argument("--export", default=None)
    p.set_defaults(func=cmd_cohort)

    p = sub.add_parser("ltv", help="customer lifetime value ranking")
    p.add_argument("--top", type=positive_int, default=10)
    p.add_argument("--export", default=None)
    p.set_defaults(func=cmd_ltv)

    p = sub.add_parser("repeat-rate", help="repeat purchase rate")
    p.add_argument("--export", default=None)
    p.set_defaults(func=cmd_repeat_rate)

    p = sub.add_parser("validate", help="show data quality / cleaning report")
    p.add_argument("--log", default="logs/cleaning_report.json")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("full-report", help="generate every report and export to a folder")
    p.add_argument("--outdir", default="reports")
    p.add_argument("--start", default=None)
    p.add_argument("--end", default=None)
    p.set_defaults(func=cmd_full, export=None, top=None, category=None)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    require_db(args.db)

    try:
        conn = a.get_connection(args.db)
    except sqlite3.Error as exc:
        print(f"error: could not open database - {exc}")
        sys.exit(1)

    try:
        args.func(args, conn)
    except sqlite3.Error as exc:
        print(f"database error: {exc}")
        sys.exit(1)
    except Exception as exc:
        print(f"unexpected error: {exc}")
        sys.exit(1)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
