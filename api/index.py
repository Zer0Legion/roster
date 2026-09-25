import os
import logging
import pandas as pd
import datetime
import calendar
from ortools.sat.python import cp_model
from flask import Flask, render_template_string

from api.loader import SpreadsheetLoader

app = Flask(__name__)

SHIFT_TABLE_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <title>Loaded Shifts</title>
</head>
<body>
    <h3>Loaded Shifts</h3>
    <table>
        <tbody>
            {{ shifts_table|safe }}
        </tbody>
    </table>
    <p>{{ message }}</p>
</body>
</html>
"""

# --- CONSTANTS ---
TOTAL_WARD_PAX = 20
MIN_PER_SHIFT = 3
MAX_PER_SHIFT = 6
HOURS_TARGET = 160
HOURS_VARIANCE = 10
SHIFT_HOURS = {"A5": 8, "N": 12, "M": 8, "OFF": 0}
SHIFT_CODES = ["A5", "N", "M"]

# env secrets
SHEET_ID = os.environ.get("SHEET_ID", "")
def solve_roster(staff_list, year, month, requests_df):
    num_days = calendar.monthrange(year, month)[1]
    model = cp_model.CpModel()

    SHIFT_HOURS = {"A5": 8, "N": 12, "M": 8, "OFF": 0}
    WORK_SHIFTS = ["A5", "N", "M"]
    ALL_SHIFTS = WORK_SHIFTS + ["OFF"]
    
    MIN_PER_SHIFT = 3
    MAX_PER_SHIFT = 6
    HOURS_TARGET = 160
    HOURS_VAR = 10

    # --- VARIABLES ---
    shifts = {}
    # is_n_start[p, d] is true if staff 'p' starts their 2-night block on day 'd'
    is_n_start = {} 

    for p in staff_list:
        for d in range(1, num_days + 1):
            is_n_start[(p, d)] = model.new_bool_var(f'n_start_{p}_{d}')
            for s in ALL_SHIFTS:
                shifts[(p, d, s)] = model.new_bool_var(f'shift_{p}_{d}_{s}')

    # --- CONSTRAINTS ---

    for p in staff_list:
        for d in range(1, num_days + 1):
            # 1. Basic: One shift per person per day
            model.add(sum(shifts[(p, d, s)] for s in ALL_SHIFTS) == 1)

            # 2. Night Shift Pattern: 2-Nights-in-a-row
            # A night shift can ONLY exist if it's the 1st or 2nd day of an N-block
            # N(d) = is_n_start(d) + is_n_start(d-1)
            if d == 1:
                model.add(shifts[(p, d, "N")] == is_n_start[(p, d)])
            else:
                model.add(shifts[(p, d, "N")] == is_n_start[(p, d)] + is_n_start[(p, d-1)])

        # 3. Recovery Rule: 2 Days OFF after the 2-Night block
        # If is_n_start(d) is true, then d+2 and d+3 MUST be OFF
        for d in range(1, num_days - 2): # Only apply if there's space in the month
            model.add(shifts[(p, d+2, "OFF")] == 1).OnlyEnforceIf(is_n_start[(p, d)])
            model.add(shifts[(p, d+3, "OFF")] == 1).OnlyEnforceIf(is_n_start[(p, d)])
        
        # 4. Monthly Work Hours (160 +- Variance)
        total_hours = sum(shifts[(p, d, s)] * SHIFT_HOURS[s] 
                          for d in range(1, num_days + 1) for s in WORK_SHIFTS)
        model.add(total_hours >= (HOURS_TARGET - HOURS_VAR))
        model.add(total_hours <= (HOURS_TARGET + HOURS_VAR))

    # 5. Staffing Limits per Shift (Min/Max people per shift)
    for d in range(1, num_days + 1):
        for s in WORK_SHIFTS:
            model.add(sum(shifts[(p, d, s)] for p in staff_list) >= MIN_PER_SHIFT)
            model.add(sum(shifts[(p, d, s)] for p in staff_list) <= MAX_PER_SHIFT)

    # 6. Objective: Maximize Shift Requests
    objective_terms = []
    req_lookup = requests_df.set_index('StaffName').to_dict('index')
    for p in staff_list:
        if p in req_lookup:
            for d in range(1, num_days + 1):
                req_shift = req_lookup[p].get(str(d)) or req_lookup[p].get(d)
                if req_shift in ALL_SHIFTS:
                    objective_terms.append(shifts[(p, d, req_shift)])
    model.maximize(sum(objective_terms))

    # --- SOLVE ---
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 25.0 
    status = solver.Solve(model)

    if status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
        output_rows = []
        for p in staff_list:
            row = {"StaffName": p}
            h_count = 0
            for d in range(1, num_days + 1):
                for s in ALL_SHIFTS:
                    if solver.Value(shifts[(p, d, s)]):
                        row[str(d)] = s
                        h_count += SHIFT_HOURS[s]
            row["TotalHours"] = h_count
            output_rows.append(row)
        return pd.DataFrame(output_rows)
    return None

@app.get("/")
def generate_roster():
    # 1. Load request data
    loader = SpreadsheetLoader()
    staff_list = loader.load_staff()
    shifts = loader.load_shifts()
    config = loader.load_config()

    logging.info(f"Loaded staff list: {staff_list['StaffName'].tolist()}")
    logging.info(f"Loaded shifts data: {[str(s) for s in shifts]}")
    logging.info(f"Loaded config data: {config.head()}") 

    requests_df = loader.load_requests()

    # 2. Determine target month (Next month)
    today = datetime.date.today()
    target_date = today + datetime.timedelta(days=20)
    year, month = target_date.year, target_date.month

    # 3. Determine staff from the request data
    staff_names = requests_df['StaffName'].tolist()

    # 4. Generate Roster
    result_df = solve_roster(staff_names, year, month, requests_df)

    if result_df is not None:
        # 5. Write the roster to a dedicated monthly tab.
        loader.write_roster(result_df, year, month)

        message = f"Roster for {month}/{year} generated."
        return render_template_string(
            SHIFT_TABLE_TEMPLATE,
            shifts_table=shifts.to_html(index=False),
            message=message,
        ), 200
    else:
        message = "Solver failed to find a solution."
        return render_template_string(
            SHIFT_TABLE_TEMPLATE,
            shifts_table=shifts.to_html(index=False),
            message=message,
        ), 500
