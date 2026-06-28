import os
import sys

import analytics as a

DB_PATH = "ecommerce.db"


def check(label, condition):
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {label}")
    return condition


def main():
    if not os.path.exists(DB_PATH):
        print(f"database not found at {DB_PATH}, run run_pipeline.py first")
        sys.exit(1)

    conn = a.get_connection(DB_PATH)
    results = []

    violations = conn.execute("PRAGMA foreign_key_check").fetchall()
    results.append(check("no foreign key violations", len(violations) == 0))

    bad_price = conn.execute("SELECT COUNT(*) FROM products WHERE unit_price < 0").fetchone()[0]
    results.append(check("no negative product prices", bad_price == 0))

    bad_qty = conn.execute("SELECT COUNT(*) FROM order_items WHERE quantity <= 0").fetchone()[0]
    results.append(check("no non-positive order item quantities", bad_qty == 0))

    bad_discount = conn.execute(
        "SELECT COUNT(*) FROM orders WHERE discount_pct < 0 OR discount_pct > 100"
    ).fetchone()[0]
    results.append(check("all discounts within 0-100 range", bad_discount == 0))

    dup_emails = conn.execute(
        "SELECT COUNT(*) FROM (SELECT email FROM customers WHERE email IS NOT NULL GROUP BY email HAVING COUNT(*) > 1)"
    ).fetchone()[0]
    results.append(check("no duplicate customer emails", dup_emails == 0))

    rev = a.revenue_trend(conn)
    results.append(check("revenue trend query returns rows", len(rev) > 0))

    seg = a.customer_segmentation(conn)
    results.append(check("segmentation query returns rows", len(seg) > 0))

    raw, matrix = a.cohort_retention(conn)
    results.append(check("cohort retention query returns rows", len(raw) > 0))

    conn.close()

    passed = sum(results)
    total = len(results)
    print(f"\n{passed}/{total} checks passed")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
