"""Render: report data -> HTML template -> PDF (via headless Chromium)."""
from html import escape

from playwright.sync_api import sync_playwright

CSS = """
  @page { margin: 18mm 14mm; }
  * { box-sizing: border-box; }
  body { font-family: Helvetica, Arial, sans-serif; color: #1c2b33; font-size: 11pt; }
  h1 { margin: 0 0 2px; font-size: 24pt; }
  h2 { margin: 22px 0 8px; font-size: 14pt; border-bottom: 2px solid #2e8b6a; padding-bottom: 3px; }
  .date { color: #5b6b73; margin-bottom: 16px; }
  .totals { display: flex; gap: 16px; }
  .card { flex: 1; background: #eaf5f0; border: 1px solid #bfe0d2; border-radius: 6px; padding: 10px 14px; }
  .card .label { font-size: 9pt; text-transform: uppercase; letter-spacing: .06em; color: #4a6b5e; }
  .card .value { font-size: 20pt; font-weight: bold; }
  table { width: 100%; border-collapse: collapse; margin-top: 6px; }
  th { background: #2e8b6a; color: #fff; text-align: left; }
  th, td { padding: 5px 8px; font-size: 10pt; border-bottom: 1px solid #d7e0e4; }
  td.num, th.num { text-align: right; }
  tbody tr:nth-child(even) { background: #f4f8f6; }

  /* The page-break trap: never slice a row in half, and repeat the header on every page. */
  thead { display: table-header-group; }
  tr { break-inside: avoid; }
  h2 { break-after: avoid; }
"""


def _money(x):
    return f"€{x:,.2f}"


def build_html(data):
    t = data["totals"]
    top_rows = "".join(
        f"<tr><td>{i}</td><td>{escape(p['product'])}</td>"
        f"<td class='num'>{p['orders']}</td><td class='num'>{_money(p['revenue'])}</td></tr>"
        for i, p in enumerate(data["top_products"], 1)
    )
    day_rows = "".join(
        f"<tr><td>{d['day']}</td><td class='num'>{d['orders']}</td></tr>" for d in data["orders_per_day"]
    )
    order_rows = "".join(
        f"<tr><td>{o['id']}</td><td>{escape(o['customer'])}</td><td>{escape(o['product'])}</td>"
        f"<td class='num'>{_money(o['amount'])}</td><td>{o['created_at']}</td></tr>"
        for o in data["all_orders"]
    )
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Sales report {data['generated_on']}</title>
<style>{CSS}</style></head>
<body>
  <h1>Sales report</h1>
  <div class="date">Generated on {data['generated_on']}</div>

  <div class="totals">
    <div class="card"><div class="label">Total orders</div><div class="value">{t['total_orders']}</div></div>
    <div class="card"><div class="label">Total revenue</div><div class="value">{_money(t['total_revenue'])}</div></div>
  </div>

  <h2>Top 5 products by revenue</h2>
  <table>
    <thead><tr><th>#</th><th>Product</th><th class="num">Orders</th><th class="num">Revenue</th></tr></thead>
    <tbody>{top_rows}</tbody>
  </table>

  <h2>Orders per day (last 7 days)</h2>
  <table>
    <thead><tr><th>Day</th><th class="num">Orders</th></tr></thead>
    <tbody>{day_rows}</tbody>
  </table>

  <h2>All orders ({len(data['all_orders'])})</h2>
  <table>
    <thead><tr><th>ID</th><th>Customer</th><th>Product</th><th class="num">Amount</th><th>Date</th></tr></thead>
    <tbody>{order_rows}</tbody>
  </table>
</body></html>"""


def render_pdf(data, path):
    """Write the report PDF to `path`."""
    html = build_html(data)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content(html)
            page.pdf(path=str(path), format="A4", print_background=True)
        finally:
            browser.close()
    return path


if __name__ == "__main__":
    import os

    from report_data import get_report_data

    os.makedirs("reports", exist_ok=True)
    render_pdf(get_report_data(), "reports/test.pdf")
    print("wrote reports/test.pdf")
