"""Build a temporary HTML page that serves the PDF reports and a data grid.

The page is written fresh on every run, served from a local HTTP server, and
deleted when the server stops, so no stale copy is ever left behind.
"""

import csv
import html
import io
import json
import operator
import signal
import sys
import time
import webbrowser
from collections.abc import Iterable
from functools import lru_cache
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote

from sqlalchemy import (
    ColumnElement,
    Engine,
    MetaData,
    Select,
    Table,
    and_,
    event,
    func,
    inspect,
    literal_column,
    or_,
    select,
)
from sqlalchemy.exc import SQLAlchemyError

from .config import (
    COMPARISON_REPORT_PATH,
    DATABASE_PATH,
    REPORT_HTML_PATH,
    REPORT_PATH,
    STATISTICS_REPORT_PATH,
    WEB_PAGE_PATH,
    WEB_SERVER_HOST,
    WEB_SERVER_PORT,
)
from .database import TABLE_NAME, get_engine

MAX_BLOCK_ROWS = 1_000  # most rows one infinite-scroll request may ask for
QUERY_TIMEOUT_SECONDS = 30
AG_GRID_URL = "https://cdn.jsdelivr.net/npm/ag-grid-community@36.3.0/dist/ag-grid-community.min.js"
# PDF.js renders the scrollable preview; the browser's own viewer would swallow clicks.
PDFJS_URL = "https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/build/pdf.min.mjs"
PDFJS_WORKER_URL = "https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/build/pdf.worker.min.mjs"
NUMERIC_TYPES = ("INT", "REAL", "FLOA", "DOUB", "NUM", "DEC")


# --------------------------------------------------------------------------- #
# Query engine
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=None)
def _read_only_engine(database_path: Path) -> Engine:
    """One shared read-only engine per database, with a per-query time limit."""
    engine = get_engine(database_path, read_only=True)

    @event.listens_for(engine, "checkout")
    def _start_deadline(dbapi_connection, connection_record, connection_proxy) -> None:
        deadline = time.monotonic() + QUERY_TIMEOUT_SECONDS
        # Abort runaway queries: a non-zero return interrupts the statement.
        dbapi_connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 10_000)

    return engine


def _engine(database_path: str | Path | None) -> Engine:
    return _read_only_engine(Path(database_path or DATABASE_PATH).resolve())


def _table(table: str, database_path: str | Path | None) -> Table:
    """Reflect a table; unknown names are rejected, so no name reaches SQL unchecked."""
    engine = _engine(database_path)
    if table not in inspect(engine).get_table_names():
        raise ValueError(f"Unknown table: {table}")
    return Table(table, MetaData(), autoload_with=engine)


_NUMBER_OPS = {
    "equals": operator.eq, "greaterThan": operator.gt, "greaterThanOrEqual": operator.ge,
    "lessThan": operator.lt, "lessThanOrEqual": operator.le,
}
_TEXT_MATCHES = {"contains": "contains", "startsWith": "startswith", "endsWith": "endswith"}


def _condition(col: ColumnElement, model: dict) -> ColumnElement[bool]:
    """Translate one AG Grid filter condition into SQL (values are bound, never inlined)."""
    if "conditions" in model:  # combined: {operator, conditions: [...]}
        joiner = or_ if str(model.get("operator", "AND")).upper() == "OR" else and_
        return joiner(*(_condition(col, c) for c in model["conditions"]))

    kind, value = model.get("type"), model.get("filter")
    if kind == "blank":
        return or_(col.is_(None), func.trim(col) == "")
    if kind == "notBlank":
        return and_(col.is_not(None), func.trim(col) != "")

    if model.get("filterType") == "number":
        if kind in _NUMBER_OPS:
            return _NUMBER_OPS[kind](col, float(value))
        if kind == "notEqual":
            return or_(col != float(value), col.is_(None))
        if kind == "inRange":
            return and_(col > float(value), col < float(model.get("filterTo")))
        raise ValueError(f"Unsupported number filter: {kind}")

    text = str(value or "")
    if kind in _TEXT_MATCHES:  # LIKE, with % and _ in the text escaped
        return getattr(col, _TEXT_MATCHES[kind])(text, autoescape=True)
    if kind == "notContains":
        return or_(~col.contains(text, autoescape=True), col.is_(None))
    if kind == "equals":
        return func.lower(col) == func.lower(text)
    if kind == "notEqual":
        return or_(func.lower(col) != func.lower(text), col.is_(None))
    raise ValueError(f"Unsupported text filter: {kind}")


def _filtered_query(table: Table, sort_model: list[dict], filter_model: dict) -> Select:
    """SELECT every column with the grid's filters and sort. Grid column ids are column indexes."""
    columns = list(table.columns)

    def column_for(col_id) -> ColumnElement:
        index = int(col_id)
        if not 0 <= index < len(columns):
            raise ValueError(f"Unknown column: {col_id}")
        return columns[index]

    order = [
        (column_for(s["colId"]).desc() if s.get("sort") == "desc" else column_for(s["colId"]).asc()).nulls_last()
        for s in (sort_model or [])
    ]
    order.append(literal_column("rowid"))  # stable paging when sort values tie
    return (
        select(table)
        .where(*(_condition(column_for(col_id), model) for col_id, model in (filter_model or {}).items()))
        .order_by(*order)
    )


def _count(query: Select) -> Select:
    return select(func.count()).select_from(query.order_by(None).subquery())


def fetch_rows(
    table: str,
    start: int,
    end: int,
    sort_model: list[dict] | None = None,
    filter_model: dict | None = None,
    database_path: str | Path | None = None,
) -> dict:
    """Return one block of rows for the grid's infinite scroll, plus the matching row count."""
    source = _table(table, database_path)
    start = max(0, int(start))
    limit = max(0, min(int(end) - start, MAX_BLOCK_ROWS))
    query = _filtered_query(source, sort_model or [], filter_model or {})

    with _engine(database_path).connect() as connection:
        started = time.perf_counter()
        rows = connection.execute(query.limit(limit).offset(start)).all()
        matching = connection.scalar(_count(query))
        total = matching if not filter_model else connection.scalar(select(func.count()).select_from(source))
        elapsed_ms = (time.perf_counter() - started) * 1000

    return {
        "columns": [column.name for column in source.columns],
        "rows": [list(row) for row in rows],
        "matching": matching,
        "total": total,
        "elapsed_ms": round(elapsed_ms, 1),
    }


def export_csv(
    table: str,
    sort_model: list[dict] | None = None,
    filter_model: dict | None = None,
    database_path: str | Path | None = None,
) -> bytes:
    """Return every row matching the grid's sort and filters as CSV."""
    source = _table(table, database_path)
    query = _filtered_query(source, sort_model or [], filter_model or {})

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(column.name for column in source.columns)
    with _engine(database_path).connect() as connection:
        writer.writerows(connection.execute(query))
    return buffer.getvalue().encode("utf-8-sig")  # BOM so Excel reads UTF-8


def count_rows(table: str, database_path: str | Path | None = None) -> int | None:
    try:
        source = _table(table, database_path)
    except ValueError:
        return None
    with _engine(database_path).connect() as connection:
        return connection.scalar(select(func.count()).select_from(source))


def describe_schema(database_path: str | Path | None = None) -> dict[str, list[tuple[str, str]]]:
    """Return {table: [(column, type), ...]} for every table in the database."""
    inspector = inspect(_engine(database_path))
    return {
        table: [(column["name"], str(column["type"])) for column in inspector.get_columns(table)]
        for table in sorted(inspector.get_table_names())
    }


# --------------------------------------------------------------------------- #
# Page
# --------------------------------------------------------------------------- #
# Menu names for the PDF reports; any other PDF is named from its file name.
REPORT_LABELS = {
    "airbnb_listings_report": "Listing Report",
    "statistical_analysis": "Statistical Analysis",
    "data_cleaning_comparison": "Data Cleaning Comparison",
}


def _pdf_links(pdf_paths: Iterable[Path]) -> str:
    """A drop-down menu with one option per PDF report."""
    options = []
    for path in pdf_paths:
        if not path.exists():
            continue
        label = html.escape(REPORT_LABELS.get(path.stem, path.stem.replace("_", " ").title()))
        href = f"/reports/{html.escape(path.name)}"
        options.append(f'<option value="{href}">{label}</option>')
    if not options:
        return '<p class="empty">No PDF reports found.</p>'
    return ('<label class="select-wrap"><span class="visually-hidden">Report</span>'
            f'<select id="report-select" class="select">{"".join(options)}</select></label>')


def _table_buttons(schema: dict[str, list[tuple[str, str]]]) -> str:
    return "".join(
        f'<button class="tab" data-table="{html.escape(table)}">{html.escape(table)}</button>'
        for table in schema
    ) or '<p class="empty">No tables found.</p>'


def _schema_json(schema: dict[str, list[tuple[str, str]]]) -> str:
    """Column names and whether each is numeric, safe to embed in <script>."""
    payload = {
        table: [
            {"name": name, "numeric": any(t in kind.upper() for t in NUMERIC_TYPES)}
            for name, kind in columns
        ]
        for table, columns in schema.items()
    }
    return json.dumps(payload).replace("</", "<\\/")


def _chart_page_link(chart_page_path: Path | None) -> str:
    """A button that opens the interactive Plotly chart report in a new tab."""
    if chart_page_path is None or not chart_page_path.exists():
        return ""
    href = f"/reports/{html.escape(chart_page_path.name)}"
    return (f'<a class="btn btn-secondary" href="{href}" target="_blank" rel="noopener" '
            f'title="Open the interactive charts in a new tab">Interactive charts ↗</a>')


def build_html(
    pdf_paths: Iterable[Path],
    schema: dict[str, list[tuple[str, str]]],
    row_count: int | None = None,
    chart_page_path: Path | None = None,
) -> str:
    """Return the complete HTML document."""
    pdf_paths = [p for p in pdf_paths if p.exists()]
    return _PAGE_TEMPLATE.format(
        chart_page_link=_chart_page_link(chart_page_path),
        generated=html.escape(time.strftime("%b %d, %Y · %H:%M")),
        pdf_count=len(pdf_paths),
        table_count=len(schema),
        pdf_links=_pdf_links(pdf_paths),
        table_buttons=_table_buttons(schema),
        schema_json=_schema_json(schema),
        default_table=json.dumps(TABLE_NAME),
        ag_grid_url=AG_GRID_URL,
        pdfjs_url=json.dumps(PDFJS_URL),
        pdfjs_worker_url=json.dumps(PDFJS_WORKER_URL),
        row_count=f"{row_count:,}" if row_count is not None else "—",
    )


def create_html_page(
    page_path: str | Path | None = None,
    pdf_paths: Iterable[Path] = (REPORT_PATH, STATISTICS_REPORT_PATH, COMPARISON_REPORT_PATH),
    database_path: str | Path | None = None,
    chart_page_path: str | Path | None = REPORT_HTML_PATH,
) -> Path:
    """Write a fresh HTML page, replacing any previous one."""
    page_path = Path(page_path or WEB_PAGE_PATH)
    destroy_html_page(page_path)
    page_path.parent.mkdir(parents=True, exist_ok=True)
    page_path.write_text(
        build_html(
            pdf_paths,
            describe_schema(database_path),
            count_rows(TABLE_NAME, database_path),
            Path(chart_page_path) if chart_page_path else None,
        ),
        encoding="utf-8",
    )
    return page_path


def destroy_html_page(page_path: str | Path | None = None) -> None:
    """Delete the generated HTML page if it exists."""
    Path(page_path or WEB_PAGE_PATH).unlink(missing_ok=True)


# --------------------------------------------------------------------------- #
# Server
# --------------------------------------------------------------------------- #
def _make_handler(
    page_path: Path,
    pdf_paths: dict[str, Path],
    database_path: Path,
    chart_pages: dict[str, Path] | None = None,
):
    chart_pages = chart_pages or {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # keep the console quiet
            pass

        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status: int, payload: dict) -> None:
            self._send(status, "application/json", json.dumps(payload, default=str).encode())

        def do_GET(self) -> None:
            path, _, query = self.path.partition("?")
            params = {k: v[-1] for k, v in parse_qs(query).items()}
            if path.startswith("/api/rows/") or path.startswith("/api/csv/"):
                kind, table = path[len("/api/"):].split("/", 1)
                table = unquote(table)
                try:
                    sort_model = json.loads(params.get("sort") or "[]")
                    filter_model = json.loads(params.get("filter") or "{}")
                    if kind == "rows":
                        payload = fetch_rows(
                            table, params.get("start", 0), params.get("end", 100),
                            sort_model, filter_model, database_path,
                        )
                        self._send_json(HTTPStatus.OK, payload)
                    else:
                        body = export_csv(table, sort_model, filter_model, database_path)
                        self.send_response(HTTPStatus.OK)
                        self.send_header("Content-Type", "text/csv; charset=utf-8")
                        self.send_header("Content-Disposition", f'attachment; filename="{table}.csv"')
                        self.send_header("Content-Length", str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)
                except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            elif path == "/favicon.ico":  # the page carries its own icon; stop the 404
                self.send_response(HTTPStatus.NO_CONTENT)
                self.end_headers()
            elif path in ("/", "/index.html") and page_path.exists():
                self._send(HTTPStatus.OK, "text/html; charset=utf-8", page_path.read_bytes())
            elif path.startswith("/reports/") and path[len("/reports/"):] in pdf_paths:
                pdf = pdf_paths[path[len("/reports/"):]]
                self._send(HTTPStatus.OK, "application/pdf", pdf.read_bytes())
            elif path.startswith("/reports/") and path[len("/reports/"):] in chart_pages:
                chart_page = chart_pages[path[len("/reports/"):]]
                self._send(HTTPStatus.OK, "text/html; charset=utf-8", chart_page.read_bytes())
            else:
                self._send(HTTPStatus.NOT_FOUND, "text/plain", b"Not found")

    return Handler


class _QuietServer(ThreadingHTTPServer):
    """Skip tracebacks for clients that disconnect mid-response.

    Browsers do this routinely (PDF viewers cancel downloads, closing a modal
    aborts its request); it is not a server error.
    """

    daemon_threads = True  # don't let a slow request block Ctrl+C

    def handle_error(self, request, client_address) -> None:
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


def _bind_server(handler, host: str, port: int) -> ThreadingHTTPServer:
    try:
        return _QuietServer((host, port), handler)
    except OSError:
        return _QuietServer((host, 0), handler)  # port busy: pick a free one


def serve_html_page(
    page_path: str | Path | None = None,
    pdf_paths: Iterable[Path] = (REPORT_PATH, STATISTICS_REPORT_PATH, COMPARISON_REPORT_PATH),
    database_path: str | Path | None = None,
    host: str = WEB_SERVER_HOST,
    port: int = WEB_SERVER_PORT,
    open_browser: bool = True,
    chart_page_path: str | Path | None = REPORT_HTML_PATH,
) -> None:
    """Create the page, serve it until Ctrl+C, then destroy it."""
    pdf_paths = tuple(Path(p) for p in pdf_paths)
    database_path = Path(database_path or DATABASE_PATH)
    chart_page = Path(chart_page_path) if chart_page_path else None
    page_path = create_html_page(page_path, pdf_paths, database_path, chart_page)

    handler = _make_handler(
        page_path,
        {p.name: p for p in pdf_paths if p.exists()},
        database_path,
        {chart_page.name: chart_page} if chart_page and chart_page.exists() else {},
    )
    server = _bind_server(handler, host, port)
    url = f"http://{host}:{server.server_address[1]}/"

    def _stop(signum, frame):
        raise KeyboardInterrupt

    previous_sigterm = signal.signal(signal.SIGTERM, _stop)  # `kill` cleans up too
    try:
        print(f"Serving report page at {url} (press Ctrl+C to stop)", flush=True)
        if open_browser:
            webbrowser.open(url)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        signal.signal(signal.SIGTERM, previous_sigterm)
        server.server_close()
        destroy_html_page(page_path)
        print(f"Report page removed: {page_path}", flush=True)


_PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Airbnb Listings Reports</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%23635bff'/%3E%3Cpath d='M8 23V14M14 23V9M20 23v-6M26 23V12' stroke='white' stroke-width='3' stroke-linecap='round'/%3E%3C/svg%3E">
<style>
  :root {{
    --bg:#f6f9fc; --panel:#fff; --navy:#0a2540; --slate:#425466; --muted:#6b7c93; --line:#e3e8ee;
    --accent:#635bff; --accent-dark:#4b44d6; --accent-soft:#eeedff; --danger:#df1b41;
    --radius:14px; --gap:clamp(10px, 1.2vw, 18px); --gutter:14px; --split:40;
    --shadow:0 13px 27px -5px rgba(50,50,93,.18), 0 8px 16px -8px rgba(0,0,0,.2);
    --shadow-lg:0 30px 60px -12px rgba(50,50,93,.22), 0 18px 36px -18px rgba(0,0,0,.25);
    --font:-apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",Inter,Roboto,"Helvetica Neue",sans-serif;
  }}
  * {{ box-sizing:border-box; }}
  /* The page itself never scrolls: panels scroll inside. */
  html, body {{ height:100%; overflow:hidden; }}
  body {{ margin:0; display:flex; flex-direction:column; font:14px/1.45 var(--font); background:var(--bg); color:var(--slate); -webkit-font-smoothing:antialiased; }}
  button {{ font:inherit; }}
  :focus-visible {{ outline:2px solid var(--accent); outline-offset:2px; }}
  [hidden] {{ display:none !important; }}

  /* Slim top bar on a slowly drifting gradient. */
  header {{ position:relative; flex:none; height:56px; padding:0 var(--gap); display:flex; align-items:center; justify-content:space-between; gap:16px; color:#fff; isolation:isolate; overflow:hidden; }}
  header::before {{
    content:""; position:absolute; inset:0; z-index:-1;
    background:
      radial-gradient(at 12% 30%, #7a73ff 0, transparent 55%),
      radial-gradient(at 78% 12%, #00d4ff 0, transparent 50%),
      radial-gradient(at 62% 85%, #ff5996 0, transparent 50%),
      radial-gradient(at 95% 70%, #ffb84d 0, transparent 45%),
      #635bff;
    background-size:180% 180%;
    animation:drift 18s ease-in-out infinite alternate;
  }}
  @keyframes drift {{ from {{ background-position:0% 0%; }} to {{ background-position:100% 100%; }} }}
  @media (prefers-reduced-motion: reduce) {{ header::before {{ animation:none; }} }}
  .brand {{ display:flex; align-items:baseline; gap:12px; min-width:0; white-space:nowrap; }}
  header h1 {{ margin:0; font-size:19px; font-weight:700; letter-spacing:-.01em; }}
  .generated {{ font-size:12px; color:rgba(255,255,255,.85); overflow:hidden; text-overflow:ellipsis; }}
  .stats {{ display:flex; gap:6px; flex:none; }}
  .stat {{ padding:4px 12px; border-radius:999px; background:rgba(255,255,255,.18); border:1px solid rgba(255,255,255,.26); font-size:12px; white-space:nowrap; }}
  .stat b {{ font-weight:700; font-variant-numeric:tabular-nums; margin-right:3px; }}

  /* Two panels with a draggable divider between them. */
  main {{ flex:1; min-height:0; padding:var(--gap); display:grid; grid-template-columns:calc((100% - var(--gutter)) * var(--split) / 100) var(--gutter) minmax(0, 1fr); }}
  section {{ min-width:0; min-height:0; display:flex; flex-direction:column; background:var(--panel); border-radius:var(--radius); padding:12px 14px 14px; box-shadow:var(--shadow-lg); }}
  .gutter {{ position:relative; cursor:col-resize; touch-action:none; display:grid; place-items:center; }}
  .gutter::before {{ content:""; width:4px; height:48px; border-radius:2px; background:#c9d1db; transition:background .15s, height .15s; }}
  .gutter:hover::before, .gutter:focus-visible::before, body.dragging .gutter::before {{ background:var(--accent); height:72px; }}
  body.dragging {{ cursor:col-resize; user-select:none; }}
  body.dragging section {{ pointer-events:none; }}

  /* One toolbar row per panel. */
  .toolbar {{ flex:none; display:flex; align-items:center; gap:8px; margin-bottom:10px; min-width:0; }}
  .toolbar .spacer {{ flex:1; }}
  .panel-title {{ font-size:15px; font-weight:650; color:var(--navy); white-space:nowrap; }}
  .tabs {{ display:inline-flex; gap:2px; padding:3px; min-width:0; overflow-x:auto; scrollbar-width:none; background:#f0f3f7; border-radius:999px; }}
  .tab {{ flex:none; border:0; background:transparent; color:var(--slate); border-radius:999px; padding:5px 12px; cursor:pointer; font-size:13px; font-weight:500; white-space:nowrap; transition:background .15s, color .15s, box-shadow .15s; }}
  .tab:hover {{ color:var(--navy); }}
  .tab.active {{ background:#fff; color:var(--accent); font-weight:600; box-shadow:0 2px 5px -1px rgba(50,50,93,.18), 0 1px 3px -1px rgba(0,0,0,.2); }}
  .select-wrap {{ position:relative; display:inline-flex; min-width:0; }}
  .select-wrap::after {{ content:""; position:absolute; right:13px; top:50%; width:6px; height:6px; margin-top:-5px;
    border-right:2px solid var(--slate); border-bottom:2px solid var(--slate); transform:rotate(45deg); pointer-events:none; }}
  .select {{ appearance:none; -webkit-appearance:none; min-width:0; max-width:100%; border:0; border-radius:999px;
    background:#f0f3f7; color:var(--navy); font:inherit; font-size:13px; font-weight:600; padding:7px 34px 7px 14px;
    cursor:pointer; text-overflow:ellipsis; transition:box-shadow .15s, background .15s; }}
  .select:hover {{ background:#e8ecf2; }}
  .select:focus-visible {{ outline:none; box-shadow:0 0 0 3px var(--accent-soft), inset 0 0 0 1px var(--accent); }}
  .visually-hidden {{ position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0 0 0 0); white-space:nowrap; }}
  .empty {{ margin:0; padding:4px 10px; color:var(--muted); font-size:13px; }}

  .btn {{ flex:none; display:inline-flex; align-items:center; gap:5px; border:0; border-radius:999px; padding:6px 12px; font-size:13px; font-weight:600; white-space:nowrap; cursor:pointer; text-decoration:none; transition:background .15s, box-shadow .15s, color .15s, opacity .15s; }}
  .btn-primary {{ background:var(--accent); color:#fff; box-shadow:0 4px 10px -3px rgba(99,91,255,.5); }}
  .btn-primary:hover:not(:disabled) {{ background:var(--accent-dark); }}
  .btn-secondary {{ background:#fff; color:var(--navy); box-shadow:inset 0 0 0 1px var(--line); }}
  .btn-secondary:hover:not(:disabled) {{ box-shadow:inset 0 0 0 1px #c1c9d2; color:var(--accent); }}
  .btn:disabled {{ opacity:.45; cursor:default; }}
  .status {{ color:var(--muted); font-size:12.5px; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
  .status.error {{ color:var(--danger); }}

  .preview {{ position:relative; flex:1; min-height:0; overflow:auto; background:linear-gradient(180deg, #f6f9fc, #eef2f7); border:1px solid var(--line); border-radius:10px; padding:12px; cursor:zoom-in; }}
  .preview canvas {{ display:block; width:100%; height:auto; margin:0 auto 12px; background:#fff; border-radius:4px; box-shadow:var(--shadow); }}
  .preview canvas:last-of-type {{ margin-bottom:0; }}
  .preview .msg {{ color:var(--muted); padding:28px; text-align:center; }}
  .hint {{ position:sticky; float:right; top:0; margin-bottom:-32px; padding:5px 12px; border-radius:999px; background:var(--navy); color:#fff; font-size:12px; font-weight:600; opacity:0; transform:translateY(-4px); transition:opacity .15s, transform .15s; pointer-events:none; z-index:1; }}
  .preview:hover .hint, .preview:focus-visible .hint {{ opacity:1; transform:none; }}

  #grid {{ flex:1; min-height:0; width:100%; }}
  #grid .ag-row {{ cursor:zoom-in; }}

  /* Narrow screens: one panel at a time, picked from the top bar. */
  .view-switch {{ display:none; gap:2px; padding:3px; border-radius:999px; background:rgba(255,255,255,.2); }}
  .view-switch button {{ border:0; background:transparent; color:#fff; border-radius:999px; padding:5px 14px; font-size:13px; font-weight:600; cursor:pointer; }}
  .view-switch button[aria-pressed="true"] {{ background:#fff; color:var(--navy); }}
  @media (max-width: 1000px) {{
    .view-switch {{ display:inline-flex; }}
    .stats, .generated {{ display:none; }}
    main {{ grid-template-columns:minmax(0, 1fr); }}
    .gutter {{ display:none; }}
    body[data-view="reports"] #db-panel, body[data-view="database"] #reports-panel {{ display:none; }}
  }}
  @media (max-width: 520px) {{
    .btn .label {{ display:none; }}
    .toolbar .status {{ display:none; }}
  }}

  dialog.modal {{ width:98vw; height:96vh; max-width:none; max-height:none; padding:0; border:0; border-radius:16px; overflow:hidden; box-shadow:var(--shadow-lg); }}
  dialog.modal::backdrop {{ background:rgba(10,37,64,.55); backdrop-filter:blur(4px); }}
  dialog.modal[open] {{ display:flex; flex-direction:column; animation:pop .18s ease-out; }}
  #modal-grid {{ flex:1; min-height:0; width:100%; padding:12px 16px 16px; }}
  @keyframes pop {{ from {{ opacity:0; transform:scale(.98) translateY(8px); }} }}
  .modal-bar {{ flex:none; display:flex; align-items:center; justify-content:space-between; gap:10px; padding:10px 16px; border-bottom:1px solid var(--line); }}
  .modal-bar strong {{ font-size:15px; color:var(--navy); }}
  .modal-bar .actions {{ display:flex; flex-wrap:wrap; align-items:center; justify-content:flex-end; gap:8px 10px; }}
  #modal-viewer {{ flex:1; min-height:0; width:100%; border:0; }}
  .link {{ color:var(--accent); font-weight:600; font-size:13px; text-decoration:none; white-space:nowrap; }}
  .link:hover {{ color:var(--navy); }}
</style>
</head>
<body data-view="reports">
<header>
  <div class="brand">
    <h1>Airbnb Listings</h1>
    <span class="generated">Generated {generated}</span>
  </div>
  <div class="stats">
    <span class="stat"><b>{pdf_count}</b>reports</span>
    <span class="stat"><b>{table_count}</b>tables</span>
    <span class="stat"><b>{row_count}</b>listings</span>
  </div>
  <div class="view-switch" role="group" aria-label="Panel">
    <button type="button" data-view="reports" aria-pressed="true">Reports</button>
    <button type="button" data-view="database" aria-pressed="false">Database</button>
  </div>
</header>
<main id="split">
  <section id="reports-panel" aria-label="Reports">
    <div class="toolbar">
      {pdf_links}
      <span class="spacer"></span>
      {chart_page_link}
      <a class="btn btn-secondary" id="open-pdf" href="#" target="_blank" rel="noopener" title="Open in new tab" hidden>↗<span class="label"> Open</span></a>
      <button type="button" class="btn btn-secondary" id="expand-pdf" title="Expand (or click the page)">⤢<span class="label"> Expand</span></button>
    </div>
    <div class="preview" id="viewer" role="button" tabindex="0" aria-label="PDF preview; click to open full screen"></div>
  </section>

  <div class="gutter" id="gutter" role="separator" aria-orientation="vertical" aria-controls="reports-panel db-panel"
       aria-label="Resize panels (drag, arrow keys, or double-click to cycle)" tabindex="0" title="Drag to resize · double-click to cycle 50/50 · 70/30 · 30/70"></div>

  <section id="db-panel" aria-label="Database">
    <div class="toolbar">
      <div class="tabs" id="tables">{table_buttons}</div>
      <span id="status" class="status">Loading…</span>
      <span class="spacer"></span>
      <button id="csv" class="btn btn-primary" title="Download all matching rows as CSV" disabled>↓<span class="label"> CSV</span></button>
      <button id="reset" class="btn btn-secondary" title="Clear filters" disabled>✕<span class="label"> Clear</span></button>
      <button type="button" class="btn btn-secondary" id="expand-grid" title="Expand (or click a row)">⤢<span class="label"> Expand</span></button>
    </div>
    <div id="grid"></div>
  </section>
</main>

<dialog id="pdf-modal" class="modal" aria-labelledby="modal-title">
  <div class="modal-bar">
    <strong id="modal-title"></strong>
    <div class="actions">
      <a class="link" id="modal-open" href="#" target="_blank" rel="noopener">Open in new tab <span class="arrow">→</span></a>
      <button type="button" class="btn btn-secondary" id="modal-close">Close</button>
    </div>
  </div>
  <iframe id="modal-viewer" title="PDF report, full screen"></iframe>
</dialog>

<dialog id="grid-modal" class="modal" aria-labelledby="grid-modal-title">
  <div class="modal-bar">
    <strong id="grid-modal-title"></strong>
    <div class="actions">
      <span id="modal-status" class="status"></span>
      <button type="button" class="btn btn-primary" id="modal-csv">Download CSV</button>
      <button type="button" class="btn btn-secondary" id="modal-reset">Clear filters</button>
      <button type="button" class="btn btn-secondary" id="grid-modal-close">Close</button>
    </div>
  </div>
  <div id="modal-grid"></div>
</dialog>

<script src="{ag_grid_url}"></script>
<script>
const viewer = document.getElementById("viewer");
const reportSelect = document.getElementById("report-select");
const selectedReport = () => reportSelect && reportSelect.selectedOptions[0];
const pdfjsReady = import({pdfjs_url}).then(lib => {{
  lib.GlobalWorkerOptions.workerSrc = {pdfjs_worker_url};
  return lib;
}});
let renderToken = 0;

async function renderPreview(src) {{
  const token = ++renderToken;
  viewer.innerHTML = '<span class="hint">Click to zoom</span><p class="msg">Loading…</p>';
  viewer.scrollTop = 0;
  try {{
    const lib = await pdfjsReady;
    const pdf = await lib.getDocument(src).promise;
    if (token !== renderToken) return;
    viewer.querySelector(".msg").remove();
    const width = viewer.clientWidth - 20, ratio = window.devicePixelRatio || 1;
    for (let n = 1; n <= pdf.numPages; n++) {{
      const page = await pdf.getPage(n);
      if (token !== renderToken) return;  // another report was picked meanwhile
      const base = page.getViewport({{ scale: 1 }});
      const viewport = page.getViewport({{ scale: (width / base.width) * ratio }});
      const canvas = document.createElement("canvas");
      canvas.width = viewport.width;
      canvas.height = viewport.height;
      canvas.setAttribute("aria-label", `Page ${{n}}`);
      viewer.appendChild(canvas);
      await page.render({{ canvasContext: canvas.getContext("2d"), viewport }}).promise;
    }}
  }} catch (error) {{
    if (token === renderToken) viewer.innerHTML = `<p class="msg">Could not render preview (${{error.message}}). Click to open it instead.</p>`;
  }}
}}

const openLink = document.getElementById("open-pdf");
function showSelectedReport() {{
  openLink.href = reportSelect.value;
  openLink.hidden = false;
  renderPreview(reportSelect.value);
}}
if (reportSelect) {{
  reportSelect.addEventListener("change", showSelectedReport);
  showSelectedReport();
}}
else viewer.innerHTML = '<p class="msg">No PDF reports found.</p>';

// Pages are drawn at the panel's width: redraw sharp after a resize.
let lastWidth = viewer.clientWidth, resizeTimer;
new ResizeObserver(() => {{
  if (!viewer.clientWidth) return;  // hidden (narrow-screen database view): nothing to draw
  if (Math.abs(viewer.clientWidth - lastWidth) < 40) return;
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {{
    lastWidth = viewer.clientWidth;
    const active = selectedReport();
    if (active) {{
      const fraction = viewer.scrollTop / Math.max(1, viewer.scrollHeight);
      renderPreview(active.value).then(() => {{ viewer.scrollTop = fraction * viewer.scrollHeight; }});
    }}
  }}, 250);
}}).observe(viewer);

const modal = document.getElementById("pdf-modal");
const modalViewer = document.getElementById("modal-viewer");
function openModal() {{
  const active = selectedReport();
  if (!active) return;
  document.getElementById("modal-title").textContent = active.textContent;
  modalViewer.src = active.value + "#view=FitH";  // open zoomed to page width
  document.getElementById("modal-open").href = active.value;
  modal.showModal();
}}
viewer.addEventListener("click", openModal);
document.getElementById("expand-pdf").addEventListener("click", openModal);
viewer.addEventListener("keydown", e => {{ if (e.key === "Enter" || e.key === " ") {{ e.preventDefault(); openModal(); }} }});
document.getElementById("modal-close").addEventListener("click", () => modal.close());
modal.addEventListener("click", e => {{ if (e.target === modal) modal.close(); }});  // backdrop click
modal.addEventListener("close", () => {{ modalViewer.src = "about:blank"; }});

const SCHEMA = {schema_json};
const tableTabs = [...document.querySelectorAll(".tab[data-table]")];
const csvButton = document.getElementById("csv");
const resetButton = document.getElementById("reset");
let currentTable = null;

const gridTheme = agGrid.themeQuartz.withParams({{
  accentColor: "#635bff",
  foregroundColor: "#0a2540",
  textColor: "#425466",
  borderColor: "#e3e8ee",
  headerBackgroundColor: "#f6f9fc",
  headerTextColor: "#0a2540",
  headerFontWeight: 600,
  oddRowBackgroundColor: "#fbfcfe",
  rowHoverColor: "#eeedff",
  selectedRowBackgroundColor: "#e6e4ff",
  fontFamily: getComputedStyle(document.body).fontFamily,
  fontSize: 13,
  borderRadius: 8,
  wrapperBorderRadius: 10,
  spacing: 7,
}});

function setStatus(el, text, isError = false) {{
  el.textContent = text;
  el.classList.toggle("error", isError);
}}

function queryString(api, extra = {{}}) {{
  const sort = api.getColumnState().filter(c => c.sort).sort((a, b) => a.sortIndex - b.sortIndex)
    .map(c => ({{ colId: c.colId, sort: c.sort }}));
  return new URLSearchParams({{ sort: JSON.stringify(sort), filter: JSON.stringify(api.getFilterModel()), ...extra }});
}}

function columnDefs(table) {{
  return (SCHEMA[table] || []).map((col, i) => ({{
    headerName: col.name,
    field: String(i),
    filter: col.numeric ? "agNumberColumnFilter" : "agTextColumnFilter",
    filterParams: {{ buttons: ["reset"], maxNumConditions: 2 }},
    cellStyle: col.numeric ? {{ textAlign: "right", fontVariantNumeric: "tabular-nums" }} : null,
  }}));
}}

// Infinite scroll: the server sorts, filters and pages; the grid asks for blocks as you scroll.
function makeDatasource(table, statusEl, onLoaded = () => {{}}) {{
  return {{
    getRows: async params => {{
      const q = new URLSearchParams({{
        start: params.startRow, end: params.endRow,
        sort: JSON.stringify(params.sortModel), filter: JSON.stringify(params.filterModel),
      }});
      try {{
        const response = await fetch(`/api/rows/${{encodeURIComponent(table)}}?${{q}}`);
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || response.statusText);
        params.successCallback(data.rows.map(row => ({{ ...row }})), data.matching);
        onLoaded();
        const count = data.matching === data.total ? `${{data.total.toLocaleString()}} rows`
          : `${{data.matching.toLocaleString()}} of ${{data.total.toLocaleString()}} rows`;
        setStatus(statusEl, `${{count}} · block in ${{data.elapsed_ms}} ms`);
      }} catch (error) {{
        params.failCallback();
        setStatus(statusEl, error.message, true);
      }}
    }},
  }};
}}

function makeGrid(el, statusEl, extra) {{
  return agGrid.createGrid(el, {{
    theme: gridTheme,
    rowModelType: "infinite",
    cacheBlockSize: 200,
    maxBlocksInCache: 50,
    blockLoadDebounceMillis: 80,
    columnDefs: [],
    defaultColDef: {{ sortable: true, resizable: true, minWidth: 110, tooltipValueGetter: p => p.valueFormatted ?? p.value }},
    enableCellTextSelection: true,
    ...extra,
  }});
}}

const statusEl = document.getElementById("status");
const grid = makeGrid(document.getElementById("grid"), statusEl, {{
  defaultColDef: {{ sortable: true, resizable: true, filter: true, minWidth: 110 }},
  onRowClicked: e => openGridModal(e.rowIndex),
}});

function loadTable(name) {{
  if (name === currentTable) return;
  currentTable = name;
  tableTabs.forEach(t => t.classList.toggle("active", t.dataset.table === name));
  setStatus(statusEl, `Loading ${{name}}…`);
  grid.setGridOption("columnDefs", columnDefs(name));
  grid.setGridOption("datasource", makeDatasource(name, statusEl));
  csvButton.disabled = resetButton.disabled = false;
}}

function downloadCsv(api) {{
  const a = document.createElement("a");
  a.href = `/api/csv/${{encodeURIComponent(currentTable)}}?${{queryString(api)}}`;
  a.download = `${{currentTable}}.csv`;
  a.click();
}}

// Full-screen grid: created on first open; sort and filters carry over both ways.
const gridModal = document.getElementById("grid-modal");
const modalStatus = document.getElementById("modal-status");
let modalGrid = null, modalTable = null, pendingRow = null;

function copyState(from, to) {{
  to.applyColumnState({{ state: from.getColumnState(), applyOrder: true }});
  to.setFilterModel(from.getFilterModel());
}}

function openGridModal(rowIndex = null) {{
  if (!currentTable) return;
  document.getElementById("grid-modal-title").textContent = currentTable;
  gridModal.showModal();
  if (!modalGrid) {{
    modalGrid = makeGrid(document.getElementById("modal-grid"), modalStatus, {{
      defaultColDef: {{ sortable: true, resizable: true, filter: true, floatingFilter: true, minWidth: 120 }},
    }});
  }}
  if (modalTable !== currentTable) {{
    modalTable = currentTable;
    modalGrid.setGridOption("columnDefs", columnDefs(currentTable));
    modalGrid.setGridOption("datasource", makeDatasource(currentTable, modalStatus, () => {{
      if (pendingRow == null) return;
      const row = pendingRow;
      pendingRow = null;
      setTimeout(() => modalGrid.ensureIndexVisible(row, "top"), 0);  // open at the clicked row
    }}));
  }}
  pendingRow = rowIndex;
  copyState(grid, modalGrid);
  modalGrid.ensureIndexVisible(0, "top");
  modalGrid.purgeInfiniteCache();
}}

gridModal.addEventListener("close", () => {{ if (modalGrid) copyState(modalGrid, grid); }});
gridModal.addEventListener("click", e => {{ if (e.target === gridModal) gridModal.close(); }});
document.getElementById("grid-modal-close").addEventListener("click", () => gridModal.close());
document.getElementById("expand-grid").addEventListener("click", () => openGridModal());
document.getElementById("modal-csv").addEventListener("click", () => downloadCsv(modalGrid));
document.getElementById("modal-reset").addEventListener("click", () => modalGrid.setFilterModel(null));
csvButton.addEventListener("click", () => downloadCsv(grid));
resetButton.addEventListener("click", () => grid.setFilterModel(null));
tableTabs.forEach(tab => tab.addEventListener("click", () => loadTable(tab.dataset.table)));

document.getElementById("tables").hidden = tableTabs.length < 2;  // no picker for a single table
const firstTable = tableTabs.find(t => t.dataset.table === {default_table}) || tableTabs[0];
if (firstTable) loadTable(firstTable.dataset.table);
else setStatus(statusEl, "No tables found.", true);

// Split view: drag the divider, use arrow keys, or double-click to cycle presets.
const split = document.getElementById("split");
const gutter = document.getElementById("gutter");
const PRESETS = [50, 70, 30, 40];
const MIN_SPLIT = 20, MAX_SPLIT = 80;
function setSplit(value, save = true) {{
  const v = Math.round(Math.max(MIN_SPLIT, Math.min(MAX_SPLIT, value)) * 10) / 10;
  split.style.setProperty("--split", v);
  gutter.setAttribute("aria-valuenow", Math.round(v));
  if (save) localStorage.setItem("report-split", v);
}}
setSplit(parseFloat(localStorage.getItem("report-split")) || 40, false);

gutter.addEventListener("pointerdown", e => {{
  gutter.setPointerCapture(e.pointerId);
  document.body.classList.add("dragging");
}});
gutter.addEventListener("pointermove", e => {{
  if (!gutter.hasPointerCapture(e.pointerId)) return;
  const box = split.getBoundingClientRect(), pad = parseFloat(getComputedStyle(split).paddingLeft);
  const usable = box.width - 2 * pad - gutter.offsetWidth;
  setSplit(((e.clientX - box.left - pad - gutter.offsetWidth / 2) / usable) * 100);
}});
const endDrag = () => document.body.classList.remove("dragging");
gutter.addEventListener("pointerup", endDrag);
gutter.addEventListener("pointercancel", endDrag);
gutter.addEventListener("dblclick", () => {{
  const current = parseFloat(split.style.getPropertyValue("--split")) || 40;
  const i = PRESETS.findIndex(p => Math.abs(p - current) < 1);
  setSplit(PRESETS[(i + 1) % PRESETS.length]);
}});
gutter.addEventListener("keydown", e => {{
  const current = parseFloat(split.style.getPropertyValue("--split")) || 40;
  if (e.key === "ArrowLeft" || e.key === "ArrowRight") {{
    e.preventDefault();
    setSplit(current + (e.key === "ArrowLeft" ? -5 : 5));
  }}
}});

// Narrow screens: one panel at a time.
const viewButtons = [...document.querySelectorAll(".view-switch button")];
viewButtons.forEach(b => b.addEventListener("click", () => {{
  document.body.dataset.view = b.dataset.view;
  viewButtons.forEach(x => x.setAttribute("aria-pressed", x === b));
}}));
</script>
</body>
</html>
"""


if __name__ == "__main__":
    serve_html_page()
