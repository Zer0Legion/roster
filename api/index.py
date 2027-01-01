import calendar
import datetime
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, Response, jsonify, request

from api.fto_importer import parse_fto_excel
from api.loader import SpreadsheetLoader
from api.roster_solver import solve_roster, solve_roster_detailed
from api.schema.shift import Shift
from api.schema.staff import Staff
from api.ui import render_dashboard_html, render_guide_html

app = Flask(__name__)

# --- CONSTANTS ---
HOURS_TARGET = 160
HOURS_VARIANCE = 5

# env secrets
SHEET_ID = os.environ.get("SHEET_ID", "")

_AM_CODES = {"A1", "A5", "A8", "A10"}
_PM_CODES = {"P2", "P7"}


def _dataframe_to_roster_rows(df, num_days: int) -> list[dict]:
    rows: list[dict] = []
    for _, r in df.iterrows():
        days = {str(d): str(r.get(str(d), "")).strip() for d in range(1, num_days + 1)}
        rows.append(
            {
                "name": str(r.get("Name of Staff", "")).strip(),
                "days": days,
                "total_hours": float(r.get("TotalHours", 0.0)),
            }
        )
    return rows


def _summarize_saved_roster(rows: list[dict], year: int, month: int, num_days: int) -> dict:
    am_counts, pm_counts, nd_counts = [], [], []
    for d in range(1, num_days + 1):
        key = str(d)
        am_counts.append(sum(1 for r in rows if r["days"].get(key, "").upper() in _AM_CODES))
        pm_counts.append(sum(1 for r in rows if r["days"].get(key, "").upper() in _PM_CODES))
        nd_counts.append(sum(1 for r in rows if r["days"].get(key, "").upper() == "NL12"))
    return {
        "year": year,
        "month": month,
        "num_days": num_days,
        "total_staff": len(rows),
        "am_daily_min": min(am_counts) if am_counts else 0,
        "am_daily_max": max(am_counts) if am_counts else 0,
        "pm_daily_min": min(pm_counts) if pm_counts else 0,
        "pm_daily_max": max(pm_counts) if pm_counts else 0,
        "nd_daily_min": min(nd_counts) if nd_counts else 0,
        "nd_daily_max": max(nd_counts) if nd_counts else 0,
    }


def _resolve_target_month(
    year_arg: str | None = None,
    month_arg: str | None = None,
    today: datetime.date | None = None,
) -> tuple[int, int]:
    """Resolve target (year, month) from query args, defaulting to next calendar month."""
    if year_arg is not None or month_arg is not None:
        if year_arg is None or month_arg is None:
            raise ValueError("Both 'year' and 'month' query parameters must be provided together.")
        year = int(year_arg)
        month = int(month_arg)
        if not (1 <= month <= 12):
            raise ValueError(f"Invalid month: {month}. Must be between 1 and 12.")
        return year, month

    ref = today or datetime.date.today()
    if ref.month == 12:
        return ref.year + 1, 1
    return ref.year, ref.month + 1


def _get_sheet_id() -> str:
    load_dotenv()
    api_env = Path(__file__).resolve().parent / ".env"
    if api_env.exists():
        load_dotenv(api_env)
    return os.environ.get("SHEET_ID", SHEET_ID).strip()


@app.get("/")
def dashboard():
    """Render the interactive Ward 62 Nurse Roster web UI."""
    default_year, default_month = _resolve_target_month()
    html = render_dashboard_html(
        default_year=default_year,
        default_month=default_month,
        sheet_id=_get_sheet_id(),
    )
    return Response(html, status=200, mimetype="text/html")


@app.get("/guide")
@app.get("/tutorial")
def user_guide():
    """Render the plain-English Nurse Tutorial page."""
    html = render_guide_html(sheet_id=_get_sheet_id())
    return Response(html, status=200, mimetype="text/html")


@app.get("/health")
@app.get("/api/health")
def health():
    return jsonify({"status": "ok"}), 200


@app.get("/roster")
@app.get("/api/roster")
def get_saved_roster():
    """Load an already-generated Roster_YYYY_MM tab from Google Sheets without solving."""
    try:
        year, month = _resolve_target_month(
            request.args.get("year"),
            request.args.get("month"),
        )
    except ValueError as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400

    loader = SpreadsheetLoader()
    rows = loader.load_saved_roster(year, month)
    sheet_title = f"Roster_{year}_{month:02d}"
    if rows is None:
        return (
            jsonify(
                {
                    "status": "not_found",
                    "sheet_title": sheet_title,
                    "message": f"No saved tab '{sheet_title}' found yet. Click Dry Run Preview or Generate & Save to create one.",
                }
            ),
            404,
        )

    num_days = calendar.monthrange(year, month)[1]
    return (
        jsonify(
            {
                "status": "ok",
                "sheet_title": sheet_title,
                "year": year,
                "month": month,
                "num_days": num_days,
                "roster": rows,
                "summary": _summarize_saved_roster(rows, year, month, num_days),
            }
        ),
        200,
    )


@app.post("/import-fto")
@app.post("/api/import-fto")
def import_fto_requests():
    """Upload a WorkforceOptimizer / FTO .xls or .xlsx file and populate the Requests tab."""
    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        return (
            jsonify(
                {
                    "status": "error",
                    "message": "Missing multipart file upload under form field 'file'.",
                }
            ),
            400,
        )

    dry_run = request.args.get("dry_run", "").strip().lower() in {"1", "true", "yes"}
    loader = SpreadsheetLoader()
    config = loader.load_roster_config()
    staff = loader.load_staff(default_hours_per_month=config.hours_target)
    known_names = [s.name for s in staff]

    try:
        import_result = parse_fto_excel(
            uploaded.read(),
            known_staff_names=known_names,
            filename=uploaded.filename,
        )
    except Exception as exc:
        return (
            jsonify({"status": "error", "message": f"Failed to parse FTO file: {exc}"}),
            400,
        )

    if not dry_run:
        loader.write_requests(import_result.requests_df)

    return (
        jsonify(
            {
                "status": "ok",
                "dry_run": dry_run,
                "message": (
                    "Dry run parsed FTO requests (not written to Google Sheets)."
                    if dry_run
                    else "Imported FTO requests into the 'Requests' tab."
                ),
                **import_result.to_summary_dict(),
            }
        ),
        200,
    )


@app.get("/api")
@app.get("/api/index.py")
def generate_roster():
    try:
        year, month = _resolve_target_month(
            request.args.get("year"),
            request.args.get("month"),
        )
    except ValueError as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400

    dry_run = request.args.get("dry_run", "").strip().lower() in {"1", "true", "yes"}
    include_roster = request.args.get("include_roster", "").strip().lower() in {"1", "true", "yes"}

    # 1. Load config, staff, and shift definitions
    loader = SpreadsheetLoader()
    config = loader.load_roster_config()
    staff: list[Staff] = loader.load_staff(default_hours_per_month=config.hours_target)
    shifts: list[Shift] = loader.load_shifts()

    logging.info("Loaded %d staff members", len(staff))
    logging.info("Loaded shifts: %s", [str(s) for s in shifts])
    logging.info("Loaded config: %s", config)

    # 2. Load requests data and validate staff names
    requests_df = loader.load_requests()
    staff_names = {s.name for s in staff}
    if "Name of Staff" in requests_df.columns:
        request_names = {
            name.strip()
            for name in requests_df["Name of Staff"].dropna().astype(str).tolist()
            if name.strip()
        }
        missing_staff = request_names - staff_names
        if missing_staff:
            return (
                jsonify(
                    {
                        "status": "error",
                        "message": f"Missing staff in the loaded staff list: {sorted(missing_staff)}",
                    }
                ),
                400,
            )

    # 3. Generate Roster
    result = solve_roster_detailed(
        staff,
        shifts,
        year,
        month,
        requests_df,
        config=config,
    )

    if result.dataframe is None:
        return (
            jsonify(
                {
                    "status": "error",
                    "message": "Solver failed to find a feasible solution.",
                    "applied_groups": result.applied_groups,
                    "relaxed_groups": result.relaxed_groups,
                    "skipped_groups": result.skipped_groups,
                    "failed_group": result.failed_group,
                }
            ),
            500,
        )

    # 4. Write the roster to a dedicated monthly tab unless dry_run is enabled
    sheet_title = f"Roster_{year}_{month:02d}"
    if not dry_run:
        loader.write_roster(result.dataframe, year, month)

    payload = {
        "status": "ok",
        "message": (
            f"Dry run solved roster for {year}-{month:02d} (not written to Google Sheets)."
            if dry_run
            else f"Roster for {year}-{month:02d} generated and written to '{sheet_title}'."
        ),
        "sheet_title": sheet_title,
        "dry_run": dry_run,
        "applied_groups": result.applied_groups,
        "relaxed_groups": result.relaxed_groups,
        "skipped_groups": result.skipped_groups,
        "failed_group": result.failed_group,
        "violations": result.violations,
        "summary": result.summary,
        "shifts": [str(s) for s in shifts],
    }
    if include_roster:
        num_days = calendar.monthrange(year, month)[1]
        payload["roster"] = _dataframe_to_roster_rows(result.dataframe, num_days)

    return jsonify(payload), 200
