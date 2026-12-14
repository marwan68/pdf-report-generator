import os
import sqlite3
import threading
from datetime import date, datetime
from typing import Optional

from fastapi import Body, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse

from render import render_pdf
from report_data import DB_PATH, get_report_data

REPORTS_DIR = "reports"

app = FastAPI(title="PDF report generator")

# One report generation at a time. This makes the "already generated today?"
# check + the generation atomic, so two rapid POSTs (a double-click) can't both
# pass the check before either has saved its row.
_generate_lock = threading.Lock()


def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


@app.on_event("startup")
def init_db():
    os.makedirs(REPORTS_DIR, exist_ok=True)
    con = db()
    con.execute(
        """CREATE TABLE IF NOT EXISTS reports (
               id         INTEGER PRIMARY KEY,
               path       TEXT NOT NULL,
               created_at TEXT NOT NULL
           )"""
    )
    con.commit()
    con.close()


def _link(report_id: int) -> dict:
    return {"id": report_id, "file": f"/reports/{report_id}/file"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/reports", status_code=201)
def create_report(response: Response, body: Optional[dict] = Body(default=None)):
    force = bool((body or {}).get("force", False))
    today = date.today().isoformat()

    with _generate_lock:
        con = db()
        try:
            # Stage 5 -- idempotency: already generated today? hand back the same report.
            if not force:
                existing = con.execute(
                    "SELECT id FROM reports WHERE substr(created_at, 1, 10) = ? ORDER BY id DESC LIMIT 1",
                    (today,),
                ).fetchone()
                if existing:
                    response.status_code = 200
                    return _link(existing["id"])

            # Stage 4 -- the whole pipeline, right here in the request: query -> render -> store.
            try:
                data = get_report_data()
            except sqlite3.OperationalError as e:
                raise HTTPException(500, f"No data to report on -- run `python seed.py` first ({e})")

            cur = con.execute(
                "INSERT INTO reports (path, created_at) VALUES ('', ?)",
                (datetime.now().isoformat(timespec="seconds"),),
            )
            report_id = cur.lastrowid
            path = os.path.join(REPORTS_DIR, f"{report_id}.pdf")
            try:
                render_pdf(data, path)
                con.execute("UPDATE reports SET path = ? WHERE id = ?", (path, report_id))
                con.commit()
            except Exception:
                con.rollback()  # don't leave a row pointing at nothing
                if os.path.exists(path):
                    os.remove(path)
                raise
            return _link(report_id)
        finally:
            con.close()


@app.get("/reports/{report_id}")
def get_report(report_id: int):
    con = db()
    try:
        row = con.execute("SELECT id, path, created_at FROM reports WHERE id = ?", (report_id,)).fetchone()
    finally:
        con.close()
    if row is None:
        raise HTTPException(404, "Report not found")
    return {**_link(row["id"]), "created_at": row["created_at"]}


@app.get("/reports/{report_id}/file")
def get_report_file(report_id: int):
    """Serve the PDF from disk -- store and link: the bytes never travel inside JSON."""
    con = db()
    try:
        row = con.execute("SELECT path FROM reports WHERE id = ?", (report_id,)).fetchone()
    finally:
        con.close()
    if row is None or not os.path.exists(row["path"]):
        raise HTTPException(404, "Report not found")
    return FileResponse(row["path"], media_type="application/pdf", filename=f"report-{report_id}.pdf")
