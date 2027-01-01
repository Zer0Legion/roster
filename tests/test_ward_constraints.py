import calendar
import datetime
import unittest
from unittest.mock import MagicMock, patch

import pandas as pd

from api.index import _resolve_target_month, app
from api.loader import RosterConfig, parse_config
from api.roster_solver import _full_calendar_weeks, solve_roster_detailed
from api.schema.shift import Shift, ShiftKind, ShiftPeriod
from api.schema.staff import Staff, StaffRank


# Exact 42-staff dataset from the staff_roster Google Sheet ("Staff List" tab)
WARD_STAFF_ROWS = [
    ("1", "Olive Baquiano Togonon", "ANC", "No", "Yes", "Yes", "No", "Yes", "Yes", ""),
    ("2", "Wai Lai Yee Christina", "ANC", "Yes", "Yes", "Yes", "No", "Yes", "Yes", ""),
    ("3", "Lim Chiaring", "ANC", "Yes", "No", "Yes", "Yes", "Yes", "Yes", ""),
    ("4", "Talam Maecel Guinanao", "ANC", "No", "No", "Yes", "Yes", "Yes", "Yes", ""),
    ("5", "Toh Junzhe Michael", "ANC", "Yes", "Yes", "Yes", "Yes", "Yes", "Yes", ""),
    ("6", "Babylyn Atienza Dailo", "ANC", "No", "No", "Yes", "No", "Yes", "Yes", ""),
    ("7", "Ligan Kristine Impas", "ANC", "No", "No", "Yes", "Yes", "Yes", "Yes", ""),
    ("8", "Vina Joy Pagcu De Leon", "ANC", "No", "No", "Yes", "Yes", "Yes", "Yes", ""),
    ("9", "Chong Wei Loon", "SSNI", "Yes", "No", "Yes", "Yes", "Yes", "Yes", ""),
    ("10", "Yap Jia Er", "SSNI", "Yes", "Yes", "Yes", "Yes", "Yes", "Yes", ""),
    ("11", "Alicia Ngu Ning Ning", "SSNI", "Yes", "Yes", "Yes", "No", "Yes", "Yes", ""),
    ("12", "Dotollo Ma Sofia Cajes", "SSNII", "No", "No", "Yes", "No", "Yes", "Yes", ""),
    ("13", "Baldres Jan Aletheau Alora", "SSNII", "No", "No", "Yes", "No", "Yes", "Yes", "128"),
    ("14", "Lim Siuk Yi", "SSNII", "Yes", "No", "Yes", "Yes", "Yes", "Yes", ""),
    ("15", "Liza Natasha Selvarajan", "SSNII", "No", "No", "Yes", "No", "Yes", "Yes", ""),
    ("16", "Komalatha Rajasingam", "SSNII", "No", "No", "Yes", "No", "Yes", "Yes", ""),
    ("17", "Saludares Maricar Dignadice", "SSNII", "No", "No", "Yes", "Yes", "Yes", "Yes", ""),
    ("18", "Jesslyn Handry", "SSNII", "No", "No", "Yes", "No", "Yes", "Yes", ""),
    ("19", "Nur Ashikin Binte Samsuri", "SNI", "No", "No", "No", "No", "No", "Yes", ""),
    ("20", "Quesada Jojen Grace Alarcon", "SNI", "No", "No", "No", "No", "Yes", "Yes", ""),
    ("21", "Hong Si Hui", "SNI", "Yes", "No", "No", "No", "Yes", "Yes", ""),
    ("22", "Jancy Chee Qian Shi", "SNI", "Yes", "No", "No", "No", "Yes", "Yes", ""),
    ("23", "Nurulsahida Binte Supati", "SNI", "No", "No", "No", "No", "Yes", "Yes", ""),
    ("24", "Law Hui Shi", "SNI", "Yes", "No", "No", "No", "Yes", "Yes", ""),
    ("25", "Mondejar Carmel Mae Balunsay", "SNI", "No", "No", "No", "No", "Yes", "Yes", ""),
    ("27", "Biagtan Erika Nicole Acosta", "SNI", "No", "No", "No", "No", "Yes", "Yes", ""),
    ("28", "Lau Re-Gine", "SNI", "Yes", "No", "No", "No", "No", "No", ""),
    ("29", "Leong Rui Na Regina", "SNI", "Yes", "No", "No", "No", "No", "No", ""),
    ("26", "Tiu Alyssa Angela Tamayo", "SNII", "No", "No", "No", "No", "No", "Yes", ""),
    ("30", "Syarifah Nadhrah Binte Ramlan", "SNII", "No", "No", "No", "No", "No", "Yes", ""),
    ("31", "Ellissa Vani Chandiran", "SNII", "No", "No", "No", "No", "No", "No", ""),
    ("32", "Vanessa Eyiah Anak Nyimbong", "SNII", "No", "No", "No", "No", "No", "No", ""),
    ("33", "Ei Htet Cho", "SNII", "No", "No", "No", "No", "No", "No", ""),
    ("34", "Vijia Letchumy Binti Engittaiyah", "PEN", "No", "No", "No", "No", "No", "Yes", ""),
    ("35", "Murugan Suganthi", "ENI", "No", "No", "No", "No", "No", "Yes", ""),
    ("36", "Govindaraj Prabavathi", "ENI", "No", "No", "No", "No", "No", "Yes", ""),
    ("37", "Nur Wahidah Adha Binte Mohammad Basri", "ENII", "No", "No", "No", "No", "No", "Yes", ""),
    ("38", "Macalma Marianne Pedraza", "HCA", "No", "No", "No", "No", "No", "No", ""),
    ("39", "Nurhafiza Binte Sidek", "BCA", "No", "No", "No", "No", "No", "No", ""),
    ("40", "Ambujakshy Jagadeesan", "BCA", "No", "No", "No", "No", "No", "No", ""),
    ("41", "Nurul Nabillah Binte Ismail", "ENI", "No", "No", "No", "No", "No", "Yes", ""),
    ("42", "Louise Au Lu Yi", "ENI", "Yes", "No", "No", "No", "No", "Yes", ""),
]


def _make_ward_staff() -> list[Staff]:
    return [
        Staff(
            ward_sn=row[0],
            name=row[1],
            designation=row[2],
            is_chinese_speaking=row[3],
            is_clinical_instructor=row[4],
            has_picc=row[5],
            has_grn=row[6],
            has_hlip=row[7],
            is_paeds_enabled=row[8],
            hours_per_month=row[9],
        )
        for row in WARD_STAFF_ROWS
    ]


def _make_ward_shifts() -> list[Shift]:
    return [
        Shift("A1", "07:00", "14:00", "SHIFT"),
        Shift("A5", "07:00", "15:00", "SHIFT"),
        Shift("A8", "07:00", "16:00", "SHIFT"),
        Shift("A10", "07:00", "17:00", "SHIFT"),
        Shift("P2", "12:00", "21:00", "SHIFT"),
        Shift("P7", "13:00", "21:00", "SHIFT"),
        Shift("NL12", "20:00", "08:00", "SHIFT"),
        Shift("TL", "09:00", "17:00", "TRAINING"),
        Shift("AL2", "09:00", "17:00", "LEAVE"),
        Shift("SD", "", "", "OFF"),
        Shift("DO / RD", "", "", "OFF"),
    ]


class SchemaAndLoaderTest(unittest.TestCase):
    def test_staff_parses_yes_no_booleans_and_blank_hours(self):
        olive = Staff("1", " Olive ", "ANC", "No", "Yes", "Yes", "No", "Yes", "Yes", "")
        self.assertEqual(olive.name, "Olive")
        self.assertEqual(olive.designation, StaffRank.ANC)
        self.assertFalse(olive.is_chinese_speaking)
        self.assertTrue(olive.is_clinical_instructor)
        self.assertTrue(olive.is_ssn_and_above)
        self.assertTrue(olive.is_rn)
        self.assertFalse(olive.is_en)
        self.assertEqual(olive.hours_per_month, 160.0)

        jan = Staff("13", "Baldres Jan", "SSNII", "No", "No", "Yes", "No", "Yes", "Yes", "128")
        self.assertEqual(jan.hours_per_month, 128.0)

        en = Staff("35", "Suganthi", "ENI", "No", "No", "No", "No", "No", "Yes", "")
        self.assertFalse(en.is_rn)
        self.assertTrue(en.is_en)
        self.assertFalse(en.is_ssn_and_above)

    def test_shift_infers_night_and_recovery_without_kind_column(self):
        shifts = {s.shift_id: s for s in _make_ward_shifts()}
        self.assertEqual(shifts["NL12"].kind, ShiftKind.NIGHT)
        self.assertEqual(shifts["NL12"].period, ShiftPeriod.NIGHT)
        self.assertEqual(shifts["NL12"].duration, 12.0)
        self.assertEqual(shifts["SD"].kind, ShiftKind.RECOVERY)
        self.assertEqual(shifts["SD"].period, ShiftPeriod.OFF)
        self.assertEqual(shifts["DO / RD"].kind, ShiftKind.REGULAR)
        self.assertEqual(shifts["A8"].period, ShiftPeriod.AM)
        self.assertEqual(shifts["P2"].period, ShiftPeriod.PM)
        self.assertEqual(shifts["AL2"].period, ShiftPeriod.LEAVE)
        self.assertEqual(shifts["TL"].period, ShiftPeriod.TRAINING)

    def test_parse_config_and_target_month(self):
        cfg_df = pd.DataFrame(
            [
                {
                    "Minimum staff per shift": "3",
                    "Maximum staff per shift": "6",
                    "Hours target": "160",
                    "Hours variance": "5",
                }
            ]
        )
        cfg = parse_config(cfg_df)
        self.assertEqual(cfg.min_staff_per_shift, 3)
        self.assertEqual(cfg.max_staff_per_shift, 6)
        self.assertEqual(cfg.hours_target, 160.0)
        self.assertEqual(cfg.hours_variance, 5.0)

        self.assertEqual(_resolve_target_month(today=datetime.date(2026, 10, 1)), (2026, 11))
        self.assertEqual(_resolve_target_month(today=datetime.date(2026, 12, 25)), (2027, 1))
        self.assertEqual(_resolve_target_month("2026", "11"), (2026, 11))

    def test_configurable_layer_order_disabled_and_priority_direction(self):
        from api import roster_solver as rs

        cfg_df = pd.DataFrame(
            [
                {
                    "Minimum staff per shift": "3",
                    "Maximum staff per shift": "6",
                    "Hours target": "160",
                    "Hours variance": "5",
                    "Prefer standard shifts": "No",
                    "Occasional shifts": "A1, A10",
                    "Layer order": "daily, night_recovery, monthly_hours, preceptor_pairing, weekend_off",
                    "Disabled layers": "no_pm_to_am",
                    "Higher request priority wins": "No",
                }
            ]
        )
        cfg = parse_config(cfg_df)
        self.assertFalse(cfg.prefer_standard_shifts)
        self.assertEqual(cfg.occasional_shift_ids, ("A1", "A10"))
        self.assertFalse(cfg.request_priority_higher_is_more_important)

        resolved = rs._resolve_ward_layers(cfg)
        names = [l.name for l in resolved]
        self.assertNotIn("prefer_standard_shifts", names)
        self.assertNotIn("no_pm_to_am", names)
        self.assertLess(names.index("preceptor_pairing"), names.index("weekend_off"))

        # Verify priority direction flip (:1 > :5 when higher_is_more_important=False)
        staff = _make_ward_staff()[:1]
        req = pd.DataFrame([{"Name of Staff": staff[0].name, "1": "A8:1", "2": "A8:5"}])
        _, soft_hi = rs._parse_requests(
            staff, 5, req, ["A8", "DO / RD"], ["A8"], [], None, None, "DO / RD", [], True
        )
        _, soft_lo = rs._parse_requests(
            staff, 5, req, ["A8", "DO / RD"], ["A8"], [], None, None, "DO / RD", [], False
        )
        w_hi = {d: w for _, d, _, w in soft_hi}
        w_lo = {d: w for _, d, _, w in soft_lo}
        self.assertGreater(w_hi[2], w_hi[1])
        self.assertGreater(w_lo[1], w_lo[2])


class RealWardRosterSolveTest(unittest.TestCase):
    def _verify_all_ward_constraints(self, df: pd.DataFrame, staff: list[Staff], year: int, month: int):
        num_days = calendar.monthrange(year, month)[1]
        staff_by_name = {s.name: s for s in staff}
        am_ids = {"A1", "A5", "A8", "A10"}
        pm_ids = {"P2", "P7"}
        off_ids = {"SD", "DO / RD"}

        # 1. Daily staffing & skill mix
        for day in range(1, num_days + 1):
            col = str(day)
            am_staff = [staff_by_name[r["Name of Staff"]] for _, r in df.iterrows() if r[col] in am_ids]
            pm_staff = [staff_by_name[r["Name of Staff"]] for _, r in df.iterrows() if r[col] in pm_ids]
            nd_staff = [staff_by_name[r["Name of Staff"]] for _, r in df.iterrows() if r[col] == "NL12"]

            self.assertGreaterEqual(len(am_staff), 6, f"Day {day} AM < 6")
            self.assertGreaterEqual(sum(s.is_rn for s in am_staff), 3, f"Day {day} AM RN < 3")
            self.assertGreaterEqual(len(pm_staff), 6, f"Day {day} PM < 6")
            self.assertGreaterEqual(sum(s.is_rn for s in pm_staff), 3, f"Day {day} PM RN < 3")
            self.assertGreaterEqual(len(nd_staff), 4, f"Day {day} ND < 4")
            self.assertLessEqual(len(nd_staff), 5, f"Day {day} ND > 5")
            self.assertGreaterEqual(sum(s.is_rn for s in nd_staff), 3, f"Day {day} ND RN < 3")

            for label, group in [("AM", am_staff), ("PM", pm_staff), ("ND", nd_staff)]:
                self.assertGreaterEqual(sum(s.is_ssn_and_above for s in group), 1, f"Day {day} {label} SSN")
                self.assertGreaterEqual(sum(s.is_chinese_speaking for s in group), 1, f"Day {day} {label} Chinese")
                self.assertGreaterEqual(sum(s.is_paeds_enabled for s in group), 1, f"Day {day} {label} Paeds")
                self.assertGreaterEqual(sum(s.has_picc for s in group), 1, f"Day {day} {label} PICC")
                self.assertGreaterEqual(sum(s.has_hlip for s in group), 1, f"Day {day} {label} HLIP")

        # 2. Per-staff constraints
        weekends = [
            (d, d + 1)
            for d in range(1, num_days)
            if datetime.date(year, month, d).weekday() == 5
        ]
        for _, row in df.iterrows():
            name = row["Name of Staff"]
            schedule = [row[str(d)] for d in range(1, num_days + 1)]
            total_hours = row["TotalHours"]

            # Hours limits (only Baldres Jan gets 128h — not Jancy or Selvarajan!)
            is_jan = name == "Baldres Jan Aletheau Alora"
            max_h = 128 if is_jan else 160
            min_var = 8 if num_days <= 29 else 5
            self.assertLessEqual(total_hours, max_h, f"{name} exceeded {max_h}h: {total_hours}")
            self.assertGreaterEqual(total_hours, max_h - min_var, f"{name} under min hours: {total_hours}")

            # Night shift 2-block + SD + DO/RD + <= 3 cycles + no orphan last-day night
            self.assertNotEqual(schedule[-1], "NL12" if schedule[-2] != "NL12" else "__never__")
            i = 0
            nd_cycles = 0
            while i < num_days:
                if schedule[i] == "NL12":
                    self.assertLess(i + 1, num_days, f"{name} orphan ND on last day")
                    self.assertEqual(schedule[i + 1], "NL12", f"{name} single ND on day {i + 1}")
                    if i + 2 < num_days:
                        self.assertEqual(schedule[i + 2], "SD", f"{name} missing SD after ND")
                    if i + 3 < num_days:
                        self.assertEqual(schedule[i + 3], "DO / RD", f"{name} missing DO/RD after SD")
                    nd_cycles += 1
                    i += 2
                else:
                    i += 1
            self.assertLessEqual(nd_cycles, 3, f"{name} > 3 ND cycles: {nd_cycles}")

            # No PM -> AM turnaround
            for d in range(num_days - 1):
                self.assertFalse(
                    schedule[d] in pm_ids and schedule[d + 1] in am_ids,
                    f"{name} PM->AM on days {d + 1}->{d + 2}",
                )

            # At least 2 full weekends off
            wknd_off_count = sum(
                1 for sat, sun in weekends if schedule[sat - 1] in off_ids and schedule[sun - 1] in off_ids
            )
            self.assertGreaterEqual(wknd_off_count, 2, f"{name} < 2 weekends off: {wknd_off_count}")

            # Named staff rules
            if "komalatha" in name.lower():
                self.assertEqual(sum(s in pm_ids for s in schedule), 0)
            if "wei loon" in name.lower():
                self.assertLessEqual(sum(s in pm_ids for s in schedule), 3)
                self.assertLessEqual(nd_cycles, 1)
            if is_jan:
                for d in range(1, num_days + 1):
                    if datetime.date(year, month, d).weekday() in {4, 5, 6}:
                        self.assertIn(schedule[d - 1], off_ids, f"Jan working on Fri-Sun day {d}")
            if "babylyn" in name.lower():
                self.assertLessEqual(nd_cycles, 2)
            if "christina" in name.lower():
                for d in range(1, num_days + 1):
                    if datetime.date(year, month, d).weekday() in {5, 6}:
                        self.assertNotIn(schedule[d - 1], pm_ids, f"Christina PM on weekend day {d}")

        # 3. Louise & Nabillah paired with Alicia >= 3 days per full calendar week
        indexed = df.set_index("Name of Staff")
        def _period(code: str) -> str:
            if code in am_ids:
                return "AM"
            if code in pm_ids:
                return "PM"
            if code == "NL12":
                return "ND"
            return "OFF"

        for week_days in _full_calendar_weeks(year, month, num_days):
            for student in ("Louise Au Lu Yi", "Nurul Nabillah Binte Ismail"):
                paired = sum(
                    1
                    for d in week_days
                    if _period(indexed.loc[student, str(d)])
                    == _period(indexed.loc["Alicia Ngu Ning Ning", str(d)])
                    != "OFF"
                )
                self.assertGreaterEqual(paired, 3, f"{student} paired < 3 days with Alicia in week {week_days}")

    def test_real_42_staff_ward_solves_all_constraints_for_jan_2027(self):
        staff = _make_ward_staff()
        shifts = _make_ward_shifts()
        requests_df = pd.DataFrame([{"Name of Staff": s.name} for s in staff])
        config = RosterConfig(min_staff_per_shift=3, max_staff_per_shift=6, hours_target=160, hours_variance=5)

        result = solve_roster_detailed(staff, shifts, 2027, 1, requests_df, config=config)
        self.assertIsNotNone(result.dataframe, f"Failed group: {result.failed_group}")
        self.assertIsNone(result.failed_group)
        self.assertIn("preceptor_pairing", result.applied_groups)
        self.assertIn("prefer_standard_shifts", result.applied_groups)
        self._verify_all_ward_constraints(result.dataframe, staff, 2027, 1)

        # With prefer_standard_shifts enabled (default), no unrequested A1 or A10 shifts are assigned
        day_cols = [str(d) for d in range(1, 32)]
        assigned_codes = set(result.dataframe[day_cols].values.ravel().tolist())
        self.assertNotIn("A1", assigned_codes)
        self.assertNotIn("A10", assigned_codes)

    def test_real_42_staff_ward_solves_all_constraints_for_feb_2027(self):
        staff = _make_ward_staff()
        shifts = _make_ward_shifts()
        requests_df = pd.DataFrame([{"Name of Staff": s.name} for s in staff])
        config = RosterConfig(hours_target=160, hours_variance=5)

        result = solve_roster_detailed(staff, shifts, 2027, 2, requests_df, config=config)
        self.assertIsNotNone(result.dataframe, f"Failed group: {result.failed_group}")
        self.assertIsNone(result.failed_group)
        self.assertEqual(result.relaxed_groups, [])
        self.assertIn("prefer_standard_shifts", result.applied_groups)
        self._verify_all_ward_constraints(result.dataframe, staff, 2027, 2)

    def test_requested_occasional_shift_is_still_honored(self):
        staff = _make_ward_staff()
        shifts = _make_ward_shifts()
        req_rows = [{"Name of Staff": s.name} for s in staff]
        # Babylyn explicitly requests A10 on day 12
        next(r for r in req_rows if "Babylyn" in r["Name of Staff"])["12"] = "A10"
        requests_df = pd.DataFrame(req_rows)
        config = RosterConfig(min_staff_per_shift=3, max_staff_per_shift=6, hours_target=160, hours_variance=5)

        result = solve_roster_detailed(staff, shifts, 2027, 1, requests_df, config=config)
        self.assertIsNotNone(result.dataframe)
        self.assertIsNone(result.failed_group)
        indexed = result.dataframe.set_index("Name of Staff")
        self.assertEqual(indexed.loc["Babylyn Atienza Dailo", "12"], "A10")
        # Every other cell in the entire roster avoids unrequested A1 and A10
        for name, row in indexed.iterrows():
            for d in range(1, 32):
                if name == "Babylyn Atienza Dailo" and d == 12:
                    continue
                self.assertNotIn(row[str(d)], {"A1", "A10"}, f"Unexpected {row[str(d)]} for {name} day {d}")

    def test_real_42_staff_ward_honors_al2_tl_and_post_al_no_nd(self):
        staff = _make_ward_staff()
        shifts = _make_ward_shifts()
        req_rows = [{"Name of Staff": s.name} for s in staff]
        # Give Olive 5 days of AL2 (Mon 4 - Fri 8 Jan 2027) and Michael a TL day + OFF request
        req_rows[0].update({"4": "AL2", "5": "AL2", "6": "AL2", "7": "AL2", "8": "AL2"})
        req_rows[4].update({"10": "TL", "15": "OFF", "16": "A8"})
        requests_df = pd.DataFrame(req_rows)
        config = RosterConfig(min_staff_per_shift=3, max_staff_per_shift=6, hours_target=160, hours_variance=5)

        result = solve_roster_detailed(staff, shifts, 2027, 1, requests_df, config=config)
        self.assertIsNotNone(result.dataframe)
        self.assertIsNone(result.failed_group)

        olive_row = result.dataframe[result.dataframe["Name of Staff"] == "Olive Baquiano Togonon"].iloc[0]
        for d in ["4", "5", "6", "7", "8"]:
            self.assertEqual(olive_row[d], "AL2")
        # Day 9 (immediately after AL) and Day 11 (if 9-10 are Sat/Sun OFF) must not be NL12
        self.assertNotEqual(olive_row["9"], "NL12")
        if olive_row["9"] in {"SD", "DO / RD"} and olive_row["10"] in {"SD", "DO / RD"}:
            self.assertNotEqual(olive_row["11"], "NL12")

        michael_row = result.dataframe[result.dataframe["Name of Staff"] == "Toh Junzhe Michael"].iloc[0]
        self.assertEqual(michael_row["10"], "TL")
        self.assertEqual(michael_row["15"], "DO / RD")
        self.assertEqual(michael_row["16"], "A8")

    def test_anchor_codes_ml2_tl2_ccl2_ph_z_and_alicia_preceptor_fallback(self):
        staff = _make_ward_staff()
        shifts = _make_ward_shifts()
        req_rows = [{"Name of Staff": s.name} for s in staff]
        by_name = {r["Name of Staff"]: r for r in req_rows}

        # Lim Siuk Yi on ML2 (Mon 4 - Fri 8 Jan 2027), Jan on PH + CCL2, Michael on TL2
        by_name["Lim Siuk Yi"].update({"4": "ML2", "5": "ML2", "6": "ML2", "7": "ML2", "8": "ML2"})
        by_name["Baldres Jan Aletheau Alora"].update({"11": "PH", "12": "CCL2"})
        by_name["Toh Junzhe Michael"].update({"13": "TL2", "14": "TL2"})
        # Alicia on AL2 for full week 2 (Mon 11 - Fri 15 Jan 2027) -> Louise/Nabillah should fall back to other CIs
        by_name["Alicia Ngu Ning Ning"].update({"11": "AL2", "12": "AL2", "13": "AL2", "14": "AL2", "15": "AL2"})
        # Louise unavailable (Z) for full month -> 0h target, no infeasibility
        by_name["Louise Au Lu Yi"].update({str(d): "Z" for d in range(1, 32)})

        requests_df = pd.DataFrame(req_rows)
        config = RosterConfig(min_staff_per_shift=3, max_staff_per_shift=6, hours_target=160, hours_variance=5)

        result = solve_roster_detailed(staff, shifts, 2027, 1, requests_df, config=config)
        self.assertIsNotNone(result.dataframe)
        self.assertIsNone(result.failed_group)
        self.assertEqual(result.relaxed_groups, [])

        indexed = result.dataframe.set_index("Name of Staff")
        for d in ["4", "5", "6", "7", "8"]:
            self.assertEqual(indexed.loc["Lim Siuk Yi", d], "ML2")
        # Post-ML2 no ND on Sat 9 or Mon 11 (if Sat-Sun OFF)
        self.assertNotEqual(indexed.loc["Lim Siuk Yi", "9"], "NL12")
        if indexed.loc["Lim Siuk Yi", "9"] in {"SD", "DO / RD"} and indexed.loc["Lim Siuk Yi", "10"] in {"SD", "DO / RD"}:
            self.assertNotEqual(indexed.loc["Lim Siuk Yi", "11"], "NL12")

        self.assertEqual(indexed.loc["Baldres Jan Aletheau Alora", "11"], "PH")
        self.assertEqual(indexed.loc["Baldres Jan Aletheau Alora", "12"], "CCL2")
        self.assertEqual(indexed.loc["Toh Junzhe Michael", "13"], "TL2")
        self.assertEqual(indexed.loc["Toh Junzhe Michael", "14"], "TL2")
        self.assertEqual(indexed.loc["Louise Au Lu Yi", "TotalHours"], 0.0)
        self.assertTrue(all(indexed.loc["Louise Au Lu Yi", str(d)] == "Z" for d in range(1, 32)))

    def test_incremental_solver_soft_degrades_single_conflicting_layer_and_continues(self):
        """Force an impossible hard conflict in weekend_off only; verify soft degradation + downstream hard layers."""
        from api import roster_solver as rs

        staff = _make_ward_staff()
        shifts = _make_ward_shifts()
        requests_df = pd.DataFrame([{"Name of Staff": s.name} for s in staff])
        config = RosterConfig(min_staff_per_shift=3, max_staff_per_shift=6, hours_target=160, hours_variance=5)

        # Make hard weekend_off impossible by requiring Jan to work 1 Saturday inside the hard layer only
        real_weekend_hard = rs._apply_weekend_off_hard

        def impossible_weekend_hard(ctx):
            real_weekend_hard(ctx)
            # Contradict Jan's Fri-Sun fixed off from staff_restrictions (higher priority!)
            jan = next(p for p in ctx.staff if p.name == "Baldres Jan Aletheau Alora")
            ctx.model.add(ctx.shifts_map[(jan.ward_sn, 2, "A8")] == 1)
            return True

        with patch.object(rs, "_apply_weekend_off_hard", side_effect=impossible_weekend_hard):
            # Also patch layer table factory to pick up patched function
            orig_layers = rs._ward_constraint_layers

            def patched_layers():
                layers = orig_layers()
                return [
                    rs.ConstraintLayer(
                        l.name,
                        l.priority,
                        l.mandatory,
                        impossible_weekend_hard if l.name == "weekend_off" else l.apply_hard,
                        l.apply_soft,
                        l.description,
                    )
                    for l in layers
                ]

            with patch.object(rs, "_ward_constraint_layers", side_effect=patched_layers):
                result = solve_roster_detailed(staff, shifts, 2027, 1, requests_df, config=config)

        self.assertIsNotNone(result.dataframe)
        # Only weekend_off was relaxed; downstream layers STILL applied HARD!
        self.assertEqual(result.relaxed_groups, ["weekend_off"])
        self.assertEqual(result.skipped_groups, [])
        self.assertIn("staff_restrictions", result.applied_groups)
        self.assertIn("post_nd_pm", result.applied_groups)
        self.assertIn("no_pm_to_am", result.applied_groups)
        self.assertIn("preceptor_pairing", result.applied_groups)
        # And the soft-degraded weekend_off achieved 0 actual violations!
        self.assertEqual(result.violations, [])

    def test_probation_staff_excluded_from_headcount(self):
        staff = _make_ward_staff()
        # Mark one extra probation staff member
        staff.append(
            Staff("99", "Probation Nurse", "ANC", "Yes", "No", "Yes", "Yes", "Yes", "Yes", "160", is_probation=True)
        )
        shifts = _make_ward_shifts()
        requests_df = pd.DataFrame([{"Name of Staff": s.name} for s in staff])
        config = RosterConfig(min_staff_per_shift=3, max_staff_per_shift=6, hours_target=160, hours_variance=5)

        result = solve_roster_detailed(staff, shifts, 2027, 1, requests_df, config=config)
        self.assertIsNotNone(result.dataframe)
        self.assertEqual(result.summary["total_staff"], 43)
        self.assertEqual(result.summary["countable_staff"], 42)
        self.assertGreaterEqual(result.summary["am_daily_min"], 6)
        self.assertGreaterEqual(result.summary["pm_daily_min"], 6)
        self.assertLessEqual(result.summary["nd_daily_max"], 5)

    def test_flask_api_routes_dry_run_and_health(self):
        client = app.test_client()
        home_resp = client.get("/")
        self.assertEqual(home_resp.status_code, 200)
        self.assertIn("text/html", home_resp.content_type)
        home_html = home_resp.get_data(as_text=True)
        self.assertIn("Ward 62 Nurse Roster", home_html)
        self.assertIn('href="/guide"', home_html)
        self.assertIn("viewport", home_html)

        for guide_path in ("/guide", "/tutorial"):
            guide_resp = client.get(guide_path)
            self.assertEqual(guide_resp.status_code, 200)
            self.assertIn("text/html", guide_resp.content_type)
            self.assertIn("How to Use the Roster Planner", guide_resp.get_data(as_text=True))

        health_resp = client.get("/health")
        self.assertEqual(health_resp.status_code, 200)
        self.assertEqual(health_resp.get_json(), {"status": "ok"})

        staff = _make_ward_staff()
        shifts = _make_ward_shifts()
        requests_df = pd.DataFrame([{"Name of Staff": s.name} for s in staff])
        mock_loader = MagicMock()
        mock_loader.load_roster_config.return_value = RosterConfig()
        mock_loader.load_staff.return_value = staff
        mock_loader.load_shifts.return_value = shifts
        mock_loader.load_requests.return_value = requests_df
        mock_loader.load_saved_roster.return_value = [
            {"name": "Olive Baquiano Togonon", "days": {"1": "A8", "2": "P2"}, "total_hours": 160.0}
        ]

        with patch("api.index.SpreadsheetLoader", return_value=mock_loader):
            saved_resp = client.get("/api/roster?year=2027&month=1")
            self.assertEqual(saved_resp.status_code, 200)
            saved_payload = saved_resp.get_json()
            self.assertEqual(saved_payload["sheet_title"], "Roster_2027_01")
            self.assertEqual(len(saved_payload["roster"]), 1)

            resp = client.get("/api?year=2027&month=1&dry_run=1&include_roster=1")
            self.assertEqual(resp.status_code, 200)
            payload = resp.get_json()
            self.assertEqual(payload["status"], "ok")
            self.assertTrue(payload["dry_run"])
            self.assertIsNone(payload["failed_group"])
            self.assertEqual(len(payload["roster"]), 42)
            mock_loader.write_roster.assert_not_called()


if __name__ == "__main__":
    unittest.main()
