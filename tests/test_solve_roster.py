import unittest
from types import SimpleNamespace
from typing import cast
from unittest.mock import patch

import pandas as pd
from ortools.sat.python import cp_model

from api.index import solve_roster
from api import roster_solver
from api.schema.shift import Shift, ShiftKind
from api.schema.staff import Staff


class SolveRosterRegressionTest(unittest.TestCase):
    @staticmethod
    def _requests(name="A"):
        return pd.DataFrame([{"Name of Staff": name}])

    @staticmethod
    def _staff(name="A"):
        return [SimpleNamespace(ward_sn=name, name=name)]

    def test_solve_roster_handles_fractional_hours_without_type_error(self):
        staff_list = ["A"]
        shifts = [
            SimpleNamespace(shift_id="NL12", duration=12.0, shift_type="SHIFT"),
            SimpleNamespace(shift_id="SD", duration=0.0, shift_type="OFF"),
        ]
        requests_df = self._requests()

        result = solve_roster(cast(list[Staff], staff_list), cast(list[Shift], shifts), 2025, 2, requests_df)

        self.assertIsNone(result)

    def test_staged_solve_without_night_shifts_is_feasible(self):
        shifts = [
            SimpleNamespace(shift_id="D8", duration=8.0, shift_type="SHIFT"),
            SimpleNamespace(shift_id="OFF", duration=0.0, shift_type="OFF"),
        ]

        result = roster_solver.solve_roster_detailed(
            cast(list[Staff], self._staff()),
            cast(list[Shift], shifts),
            2025,
            2,
            self._requests(),
        )

        if result.dataframe is None:
            self.fail("Expected a feasible roster dataframe")
        dataframe = result.dataframe
        self.assertEqual(result.applied_groups, ["daily", "night_recovery", "monthly_hours"])
        self.assertIsNone(result.failed_group)
        self.assertEqual(dataframe.loc[0, "TotalHours"], 160)
        self.assertTrue(
            all(dataframe.loc[0, str(day)] in {"D8", "OFF"} for day in range(1, 29))
        )

    def test_detailed_solve_reports_infeasible_group(self):
        result = roster_solver.solve_roster_detailed(
            cast(list[Staff], self._staff()),
            cast(list[Shift], []),
            2025,
            2,
            self._requests(),
        )

        self.assertIsNone(result.dataframe)
        self.assertEqual(result.applied_groups, [])
        self.assertEqual(result.failed_group, "daily")

    def test_detailed_solve_preserves_last_feasible_roster_after_later_group_fails(self):
        shifts = [
            SimpleNamespace(
                shift_id="NIGHT-A", duration=8.0, shift_type="SHIFT", kind=ShiftKind.NIGHT
            ),
            SimpleNamespace(
                shift_id="REST-B", duration=0.0, shift_type="OFF", kind=ShiftKind.RECOVERY
            ),
        ]
        requests = pd.DataFrame(
            [{"Name of Staff": "A", **{str(day): "NIGHT-A" for day in range(1, 29)}}]
        )
        solve_calls = []
        real_solve_model = roster_solver._solve_model

        def solve_first_model_only(model):
            if not solve_calls:
                solve_calls.append(model)
                return real_solve_model(model)
            return cp_model.CpSolver(), cp_model.INFEASIBLE

        with patch.object(roster_solver, "_solve_model", side_effect=solve_first_model_only):
            result = roster_solver.solve_roster_detailed(
                cast(list[Staff], self._staff()),
                cast(list[Shift], shifts),
                2025,
                2,
                requests,
            )

        if result.dataframe is None:
            self.fail("Expected the last feasible roster dataframe")
        dataframe = result.dataframe
        self.assertEqual(result.applied_groups, ["daily"])
        self.assertEqual(result.failed_group, "night_recovery")
        self.assertEqual(len(solve_calls), 1)
        self.assertEqual(dataframe.loc[0, "TotalHours"], 224)

    def test_semantic_shift_kinds_are_independent_of_shift_ids(self):
        shifts = [
            SimpleNamespace(
                shift_id="NIGHT-A", duration=8.0, shift_type="SHIFT", kind=ShiftKind.NIGHT
            ),
            SimpleNamespace(
                shift_id="REST-B", duration=0.0, shift_type="OFF", kind=ShiftKind.RECOVERY
            ),
        ]

        result = roster_solver.solve_roster_detailed(
            cast(list[Staff], [SimpleNamespace(ward_sn="A", name="A", hours_per_month=80)]),
            cast(list[Shift], shifts),
            2025,
            2,
            self._requests(),
        )

        self.assertEqual(result.applied_groups, ["daily", "night_recovery", "monthly_hours"])
        self.assertIsNone(result.failed_group)
        if result.dataframe is None:
            self.fail("Expected a feasible roster dataframe")
        self.assertTrue(
            set(result.dataframe.loc[0, [str(day) for day in range(1, 29)]])
            <= {"NIGHT-A", "REST-B"}
        )

    def test_shift_kind_defaults_to_regular_for_existing_construction(self):
        shift = Shift("D8", "08:00", "16:00", "SHIFT")

        self.assertEqual(shift.kind, ShiftKind.REGULAR)


if __name__ == "__main__":
    unittest.main()
