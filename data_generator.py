import argparse
import os
import random
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
from faker import Faker

CATEGORIES = {
    "Electronics": ["Mobiles", "Laptops", "Headphones", "Cameras", "Accessories"],
    "Clothing": ["Men", "Women", "Kids", "Footwear"],
    "Home & Kitchen": ["Furniture", "Decor", "Appliances", "Storage"],
    "Sports": ["Fitness", "Outdoor", "Team Sports"],
    "Beauty": ["Skincare", "Haircare", "Makeup"],
    "Books": ["Fiction", "Non-Fiction", "Academic"],
    "Grocery": ["Snacks", "Beverages", "Staples"],
}

ORDER_STATUSES = ["Completed", "Pending", "Cancelled", "Returned", "Refunded"]
PAYMENT_METHODS = ["Credit Card", "Debit Card", "UPI", "Net Banking", "Cash on Delivery", "Wallet"]


def case_variant(s):
    return random.choice([s.lower(), s.upper(), s.title(), s])


def messy_date(d, allow_future=False):
    fmt = random.choice(["%Y-%m-%d", "%d/%m/%Y", "%m-%d-%Y", "%d-%b-%Y", "%Y/%m/%d"])
    if allow_future and random.random() < 0.02:
        d = d + timedelta(days=random.randint(30, 600))
    return d.strftime(fmt)


def build_customers(fake, n, dirty_rate):
    rows = []
    start = datetime(2021, 1, 1)
    end = datetime(2026, 6, 27)
    span = (end - start).days

    for cid in range(1, n + 1):
        first = fake.first_name()
        last = fake.last_name()
        domain = random.choice(["gmail.com", "yahoo.com", "outlook.com", "hotmail.com"])
        email = f"{first}.{last}{cid}@{domain}".lower()
        phone = fake.phone_number()
        city = fake.city()
        state = fake.state()
        country = fake.country()
        signup = start + timedelta(days=random.randint(0, span))

        row = {
            "customer_id": cid,
            "first_name": first,
            "last_name": last,
            "email": email,
            "phone": phone,
            "city": city,
            "state": state,
            "country": country,
            "signup_date": signup.strftime("%Y-%m-%d"),
        }
        rows.append(row)

    df = pd.DataFrame(rows)
    n_dirty = int(n * dirty_rate)
    dirty_idx = np.random.choice(df.index, size=n_dirty, replace=False)

    for i, idx in enumerate(dirty_idx):
        kind = i % 8
        if kind == 0:
            df.loc[idx, "email"] = None
        elif kind == 1:
            df.loc[idx, "email"] = df.loc[idx, "email"].split("@")[0]
        elif kind == 2:
            other = random.choice(df.index)
            df.loc[idx, "email"] = df.loc[other, "email"]
        elif kind == 3:
            df.loc[idx, "city"] = case_variant(str(df.loc[idx, "city"]))
            df.loc[idx, "state"] = f"  {df.loc[idx, 'state']}  "
        elif kind == 4:
            df.loc[idx, "signup_date"] = messy_date(
                datetime.strptime(df.loc[idx, "signup_date"], "%Y-%m-%d"), allow_future=True
            )
        elif kind == 5:
            df.loc[idx, "phone"] = None
        elif kind == 6:
            df.loc[idx, "first_name"] = f" {df.loc[idx, 'first_name']} "
        elif kind == 7:
            dup_row = df.loc[idx].copy()
            dup_row["customer_id"] = df["customer_id"].max() + 1
            df = pd.concat([df, pd.DataFrame([dup_row])], ignore_index=True)

    return df


def build_products(fake, n, dirty_rate):
    rows = []
    pid = 1
    for category, subcats in CATEGORIES.items():
        per_cat = max(1, n // len(CATEGORIES))
        for _ in range(per_cat):
            subcat = random.choice(subcats)
            cost = round(random.uniform(50, 4000), 2)
            margin = random.uniform(1.15, 1.8)
            price = round(cost * margin, 2)
            rows.append({
                "product_id": pid,
                "product_name": f"{fake.word().title()} {subcat} {pid}",
                "category": category,
                "subcategory": subcat,
                "unit_price": price,
                "cost_price": cost,
                "stock_quantity": random.randint(0, 500),
            })
            pid += 1

    df = pd.DataFrame(rows)
    n_dirty = int(len(df) * dirty_rate)
    dirty_idx = np.random.choice(df.index, size=min(n_dirty, len(df)), replace=False)

    for i, idx in enumerate(dirty_idx):
        kind = i % 6
        if kind == 0:
            df.loc[idx, "category"] = case_variant(df.loc[idx, "category"])
        elif kind == 1:
            df.loc[idx, "unit_price"] = -abs(df.loc[idx, "unit_price"])
        elif kind == 2:
            df.loc[idx, "stock_quantity"] = -random.randint(1, 20)
        elif kind == 3:
            df.loc[idx, "cost_price"] = df.loc[idx, "unit_price"] * random.uniform(1.5, 2.5)
        elif kind == 4:
            df.loc[idx, "subcategory"] = None
        elif kind == 5:
            df.loc[idx, "product_name"] = f"  {df.loc[idx, 'product_name'].upper()}  "

    return df


def build_orders(customers_df, n, dirty_rate):
    rows = []
    valid_ids = customers_df["customer_id"].tolist()
    start = datetime(2023, 1, 1)
    end = datetime(2026, 6, 27)
    span = (end - start).days

    for oid in range(1, n + 1):
        cust_id = random.choice(valid_ids)
        order_dt = start + timedelta(days=random.randint(0, span))
        rows.append({
            "order_id": oid,
            "customer_id": cust_id,
            "order_date": order_dt.strftime("%Y-%m-%d"),
            "order_status": random.choice(ORDER_STATUSES),
            "payment_method": random.choice(PAYMENT_METHODS),
            "shipping_cost": round(random.uniform(0, 150), 2),
            "discount_pct": round(random.choice([0, 0, 0, 5, 10, 15, 20]), 2),
        })

    df = pd.DataFrame(rows)
    n_dirty = int(n * dirty_rate)
    dirty_idx = np.random.choice(df.index, size=n_dirty, replace=False)

    for i, idx in enumerate(dirty_idx):
        kind = i % 7
        if kind == 0:
            df.loc[idx, "customer_id"] = df["customer_id"].max() + random.randint(1000, 5000)
        elif kind == 1:
            df.loc[idx, "order_date"] = messy_date(
                datetime.strptime(df.loc[idx, "order_date"], "%Y-%m-%d"), allow_future=True
            )
        elif kind == 2:
            df.loc[idx, "order_status"] = case_variant(df.loc[idx, "order_status"])
        elif kind == 3:
            df.loc[idx, "discount_pct"] = random.choice([-10, 150, 999])
        elif kind == 4:
            df.loc[idx, "shipping_cost"] = -abs(df.loc[idx, "shipping_cost"])
        elif kind == 5:
            df.loc[idx, "payment_method"] = None
        elif kind == 6:
            df.loc[idx, "order_status"] = random.choice(["Completd", "compelte", "shiped"])

    return df


def build_order_items(orders_df, products_df, dirty_rate):
    rows = []
    item_id = 1
    valid_orders = orders_df["order_id"].tolist()
    valid_products = products_df.set_index("product_id")["unit_price"].to_dict()

    for oid in valid_orders:
        n_items = random.randint(1, 5)
        chosen = random.sample(list(valid_products.keys()), k=min(n_items, len(valid_products)))
        for pid in chosen:
            rows.append({
                "order_item_id": item_id,
                "order_id": oid,
                "product_id": pid,
                "quantity": random.randint(1, 6),
                "unit_price": valid_products[pid],
            })
            item_id += 1

    df = pd.DataFrame(rows)
    df["unit_price"] = df["unit_price"].astype(object)
    n_dirty = int(len(df) * dirty_rate)
    dirty_idx = np.random.choice(df.index, size=min(n_dirty, len(df)), replace=False)

    for i, idx in enumerate(dirty_idx):
        kind = i % 6
        if kind == 0:
            df.loc[idx, "order_id"] = df["order_id"].max() + random.randint(1000, 5000)
        elif kind == 1:
            df.loc[idx, "product_id"] = df["product_id"].max() + random.randint(1000, 5000)
        elif kind == 2:
            df.loc[idx, "quantity"] = -random.randint(1, 5)
        elif kind == 3:
            df.loc[idx, "quantity"] = 0
        elif kind == 4:
            price = df.loc[idx, "unit_price"]
            df.loc[idx, "unit_price"] = f"${price:,.2f}"
        elif kind == 5:
            dup_row = df.loc[idx].copy()
            dup_row["order_item_id"] = df["order_item_id"].max() + 1
            df = pd.concat([df, pd.DataFrame([dup_row])], ignore_index=True)

    return df


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--customers", type=int, default=500)
    parser.add_argument("--products", type=int, default=84)
    parser.add_argument("--orders", type=int, default=4000)
    parser.add_argument("--dirty-rate", type=float, default=0.07)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=str, default="data/raw")
    args = parser.parse_args()

    random.seed(args.seed)
    np.random.seed(args.seed)
    fake = Faker()
    Faker.seed(args.seed)

    os.makedirs(args.out, exist_ok=True)

    customers_df = build_customers(fake, args.customers, args.dirty_rate)
    products_df = build_products(fake, args.products, args.dirty_rate)
    orders_df = build_orders(customers_df, args.orders, args.dirty_rate)
    order_items_df = build_order_items(orders_df, products_df, args.dirty_rate)

    customers_df.to_csv(os.path.join(args.out, "customers.csv"), index=False)
    products_df.to_csv(os.path.join(args.out, "products.csv"), index=False)
    orders_df.to_csv(os.path.join(args.out, "orders.csv"), index=False)
    order_items_df.to_csv(os.path.join(args.out, "order_items.csv"), index=False)

    print(f"customers: {len(customers_df)} rows")
    print(f"products: {len(products_df)} rows")
    print(f"orders: {len(orders_df)} rows")
    print(f"order_items: {len(order_items_df)} rows")
    print(f"raw data written to {args.out}")


if __name__ == "__main__":
    main()
