# AGENTS.md — Ward 62 Nurse Roster Project Handover Guide

This file is the primary onboarding and operating manual for any AI agent or coding assistant taking over the **Ward 62 Nurse Roster** project.

---

## 1. High-Level Aim of This Project

This project automates monthly duty roster scheduling for **Ward 62 (Isolation Ward)** nurses and syncs directly with a shared Google Sheet (`staff_roster`).

- **Primary users:** Ward nurses and roster planners (non-technical staff, e.g., Sister Jasline, Michael, Christina).
- **Goal:** Eliminate tedious manual monthly roster building by:
  1. Importing staff leave/shift requests directly from hospital **FTO / WorkforceOptimizer** Excel exports (`.xls`/`.xlsx`) into the `Requests` tab of Google Sheets.
  2. Solving a safe, fair, compliant monthly roster obeying all Ward 62 staffing minimums, skill-mix rules, night-shift recovery rules, weekend-off rules, and individual nurse arrangements.
  3. Providing a simple, mobile-friendly web page where nurses can upload FTO requests, preview a draft roster, save it to Google Sheets (`Roster_YYYY_MM`), and view an interactive tutorial.
- **Production URL:** `https://roster-three-blush.vercel.app/` (auto-deployed from GitHub `Zer0Legion/roster`, branch `main`, protected by Vercel SSO).

---

## 2. Standing Instructions (MUST FOLLOW)

1. **Always use nurse-friendly, plain-English language on the frontend and user-facing docs:**
   - Everything a nurse reads — the web UI (`api/ui.py`), status banners, rule names, error messages, the `/guide` tutorial page, and `README.md` — **must avoid technical jargon**.
   - Avoid words like `CP-SAT`, `API`, `JSON`, `dry run`, `constraint layer`, `anchors`, `soft degradation`, `payload`, `endpoint`, `regex`, or raw `snake_case` identifiers (e.g., show *"2 Nights + Sleep Day + Off Day"* instead of `night_recovery`, and *"Preview Draft"* instead of `Dry Run`).
   - Keep developer/technical documentation strictly inside `AGENTS.md` and `DEVELOPER_NOTES.md`.
2. **Keep the frontend mobile-friendly:**
   - Nurses frequently inspect rosters and tutorials on phones and tablets.
   - Maintain responsive layouts (`@media (max-width: 640px)`), `>= 44px` tap targets, `16px` input font sizes (prevents iOS auto-zoom), clean horizontal scrolling for the roster grid, and zero horizontal page overflow.
3. **Keep constraints reversible and configurable:**
   - Put tunable settings (staffing minimums, standard vs. occasional shifts, layer priority order, disabled layers, request priority direction) in `RosterConfig` (`api/loader.py`) so policies can be changed or reverted without rewriting solver code.
4. **Never commit sensitive hospital files or credentials:**
   - `.gitignore` intentionally excludes `.env*`, `*.docx`, `*.xls`, `*.xlsx`, `.vercel`, `myenv/`, and `__pycache__/`. Never force-add staff request Excel files or service account credentials to Git.
5. **Do not break the monthly Vercel cron or Vercel Python routing:**
   - `vercel.json` schedules `0 0 1 * *` → `GET /api`.
   - **CRITICAL:** Do **NOT** add a `"rewrites": [{ "source": "/(.*)", "destination": "/api/index.py" }]` rule to `vercel.json`. On Vercel's Python framework, rewriting to `/api/index.py` overwrites Flask's request path to `/api/index.py`, causing 404s on `/`, `/health`, `/guide`, and `/api`. Leave `vercel.json` without `rewrites` so Vercel's native Python router preserves original paths.
6. **Verify before pushing:**
   - Run the full unit & integration test suite (`python -m unittest discover -s tests -v`) after solver, loader, or UI changes.
   - After pushing to `main`, verify the Vercel production deployment reaches `READY` and live routes (`/health`, `/`, `/guide`, `/api/roster`) return `200 OK`.

---

## 3. Project Navigation & File Map

```text
roster/
├── AGENTS.md                 # THIS FILE — onboarding, architecture & standing rules for agents
├── README.md                 # Plain-English Nurse User Guide (keep free of tech jargon!)
├── DEVELOPER_NOTES.md        # Technical reference: endpoints, CLI commands, Config sheet columns
├── vercel.json               # Vercel cron config (NO rewrites block!)
├── requirements.txt          # Python deps: pandas, ortools, gspread, google-auth, flask, python-dotenv, xlrd, openpyxl
├── api/
│   ├── index.py              # Flask entrypoint & routes:
│   │                         #   GET  /              -> Ward 62 Roster Planner web UI
│   │                         #   GET  /guide         -> Plain-English Nurse Tutorial page (also /tutorial)
│   │                         #   GET  /health        -> Health check {"status": "ok"} (also /api/health)
│   │                         #   GET  /api/roster    -> Load existing saved Roster_YYYY_MM tab from Sheets
│   │                         #   GET  /api           -> Run solver (?year=YYYY&month=MM&dry_run=1&include_roster=1)
│   │                         #   POST /api/import-fto-> Upload FTO .xls/.xlsx into Requests tab (?dry_run=1)
│   ├── ui.py                 # Self-contained HTML/CSS/JS templates for / and /guide
│   │                         #   (Kept as Python strings so Vercel Python bundler never misses template files)
│   ├── loader.py             # SpreadsheetLoader (Google Sheets I/O) & RosterConfig parser
│   ├── roster_solver.py      # 13-layer priority-ordered CP-SAT incremental solver
│   ├── fto_importer.py       # WorkforceOptimizer / FTO Excel (.xls/.xlsx) parser + CLI
│   └── schema/
│       ├── shift.py          # Shift, ShiftKind (REGULAR/NIGHT/RECOVERY), ShiftPeriod
│       └── staff.py          # Staff, StaffRank (RN/EN/SSN+/HCA/BCA), safe bool & hours parsers
└── tests/
    ├── test_solve_roster.py     # Core solver regression tests (non-ward synthetic tests)
    ├── test_ward_constraints.py # Real 42-staff ward constraints, soft-degradation stress test, Flask route tests
    └── test_fto_importer.py     # FTO parser, upload endpoint, and real Nov 2026 end-to-end test
```

### Connected Google Sheet (`staff_roster`)
Configured via `SHEET_ID` and `GOOGLE_CREDS` (service account JSON) in Vercel production env vars (and `api/.env` locally):

| Worksheet Tab | Role |
|---|---|
| `Staff List` | Master list of Ward 62 staff (42 staff), skills (`Yes`/`No`), designation (`ANC`/`SSNI`/`SSNII`/`SNI`/`SNII`/`PEN`/`ENI`/`ENII`/`HCA`/`BCA`), optional `Hours per month` (blank defaults to 160; Jan = 128), optional `Probation`. |
| `Shifts` | Shift codes (`A1`, `A5`, `A8`, `A10`, `P2`, `P7`, `NL12`, `TL`, `AL2`, `SD`, `DO / RD`). Raw `StartTime`→`EndTime` spans are used (meal breaks are disregarded per user decision). `NL12` (crosses midnight) auto-infers `NIGHT`; `SD` auto-infers `RECOVERY`. |
| `Config` | Global solver parameters (`Hours target`, `Hours variance`, plus optional columns for staffing mins/maxes, `Prefer standard shifts`, `Layer order`, `Disabled layers`, etc.). |
| `Requests` | Monthly per-staff leave/training/shift requests (`Name of Staff`, days `1`–`31`). Populated manually or via `POST /api/import-fto` / `python -m api.fto_importer`. |
| `Requirements and Constraints` | Living ward policy notes written by the team. Check here if new ward rules are requested. |
| `Roster_YYYY_MM` | Output tabs written by the solver (e.g., `Roster_2027_01`). |

---

## 4. Solver & Importer Design Invariants

### Incremental Solver (`api/roster_solver.py`)
1. **13 Priority Layers** (in order):
   - **Mandatory (1–5):** `daily` (1 shift/day, high-priority leave/training/PH/`Z` anchors, 2-night blocks), `night_recovery` (`NL12, NL12 → SD → DO / RD`, no stray `SD`, Day 1 carryover `SD` support), `monthly_hours` (within `[target - variance, target]`, ≤160h general / ≤128h Jan, scaled for `Z`), `ward_staffing` (`AM >= 6`, `PM >= 6`, `ND = 4–5`, ≥3 RN each, probation excluded), `skill_mix` (≥1 SSN+, Chinese-speaking, Paeds-enabled, PICC, HLIP per shift).
   - **Soft-Degradable (6–13):** `staff_restrictions` (Komalatha no PM; Jan Fri–Sun off & ≤128h; Christina no weekend PM; Babylyn ≤2 ND cycles; Wei Loon ≤3 PM & ≤1 ND cycle with 2-cycle/4-PM soft tier; all staff ≤3 ND cycles), `weekly_off` (≥2 off/full week, ≥1 off/partial week ≥4d, ≥8 off/month, max 6 consecutive days), `weekend_off` (≥2 full Sat+Sun weekends off), `post_leave_no_nd` (no ND right after `AL2`/`ML2` across 0–3 intervening off days), `post_nd_pm` (no AM/ND on `d+4` post-ND), `no_pm_to_am` (no PM→AM clopening), `preceptor_pairing` (Louise & Nabillah ≥3 days/week with Alicia, falling back to other Clinical Instructors when Alicia is on leave), `prefer_standard_shifts` (keeps `A1`/`A10` request-only unless needed; reversible via `RosterConfig`).
2. **Solving Strategy & Serverless Tuning:**
   - **Fast path:** Solves all enabled layers hard in a 2-phase hinted solve (Phase 1: feasibility + requests, 45s timeout; Phase 2: quality polish hinted from Phase 1, 5s timeout).
   - **Skip-and-degrade fallback:** If full-hard is infeasible, probes layers in priority order (`stop_after_first_solution=True`, 20s timeout). If an optional layer fails hard, degrades **only that layer** to slack-minimizing soft constraints and **continues** enforcing remaining lower-priority layers hard, followed by lexicographic optimization (minimize slack → lock `total_slack <= best` → polish).
   - **Keep `num_search_workers = 8`**: OR-Tools CP-SAT requires its full 8-worker portfolio (`quick_restart`, `no_lp`, LNS) to solve this 42-staff model reliably in ~2–8s locally (~17–33s on Vercel). Reducing to 1–4 workers causes major slowdowns.
3. **High-Priority Anchor Codes:**
   - `AL2`, `ML2`, `TL`, `TL2`, `CCL2`, `PH` (8h paid, excluded from ward headcount) and `Z` (0h unavailable) are dynamically recognized even if absent from the `Shifts` tab, locked in as fixed anchors, and preserved verbatim in the output roster.
4. **Word-Boundary Staff Matching:**
   - Named rules use regex word boundaries (`\bjan\b`) so `"Jan"` only matches `Baldres Jan Aletheau Alora` and never matches `Jancy` or `Selvarajan`.

### FTO Excel Importer (`api/fto_importer.py`)
- Handles WorkforceOptimizer multi-page `.xls` and `.xlsx` exports (`S/N | Grade | Name | Points | <days>`).
- Strips WorkforceOptimizer shifted-digit footnotes (`)!@#$%^&*(`) while preserving shift codes, `:priority` suffixes, and anchor codes.
- Fuzzy-matches staff names against `Staff List` (exact, punctuation-normalized, token-subset, and high-similarity match) and transparently reports `name_mappings` and `unmatched_staff`.

---

## 5. Local Development & Deployment Quick Reference

```powershell
# Activate / use local virtualenv (or create a new venv on another machine and pip install -r requirements.txt)
.\myenv\Scripts\python.exe -m unittest discover -s tests -v

# Test FTO import locally (dry-run by default; add --write to update Requests tab)
.\myenv\Scripts\python.exe -m api.fto_importer "path\to\Staff_Request.xls"

# Deploy: push to main on GitHub (triggers automatic Vercel production deploy)
git push origin main

# Verify protected Vercel endpoints using Vercel CLI
vc curl https://roster-three-blush.vercel.app/health
vc curl https://roster-three-blush.vercel.app/guide
vc curl "https://roster-three-blush.vercel.app/api?year=2027&month=1&dry_run=1"
```

When setting up on a new computer:
1. Clone `https://github.com/Zer0Legion/roster.git`.
2. Create a Python 3.12+ virtualenv and run `pip install -r requirements.txt`.
3. Create `api/.env` with `SHEET_ID=<spreadsheet id>` and `GOOGLE_CREDS=<service account json>` (can be copied from Vercel project env settings if needed).
4. Run `python -m unittest discover -s tests -v` to confirm everything works.
