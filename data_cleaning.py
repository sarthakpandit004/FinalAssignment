import argparse
import json
import os
import re
from datetime import datetime

import numpy as np
import pandas as pd

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
DATE_FORMATS = ["%Y-%m-%d", "%d/%m/%Y", "%m-%d-%Y", "%d-%b-%Y", "%Y/%m/%d"]
STATUS_MAP = {
    "completed": "Completed", "completd": "Completed", "compelte": "Completed",
    "pending": "Pending", "cancelled": "Cancelled", "canceled": "Cancelled",
    "returned": "Returned", "refunded": "Refunded", "shiped": "Completed",
    "shipped": "Completed",
}
TODAY = datetime(2026, 6, 27)


def parse_any_date(value):
    if pd.isnull(value):
        return None
    value = str(value).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    try:
        return pd.to_datetime(value).to_pydatetime()
    except Exception:
        return None


def parse_money(value):
    if pd.isnull(value):
        return np.nan
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = re.sub(r"[^0-9.\-]", "", str(value))
    if cleaned in ("", "-", "."):
        return np.nan
    try:
        return float(cleaned)
    except ValueError:
        return np.nan


def clean_customers(df, log):
    df = df.copy()
    before = len(df)

    for col in ["first_name", "last_name", "city", "state", "country"]:
        df[col] = df[col].astype(str).str.strip().str.title()

    df["email"] = df["email"].astype(str).str.strip().str.lower()
    df.loc[df["email"].isin(["nan", "none", ""]), "email"] = np.nan

    invalid_email_mask = df["email"].notna() & ~df["email"].str.match(EMAIL_RE, na=False)
    log["customers_invalid_email_nulled"] = int(invalid_email_mask.sum())
    df.loc[invalid_email_mask, "email"] = np.nan

    df["signup_date_parsed"] = df["signup_date"].apply(parse_any_date)
    log["customers_unparseable_signup_date"] = int(df["signup_date_parsed"].isna().sum())
    df = df[df["signup_date_parsed"].notna()]

    future_mask = df["signup_date_parsed"] > TODAY
    log["customers_future_signup_capped"] = int(future_mask.sum())
    df.loc[future_mask, "signup_date_parsed"] = TODAY
    df["signup_date"] = df["signup_date_parsed"].dt.strftime("%Y-%m-%d")
    df = df.drop(columns=["signup_date_parsed"])

    dup_id_count = df.duplicated(subset=["customer_id"]).sum()
    log["customers_duplicate_id_dropped"] = int(dup_id_count)
    df = df.drop_duplicates(subset=["customer_id"], keep="first")

    has_email = df["email"].notna()
    dup_email_mask = has_email & df["email"].duplicated(keep="first")
    log["customers_duplicate_email_nulled"] = int(dup_email_mask.sum())
    df.loc[dup_email_mask, "email"] = np.nan

    log["customers_rows_in"] = before
    log["customers_rows_out"] = len(df)
    return df.reset_index(drop=True)


def clean_products(df, log):
    df = df.copy()
    before = len(df)

    df["product_name"] = df["product_name"].astype(str).str.strip().str.title()
    df["category"] = df["category"].astype(str).str.strip().str.title()
    df["subcategory"] = df["subcategory"].astype(str).str.strip().str.title()
    df.loc[df["subcategory"].isin(["Nan", "None", ""]), "subcategory"] = "Unspecified"

    df["unit_price"] = df["unit_price"].apply(parse_money)
    df["cost_price"] = df["cost_price"].apply(parse_money)
    df["stock_quantity"] = pd.to_numeric(df["stock_quantity"], errors="coerce")

    bad_price_mask = df["unit_price"].isna() | (df["unit_price"] < 0)
    bad_cost_mask = df["cost_price"].isna() | (df["cost_price"] < 0)
    bad_stock_mask = df["stock_quantity"].isna() | (df["stock_quantity"] < 0)
    drop_mask = bad_price_mask | bad_cost_mask | bad_stock_mask
    log["products_invalid_numeric_dropped"] = int(drop_mask.sum())
    df = df[~drop_mask]

    inverted_margin_mask = df["cost_price"] > df["unit_price"]
    log["products_cost_above_price_flagged"] = int(inverted_margin_mask.sum())

    dup_id_count = df.duplicated(subset=["product_id"]).sum()
    log["products_duplicate_id_dropped"] = int(dup_id_count)
    df = df.drop_duplicates(subset=["product_id"], keep="first")

    df["stock_quantity"] = df["stock_quantity"].astype(int)
    log["products_rows_in"] = before
    log["products_rows_out"] = len(df)
    return df.reset_index(drop=True)


def clean_orders(df, customers_df, log):
    df = df.copy()
    before = len(df)

    valid_customers = set(customers_df["customer_id"])
    orphan_mask = ~df["customer_id"].isin(valid_customers)
    log["orders_orphan_customer_dropped"] = int(orphan_mask.sum())
    df = df[~orphan_mask]

    df["order_date_parsed"] = df["order_date"].apply(parse_any_date)
    log["orders_unparseable_date_dropped"] = int(df["order_date_parsed"].isna().sum())
    df = df[df["order_date_parsed"].notna()]

    future_mask = df["order_date_parsed"] > TODAY
    log["orders_future_date_dropped"] = int(future_mask.sum())
    df = df[~future_mask]
    df["order_date"] = df["order_date_parsed"].dt.strftime("%Y-%m-%d")
    df = df.drop(columns=["order_date_parsed"])

    df["order_status"] = df["order_status"].astype(str).str.strip().str.lower().map(
        lambda s: STATUS_MAP.get(s, s.title())
    )

    df["payment_method"] = df["payment_method"].astype(str).str.strip()
    df.loc[df["payment_method"].isin(["Nan", "None", ""]), "payment_method"] = "Unknown"

    df["shipping_cost"] = pd.to_numeric(df["shipping_cost"], errors="coerce")
    neg_ship_mask = df["shipping_cost"] < 0
    log["orders_negative_shipping_clamped"] = int(neg_ship_mask.sum())
    df.loc[neg_ship_mask, "shipping_cost"] = 0
    df["shipping_cost"] = df["shipping_cost"].fillna(0)

    df["discount_pct"] = pd.to_numeric(df["discount_pct"], errors="coerce").fillna(0)
    bad_discount_mask = (df["discount_pct"] < 0) | (df["discount_pct"] > 100)
    log["orders_discount_out_of_range_clamped"] = int(bad_discount_mask.sum())
    df["discount_pct"] = df["discount_pct"].clip(lower=0, upper=100)

    dup_id_count = df.duplicated(subset=["order_id"]).sum()
    log["orders_duplicate_id_dropped"] = int(dup_id_count)
    df = df.drop_duplicates(subset=["order_id"], keep="first")

    log["orders_rows_in"] = before
    log["orders_rows_out"] = len(df)
    return df.reset_index(drop=True)


def clean_order_items(df, orders_df, products_df, log):
    df = df.copy()
    before = len(df)

    valid_orders = set(orders_df["order_id"])
    valid_products = set(products_df["product_id"])

    orphan_order_mask = ~df["order_id"].isin(valid_orders)
    orphan_product_mask = ~df["product_id"].isin(valid_products)
    log["items_orphan_order_dropped"] = int(orphan_order_mask.sum())
    log["items_orphan_product_dropped"] = int((~orphan_order_mask & orphan_product_mask).sum())
    df = df[~orphan_order_mask & ~orphan_product_mask]

    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce")
    bad_qty_mask = df["quantity"].isna() | (df["quantity"] <= 0)
    log["items_invalid_quantity_dropped"] = int(bad_qty_mask.sum())
    df = df[~bad_qty_mask]
    df["quantity"] = df["quantity"].astype(int)

    df["unit_price"] = df["unit_price"].apply(parse_money)
    fallback_price = products_df.set_index("product_id")["unit_price"]
    missing_price_mask = df["unit_price"].isna() | (df["unit_price"] < 0)
    log["items_price_filled_from_catalog"] = int(missing_price_mask.sum())
    df.loc[missing_price_mask, "unit_price"] = df.loc[missing_price_mask, "product_id"].map(fallback_price)
    df = df[df["unit_price"].notna()]

    dup_id_count = df.duplicated(subset=["order_item_id"]).sum()
    log["items_duplicate_id_dropped"] = int(dup_id_count)
    df = df.drop_duplicates(subset=["order_item_id"], keep="first")

    full_dup_mask = df.duplicated(subset=["order_id", "product_id", "quantity", "unit_price"], keep="first")
    log["items_full_duplicate_dropped"] = int(full_dup_mask.sum())
    df = df[~full_dup_mask]

    df["line_total"] = (df["quantity"] * df["unit_price"]).round(2)

    log["items_rows_in"] = before
    log["items_rows_out"] = len(df)
    return df.reset_index(drop=True)


def run(raw_dir, out_dir, log_dir):
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(log_dir, exist_ok=True)
    log = {}

    customers_raw = pd.read_csv(os.path.join(raw_dir, "customers.csv"))
    products_raw = pd.read_csv(os.path.join(raw_dir, "products.csv"))
    orders_raw = pd.read_csv(os.path.join(raw_dir, "orders.csv"))
    items_raw = pd.read_csv(os.path.join(raw_dir, "order_items.csv"))

    customers = clean_customers(customers_raw, log)
    products = clean_products(products_raw, log)
    orders = clean_orders(orders_raw, customers, log)
    order_items = clean_order_items(items_raw, orders, products, log)

    customers.to_csv(os.path.join(out_dir, "customers.csv"), index=False)
    products.to_csv(os.path.join(out_dir, "products.csv"), index=False)
    orders.to_csv(os.path.join(out_dir, "orders.csv"), index=False)
    order_items.to_csv(os.path.join(out_dir, "order_items.csv"), index=False)

    with open(os.path.join(log_dir, "cleaning_report.json"), "w") as f:
        json.dump(log, f, indent=2)

    print("cleaning summary")
    for k, v in log.items():
        print(f"  {k}: {v}")
    print(f"cleaned data written to {out_dir}")
    print(f"report written to {os.path.join(log_dir, 'cleaning_report.json')}")

    return customers, products, orders, order_items


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-dir", default="data/raw")
    parser.add_argument("--out-dir", default="data/cleaned")
    parser.add_argument("--log-dir", default="logs")
    args = parser.parse_args()
    run(args.raw_dir, args.out_dir, args.log_dir)


if __name__ == "__main__":
    main()
