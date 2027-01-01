"""Self-contained, mobile-friendly HTML/CSS/JS pages for the Ward 62 Nurse Roster Planner."""

from __future__ import annotations

import json


_SHARED_BASE_CSS = """
    :root {
      --bg: #f4f7fb;
      --surface: #ffffff;
      --surface-subtle: #f8fafc;
      --border: #e2e8f0;
      --border-strong: #cbd5e1;
      --text: #0f172a;
      --text-muted: #64748b;
      --primary: #0f766e;
      --primary-hover: #115e59;
      --primary-soft: #ccfbf1;
      --indigo: #4338ca;
      --indigo-soft: #e0e7ff;
      --amber: #b45309;
      --amber-soft: #fef3c7;
      --sky: #0369a1;
      --sky-soft: #e0f2fe;
      --violet: #6b21a8;
      --violet-soft: #f3e8ff;
      --emerald: #047857;
      --emerald-soft: #d1fae5;
      --rose: #be123c;
      --rose-soft: #ffe4e6;
      --slate-soft: #f1f5f9;
      --radius: 14px;
      --radius-sm: 9px;
      --shadow-sm: 0 1px 2px rgba(15, 23, 42, 0.04), 0 1px 3px rgba(15, 23, 42, 0.06);
      --shadow-md: 0 4px 16px rgba(15, 23, 42, 0.06);
    }

    * { box-sizing: border-box; }

    html, body {
      margin: 0;
      padding: 0;
      overflow-x: hidden;
    }

    body {
      font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background:
        radial-gradient(circle at 0% 0%, rgba(15, 118, 110, 0.06), transparent 42%),
        radial-gradient(circle at 100% 0%, rgba(67, 56, 202, 0.05), transparent 38%),
        var(--bg);
      color: var(--text);
      min-height: 100vh;
      -webkit-font-smoothing: antialiased;
      -webkit-tap-highlight-color: transparent;
    }

    .shell {
      max-width: 1480px;
      margin: 0 auto;
      padding: 24px 24px 48px;
    }

    .topbar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 14px;
      margin-bottom: 22px;
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 14px;
      min-width: 0;
    }

    .brand-icon {
      width: 44px;
      height: 44px;
      border-radius: 12px;
      background: linear-gradient(135deg, #0f766e, #0d9488);
      color: #fff;
      display: grid;
      place-items: center;
      box-shadow: 0 6px 16px rgba(15, 118, 110, 0.25);
      flex-shrink: 0;
    }

    .brand h1 {
      margin: 0;
      font-size: 1.35rem;
      font-weight: 700;
      letter-spacing: -0.02em;
      line-height: 1.2;
    }

    .brand p {
      margin: 3px 0 0;
      font-size: 0.85rem;
      color: var(--text-muted);
    }

    .topbar-actions {
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }

    .status-dot-pill {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 6px 12px;
      border-radius: 999px;
      background: var(--surface);
      border: 1px solid var(--border);
      font-size: 0.8rem;
      font-weight: 500;
      color: var(--text-muted);
      box-shadow: var(--shadow-sm);
    }

    .dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: #10b981;
      box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.18);
    }

    .btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 7px;
      min-height: 40px;
      border-radius: var(--radius-sm);
      padding: 9px 15px;
      font-size: 0.86rem;
      font-weight: 600;
      font-family: inherit;
      cursor: pointer;
      border: 1px solid transparent;
      text-decoration: none;
      transition: all 0.15s ease;
      white-space: nowrap;
    }

    .btn:disabled {
      opacity: 0.55;
      cursor: not-allowed;
    }

    .btn-primary {
      background: var(--primary);
      color: #ffffff;
      box-shadow: 0 2px 6px rgba(15, 118, 110, 0.25);
    }

    .btn-primary:hover:not(:disabled) {
      background: var(--primary-hover);
      transform: translateY(-1px);
    }

    .btn-secondary {
      background: var(--surface);
      color: var(--text);
      border-color: var(--border-strong);
      box-shadow: var(--shadow-sm);
    }

    .btn-secondary:hover:not(:disabled) {
      background: var(--surface-subtle);
      border-color: #94a3b8;
    }

    .btn-ghost {
      background: var(--surface);
      color: var(--primary);
      border-color: var(--border);
      box-shadow: var(--shadow-sm);
    }

    .btn-ghost:hover:not(:disabled) {
      background: #f0fdfa;
      border-color: #99f6e4;
    }

    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 18px 20px;
      box-shadow: var(--shadow-sm);
    }

    .card-title {
      margin: 0;
      font-size: 0.98rem;
      font-weight: 700;
      letter-spacing: -0.01em;
    }

    .card-subtitle {
      margin: 3px 0 0;
      font-size: 0.83rem;
      color: var(--text-muted);
      line-height: 1.45;
    }

    .step-badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      background: #f0fdfa;
      color: var(--primary);
      font-size: 0.72rem;
      font-weight: 700;
      margin-right: 6px;
      vertical-align: middle;
    }

    /* Shift Badges */
    .badge {
      display: inline-block;
      min-width: 38px;
      padding: 3px 6px;
      border-radius: 6px;
      font-family: "JetBrains Mono", monospace;
      font-size: 0.72rem;
      font-weight: 600;
      letter-spacing: -0.02em;
      text-align: center;
    }

    .b-am { background: var(--sky-soft); color: var(--sky); }
    .b-pm { background: var(--amber-soft); color: var(--amber); }
    .b-nd { background: var(--indigo-soft); color: var(--indigo); }
    .b-sd { background: var(--violet-soft); color: var(--violet); }
    .b-off { background: var(--slate-soft); color: #64748b; font-weight: 500; }
    .b-leave { background: var(--emerald-soft); color: var(--emerald); }
    .b-z { background: var(--rose-soft); color: var(--rose); }

    @media (max-width: 640px) {
      .shell { padding: 14px 12px 36px; }
      .brand h1 { font-size: 1.15rem; }
      .brand p { font-size: 0.78rem; }
      .brand-icon { width: 38px; height: 38px; border-radius: 10px; }
      .topbar { gap: 12px; margin-bottom: 16px; }
      .topbar-actions { width: 100%; }
      .topbar-actions .btn { flex: 1 1 auto; min-height: 44px; font-size: 0.84rem; }
      .status-dot-pill { display: none; }
      .card { padding: 15px 14px; border-radius: 12px; }
      .btn { min-height: 44px; padding: 10px 14px; }
    }
"""


def _sheet_button_html(sheet_id: str) -> str:
    if not sheet_id:
        return ""
    sheet_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit"
    return (
        f'<a class="btn btn-ghost" href="{sheet_url}" target="_blank" rel="noopener noreferrer">'
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>'
        "Open Google Sheet</a>"
    )


def render_dashboard_html(
    default_year: int,
    default_month: int,
    sheet_id: str = "",
) -> str:
    sheet_url = (
        f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit"
        if sheet_id
        else ""
    )
    boot_config = json.dumps(
        {
            "defaultYear": default_year,
            "defaultMonth": default_month,
            "sheetUrl": sheet_url,
        }
    )

    sheet_btn = _sheet_button_html(sheet_id)

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Ward 62 — Nurse Roster Planner</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap" rel="stylesheet" />
  <style>
{_SHARED_BASE_CSS}

    /* Two-column workspace controls */
    .controls-grid {{
      display: grid;
      grid-template-columns: 1.35fr 1fr;
      gap: 18px;
      margin-bottom: 18px;
    }}

    @media (max-width: 980px) {{
      .controls-grid {{ grid-template-columns: 1fr; gap: 14px; }}
    }}

    .card-header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      margin-bottom: 14px;
    }}

    .form-row {{
      display: flex;
      flex-wrap: wrap;
      align-items: flex-end;
      gap: 10px;
    }}

    .date-fields {{
      display: flex;
      gap: 10px;
      flex-wrap: nowrap;
    }}

    .action-buttons {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      flex: 1 1 auto;
    }}

    .field {{
      display: flex;
      flex-direction: column;
      gap: 5px;
    }}

    .field label {{
      font-size: 0.74rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--text-muted);
    }}

    select, input[type="number"], input[type="search"] {{
      height: 40px;
      padding: 0 12px;
      border-radius: var(--radius-sm);
      border: 1px solid var(--border-strong);
      background: var(--surface);
      font-family: inherit;
      font-size: 0.9rem;
      color: var(--text);
      outline: none;
      transition: border-color 0.15s ease, box-shadow 0.15s ease;
    }}

    select:focus, input:focus {{
      border-color: var(--primary);
      box-shadow: 0 0 0 3px rgba(15, 118, 110, 0.12);
    }}

    /* FTO Dropzone */
    .dropzone {{
      border: 1.5px dashed var(--border-strong);
      border-radius: 10px;
      padding: 12px 14px;
      background: var(--surface-subtle);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      cursor: pointer;
      transition: border-color 0.15s ease, background 0.15s ease;
      margin-bottom: 12px;
      min-height: 48px;
    }}

    .dropzone:hover, .dropzone.dragover {{
      border-color: var(--primary);
      background: #f0fdfa;
    }}

    .dropzone-label {{
      font-size: 0.84rem;
      color: var(--text-muted);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }}

    .dropzone-label strong {{ color: var(--text); }}

    /* Banner */
    .banner {{
      display: none;
      align-items: flex-start;
      gap: 10px;
      padding: 12px 16px;
      border-radius: 11px;
      font-size: 0.86rem;
      line-height: 1.45;
      margin-bottom: 18px;
      border: 1px solid transparent;
    }}

    .banner.show {{ display: flex; }}
    .banner.info {{ background: var(--sky-soft); border-color: #bae6fd; color: #0c4a6e; }}
    .banner.success {{ background: var(--emerald-soft); border-color: #a7f3d0; color: #065f46; }}
    .banner.warn {{ background: var(--amber-soft); border-color: #fde68a; color: #78350f; }}
    .banner.error {{ background: var(--rose-soft); border-color: #fecdd3; color: #881337; }}

    .spinner {{
      width: 16px;
      height: 16px;
      border: 2px solid currentColor;
      border-right-color: transparent;
      border-radius: 50%;
      animation: spin 0.7s linear infinite;
      flex-shrink: 0;
      margin-top: 2px;
    }}

    @keyframes spin {{ to {{ transform: rotate(360deg); }} }}

    /* KPI Strip */
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(5, minmax(0, 1fr));
      gap: 12px;
      margin-bottom: 18px;
    }}

    .kpi {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px 16px;
      box-shadow: var(--shadow-sm);
    }}

    .kpi-label {{
      font-size: 0.72rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--text-muted);
    }}

    .kpi-value {{
      margin-top: 5px;
      font-size: 1.3rem;
      font-weight: 700;
      letter-spacing: -0.02em;
      color: var(--text);
    }}

    .kpi-sub {{
      margin-top: 2px;
      font-size: 0.76rem;
      color: var(--text-muted);
    }}

    /* Ward Rules Pills */
    .layers-bar {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 8px;
    }}

    .layer-pill {{
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 5px 11px;
      border-radius: 999px;
      font-size: 0.76rem;
      font-weight: 600;
      border: 1px solid transparent;
    }}

    .layer-pill.hard {{ background: #ecfdf5; color: #047857; border-color: #a7f3d0; }}
    .layer-pill.soft {{ background: #fffbeb; color: #b45309; border-color: #fde68a; }}
    .layer-pill.fail {{ background: #fff1f2; color: #be123c; border-color: #fecdd3; }}

    /* Roster Table Card */
    .roster-toolbar {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 12px;
    }}

    .legend {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
      font-size: 0.76rem;
      color: var(--text-muted);
    }}

    .legend-item {{
      display: inline-flex;
      align-items: center;
      gap: 5px;
    }}

    .swipe-hint {{
      display: none;
      font-size: 0.75rem;
      color: var(--text-muted);
      margin-bottom: 8px;
      text-align: center;
      background: var(--surface-subtle);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 5px 10px;
    }}

    .table-wrap {{
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
      border: 1px solid var(--border);
      border-radius: 12px;
      background: var(--surface);
      max-height: 70vh;
      overflow-y: auto;
    }}

    table.roster-table {{
      width: 100%;
      border-collapse: separate;
      border-spacing: 0;
      font-size: 0.78rem;
    }}

    .roster-table th,
    .roster-table td {{
      padding: 6px 5px;
      border-bottom: 1px solid #f1f5f9;
      border-right: 1px solid #f1f5f9;
      text-align: center;
      white-space: nowrap;
    }}

    .roster-table thead th {{
      position: sticky;
      top: 0;
      z-index: 3;
      background: #f8fafc;
      color: var(--text-muted);
      font-weight: 600;
      border-bottom: 1px solid var(--border);
      padding: 8px 5px;
    }}

    .roster-table th.wknd,
    .roster-table td.wknd {{
      background-color: #f8fafc;
    }}

    .roster-table thead th.wknd {{
      background-color: #eef2ff;
      color: #4338ca;
    }}

    .roster-table th.col-name,
    .roster-table td.col-name {{
      position: sticky;
      left: 0;
      z-index: 2;
      background: var(--surface);
      text-align: left;
      padding: 7px 14px;
      min-width: 215px;
      max-width: 240px;
      overflow: hidden;
      text-overflow: ellipsis;
      font-weight: 600;
      color: var(--text);
      border-right: 1px solid var(--border);
    }}

    .roster-table thead th.col-name {{
      z-index: 4;
      background: #f8fafc;
    }}

    .roster-table th.col-hrs,
    .roster-table td.col-hrs {{
      position: sticky;
      right: 0;
      z-index: 2;
      background: var(--surface);
      font-family: "JetBrains Mono", monospace;
      font-weight: 600;
      padding: 7px 12px;
      border-left: 1px solid var(--border);
      border-right: none;
    }}

    .roster-table thead th.col-hrs {{
      z-index: 4;
      background: #f8fafc;
    }}

    .roster-table tbody tr:hover td {{
      background-color: #f0fdfa;
    }}

    .roster-table tbody tr:hover td.col-name,
    .roster-table tbody tr:hover td.col-hrs {{
      background-color: #f0fdfa;
    }}

    .roster-table tfoot tr {{
      height: 30px;
    }}

    .roster-table tfoot td {{
      position: sticky;
      z-index: 3;
      height: 30px;
      padding: 0 5px;
      line-height: 30px;
      background: #f8fafc;
      font-family: "JetBrains Mono", monospace;
      font-weight: 700;
      font-size: 0.74rem;
      border-top: 1px solid var(--border);
      border-bottom: none;
    }}

    .roster-table tfoot tr.sum-am td {{
      bottom: 60px;
      border-top: 2px solid var(--border-strong);
      box-shadow: 0 -3px 8px rgba(15, 23, 42, 0.06);
    }}

    .roster-table tfoot tr.sum-pm td {{
      bottom: 30px;
    }}

    .roster-table tfoot tr.sum-nd td {{
      bottom: 0;
    }}

    .roster-table tfoot td.col-name {{
      z-index: 5;
      font-family: "Inter", sans-serif;
      background: #f8fafc;
      color: var(--text);
      padding: 0 14px;
    }}

    .roster-table tfoot td.col-hrs {{
      z-index: 5;
      background: #f8fafc;
      padding: 0 12px;
    }}

    .sum-dot {{
      display: inline-block;
      width: 8px;
      height: 8px;
      border-radius: 50%;
      margin-right: 7px;
      vertical-align: middle;
    }}

    .sum-dot-am {{ background: var(--sky); }}
    .sum-dot-pm {{ background: var(--amber); }}
    .sum-dot-nd {{ background: var(--indigo); }}

    .day-num {{ display: block; font-size: 0.82rem; font-weight: 700; color: var(--text); }}
    .day-dow {{ display: block; font-size: 0.66rem; font-weight: 500; opacity: 0.85; }}

    .cnt-ok {{ color: var(--emerald); }}
    .cnt-bad {{ color: var(--rose); background: #fff1f2 !important; }}

    .empty-state {{
      text-align: center;
      padding: 48px 16px;
      color: var(--text-muted);
    }}

    .empty-state h3 {{
      margin: 0 0 6px;
      color: var(--text);
      font-size: 1rem;
    }}

    .empty-state p {{
      margin: 0;
      font-size: 0.86rem;
      line-height: 1.5;
    }}

    .fto-summary {{
      margin-top: 10px;
      font-size: 0.8rem;
      color: var(--text-muted);
      line-height: 1.55;
      display: none;
      padding: 10px 12px;
      border-radius: 9px;
      background: var(--surface-subtle);
      border: 1px solid var(--border);
    }}

    .fto-summary.show {{ display: block; }}

    .search-input {{ width: 240px; }}

    @media (max-width: 900px) {{
      .kpi-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }}
      .kpi:last-child {{ grid-column: 1 / -1; }}
    }}

    @media (max-width: 640px) {{
      /* Prevent iOS Safari zoom on input focus */
      select, input[type="number"], input[type="search"] {{
        font-size: 16px;
        height: 44px;
      }}
      .date-fields {{ width: 100%; }}
      .date-fields .field {{ flex: 1 1 0; }}
      .date-fields select, .date-fields input {{ width: 100% !important; }}
      .action-buttons {{ width: 100%; display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }}
      .action-buttons .btn-primary {{ grid-column: 1 / -1; }}
      .fto-actions {{ width: 100%; display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }}
      .search-input {{ width: 100%; }}
      .swipe-hint {{ display: block; }}
      .kpi {{ padding: 12px 13px; }}
      .kpi-value {{ font-size: 1.15rem; }}

      /* Mobile roster grid: keep name compact and un-stick Hours so 5-6 days fit cleanly */
      .table-wrap {{ max-height: 62vh; }}
      .roster-table th.col-name,
      .roster-table td.col-name {{
        min-width: 124px;
        max-width: 136px;
        padding: 6px 8px;
        font-size: 0.74rem;
      }}
      .roster-table thead th.col-hrs,
      .roster-table tbody td.col-hrs {{
        position: static;
        padding: 6px 8px;
      }}
      .roster-table tfoot td.col-name {{
        padding: 0 8px;
      }}
      .roster-table tfoot td.col-hrs {{
        right: auto;
        z-index: 3;
        padding: 0 8px;
      }}
      .badge {{ min-width: 34px; padding: 3px 4px; font-size: 0.7rem; }}
    }}
  </style>
</head>
<body>
  <div class="shell">
    <header class="topbar">
      <div class="brand">
        <div class="brand-icon" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <rect x="3" y="4" width="18" height="18" rx="2" ry="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/><path d="M9 16l2 2 4-4"/>
          </svg>
        </div>
        <div>
          <h1>Ward 62 Nurse Roster</h1>
          <p>Monthly Duty Roster Planner &middot; Connected to Google Sheets</p>
        </div>
      </div>
      <div class="topbar-actions">
        <span class="status-dot-pill"><span class="dot"></span>Ready</span>
        <a class="btn btn-secondary" href="/guide">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><line x1="12" y1="17" x2="12.01" y2="17"/>
          </svg>
          How to Use
        </a>
        {sheet_btn}
      </div>
    </header>

    <section class="controls-grid">
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title"><span class="step-badge">Step 2</span>Create or View Monthly Roster</h2>
            <p class="card-subtitle">Pick a month to view its saved roster, preview a draft first, or save a new roster straight to Google Sheets.</p>
          </div>
        </div>
        <div class="form-row">
          <div class="date-fields">
            <div class="field">
              <label for="monthSelect">Month</label>
              <select id="monthSelect">
                <option value="1">January</option>
                <option value="2">February</option>
                <option value="3">March</option>
                <option value="4">April</option>
                <option value="5">May</option>
                <option value="6">June</option>
                <option value="7">July</option>
                <option value="8">August</option>
                <option value="9">September</option>
                <option value="10">October</option>
                <option value="11">November</option>
                <option value="12">December</option>
              </select>
            </div>
            <div class="field">
              <label for="yearInput">Year</label>
              <input id="yearInput" type="number" min="2024" max="2035" style="width: 96px;" />
            </div>
          </div>
          <div class="action-buttons">
            <button id="btnLoad" class="btn btn-secondary" type="button">View Saved Roster</button>
            <button id="btnDryRun" class="btn btn-ghost" type="button">Preview Draft</button>
            <button id="btnGenerate" class="btn btn-primary" type="button">Create &amp; Save Roster</button>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title"><span class="step-badge">Step 1</span>Upload Staff Requests (FTO Excel)</h2>
            <p class="card-subtitle">Optional: upload the Excel file exported from FTO to fill in everyone's leave and shift requests automatically.</p>
          </div>
        </div>
        <label class="dropzone" id="dropzone" for="ftoFile">
          <span class="dropzone-label" id="dropzoneLabel"><strong>Choose FTO Excel file</strong> or drag &amp; drop here</span>
          <span class="btn btn-secondary" style="padding: 5px 10px; min-height: 32px; font-size: 0.78rem; pointer-events: none;">Browse</span>
          <input id="ftoFile" type="file" accept=".xls,.xlsx" hidden />
        </label>
        <div class="form-row fto-actions">
          <button id="btnFtoDry" class="btn btn-secondary" type="button" disabled>Check File First</button>
          <button id="btnFtoWrite" class="btn btn-primary" type="button" disabled>Upload to Requests Sheet</button>
        </div>
        <div id="ftoSummary" class="fto-summary"></div>
      </div>
    </section>

    <div id="banner" class="banner" role="status" aria-live="polite"></div>

    <section class="kpi-grid" id="kpiGrid" style="display: none;">
      <div class="kpi">
        <div class="kpi-label">Staff Scheduled</div>
        <div class="kpi-value" id="kpiStaff">—</div>
        <div class="kpi-sub" id="kpiTab">—</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Morning (AM) / Day</div>
        <div class="kpi-value" id="kpiAm">—</div>
        <div class="kpi-sub">Min 6 staff (at least 3 RN)</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Afternoon (PM) / Day</div>
        <div class="kpi-value" id="kpiPm">—</div>
        <div class="kpi-sub">Min 6 staff (at least 3 RN)</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Night (ND) / Day</div>
        <div class="kpi-value" id="kpiNd">—</div>
        <div class="kpi-sub">4–5 staff (aiming for 5, min 3 RN)</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Requests Honoured</div>
        <div class="kpi-value" id="kpiReq">—</div>
        <div class="kpi-sub" id="kpiReqSub">—</div>
      </div>
    </section>

    <section class="card" id="layersCard" style="display: none; margin-bottom: 18px;">
      <div class="card-header" style="margin-bottom: 4px;">
        <div>
          <h2 class="card-title">Ward Rules Check</h2>
          <p class="card-subtitle" id="layersSubtitle">All ward staffing, rest, and skill-mix rules checked automatically.</p>
        </div>
      </div>
      <div id="layersBar" class="layers-bar"></div>
      <div id="violationsBox" style="margin-top: 10px; font-size: 0.82rem; color: var(--amber); display: none;"></div>
    </section>

    <section class="card">
      <div class="roster-toolbar">
        <div>
          <h2 class="card-title" id="rosterHeading">Monthly Roster</h2>
          <div class="legend" style="margin-top: 6px;">
            <span class="legend-item"><span class="badge b-am">A5/A8</span> Morning</span>
            <span class="legend-item"><span class="badge b-pm">P2/P7</span> Afternoon</span>
            <span class="legend-item"><span class="badge b-nd">NL12</span> Night</span>
            <span class="legend-item"><span class="badge b-sd">SD</span> Sleep Day</span>
            <span class="legend-item"><span class="badge b-off">OFF</span> Day / Rest Off</span>
            <span class="legend-item"><span class="badge b-leave">AL2/TL</span> Leave / Training / PH</span>
          </div>
        </div>
        <input id="searchStaff" class="search-input" type="search" placeholder="Search nurse by name..." />
      </div>

      <div class="swipe-hint">&larr; Swipe sideways on the table to see all days &rarr;</div>

      <div id="rosterContainer">
        <div class="empty-state">
          <h3>Loading saved roster...</h3>
          <p>Checking Google Sheets for this month's saved roster. You can also click <strong>Preview Draft</strong> to create a new one.</p>
        </div>
      </div>
    </section>
  </div>

  <script>
    const BOOT = {boot_config};
    const DOW = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    const AM_CODES = new Set(["A1", "A5", "A8", "A10"]);
    const PM_CODES = new Set(["P2", "P7"]);
    const LEAVE_CODES = new Set(["AL", "AL2", "ML", "ML2", "TL", "TL2", "CCL", "CCL2", "PH"]);

    const RULE_LABELS = {{
      daily: "Daily Shifts & Approved Leave",
      night_recovery: "2 Nights + Sleep Day + Off Day",
      monthly_hours: "Monthly Hours Limit (160h / 128h)",
      ward_staffing: "Daily Staffing & RN Minimums",
      skill_mix: "Skill Mix (SSN, Chinese, Paeds, PICC, HLIP)",
      staff_restrictions: "Individual Staff Arrangements",
      weekly_off: "2 Days Off Each Week",
      weekend_off: "At Least 2 Weekends Off",
      post_leave_no_nd: "No Night Shift Right After Leave",
      post_nd_pm: "PM Shift After Night Recovery",
      no_pm_to_am: "No PM Followed by Morning Shift",
      preceptor_pairing: "Preceptor Pairing (Louise & Nabillah)",
      prefer_standard_shifts: "Standard Shifts Preferred (No Extra A1/A10)",
    }};

    const monthSelect = document.getElementById("monthSelect");
    const yearInput = document.getElementById("yearInput");
    const btnLoad = document.getElementById("btnLoad");
    const btnDryRun = document.getElementById("btnDryRun");
    const btnGenerate = document.getElementById("btnGenerate");
    const ftoFile = document.getElementById("ftoFile");
    const dropzone = document.getElementById("dropzone");
    const dropzoneLabel = document.getElementById("dropzoneLabel");
    const btnFtoDry = document.getElementById("btnFtoDry");
    const btnFtoWrite = document.getElementById("btnFtoWrite");
    const ftoSummary = document.getElementById("ftoSummary");
    const banner = document.getElementById("banner");
    const searchStaff = document.getElementById("searchStaff");
    const rosterContainer = document.getElementById("rosterContainer");

    let currentRoster = null;
    let selectedFile = null;

    monthSelect.value = String(BOOT.defaultMonth);
    yearInput.value = String(BOOT.defaultYear);

    function monthLabel(monthNum) {{
      return monthSelect.options[monthNum - 1]?.text || String(monthNum);
    }}

    function friendlyRule(code) {{
      return RULE_LABELS[code] || code;
    }}

    function setBanner(type, message, loading = false) {{
      banner.className = "banner show " + type;
      banner.innerHTML = (loading ? '<span class="spinner"></span>' : "") + "<span>" + escapeHtml(message) + "</span>";
    }}

    function clearBanner() {{
      banner.className = "banner";
      banner.innerHTML = "";
    }}

    function escapeHtml(str) {{
      return String(str ?? "").replace(/[&<>"']/g, (ch) => ({{
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
      }})[ch]);
    }}

    function setBusy(busy) {{
      btnLoad.disabled = busy;
      btnDryRun.disabled = busy;
      btnGenerate.disabled = busy;
      btnFtoDry.disabled = busy || !selectedFile;
      btnFtoWrite.disabled = busy || !selectedFile;
    }}

    function badgeClass(code) {{
      const up = (code || "").trim().toUpperCase();
      if (AM_CODES.has(up)) return "b-am";
      if (PM_CODES.has(up)) return "b-pm";
      if (up === "NL12" || up === "N") return "b-nd";
      if (up === "SD") return "b-sd";
      if (LEAVE_CODES.has(up)) return "b-leave";
      if (up === "Z") return "b-z";
      return "b-off";
    }}

    function shortLabel(code) {{
      const c = (code || "").trim();
      return c === "DO / RD" ? "OFF" : c;
    }}

    function renderLayers(payload) {{
      const card = document.getElementById("layersCard");
      const bar = document.getElementById("layersBar");
      const vbox = document.getElementById("violationsBox");
      if (!payload || !payload.applied_groups) {{
        card.style.display = "none";
        return;
      }}
      card.style.display = "block";
      const pills = [];
      for (const g of payload.applied_groups || []) {{
        pills.push('<span class="layer-pill hard">&#10003; ' + escapeHtml(friendlyRule(g)) + "</span>");
      }}
      for (const g of payload.relaxed_groups || []) {{
        pills.push('<span class="layer-pill soft">&#9888; ' + escapeHtml(friendlyRule(g)) + " (adjusted slightly)</span>");
      }}
      for (const g of payload.skipped_groups || []) {{
        pills.push('<span class="layer-pill fail">&#10005; ' + escapeHtml(friendlyRule(g)) + " (could not be applied)</span>");
      }}
      bar.innerHTML = pills.join("");

      const viols = payload.violations || [];
      if (viols.length > 0) {{
        vbox.style.display = "block";
        vbox.innerHTML = "<strong>Adjustments made to fit all requests:</strong> " +
          viols.map((v) => escapeHtml(v.detail)).join(" &middot; ");
      }} else {{
        vbox.style.display = "none";
      }}
    }}

    function renderKpis(year, month, sheetTitle, summary, sourceLabel) {{
      const grid = document.getElementById("kpiGrid");
      grid.style.display = "grid";
      document.getElementById("kpiStaff").textContent = summary.total_staff ?? "—";
      document.getElementById("kpiTab").textContent = (sheetTitle || "") + (sourceLabel ? " · " + sourceLabel : "");
      document.getElementById("kpiAm").textContent = summary.am_daily_min + "–" + summary.am_daily_max;
      document.getElementById("kpiPm").textContent = summary.pm_daily_min + "–" + summary.pm_daily_max;
      document.getElementById("kpiNd").textContent = summary.nd_daily_min + "–" + summary.nd_daily_max;

      if (summary.soft_requests_total != null) {{
        document.getElementById("kpiReq").textContent =
          summary.soft_requests_matched + " / " + summary.soft_requests_total;
        document.getElementById("kpiReqSub").textContent =
          (summary.fixed_assignments || 0) + " leave, training & PH days locked in";
      }} else {{
        document.getElementById("kpiReq").textContent = "Saved";
        document.getElementById("kpiReqSub").textContent = "Loaded from Google Sheets";
      }}
    }}

    function renderRosterTable() {{
      if (!currentRoster || !currentRoster.rows || !currentRoster.rows.length) {{
        rosterContainer.innerHTML =
          '<div class="empty-state"><h3>No roster saved for this month yet</h3>' +
          '<p>Click <strong>Preview Draft</strong> to try a schedule first, or <strong>Create &amp; Save Roster</strong> to save it to Google Sheets.</p></div>';
        return;
      }}

      const {{ year, month, numDays, rows, sheetTitle }} = currentRoster;
      const filterText = (searchStaff.value || "").trim().toLowerCase();
      const filteredRows = filterText
        ? rows.filter((r) => r.name.toLowerCase().includes(filterText))
        : rows;

      document.getElementById("rosterHeading").textContent =
        monthLabel(month) + " " + year + " (" + sheetTitle + ") — " + filteredRows.length + " staff";

      const amCnt = Array(numDays + 1).fill(0);
      const pmCnt = Array(numDays + 1).fill(0);
      const ndCnt = Array(numDays + 1).fill(0);
      for (const r of rows) {{
        for (let d = 1; d <= numDays; d++) {{
          const code = (r.days[String(d)] || "").trim().toUpperCase();
          if (AM_CODES.has(code)) amCnt[d]++;
          else if (PM_CODES.has(code)) pmCnt[d]++;
          else if (code === "NL12") ndCnt[d]++;
        }}
      }}

      const isWknd = [];
      let headCells = '<th class="col-name">Staff Name</th>';
      for (let d = 1; d <= numDays; d++) {{
        const dowIdx = new Date(year, month - 1, d).getDay();
        const wknd = dowIdx === 0 || dowIdx === 6;
        isWknd[d] = wknd;
        headCells += '<th class="' + (wknd ? "wknd" : "") + '"><span class="day-num">' + d +
          '</span><span class="day-dow">' + DOW[dowIdx] + "</span></th>";
      }}
      headCells += '<th class="col-hrs">Total</th>';

      let bodyHtml = "";
      for (const r of filteredRows) {{
        bodyHtml += '<tr><td class="col-name" title="' + escapeHtml(r.name) + '">' + escapeHtml(r.name) + "</td>";
        for (let d = 1; d <= numDays; d++) {{
          const raw = r.days[String(d)] || "";
          const cls = badgeClass(raw);
          bodyHtml += '<td class="' + (isWknd[d] ? "wknd" : "") + '"><span class="badge ' + cls + '" title="' +
            escapeHtml(raw) + '">' + escapeHtml(shortLabel(raw)) + "</span></td>";
        }}
        bodyHtml += '<td class="col-hrs">' + escapeHtml(r.total_hours) + "h</td></tr>";
      }}

      function summaryRow(rowClass, dotClass, label, arr, okFn) {{
        let tr = '<tr class="' + rowClass + '"><td class="col-name"><span class="sum-dot ' + dotClass + '"></span>' + label + "</td>";
        for (let d = 1; d <= numDays; d++) {{
          const v = arr[d];
          tr += '<td class="' + (okFn(v) ? "cnt-ok" : "cnt-bad") + '">' + v + "</td>";
        }}
        tr += '<td class="col-hrs">—</td></tr>';
        return tr;
      }}

      const footHtml =
        summaryRow("sum-am", "sum-dot-am", "Morning (AM)", amCnt, (v) => v >= 6) +
        summaryRow("sum-pm", "sum-dot-pm", "Afternoon (PM)", pmCnt, (v) => v >= 6) +
        summaryRow("sum-nd", "sum-dot-nd", "Night (ND)", ndCnt, (v) => v >= 4 && v <= 5);

      rosterContainer.innerHTML =
        '<div class="table-wrap"><table class="roster-table">' +
        "<thead><tr>" + headCells + "</tr></thead>" +
        "<tbody>" + bodyHtml + "</tbody>" +
        "<tfoot>" + footHtml + "</tfoot>" +
        "</table></div>";
    }}

    async function loadSavedTab(silent = false) {{
      const year = Number(yearInput.value);
      const month = Number(monthSelect.value);
      const label = monthLabel(month) + " " + year;
      setBusy(true);
      if (!silent) setBanner("info", "Opening saved roster for " + label + "...", true);
      try {{
        const res = await fetch("/api/roster?year=" + year + "&month=" + month);
        const data = await res.json();
        if (!res.ok) {{
          currentRoster = null;
          renderRosterTable();
          document.getElementById("kpiGrid").style.display = "none";
          document.getElementById("layersCard").style.display = "none";
          if (!silent) setBanner("warn", "No saved roster found for " + label + " yet. Click Preview Draft or Create & Save Roster to make one.");
          else clearBanner();
          return;
        }}
        currentRoster = {{
          year: data.year,
          month: data.month,
          numDays: data.num_days,
          rows: data.roster,
          sheetTitle: data.sheet_title,
        }};
        renderKpis(data.year, data.month, data.sheet_title, data.summary, "Saved in Sheets");
        document.getElementById("layersCard").style.display = "none";
        renderRosterTable();
        setBanner("success", "Showing saved roster for " + label + " (" + data.sheet_title + ").");
      }} catch (err) {{
        setBanner("error", "Could not load the saved roster right now. Please try again.");
      }} finally {{
        setBusy(false);
      }}
    }}

    async function runSolve(dryRun) {{
      const year = Number(yearInput.value);
      const month = Number(monthSelect.value);
      const label = monthLabel(month) + " " + year;
      setBusy(true);
      setBanner(
        "info",
        (dryRun
          ? "Preparing a draft roster for " + label + " (nothing will be saved yet, takes about 15–35 seconds)..."
          : "Creating and saving the " + label + " roster to Google Sheets (takes about 15–35 seconds)..."),
        true
      );
      try {{
        const url = "/api?year=" + year + "&month=" + month + "&include_roster=1" + (dryRun ? "&dry_run=1" : "");
        const res = await fetch(url);
        const data = await res.json();
        if (!res.ok) {{
          renderLayers(data);
          setBanner("error", data.message || "Could not build a roster with the current requests. Please check for conflicting leave or shift requests.");
          return;
        }}
        currentRoster = {{
          year: data.summary.year,
          month: data.summary.month,
          numDays: data.summary.num_days,
          rows: data.roster || [],
          sheetTitle: data.sheet_title,
        }};
        renderKpis(
          data.summary.year,
          data.summary.month,
          data.sheet_title,
          data.summary,
          dryRun ? "Draft Preview" : "Saved to Sheets"
        );
        renderLayers(data);
        renderRosterTable();
        setBanner(
          dryRun ? "info" : "success",
          dryRun
            ? "Draft roster ready for " + label + " (preview only — click Create & Save Roster when you want to save it to Google Sheets)."
            : "Saved the " + label + " roster to Google Sheets (tab: " + data.sheet_title + ")."
        );
      }} catch (err) {{
        setBanner("error", "Something went wrong while building the roster. Please try again.");
      }} finally {{
        setBusy(false);
      }}
    }}

    async function runFtoImport(dryRun) {{
      if (!selectedFile) return;
      setBusy(true);
      setBanner("info", (dryRun ? "Checking " : "Uploading ") + selectedFile.name + "...", true);
      try {{
        const form = new FormData();
        form.append("file", selectedFile);
        const res = await fetch("/api/import-fto" + (dryRun ? "?dry_run=1" : ""), {{
          method: "POST",
          body: form,
        }});
        const data = await res.json();
        if (!res.ok) {{
          setBanner("error", data.message || "Could not read that Excel file. Please check that it is an FTO Staff Request export.");
          return;
        }}
        const mappedCount = Object.keys(data.name_mappings || {{}}).length;
        const unmatched = (data.unmatched_staff || []).join(", ") || "None";
        ftoSummary.className = "fto-summary show";
        ftoSummary.innerHTML =
          "<strong>Dates detected:</strong> " + escapeHtml(data.period_label || "Detected") +
          " &middot; <strong>Staff matched:</strong> " + data.matched_staff_count + " of " + data.total_fto_rows +
          "<br/><strong>Leave / Training / PH days:</strong> " + data.anchor_entries +
          " &middot; <strong>Shift / Off requests:</strong> " + data.soft_request_entries +
          "<br/><strong>Names matched automatically:</strong> " + mappedCount +
          " &middot; <strong>Not on Ward 62 list:</strong> " + escapeHtml(unmatched);

        if (data.year && data.month) {{
          yearInput.value = String(data.year);
          monthSelect.value = String(data.month);
        }}
        setBanner(
          dryRun ? "info" : "success",
          dryRun
            ? "File checked! Review the summary above, then click Upload to Requests Sheet when ready."
            : "Uploaded staff requests to the Requests tab in Google Sheets. You can now click Preview Draft or Create & Save Roster."
        );
      }} catch (err) {{
        setBanner("error", "Could not upload the file. Please try again.");
      }} finally {{
        setBusy(false);
      }}
    }}

    function selectFile(file) {{
      selectedFile = file || null;
      if (selectedFile) {{
        dropzoneLabel.innerHTML = "<strong>" + escapeHtml(selectedFile.name) + "</strong> (" +
          Math.max(1, Math.round(selectedFile.size / 1024)) + " KB)";
        btnFtoDry.disabled = false;
        btnFtoWrite.disabled = false;
      }} else {{
        dropzoneLabel.innerHTML = "<strong>Choose FTO Excel file</strong> or drag &amp; drop here";
        btnFtoDry.disabled = true;
        btnFtoWrite.disabled = true;
      }}
    }}

    ftoFile.addEventListener("change", () => selectFile(ftoFile.files[0]));
    dropzone.addEventListener("dragover", (e) => {{ e.preventDefault(); dropzone.classList.add("dragover"); }});
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", (e) => {{
      e.preventDefault();
      dropzone.classList.remove("dragover");
      if (e.dataTransfer.files.length) selectFile(e.dataTransfer.files[0]);
    }});

    btnLoad.addEventListener("click", () => loadSavedTab(false));
    btnDryRun.addEventListener("click", () => runSolve(true));
    btnGenerate.addEventListener("click", () => runSolve(false));
    btnFtoDry.addEventListener("click", () => runFtoImport(true));
    btnFtoWrite.addEventListener("click", () => runFtoImport(false));
    searchStaff.addEventListener("input", renderRosterTable);

    loadSavedTab(true);
  </script>
</body>
</html>
"""


def render_guide_html(sheet_id: str = "") -> str:
    """Render the plain-English, mobile-friendly Nurse Tutorial page (/guide)."""
    sheet_btn = _sheet_button_html(sheet_id)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>How to Use — Ward 62 Nurse Roster Planner</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap" rel="stylesheet" />
  <style>
{_SHARED_BASE_CSS}

    .guide-shell {{
      max-width: 980px;
      margin: 0 auto;
      padding: 24px 20px 56px;
    }}

    .hero {{
      background: linear-gradient(135deg, #0f766e, #0d9488);
      color: #ffffff;
      border-radius: 16px;
      padding: 24px 26px;
      margin-bottom: 20px;
      box-shadow: 0 10px 24px rgba(15, 118, 110, 0.2);
    }}

    .hero h2 {{
      margin: 0 0 8px;
      font-size: 1.35rem;
      letter-spacing: -0.02em;
    }}

    .hero p {{
      margin: 0;
      font-size: 0.94rem;
      line-height: 1.55;
      color: rgba(255, 255, 255, 0.92);
    }}

    .section-title {{
      margin: 26px 0 12px;
      font-size: 1.08rem;
      font-weight: 700;
      letter-spacing: -0.01em;
    }}

    .steps-grid {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 14px;
    }}

    @media (max-width: 820px) {{
      .steps-grid {{ grid-template-columns: 1fr; }}
    }}

    .step-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 18px;
      box-shadow: var(--shadow-sm);
    }}

    .step-num {{
      width: 32px;
      height: 32px;
      border-radius: 9px;
      background: #f0fdfa;
      color: var(--primary);
      border: 1px solid #99f6e4;
      display: inline-grid;
      place-items: center;
      font-weight: 700;
      font-size: 0.9rem;
      margin-bottom: 10px;
    }}

    .step-card h3 {{
      margin: 0 0 8px;
      font-size: 0.96rem;
    }}

    .step-card ol, .step-card ul {{
      margin: 0;
      padding-left: 18px;
      font-size: 0.85rem;
      line-height: 1.6;
      color: var(--text-muted);
    }}

    .step-card li {{ margin-bottom: 6px; }}
    .step-card strong {{ color: var(--text); }}

    .shift-list {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
    }}

    @media (max-width: 640px) {{
      .guide-shell {{ padding: 14px 12px 44px; }}
      .hero {{ padding: 18px; }}
      .hero h2 {{ font-size: 1.15rem; }}
      .shift-list {{ grid-template-columns: 1fr; }}
    }}

    .shift-item {{
      display: flex;
      align-items: flex-start;
      gap: 12px;
      padding: 12px 14px;
      border-radius: 11px;
      background: var(--surface-subtle);
      border: 1px solid var(--border);
    }}

    .shift-item .badge {{
      min-width: 64px;
      padding: 5px 8px;
      font-size: 0.76rem;
      flex-shrink: 0;
    }}

    .shift-item strong {{ display: block; font-size: 0.86rem; color: var(--text); }}
    .shift-item span {{ display: block; font-size: 0.8rem; color: var(--text-muted); margin-top: 2px; line-height: 1.45; }}

    .rules-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }}

    @media (max-width: 720px) {{
      .rules-grid {{ grid-template-columns: 1fr; }}
    }}

    .rule-box {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 15px 16px;
      box-shadow: var(--shadow-sm);
    }}

    .rule-box h4 {{
      margin: 0 0 8px;
      font-size: 0.9rem;
      color: var(--primary);
    }}

    .rule-box ul {{
      margin: 0;
      padding-left: 18px;
      font-size: 0.84rem;
      line-height: 1.6;
      color: var(--text-muted);
    }}

    .rule-box strong {{ color: var(--text); }}

    details.faq {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 11px;
      padding: 13px 16px;
      margin-bottom: 10px;
      box-shadow: var(--shadow-sm);
    }}

    details.faq summary {{
      cursor: pointer;
      font-weight: 600;
      font-size: 0.88rem;
      list-style: none;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }}

    details.faq summary::-webkit-details-marker {{ display: none; }}
    details.faq summary::after {{
      content: "+";
      font-size: 1.15rem;
      color: var(--primary);
      font-weight: 700;
      flex-shrink: 0;
    }}
    details.faq[open] summary::after {{ content: "−"; }}

    details.faq p {{
      margin: 10px 0 0;
      font-size: 0.85rem;
      line-height: 1.6;
      color: var(--text-muted);
    }}

    .footer-cta {{
      margin-top: 24px;
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      justify-content: center;
    }}
  </style>
</head>
<body>
  <div class="guide-shell">
    <header class="topbar">
      <div class="brand">
        <div class="brand-icon" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>
          </svg>
        </div>
        <div>
          <h1>How to Use the Roster Planner</h1>
          <p>Quick step-by-step guide for Ward 62 nurses</p>
        </div>
      </div>
      <div class="topbar-actions">
        <a class="btn btn-primary" href="/">&larr; Back to Roster Planner</a>
        {sheet_btn}
      </div>
    </header>

    <section class="hero">
      <h2>Create a full monthly ward roster in 3 simple steps</h2>
      <p>
        This website connects directly to Ward 62's <strong>staff_roster</strong> Google Sheet.
        You can safely preview drafts on screen as many times as you like — nothing in Google Sheets changes until you click <strong>Create &amp; Save Roster</strong>.
      </p>
    </section>

    <h3 class="section-title">Step-by-Step Walkthrough</h3>
    <section class="steps-grid">
      <div class="step-card">
        <div class="step-num">1</div>
        <h3>Add Staff Requests (Optional)</h3>
        <ol>
          <li>Export the monthly Staff Request Excel file from <strong>FTO</strong>.</li>
          <li>On the main page, tap <strong>Browse</strong> (or drag the Excel file into the box).</li>
          <li>Tap <strong>Check File First</strong> to review matched staff and leave days.</li>
          <li>Tap <strong>Upload to Requests Sheet</strong> to save everyone's requests into Google Sheets.</li>
        </ol>
      </div>

      <div class="step-card">
        <div class="step-num">2</div>
        <h3>Preview a Draft First</h3>
        <ol>
          <li>Pick the <strong>Month</strong> and <strong>Year</strong> you want to schedule.</li>
          <li>Tap <strong>Preview Draft</strong> and wait about <strong>15–35 seconds</strong>.</li>
          <li>Check the top summary cards, the green ticks under <strong>Ward Rules Check</strong>, and the daily Morning / Afternoon / Night totals at the bottom of the table.</li>
          <li>Use the search box to inspect any nurse's schedule.</li>
        </ol>
      </div>

      <div class="step-card">
        <div class="step-num">3</div>
        <h3>Save to Google Sheets</h3>
        <ol>
          <li>When the draft looks good, tap <strong>Create &amp; Save Roster</strong>.</li>
          <li>Wait for the green confirmation banner.</li>
          <li>Tap <strong>Open Google Sheet</strong> to find the new monthly tab (for example, <strong>Roster_2027_01</strong>).</li>
          <li>Later on, you can return anytime and tap <strong>View Saved Roster</strong> to view that month right away.</li>
        </ol>
      </div>
    </section>

    <h3 class="section-title">Shift Colour Legend</h3>
    <section class="card">
      <div class="shift-list">
        <div class="shift-item">
          <span class="badge b-am">A5 / A8</span>
          <div>
            <strong>Morning Shift (AM)</strong>
            <span>A5 (7am–3pm) and A8 (7am–4pm). A1 and A10 are only assigned when specifically requested.</span>
          </div>
        </div>
        <div class="shift-item">
          <span class="badge b-pm">P2 / P7</span>
          <div>
            <strong>Afternoon Shift (PM)</strong>
            <span>P2 (12pm–9pm) and P7 (1pm–9pm).</span>
          </div>
        </div>
        <div class="shift-item">
          <span class="badge b-nd">NL12</span>
          <div>
            <strong>Night Shift (ND)</strong>
            <span>8pm–8am, always scheduled as 2 consecutive nights.</span>
          </div>
        </div>
        <div class="shift-item">
          <span class="badge b-sd">SD</span>
          <div>
            <strong>Sleep Day</strong>
            <span>Automatically placed the day right after a 2-night block.</span>
          </div>
        </div>
        <div class="shift-item">
          <span class="badge b-off">OFF</span>
          <div>
            <strong>Day Off / Rest Day (DO / RD)</strong>
            <span>Placed after Sleep Day and on weekly rest days &amp; weekends off.</span>
          </div>
        </div>
        <div class="shift-item">
          <span class="badge b-leave">AL2 / TL</span>
          <div>
            <strong>Leave, Training &amp; Public Holiday</strong>
            <span>Includes AL2, ML2, TL, TL2, CCL2, and PH (8h paid each; locked in first and excluded from ward shift headcount).</span>
          </div>
        </div>
        <div class="shift-item">
          <span class="badge b-z">Z</span>
          <div>
            <strong>Unavailable / Attached Out</strong>
            <span>Counts as 0 hours; nurse is excluded from ward duties on those days.</span>
          </div>
        </div>
      </div>
    </section>

    <h3 class="section-title">Ward Rules Checked Automatically</h3>
    <section class="rules-grid">
      <div class="rule-box">
        <h4>Daily Staffing &amp; Skill Mix</h4>
        <ul>
          <li><strong>Morning (AM):</strong> at least 6 staff (min 3 RN).</li>
          <li><strong>Afternoon (PM):</strong> at least 6 staff (min 3 RN).</li>
          <li><strong>Night (ND):</strong> 4–5 staff, aiming for 5 (min 3 RN).</li>
          <li>Every shift has at least 1 <strong>SSN+</strong>, <strong>Chinese-speaking</strong>, <strong>Paeds-enabled</strong>, <strong>PICC</strong>, and <strong>HLIP</strong> nurse.</li>
        </ul>
      </div>
      <div class="rule-box">
        <h4>Rest, Recovery &amp; Hours</h4>
        <ul>
          <li>Every night block is <strong>2 nights &rarr; SD &rarr; OFF &rarr; PM shift</strong> (max 3 cycles/month).</li>
          <li>No night shift immediately after Annual or Maternity Leave.</li>
          <li>No PM shift followed by a Morning shift the next day.</li>
          <li>At least <strong>2 days off/week</strong>, <strong>2 full weekends off/month</strong>, max <strong>6 work days in a row</strong>, and max <strong>160h</strong> (128h for Jan).</li>
        </ul>
      </div>
      <div class="rule-box">
        <h4>Individual Staff Arrangements</h4>
        <ul>
          <li><strong>Komalatha:</strong> Morning &amp; Night shifts only (no PM).</li>
          <li><strong>Wei Loon:</strong> Max 3 PM shifts and 1 night cycle (can do 2 only if strictly needed).</li>
          <li><strong>Jan:</strong> Fixed off Fri/Sat/Sun (Fri may be Sleep Day); max 128h.</li>
          <li><strong>Babylyn:</strong> Max 2 night cycles. <strong>Christina:</strong> No PM on weekends.</li>
          <li><strong>Louise &amp; Nabillah:</strong> Paired with Alicia (or another Clinical Instructor) &ge; 3 days/week.</li>
        </ul>
      </div>
      <div class="rule-box">
        <h4>Updating Staff or Ward Numbers</h4>
        <ul>
          <li>Open Google Sheets &rarr; edit the <strong>Staff List</strong> tab when nurses join, leave, or change skills/hours.</li>
          <li>Leave <strong>Hours per month</strong> blank for standard 160h (type <code>128</code> for part-time).</li>
          <li>Edit the <strong>Config</strong> tab to adjust monthly hour targets or minimum shift counts.</li>
        </ul>
      </div>
    </section>

    <h3 class="section-title">Common Questions</h3>
    <details class="faq">
      <summary>Does clicking "Preview Draft" change anything in Google Sheets?</summary>
      <p>No! <strong>Preview Draft</strong> only shows a draft roster on your screen so you can inspect it safely. Google Sheets is only updated when you click <strong>Create &amp; Save Roster</strong> (or <strong>Upload to Requests Sheet</strong> for FTO uploads).</p>
    </details>
    <details class="faq">
      <summary>Why does creating a roster take around 15–35 seconds?</summary>
      <p>The planner checks thousands of combinations across all 42 nurses, 31 days, skill mix, rest rules, and individual requests to find a balanced, fair roster.</p>
    </details>
    <details class="faq">
      <summary>What if an FTO upload says a nurse is "Not on Ward 62 list"?</summary>
      <p>If someone in the FTO export (for example, a nurse attached elsewhere) is not listed on the <strong>Staff List</strong> tab in Google Sheets, the uploader safely skips them and shows their name so you know. Minor spelling differences (like missing middle names) are matched automatically.</p>
    </details>
    <details class="faq">
      <summary>What if a yellow "adjusted slightly" pill appears under Ward Rules Check?</summary>
      <p>In a very busy month with lots of overlapping leave, it can be mathematically impossible to meet every single preference at once. Instead of failing, the planner keeps all core ward safety rules intact, makes the smallest possible adjustment to one lower-priority rule, and tells you exactly what was adjusted.</p>
    </details>

    <div class="footer-cta">
      <a class="btn btn-primary" href="/">&larr; Go to Roster Planner</a>
      {sheet_btn}
    </div>
  </div>
</body>
</html>
"""
