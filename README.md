# Ward 62 Nurse Roster Scheduler

Automated monthly nurse rostering API and Google Sheets integration for Ward 62, built with **Flask**, **Google OR-Tools (CP-SAT)**, and **Vercel**.

---

## 1. Current State of the Project

### Deployment & Infrastructure
- **Live Vercel URL**: `https://roster-three-blush.vercel.app` (protected by Vercel SSO / Authentication; auto-deploys from `main`)
- **Cron Schedule**: Monthly automatic trigger on the 1st of each month (`0 0 1 * *` → `GET /api`) defined in `vercel.json`.
- **Google Sheet Backend**: Connected via `SHEET_ID` and `GOOGLE_CREDS` (service account JSON) in Vercel production environment variables and locally in `api/.env`.
- **Verified Live Output**: `Roster_2027_01` was generated and written live to `staff_roster` with all 13 constraint layers enforced hard and 0 violations.

### Repository Layout
```text
api/
  index.py          # Flask endpoints: / (UI), /health, /api, /api/roster, POST /api/import-fto
  ui.py             # Self-contained Ward 62 Roster web dashboard UI
  loader.py         # Google Sheets loader/writer + RosterConfig parser
  roster_solver.py  # 13-layer priority-ordered CP-SAT incremental solver
  fto_importer.py   # WorkforceOptimizer / FTO Excel (.xls/.xlsx) importer + CLI
  schema/
    shift.py        # Shift model, ShiftKind (NIGHT/RECOVERY/REGULAR), ShiftPeriod
    staff.py        # Staff model, StaffRank (RN/EN/SSN+/HCA/BCA), bool & hours parsing
tests/
  test_solve_roster.py     # Core solver regression tests
  test_ward_constraints.py # Real 42-staff ward constraint & soft-degradation tests
  test_fto_importer.py     # FTO Excel importer & end-to-end Nov 2026 tests
vercel.json         # Monthly cron configuration
requirements.txt    # Python dependencies (ortools, pandas, gspread, flask, xlrd, openpyxl)
```

### Google Sheet Tabs (`staff_roster`)
| Tab | Purpose |
|---|---|
| `Staff List` | Ward staff directory (S/N, Name, Designation, skills: Chinese-speaking, Clinical Instructor, PICC, GRN, HLIP, Paeds enabled, optional `Hours per month`, optional `Probation`). Blank `Hours per month` defaults to `Config`'s `Hours target` (160h); Jan is set to `128`. |
| `Shifts` | Shift codes (`A1`, `A5`, `A8`, `A10`, `P2`, `P7`, `NL12`, `TL`, `AL2`, `SD`, `DO / RD`). Raw start→end spans are used (meal breaks are not deducted). `NL12` and `SD` are automatically recognized as `NIGHT` and `RECOVERY` even without a `Kind` column. |
| `Config` | Solver settings (`Minimum staff per shift`, `Maximum staff per shift`, `Hours target`, `Hours variance`). Also supports optional override columns: `Prefer standard shifts`, `Occasional shifts`, `Layer order`, `Disabled layers`, `Mandatory layers`, `Higher request priority wins`. |
| `Requests` | Monthly per-staff requests (`Name of Staff`, days `1`–`31`). Supports high-priority fixed anchors (`AL2`, `ML2`, `TL`, `TL2`, `CCL2`, `PH`, `Z`) and soft requests (`A8`, `P2`, `OFF:5`, `N:1`, etc.). Can be populated manually or via the FTO Excel importer. |
| `Roster_YYYY_MM` | Generated monthly roster tab written automatically by the solver (e.g., `Roster_2027_01`). |

---

## 2. Incremental Solver Architecture (13 Priority Layers)

`api/roster_solver.py` uses a **2-phase hinted CP-SAT solver** with an **incremental skip-and-degrade fallback**:

1. **Fast Full-Hard Path**: Attempts all 13 layers as hard constraints in one 2-phase hinted solve (Phase 1: feasibility + requests; Phase 2: quality polish for `ND = 5`, EN spread across shifts, fair night cycles, balanced AM/PM peaks, and hours close to target).
2. **Incremental Skip-and-Degrade Fallback** (if an over-constrained request set conflicts):
   - Probes layers in priority order (`1 → 13`).
   - Mandatory layers (`1–5`) halt with an exact failure report if infeasible.
   - Optional layers (`6–13`) **soft-degrade individually** using minimum-violation slack variables, log themselves in `relaxed_groups`, and **continue enforcing all remaining lower-priority layers hard**.
   - Runs **lexicographic optimization**: minimizes total slack first, locks `total_slack <= best_min_slack`, then polishes requests and balance. Exact per-staff/per-day breaches are returned in `violations`.

| Priority | Layer | Mode | Rules Enforced |
|---:|---|---|---|
| 1 | `daily` | Mandatory | 1 shift/day; high-priority fixed anchors (`AL2`, `ML2`, `TL`, `TL2`, `CCL2`, `PH` at 8h paid, excluded from ward headcount; `Z` unavailable at 0h); 2-night block structure; no orphan last-day night. |
| 2 | `night_recovery` | Mandatory | `NL12, NL12 → SD → DO / RD`; `SD` restricted to post-night sleep days (plus Day 1 carryover `SD →` Day 2 `DO / RD`). |
| 3 | `monthly_hours` | Mandatory | Paid hours (`SHIFT` + paid anchors) within `[target - variance, target]` (never >160h general, never >128h Jan; scaled for `Z` days). |
| 4 | `ward_staffing` | Mandatory | Non-probation staff: AM `6–14` (≥3 RN), PM `6–14` (≥3 RN), ND `4–5` (target 5, ≥3 RN). |
| 5 | `skill_mix` | Mandatory | Per shift (AM, PM, ND): ≥1 SSN+, ≥1 Chinese-speaking, ≥1 Paeds-enabled, ≥1 PICC, ≥1 HLIP. |
| 6 | `staff_restrictions` | Soft-degradable | Komalatha (AM/ND only), Jan (Fri–Sun off, Fri may be `SD`, ≤128h), Christina (no weekend PM), Babylyn (≤2 ND cycles), Wei Loon (≤3 PM, ≤1 ND cycle; soft fallback allows documented 2nd ND cycle / 4th PM first), all staff ≤3 ND cycles. |
| 7 | `weekly_off` | Soft-degradable | ≥2 off days per full Mon–Sun week, ≥1 off day in partial boundary weeks ≥4 days, ≥8 off days/month, max 6 consecutive work days. |
| 8 | `weekend_off` | Soft-degradable | ≥2 full weekends (`Sat + Sun`) off per roster. |
| 9 | `post_leave_no_nd` | Soft-degradable | No `NL12` immediately after returning from `AL2` or `ML2` (including across 1–3 intervening off days). |
| 10 | `post_nd_pm` | Soft-degradable | No AM/ND on `d+4` post-ND (or Day 3 after carryover Day 1 `SD`), exempting Komalatha & Christina weekends. |
| 11 | `no_pm_to_am` | Soft-degradable | No PM → AM turnaround. |
| 12 | `preceptor_pairing` | Soft-degradable | Louise & Nabillah paired ≥3 days/full week with Alicia (falls back to other Clinical Instructors if Alicia is on leave). |
| 13 | `prefer_standard_shifts` | Soft-degradable (reversible) | Keeps `A1` and `A10` request-only while preferring standard shifts (`A5`, `A8`, `P2`, `P7`). Easily reverted by setting `Prefer standard shifts = No` in `Config` or `RosterConfig(prefer_standard_shifts=False)`. |

---

## 3. FTO / WorkforceOptimizer Excel Importer

`api/fto_importer.py` parses raw WorkforceOptimizer `.xls` / `.xlsx` exports (such as `Staff_Request (2 - 29 Nov).xls`):
- Handles multi-page repeated headers (`S/N | Grade | Name | Points | <days>`).
- Strips WorkforceOptimizer shifted-digit footnote markers (`)!@#$%^&*(`) while preserving shift codes, priority suffixes (`OFF:5`, `A8:1`), and fixed anchors (`AL2`, `ML2`, `TL`, `TL2`, `CCL2`, `PH`, `Z`).
- Matches staff names against `Staff List` (handling missing middle/English names, punctuation, and minor spelling typos) and reports `name_mappings` and `unmatched_staff`.
- Verified end-to-end on the real Nov 2026 export: 42/42 ward staff matched, 156 fixed anchors + 189 soft requests imported, solved all 13 layers hard in ~8.7s with 178/189 (94.2%) soft requests honored.

---

## 4. How to Try 1x Roster Scheduling Live

### Option A: Against the Live Vercel Deployment (Recommended)

Because the deployment is protected by Vercel SSO, use `vercel curl` (`vc curl`) from your terminal (or open the URL while signed into Vercel in your browser).

#### Step 1 — Check API Health
```powershell
vc curl https://roster-three-blush.vercel.app/health
```
Expected: `{"status":"ok"}`.

#### Step 2 — (Optional) Import an FTO Excel Export into `Requests`
First preview with `dry_run=1` (parses and matches names without writing):
```powershell
vc curl "https://roster-three-blush.vercel.app/api/import-fto?dry_run=1" -X POST -F "file=@Staff_Request (2 - 29 Nov).xls"
```
When the `name_mappings` and `unmatched_staff` look good, write to the `Requests` tab:
```powershell
vc curl "https://roster-three-blush.vercel.app/api/import-fto" -X POST -F "file=@Staff_Request (2 - 29 Nov).xls"
```

#### Step 3 — Dry-Run the Roster Scheduler (No Write to Google Sheets)
Specify `year` and `month` (omit them to default to next calendar month):
```powershell
vc curl "https://roster-three-blush.vercel.app/api?year=2027&month=1&dry_run=1"
```
Check the JSON response for:
- `"status": "ok"`
- `"applied_groups"` (layers enforced hard)
- `"relaxed_groups"` & `"violations"` (empty when all layers pass hard)
- `"summary"` (daily AM/PM/ND min/max headcounts & matched requests)

#### Step 4 — Generate & Write the Live Roster Tab to Google Sheets
Remove `dry_run=1`:
```powershell
vc curl "https://roster-three-blush.vercel.app/api?year=2027&month=1"
```
This creates/overwrites the **`Roster_2027_01`** tab in the `staff_roster` Google Sheet.

---

### Option B: Run Locally (Using `myenv` + `api/.env`)

Ensure `api/.env` contains `SHEET_ID` and `GOOGLE_CREDS`.

#### 1. Import an FTO Excel file via CLI
```powershell
# Preview (dry-run, connects to Staff List for name matching, does not write)
.\myenv\Scripts\python.exe -m api.fto_importer "Staff_Request (2 - 29 Nov).xls"

# Write normalized requests into the 'Requests' tab
.\myenv\Scripts\python.exe -m api.fto_importer "Staff_Request (2 - 29 Nov).xls" --write
```

#### 2. Run 1x Live Roster Solve via Local Flask Client
```powershell
# Dry-run against live Google Sheet (reads live tabs, solves, does NOT write)
.\myenv\Scripts\python.exe -c "from api.index import app; r = app.test_client().get('/api?year=2027&month=1&dry_run=1'); print(r.status_code, r.get_data(as_text=True))"

# Live write to Google Sheet tab Roster_2027_01
.\myenv\Scripts\python.exe -c "from api.index import app; r = app.test_client().get('/api?year=2027&month=1'); print(r.status_code, r.get_data(as_text=True))"
```

#### 3. Run the Automated Test Suite
```powershell
.\myenv\Scripts\python.exe -m unittest discover -s tests -v
```
