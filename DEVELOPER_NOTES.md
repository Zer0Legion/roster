# Developer & Operations Notes

Technical reference for maintaining, testing, and deploying the Ward 62 Nurse Roster backend. For the nurse-facing user guide, see [README.md](README.md).

---

## Architecture Overview
- **Runtime**: Python Flask app on Vercel (`framework: "python"`, Fluid Compute, 300s default timeout).
- **Live URL**: `https://roster-three-blush.vercel.app` (protected by Vercel SSO; auto-deploys from `main`).
- **Cron**: `0 0 1 * *` → `GET /api` (defined in `vercel.json`).
- **Environment Variables**: `SHEET_ID` and `GOOGLE_CREDS` (Google service account JSON) configured in Vercel Production env vars and locally in `api/.env`.

```text
api/
  index.py          # Flask endpoints: / (UI), /health, /api, /api/roster, POST /api/import-fto
  ui.py             # Self-contained HTML/CSS/JS dashboard rendered at GET /
  loader.py         # Google Sheets I/O (gspread) + typed RosterConfig parser
  roster_solver.py  # 13-layer priority-ordered CP-SAT incremental solver (2-phase hinted + lexicographic slack lock)
  fto_importer.py   # WorkforceOptimizer .xls/.xlsx parser + CLI
  schema/
    shift.py        # Shift model, ShiftKind (NIGHT/RECOVERY/REGULAR), ShiftPeriod
    staff.py        # Staff model, StaffRank (RN/EN/SSN+/HCA/BCA), bool & hours parsing
tests/
  test_solve_roster.py     # Core solver regression tests
  test_ward_constraints.py # Real 42-staff ward constraints, soft degradation, and Flask route tests
  test_fto_importer.py     # FTO parser, upload endpoint, and real Nov 2026 end-to-end tests
```

---

## API Endpoints

| Method & Path | Description |
|---|---|
| `GET /` | Serves the interactive Ward 62 Nurse Roster Planner web UI (auto-loads saved roster, zero mutations). |
| `GET /health` | Lightweight health check (`{"status": "ok"}`). |
| `GET /api/roster?year=YYYY&month=MM` | Reads an already-saved `Roster_YYYY_MM` worksheet and returns rows + daily AM/PM/ND summary. |
| `GET /api?year=YYYY&month=MM&dry_run=1&include_roster=1` | Runs the 13-layer CP-SAT solver. Omit `year`/`month` for next calendar month; omit `dry_run=1` to write `Roster_YYYY_MM` to Google Sheets. |
| `POST /api/import-fto?dry_run=1` | Multipart upload (`file`) of a WorkforceOptimizer `.xls`/`.xlsx` export. Omit `dry_run=1` to write normalized rows to the `Requests` tab. |

---

## CLI & Verification Commands

### Protected Vercel Endpoints (`vc curl`)
```powershell
vc curl https://roster-three-blush.vercel.app/health
vc curl "https://roster-three-blush.vercel.app/api?year=2027&month=1&dry_run=1"
vc curl "https://roster-three-blush.vercel.app/api?year=2027&month=1"
vc curl "https://roster-three-blush.vercel.app/api/import-fto?dry_run=1" -X POST -F "file=@Staff_Request (2 - 29 Nov).xls"
```

### Local FTO Importer CLI
```powershell
.\myenv\Scripts\python.exe -m api.fto_importer "Staff_Request (2 - 29 Nov).xls"
.\myenv\Scripts\python.exe -m api.fto_importer "Staff_Request (2 - 29 Nov).xls" --write
```

### Run Unit & Integration Tests
```powershell
.\myenv\Scripts\python.exe -m unittest discover -s tests -v
```

---

## Configurable `Config` Sheet Columns
In addition to `Hours target` and `Hours variance`, `parse_config()` in `api/loader.py` supports optional override columns in the `Config` worksheet:
- `Minimum AM staff` (default `6`), `Minimum PM staff` (default `6`)
- `Minimum ND staff` (default `4`), `Maximum ND staff` (default `5`)
- `Minimum RN per shift` (default `3`)
- `Prefer standard shifts` (`Yes`/`No`, default `Yes`)
- `Occasional shifts` (comma-separated, default `A1, A10`)
- `Layer order` (comma-separated layer IDs)
- `Disabled layers` (comma-separated layer IDs)
- `Mandatory layers` (comma-separated layer IDs)
- `Higher request priority wins` (`Yes`/`No`, default `Yes`)
