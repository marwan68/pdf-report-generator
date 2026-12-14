"""Aggregation queries: turn ~200 order rows into the numbers a report needs."""
import sqlite3
from datetime import date, timedelta

DB_PATH = "report.db"

# --- The four aggregation queries (pasted into the README too) -------------

TOTALS_SQL = """
SELECT COUNT(*)                       AS total_orders,
       ROUND(COALESCE(SUM(amount), 0), 2) AS total_revenue
FROM orders
"""

TOP_PRODUCTS_SQL = """
SELECT product,
       COUNT(*)                AS orders,
       ROUND(SUM(amount), 2)   AS revenue
FROM orders
GROUP BY product
ORDER BY revenue DESC
LIMIT 5
"""

# Days with no orders produce no row in GROUP BY, so we fill the gaps in Python.
ORDERS_PER_DAY_SQL = """
SELECT created_at              AS day,
       COUNT(*)                AS orders
FROM orders
WHERE created_at >= ?
GROUP BY created_at
ORDER BY created_at
"""

ALL_ORDERS_SQL = """
SELECT id, customer, product, amount, created_at
FROM orders
ORDER BY created_at DESC, id DESC
"""


def get_report_data(db_path=DB_PATH):
    """Return a single dict with every number the report needs."""
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        totals = dict(con.execute(TOTALS_SQL).fetchone())
        top_products = [dict(r) for r in con.execute(TOP_PRODUCTS_SQL)]

        today = date.today()
        since = (today - timedelta(days=6)).isoformat()  # today + previous 6 = 7 days
        counts = {r["day"]: r["orders"] for r in con.execute(ORDERS_PER_DAY_SQL, (since,))}
        orders_per_day = [
            {"day": d, "orders": counts.get(d, 0)}
            for d in ((today - timedelta(days=i)).isoformat() for i in range(6, -1, -1))
        ]

        all_orders = [dict(r) for r in con.execute(ALL_ORDERS_SQL)]
    finally:
        con.close()

    return {
        "generated_on": date.today().isoformat(),
        "totals": totals,
        "top_products": top_products,
        "orders_per_day": orders_per_day,
        "all_orders": all_orders,
    }


if __name__ == "__main__":
    import json

    data = get_report_data()
    summary = {k: v for k, v in data.items() if k != "all_orders"}
    summary["all_orders_count"] = len(data["all_orders"])
    print(json.dumps(summary, indent=2))
