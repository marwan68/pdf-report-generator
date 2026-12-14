"""Seed report.db with ~200 random shop orders.

Safe to run twice: it creates the table if needed and starts by deleting
all rows, so the result is always exactly one clean copy.
"""
import random
import sqlite3
from datetime import date, timedelta

DB_PATH = "report.db"
N_ORDERS = 200

PRODUCTS = ["Coffee Beans", "Espresso Machine", "Ceramic Mug", "Milk Frother", "Paper Filters", "Grinder"]
CUSTOMERS = ["Amira", "Omar", "Layla", "Youssef", "Nour", "Karim", "Salma", "Hassan", "Mariam", "Tarek"]


def seed(n=N_ORDERS, db_path=DB_PATH):
    con = sqlite3.connect(db_path)
    con.execute(
        """CREATE TABLE IF NOT EXISTS orders (
               id         INTEGER PRIMARY KEY,
               customer   TEXT NOT NULL,
               product    TEXT NOT NULL,
               amount     REAL NOT NULL,
               created_at DATE NOT NULL
           )"""
    )
    con.execute("DELETE FROM orders")  # idempotent: always start clean
    today = date.today()
    rows = [
        (
            random.choice(CUSTOMERS),
            random.choice(PRODUCTS),
            round(random.uniform(5, 200), 2),
            (today - timedelta(days=random.randint(0, 29))).isoformat(),
        )
        for _ in range(n)
    ]
    con.executemany(
        "INSERT INTO orders (customer, product, amount, created_at) VALUES (?, ?, ?, ?)", rows
    )
    con.commit()
    count = con.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    con.close()
    return count


if __name__ == "__main__":
    print(f"Seeded {seed()} orders into {DB_PATH}")
