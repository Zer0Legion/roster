# Ward 62 Nurse Roster Planner — User Guide

Welcome! This tool automatically creates the monthly duty roster for **Ward 62** and saves it straight into the **staff_roster** Google Sheet.

**Website:** https://roster-three-blush.vercel.app/
**In-App Tutorial Page:** https://roster-three-blush.vercel.app/guide *(also linked via the **How to Use** button at the top of the website)*

---

## How to Generate a Monthly Roster (Step-by-Step)

### Step 1 — Prepare Staff Requests (Choose One Method)

**Option A: Upload directly from FTO Excel (Fastest)**
1. Export the staff requests Excel file from FTO (for example, `Staff_Request (2 - 29 Nov).xls`).
2. Open https://roster-three-blush.vercel.app/.
3. Under **Step 1 — Upload Staff Requests (FTO Excel)**, drag and drop the Excel file into the box (or click **Browse**).
4. Click **Check File First** to see how many staff, leave days, and shift requests were read.
   - If a nurse is not on Ward 62's `Staff List` tab, their name will be listed under *Not on Ward 62 list* and safely skipped.
   - Minor name differences (like `Toh Junzhe` vs `Toh Junzhe Michael`) are matched automatically.
5. Click **Upload to Requests Sheet** to fill in the `Requests` tab in Google Sheets.

**Option B: Type requests directly in Google Sheets**
1. Click **Open Google Sheet** at the top-right of the website.
2. Open the **`Requests`** tab and type each nurse's leave or shift requests under the day number (`1` to `31`).
   - Approved leave & training codes (`AL2`, `ML2`, `TL`, `TL2`, `CCL2`, `PH`) are locked in first, and the roster is built around them.
   - Shift or off-day requests (`A8`, `P2`, `OFF`, `NL12`, etc.) are honoured as much as possible while keeping the ward safely staffed.

---

### Step 2 — Preview a Draft Roster
1. Under **Step 2 — Create or View Monthly Roster**, choose the **Month** and **Year** you want to plan.
2. Click **Preview Draft** and wait about **15–35 seconds**.
   - This creates a draft on screen **without changing anything in Google Sheets**.
3. Review the draft on screen:
   - **Summary cards** at the top show total staff scheduled, daily Morning / Afternoon / Night counts, and how many requests were honoured.
   - **Ward Rules Check** shows green ticks for every ward rule that was met. If a very busy month required a small adjustment to fit everyone's leave, it will clearly tell you which rule was adjusted.
   - **Bottom rows of the roster table** show the total **Morning (AM)**, **Afternoon (PM)**, and **Night (ND)** headcount for every day of the month (green = meets ward target).
   - Use **Search nurse by name...** to quickly check any individual nurse's schedule.

---

### Step 3 — Save the Roster to Google Sheets
1. Once you are happy with the preview, click **Create & Save Roster**.
2. Wait about **15–35 seconds** for the green confirmation message.
3. Click **Open Google Sheet** — you will see a new tab named **`Roster_YYYY_MM`** (for example, `Roster_2027_01`) with everyone's shifts and total monthly hours.
4. Any time you revisit the website later, you can pick a month and click **View Saved Roster** to view the saved Google Sheet tab instantly.

---

## Understanding the Shift Colours

| Badge | Meaning | Typical Timing |
|---|---|---|
| **A5 / A8** (Blue) | Morning shift (AM) | `A5`: 7am–3pm · `A8`: 7am–4pm (`A1`/`A10` only used if requested) |
| **P2 / P7** (Amber) | Afternoon shift (PM) | `P2`: 12pm–9pm · `P7`: 1pm–9pm |
| **NL12** (Indigo) | Night shift (ND) | 8pm–8am (always in 2-night blocks) |
| **SD** (Purple) | Sleep Day | Automatically placed the day after 2 night shifts |
| **OFF** (Grey) | Day Off / Rest Day (`DO / RD`) | Automatically placed after `SD` and on rest days |
| **AL2 / ML2 / TL / TL2 / CCL2 / PH** (Green) | Leave, Training, or Public Holiday | Counts as 8 hours paid; nurse is not counted in ward shift headcount |
| **Z** (Red) | Unavailable / Attached out | 0 hours; nurse is not rostered on ward |

---

## Ward Rules Built Into the Planner

The planner checks these rules automatically every time a roster is created:

1. **Daily Staffing Minimums**
   - **Morning (AM):** at least **6 staff** (at least 3 RN)
   - **Afternoon (PM):** at least **6 staff** (at least 3 RN)
   - **Night (ND):** **4–5 staff** (aiming for 5, at least 3 RN)
   - Probation staff (if marked in `Staff List`) are scheduled normally without being counted toward minimum headcount.
2. **Skill Mix on Every Shift (AM, PM, and ND)**
   - At least 1 SSN (or above), 1 Chinese-speaking nurse, 1 Paeds-enabled nurse, 1 PICC-trained nurse, and 1 HLIP-trained nurse (one nurse can cover multiple skills).
3. **Night Shift & Rest Rules**
   - Night shifts are always **2 nights in a row**, followed by **Sleep Day (`SD`)** and **Day Off (`DO / RD`)**, then a **PM shift** on return.
   - Maximum **3 night cycles** per nurse per month.
   - No night shift immediately after returning from Annual Leave (`AL2`) or Maternity Leave (`ML2`).
   - No Afternoon (PM) shift immediately followed by a Morning (AM) shift the next day.
4. **Weekly Rest & Weekends Off**
   - At least **2 days off every week** and **8 days off per month**.
   - No more than **6 working days in a row**.
   - At least **2 full weekends (Saturday + Sunday) off** per month.
5. **Working Hours**
   - Up to **160 hours** per month for full-time staff (target 155–160h).
   - Up to **128 hours** per month for Jan (target 123–128h).
6. **Individual Staff Arrangements**
   - **Komalatha:** Morning (AM) and Night (ND) shifts only (no PM).
   - **Wei Loon:** Maximum 3 PM shifts and 1 night cycle (can expand to 2 night cycles only if strictly needed).
   - **Jan:** Off every Friday, Saturday, and Sunday (Friday may be a Sleep Day after Wed–Thu nights); max 128 hours.
   - **Babylyn:** Maximum 2 night cycles per month.
   - **Christina:** No PM shifts on weekends (Saturday/Sunday).
   - **Louise & Nabillah:** Paired on the same shift with **Alicia** (or another Clinical Instructor if Alicia is on leave) at least 3 days per week.

---

## Updating Staff or Ward Settings in Google Sheets

You do not need any coding to update normal ward changes—just edit the Google Sheet tabs:
- **New or leaving nurse / skill updates:** Edit the **`Staff List`** tab. Leave `Hours per month` blank for standard 160h, or type a number (e.g., `128`) for part-time hours.
- **Monthly hour targets or shift minimums:** Edit the **`Config`** tab.
- **Automatic monthly schedule:** The system also automatically prepares the next month's roster on the 1st of every month.

---

*For technical setup, code details, and developer commands, see [DEVELOPER_NOTES.md](DEVELOPER_NOTES.md).*
