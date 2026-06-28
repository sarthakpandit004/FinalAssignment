import sqlite3

import pandas as pd

TODAY = "2026-06-27"

REVENUE_TREND_SQL = """
WITH monthly AS (
    SELECT
        strftime('%Y-%m', o.order_date) AS month,
        SUM(oi.line_total) AS revenue,
        COUNT(DISTINCT o.order_id) AS order_count,
        COUNT(DISTINCT o.customer_id) AS active_customers
    FROM orders o
    JOIN order_items oi ON oi.order_id = o.order_id
    WHERE o.order_status = 'Completed'
    {date_filter}
    GROUP BY 1
)
SELECT
    month,
    revenue,
    order_count,
    active_customers,
    ROUND(revenue / order_count, 2) AS avg_order_value,
    ROUND(
        100.0 * (revenue - LAG(revenue) OVER (ORDER BY month)) / LAG(revenue) OVER (ORDER BY month),
        2
    ) AS mom_growth_pct,
    ROUND(SUM(revenue) OVER (ORDER BY month), 2) AS running_total_revenue
FROM monthly
ORDER BY month;
"""

TOP_PRODUCTS_SQL = """
WITH product_sales AS (
    SELECT
        p.product_id,
        p.product_name,
        p.category,
        SUM(oi.line_total) AS revenue,
        SUM(oi.quantity) AS units_sold
    FROM order_items oi
    JOIN orders o ON o.order_id = oi.order_id AND o.order_status = 'Completed'
    JOIN products p ON p.product_id = oi.product_id
    {category_filter}
    GROUP BY p.product_id
)
SELECT
    category,
    product_name,
    units_sold,
    ROUND(revenue, 2) AS revenue,
    RANK() OVER (PARTITION BY category ORDER BY revenue DESC) AS rank_in_category
FROM product_sales
ORDER BY category, rank_in_category;
"""

SEGMENTATION_SQL = """
WITH customer_orders AS (
    SELECT
        c.customer_id,
        c.first_name || ' ' || c.last_name AS customer_name,
        MAX(o.order_date) AS last_order_date,
        COUNT(DISTINCT o.order_id) AS frequency,
        SUM(oi.line_total) AS monetary
    FROM customers c
    JOIN orders o ON o.customer_id = c.customer_id AND o.order_status = 'Completed'
    JOIN order_items oi ON oi.order_id = o.order_id
    GROUP BY c.customer_id
),
rfm AS (
    SELECT
        customer_id,
        customer_name,
        frequency,
        monetary,
        CAST((julianday(:asof) - julianday(last_order_date)) AS INT) AS recency_days,
        NTILE(4) OVER (ORDER BY (julianday(:asof) - julianday(last_order_date)) DESC) AS recency_score,
        NTILE(4) OVER (ORDER BY frequency) AS frequency_score,
        NTILE(4) OVER (ORDER BY monetary) AS monetary_score
    FROM customer_orders
)
SELECT
    customer_id,
    customer_name,
    recency_days,
    frequency,
    ROUND(monetary, 2) AS monetary,
    recency_score,
    frequency_score,
    monetary_score,
    (recency_score + frequency_score + monetary_score) AS rfm_total,
    CASE
        WHEN recency_score >= 3 AND frequency_score >= 3 AND monetary_score >= 3 THEN 'Champions'
        WHEN frequency_score >= 3 AND monetary_score >= 3 THEN 'Loyal Customers'
        WHEN recency_score >= 3 AND frequency_score <= 2 THEN 'New Customers'
        WHEN recency_score <= 2 AND frequency_score <= 2 AND monetary_score <= 2 THEN 'At Risk'
        ELSE 'Needs Attention'
    END AS segment
FROM rfm
ORDER BY rfm_total DESC;
"""

COHORT_SQL = """
WITH first_order AS (
    SELECT customer_id, MIN(order_date) AS first_order_date
    FROM orders
    GROUP BY customer_id
),
cohorts AS (
    SELECT
        o.customer_id,
        strftime('%Y-%m', f.first_order_date) AS cohort_month,
        strftime('%Y-%m', o.order_date) AS order_month
    FROM orders o
    JOIN first_order f ON f.customer_id = o.customer_id
    WHERE o.order_status = 'Completed'
),
cohort_size AS (
    SELECT cohort_month, COUNT(DISTINCT customer_id) AS cohort_customers
    FROM cohorts
    WHERE cohort_month = order_month
    GROUP BY cohort_month
),
activity AS (
    SELECT
        cohort_month,
        order_month,
        COUNT(DISTINCT customer_id) AS active_customers,
        (CAST(substr(order_month, 1, 4) AS INT) * 12 + CAST(substr(order_month, 6, 2) AS INT))
        - (CAST(substr(cohort_month, 1, 4) AS INT) * 12 + CAST(substr(cohort_month, 6, 2) AS INT)) AS month_index
    FROM cohorts
    GROUP BY cohort_month, order_month
)
SELECT
    a.cohort_month,
    a.month_index,
    a.active_customers,
    cs.cohort_customers,
    ROUND(100.0 * a.active_customers / cs.cohort_customers, 2) AS retention_pct
FROM activity a
JOIN cohort_size cs ON cs.cohort_month = a.cohort_month
ORDER BY a.cohort_month, a.month_index;
"""

LTV_SQL = """
WITH ltv AS (
    SELECT
        c.customer_id,
        c.first_name || ' ' || c.last_name AS customer_name,
        c.country,
        SUM(oi.line_total) AS lifetime_value,
        COUNT(DISTINCT o.order_id) AS total_orders
    FROM customers c
    JOIN orders o ON o.customer_id = c.customer_id AND o.order_status = 'Completed'
    JOIN order_items oi ON oi.order_id = o.order_id
    GROUP BY c.customer_id
)
SELECT
    customer_id,
    customer_name,
    country,
    total_orders,
    ROUND(lifetime_value, 2) AS lifetime_value,
    RANK() OVER (ORDER BY lifetime_value DESC) AS ltv_rank,
    ROUND(PERCENT_RANK() OVER (ORDER BY lifetime_value), 4) AS percentile
FROM ltv
ORDER BY ltv_rank
LIMIT :limit;
"""

REPEAT_RATE_SQL = """
WITH order_counts AS (
    SELECT customer_id, COUNT(*) AS n_orders
    FROM orders
    WHERE order_status = 'Completed'
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS total_customers,
    SUM(CASE WHEN n_orders > 1 THEN 1 ELSE 0 END) AS repeat_customers,
    ROUND(100.0 * SUM(CASE WHEN n_orders > 1 THEN 1 ELSE 0 END) / COUNT(*), 2) AS repeat_rate_pct
FROM order_counts;
"""


def get_connection(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def revenue_trend(conn, start=None, end=None):
    clauses = []
    params = []
    if start:
        clauses.append("AND o.order_date >= ?")
        params.append(start)
    if end:
        clauses.append("AND o.order_date <= ?")
        params.append(end)
    sql = REVENUE_TREND_SQL.format(date_filter=" ".join(clauses))
    return pd.read_sql_query(sql, conn, params=params)


def top_products(conn, top_n=10, category=None):
    params = []
    category_filter = ""
    if category:
        category_filter = "WHERE p.category = ?"
        params.append(category)
    sql = TOP_PRODUCTS_SQL.format(category_filter=category_filter)
    df = pd.read_sql_query(sql, conn, params=params)
    if df.empty:
        return df
    return df[df["rank_in_category"] <= top_n].reset_index(drop=True)


def customer_segmentation(conn, asof=TODAY):
    return pd.read_sql_query(SEGMENTATION_SQL, conn, params={"asof": asof})


def cohort_retention(conn):
    df = pd.read_sql_query(COHORT_SQL, conn)
    if df.empty:
        return df, pd.DataFrame()
    matrix = df.pivot_table(
        index="cohort_month", columns="month_index", values="retention_pct"
    )
    return df, matrix


def customer_ltv(conn, top_n=10):
    return pd.read_sql_query(LTV_SQL, conn, params={"limit": top_n})


def repeat_purchase_rate(conn):
    return pd.read_sql_query(REPEAT_RATE_SQL, conn)


def segment_summary(conn, asof=TODAY):
    df = customer_segmentation(conn, asof)
    if df.empty:
        return df
    summary = df.groupby("segment").agg(
        customers=("customer_id", "count"),
        avg_monetary=("monetary", "mean"),
        avg_frequency=("frequency", "mean"),
        avg_recency_days=("recency_days", "mean"),
    ).round(2).reset_index()
    return summary.sort_values("avg_monetary", ascending=False).reset_index(drop=True)
