import io
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

import openpyxl

from api.fto_importer import clean_fto_cell, match_staff_name, parse_fto_excel
from api.index import app
from api.loader import RosterConfig
from api.roster_solver import solve_roster_detailed
from tests.test_ward_constraints import _make_ward_shifts, _make_ward_staff


def _build_synthetic_fto_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["STAFF REQUESTS AND FIXED ASSIGNMENTS"])
    ws.append(["Dept: W62: Isolation Ward", "", "", "", "2 to 29 NOVEMBER 2026"])
    ws.append(["S/N", "Grade", "Name", "Points", 2, 3, 4, 5, 6])
    ws.append([1, "ASSTNUC", "Toh Junzhe", 36, "A8:1*\n", "", "P7#*\n", "TL2$@\n", "AL2:1!&\n"])
    ws.append([2, "ASSTNUC", "Wai Lai Yee", 28, "", "OFF:5#!\n", "PH:5!@\n", "", "DO:1!&\n"])
    ws.append([3, "STANU1", "Leong Rui Na, Regina", 39, "P2%^\n", "", "CCL2:4@(\n", "", ""])
    ws.append([4, "HCAA", "Nurhafidza Binte Sidek", 40, "", "", "", "", "Z\n"])
    ws.append([5, "SRASNII", "Unknown External Staff", 40, "TL\n", "TL\n", "", "", ""])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class FtoImporterUnitTest(unittest.TestCase):
    def test_clean_fto_cell_strips_footnotes_and_preserves_anchors_and_priorities(self):
        self.assertEqual(clean_fto_cell("AL2:1!&\n"), ("AL2", True, True))
        self.assertEqual(clean_fto_cell("ML2\n"), ("ML2", True, True))
        self.assertEqual(clean_fto_cell("TL2#@\n"), ("TL2", True, True))
        self.assertEqual(clean_fto_cell("CCL2:4@(\n"), ("CCL2", True, True))
        self.assertEqual(clean_fto_cell("PH:5!@\n"), ("PH", True, True))
        self.assertEqual(clean_fto_cell("Z\n"), ("Z", True, True))
        self.assertEqual(clean_fto_cell("OFF:5#!\n"), ("OFF:5", False, True))
        self.assertEqual(clean_fto_cell("OFF:10\n"), ("OFF:10", False, True))
        self.assertEqual(clean_fto_cell("A8:1%\n"), ("A8:1", False, True))
        self.assertEqual(clean_fto_cell("A10##\n"), ("A10", False, True))
        self.assertEqual(clean_fto_cell("SD^\n"), ("SD", False, True))
        self.assertEqual(clean_fto_cell("  "), (None, False, True))

    def test_match_staff_name_handles_subsets_punctuation_and_typos(self):
        known = [s.name for s in _make_ward_staff()]
        self.assertEqual(match_staff_name("Toh Junzhe", known), "Toh Junzhe Michael")
        self.assertEqual(match_staff_name("Wai Lai Yee", known), "Wai Lai Yee Christina")
        self.assertEqual(match_staff_name("Leong Rui Na, Regina", known), "Leong Rui Na Regina")
        self.assertEqual(match_staff_name("Nurhafidza Binte Sidek", known), "Nurhafiza Binte Sidek")
        self.assertIsNone(match_staff_name("Syaza Rasyiqah Binte Rashid", known))

    def test_parse_synthetic_xlsx_and_flask_import_endpoint(self):
        xlsx_bytes = _build_synthetic_fto_xlsx()
        staff = _make_ward_staff()
        known = [s.name for s in staff]

        result = parse_fto_excel(xlsx_bytes, known_staff_names=known, filename="fto.xlsx")
        self.assertEqual(result.year, 2026)
        self.assertEqual(result.month, 11)
        self.assertEqual(result.days_imported, [2, 3, 4, 5, 6])
        self.assertEqual(result.matched_staff_count, 4)
        self.assertEqual(result.unmatched_staff, ["Unknown External Staff"])
        self.assertEqual(result.unrecognized_tokens, [])
        self.assertEqual(result.name_mappings["Toh Junzhe"], "Toh Junzhe Michael")

        indexed = result.requests_df.set_index("Name of Staff")
        self.assertEqual(indexed.loc["Toh Junzhe Michael", "2"], "A8:1")
        self.assertEqual(indexed.loc["Toh Junzhe Michael", "5"], "TL2")
        self.assertEqual(indexed.loc["Toh Junzhe Michael", "6"], "AL2")
        self.assertEqual(indexed.loc["Wai Lai Yee Christina", "3"], "OFF:5")
        self.assertEqual(indexed.loc["Wai Lai Yee Christina", "4"], "PH")
        self.assertEqual(indexed.loc["Nurhafiza Binte Sidek", "6"], "Z")

        # Verify Flask upload endpoint (dry_run=1 does not write; dry_run=0 writes)
        client = app.test_client()
        mock_loader = MagicMock()
        mock_loader.load_roster_config.return_value = RosterConfig()
        mock_loader.load_staff.return_value = staff

        with patch("api.index.SpreadsheetLoader", return_value=mock_loader):
            resp = client.post(
                "/api/import-fto?dry_run=1",
                data={"file": (io.BytesIO(xlsx_bytes), "fto.xlsx")},
                content_type="multipart/form-data",
            )
            self.assertEqual(resp.status_code, 200)
            payload = resp.get_json()
            self.assertEqual(payload["status"], "ok")
            self.assertTrue(payload["dry_run"])
            self.assertEqual(payload["matched_staff_count"], 4)
            mock_loader.write_requests.assert_not_called()

            resp_write = client.post(
                "/api/import-fto",
                data={"file": (io.BytesIO(xlsx_bytes), "fto.xlsx")},
                content_type="multipart/form-data",
            )
            self.assertEqual(resp_write.status_code, 200)
            mock_loader.write_requests.assert_called_once()

    def test_real_nov_2026_fto_export_imports_and_solves_all_layers(self):
        real_xls = Path("Staff_Request (2 - 29 Nov).xls")
        if not real_xls.exists():
            self.skipTest("Local gitignored FTO .xls file not present")

        staff = _make_ward_staff()
        shifts = _make_ward_shifts()
        imp = parse_fto_excel(real_xls, known_staff_names=[s.name for s in staff])

        self.assertEqual(imp.year, 2026)
        self.assertEqual(imp.month, 11)
        self.assertEqual(imp.matched_staff_count, 42)
        self.assertEqual(imp.unrecognized_tokens, [])
        self.assertEqual(imp.unmatched_staff, ["Syaza Rasyiqah Binte Rashid"])
        self.assertGreater(imp.anchor_entries, 100)
        self.assertGreater(imp.soft_request_entries, 150)

        solve_res = solve_roster_detailed(
            staff, shifts, 2026, 11, imp.requests_df, config=RosterConfig()
        )
        self.assertIsNotNone(solve_res.dataframe)
        self.assertIsNone(solve_res.failed_group)
        self.assertEqual(solve_res.relaxed_groups, [])
        self.assertEqual(solve_res.violations, [])
        self.assertGreaterEqual(solve_res.summary["soft_requests_matched"], 160)


if __name__ == "__main__":
    unittest.main()
