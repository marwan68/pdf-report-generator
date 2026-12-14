# PDF report generator

A small FastAPI service that turns rows in a SQLite database into a real PDF sales report.
`POST /reports` runs the whole pipeline — **query → render → store → serve** — and hands back a
link; the client then downloads the finished PDF by that link. (FlyRank Backend Track · W4 · A8)

**Dataset:** Option A — the little shop. `seed.py` inserts 200 random orders
(6 products, amounts €5–€200, dates in the last 30 days) into `report.db`.

**Stack:** Python 3.10+ · FastAPI · SQLite (built-in `sqlite3`) · Playwright (headless Chromium).

## Run it (under 5 minutes)

```bash
pip install -r requirements.txt
playwright install chromium          # one-time, ~1 min

python seed.py                       # creates report.db with 200 orders (safe to run twice)
python report_data.py                # optional: print the aggregated numbers as JSON
uvicorn main:app --port 8000         # start the API
```

In a second terminal:

```bash
curl -i http://localhost:8000/health                      # 200 {"status":"ok"}
time curl -i -X POST http://localhost:8000/reports        # 201 + {"id": 1, "file": "/reports/1/file"}
curl -o my-report.pdf http://localhost:8000/reports/1/file   # download the PDF
curl http://localhost:8000/reports/1                      # the record (id, link, created_at)
curl -X POST http://localhost:8000/reports \
     -H 'content-type: application/json' -d '{"force": true}'   # a fresh report even if one exists today
```

| Endpoint | What it does |
|---|---|
| `GET /health` | `{"status": "ok"}` |
| `POST /reports` | Generates the report. `201` + id + file link; if one was already generated today, `200` + the **same** id. Body `{"force": true}` skips that check. |
| `GET /reports/{id}` | The record, including the file link. Unknown id → `404`. |
| `GET /reports/{id}/file` | Serves the PDF **from disk** (`FileResponse`). JSON responses never carry the file's bytes. |

## Files

| File | Stage | Role |
|---|---|---|
| `main.py` | 0, 4, 5 | FastAPI app: health, generate, status, download, once-per-day rule |
| `seed.py` | 1 | Creates `orders`, deletes all rows, inserts 200 random ones |
| `report_data.py` | 2 | `get_report_data()` — the aggregation queries, one dict out |
| `render.py` | 3 | HTML template → PDF with Playwright, with print CSS for clean page breaks |

`reports/` (the PDFs) and `report.db` are in `.gitignore` — generated artifacts don't belong in Git;
`seed.py` is the recipe for the data.

## The aggregation SQL (Stage 2)

```sql
-- Two totals
SELECT COUNT(*)                           AS total_orders,
       ROUND(COALESCE(SUM(amount), 0), 2) AS total_revenue
FROM orders;

-- Top 5 products by revenue
SELECT product,
       COUNT(*)              AS orders,
       ROUND(SUM(amount), 2) AS revenue
FROM orders
GROUP BY product
ORDER BY revenue DESC
LIMIT 5;

-- Orders per day, last 7 days  (? = today minus 6 days)
SELECT created_at AS day,
       COUNT(*)   AS orders
FROM orders
WHERE created_at >= ?
GROUP BY created_at
ORDER BY created_at;
```

Days with zero orders produce no row from `GROUP BY`, so `get_report_data()` fills those gaps in
Python to always show exactly 7 days. The report's long table at the bottom is simply
`SELECT id, customer, product, amount, created_at FROM orders ORDER BY created_at DESC, id DESC`.

Sanity checks I ran: total revenue equals `SELECT SUM(amount)`, no product's revenue exceeds the
total, and the order count equals the number of rows in the long table (200).

## The page-break trap (Stage 3)

The "All orders" table is long on purpose. Without print CSS, Chromium slices a row across two pages
and the header only appears on page 1. The fix is three lines in `render.py`:

```css
thead { display: table-header-group; }   /* repeat the header row on every page */
tr    { break-inside: avoid; }           /* never cut a row in half */
h2    { break-after: avoid; }            /* never strand a heading at the bottom of a page */
```

I verified it by extracting the text of each page of the 7-page PDF: the
`ID / Customer / Product / Amount / Date` header is on all 7 pages, and the full-row counts per page
(10 + 37×5 + 5) add up to exactly 200 — no row is split.

## Proof: POST → download, and the double-click (Stages 4 & 5)

Real output from a clean run (fresh `report.db`, seeded twice, empty `reports/`). The two POSTs are
the "double-click" — fired back-to-back:

```text
$ ls reports/
$ time curl -i -X POST http://localhost:8000/reports
HTTP/1.1 201 Created
content-type: application/json
{"id":1,"file":"/reports/1/file"}
real    0m0.628s
$ curl -X POST http://localhost:8000/reports
{"id":1,"file":"/reports/1/file"}  -> HTTP 200        <- same id, nothing new generated
$ ls reports/
1.pdf                                                 <- exactly one file

$ curl -o my-report.pdf http://localhost:8000/reports/1/file
HTTP 200, application/pdf, 47189 bytes
$ pdfinfo my-report.pdf | grep Pages
Pages:           7

$ curl -X POST .../reports -H 'content-type: application/json' -d '{"force": true}'
{"id":2,"file":"/reports/2/file"}  -> HTTP 201        <- force -> new id
$ ls reports/
1.pdf
2.pdf

$ curl .../reports/999
{"detail":"Report not found"}  -> HTTP 404
```

I also fired two **truly concurrent** POSTs on an empty state: one got `201`, the other `200`, same id,
one file. The handler holds a lock around "check, then generate", so a double-click can't slip two
requests past the check before either has saved its row.

### Stage 4 — when would I move this out of the request?

The POST currently takes about 0.6 s for 200 rows because it renders the whole PDF before answering;
I would move it into a background job (answer `202` immediately and let the client poll
`GET /reports/{id}` for `pending`/`done`) as soon as generation takes more than a few seconds — for
example with thousands of rows, many concurrent users, or anything close to a proxy/browser timeout.

### Stage 5 — why the once-per-day check?

The check protects against a double-click (or a retrying client) generating and storing two
identical reports — wasted CPU, disk, and a confusing "which one is the real one?" for the user.
A real example where a missing check costs money: a billing job that is retried after a timeout and
emails the same invoice to a customer twice (or, worse, charges their card twice).

## Screenshot — page 1 of a generated PDF

![Page 1 of the generated report](docs/page1.png)

## Notes / limitations

- "Already generated today" uses the server's local date (`created_at` is stored as a local ISO timestamp).
- `POST /reports` returns `500` with a hint to run `python seed.py` if `report.db` has no `orders` table.
- If the PDF render fails, the half-created `reports` row and file are removed, so a row never
  points at a file that doesn't exist.
