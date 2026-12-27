"""Import WorkforceOptimizer / FTO staff request exports (.xls / .xlsx) into the Requests format.

Usage (CLI):
    python -m api.fto_importer "Staff_Request (2 - 29 Nov).xls" --dry-run
    python -m api.fto_importer "Staff_Request (2 - 29 Nov).xls" --write
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from difflib import SequenceMatcher
import io
import json
from pathlib import Path
import re
from typing import BinaryIO

import openpyxl
import pandas as pd
import xlrd

from api.roster_solver import BUILTIN_ANCHOR_CODES

# WorkforceOptimizer footnotes use shifted digit characters: )!@#$%^&*(
_FTO_CELL_RE = re.compile(
    r"^([A-Za-z][A-Za-z0-9/]*)(?::(\d+))?(?:[)!@#$%^&*(]+)?$"
)

_MONTH_NAMES = {
    "JAN": 1, "JANUARY": 1,
    "FEB": 2, "FEBRUARY": 2,
    "MAR": 3, "MARCH": 3,
    "APR": 4, "APRIL": 4,
    "MAY": 5,
    "JUN": 6, "JUNE": 6,
    "JUL": 7, "JULY": 7,
    "AUG": 8, "AUGUST": 8,
    "SEP": 9, "SEPT": 9, "SEPTEMBER": 9,
    "OCT": 10, "OCTOBER": 10,
    "NOV": 11, "NOVEMBER": 11,
    "DEC": 12, "DECEMBER": 12,
}

_PERIOD_RE = re.compile(
    r"(\d{1,2})\s*(?:([A-Za-z]+)\s*)?(?:to|-)\s*(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})",
    flags=re.IGNORECASE,
)


@dataclass
class FtoImportResult:
    requests_df: pd.DataFrame
    period_label: str | None = None
    year: int | None = None
    month: int | None = None
    days_imported: list[int] = field(default_factory=list)
    matched_staff_count: int = 0
    total_fto_rows: int = 0
    total_entries: int = 0
    anchor_entries: int = 0
    soft_request_entries: int = 0
    name_mappings: dict[str, str] = field(default_factory=dict)
    unmatched_staff: list[str] = field(default_factory=list)
    unrecognized_tokens: list[str] = field(default_factory=list)

    def to_summary_dict(self) -> dict:
        return {
            "period_label": self.period_label,
            "year": self.year,
            "month": self.month,
            "days_imported": self.days_imported,
            "matched_staff_count": self.matched_staff_count,
            "total_fto_rows": self.total_fto_rows,
            "total_entries": self.total_entries,
            "anchor_entries": self.anchor_entries,
            "soft_request_entries": self.soft_request_entries,
            "name_mappings": self.name_mappings,
            "unmatched_staff": self.unmatched_staff,
            "unrecognized_tokens": self.unrecognized_tokens,
        }


def _normalize_name(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", name.lower())
    return " ".join(cleaned.split())


def match_staff_name(
    raw_name: str,
    known_staff_names: list[str],
    fuzzy_threshold: float = 0.88,
) -> str | None:
    """Match an FTO export staff name to the canonical name in Staff List."""
    cleaned = str(raw_name).strip()
    if not cleaned:
        return None
    if not known_staff_names:
        return cleaned

    # 1. Exact match (case-insensitive)
    for known in known_staff_names:
        if known.strip().lower() == cleaned.lower():
            return known

    norm_target = _normalize_name(cleaned)
    norm_map = {known: _normalize_name(known) for known in known_staff_names}

    # 2. Exact punctuation-normalized match (e.g. "Leong Rui Na, Regina" -> "Leong Rui Na Regina")
    for known, norm_known in norm_map.items():
        if norm_known == norm_target:
            return known

    # 3. Unambiguous word-token subset match (e.g. "Toh Junzhe" -> "Toh Junzhe Michael")
    target_tokens = set(norm_target.split())
    if len(target_tokens) >= 2:
        subset_matches = [
            known
            for known, norm_known in norm_map.items()
            if target_tokens.issubset(set(norm_known.split()))
        ]
        if len(subset_matches) == 1:
            return subset_matches[0]

    # 4. High-similarity fuzzy match (e.g. "Nurhafidza Binte Sidek" -> "Nurhafiza Binte Sidek")
    scored = sorted(
        (
            (SequenceMatcher(None, norm_target, norm_known).ratio(), known)
            for known, norm_known in norm_map.items()
        ),
        key=lambda item: item[0],
        reverse=True,
    )
    if scored and scored[0][0] >= fuzzy_threshold:
        if len(scored) == 1 or scored[0][0] - scored[1][0] >= 0.05:
            return scored[0][1]

    return None


def clean_fto_cell(raw_value) -> tuple[str | None, bool, bool]:
    """Parse one FTO cell into (normalized_token, is_anchor, recognized).

    Examples:
        'AL2:1!&\\n'  -> ('AL2', True, True)
        'OFF:5#!\\n'  -> ('OFF:5', False, True)
        'A8:1%\\n'    -> ('A8:1', False, True)
        'A10)\\n'     -> ('A10', False, True)
        'SD^\\n'      -> ('SD', False, True)
        'Z\\n'        -> ('Z', True, True)
    """
    if raw_value is None:
        return None, False, True
    text = str(raw_value).strip()
    if not text:
        return None, False, True

    first_line = text.splitlines()[0].strip()
    if not first_line:
        return None, False, True

    match = _FTO_CELL_RE.match(first_line)
    if not match:
        return None, False, False

    code = match.group(1).strip().upper()
    prio = match.group(2)

    if code in BUILTIN_ANCHOR_CODES:
        return code, True, True

    if prio is not None:
        return f"{code}:{prio}", False, True
    return code, False, True


def _read_excel_grid(source: str | Path | bytes | BinaryIO, filename: str | None = None) -> list[list]:
    """Read the first worksheet of an .xls or .xlsx source into a 2D list of values."""
    if isinstance(source, (str, Path)):
        path = Path(source)
        ext = path.suffix.lower()
        data = path.read_bytes()
    elif isinstance(source, bytes):
        data = source
        ext = Path(filename).suffix.lower() if filename else ""
    else:
        data = source.read()
        ext = Path(filename).suffix.lower() if filename else ""

    # Detect format by extension or magic bytes (OLE2 Compound Document = .xls, ZIP = .xlsx)
    is_xls = ext == ".xls" or (not ext and data[:4] == b"\xd0\xcf\x11\xe0")
    if is_xls:
        wb = xlrd.open_workbook(file_contents=data)
        sh = wb.sheet_by_index(0)
        return [
            [sh.cell_value(r, c) for c in range(sh.ncols)]
            for r in range(sh.nrows)
        ]

    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    ws = wb.active
    return [list(row) for row in ws.iter_rows(values_only=True)]


def _parse_period_metadata(grid: list[list]) -> tuple[str | None, int | None, int | None]:
    for row in grid[:15]:
        for val in row:
            if not val:
                continue
            text = str(val).strip()
            m = _PERIOD_RE.search(text)
            if m:
                end_month_name = m.group(4).upper()
                year = int(m.group(5))
                month = _MONTH_NAMES.get(end_month_name)
                return text, year, month
    return None, None, None


def _parse_day_header(row: list) -> dict[int, int] | None:
    """Detect a table header row ('S/N', 'Grade', 'Name', ..., day numbers) -> {col_idx: day_int}."""
    if len(row) < 5:
        return None
    c0 = str(row[0] or "").strip().upper()
    c2 = str(row[2] or "").strip().upper()
    if c0 != "S/N" or "NAME" not in c2:
        return None

    col_to_day: dict[int, int] = {}
    for col_idx in range(4, len(row)):
        raw = row[col_idx]
        if raw is None or str(raw).strip() == "":
            continue
        try:
            day_num = int(float(str(raw).strip()))
        except ValueError:
            continue
        if 1 <= day_num <= 31:
            col_to_day[col_idx] = day_num

    return col_to_day if col_to_day else None


def parse_fto_excel(
    source: str | Path | bytes | BinaryIO,
    known_staff_names: list[str] | None = None,
    filename: str | None = None,
) -> FtoImportResult:
    """Parse a WorkforceOptimizer / FTO .xls or .xlsx export into a clean Requests DataFrame."""
    grid = _read_excel_grid(source, filename=filename)
    period_label, year, month = _parse_period_metadata(grid)

    known_names = list(known_staff_names) if known_staff_names else []
    active_day_cols: dict[int, int] = {}
    all_days_seen: set[int] = set()
    parsed_by_staff: dict[str, dict[int, str]] = {}

    name_mappings: dict[str, str] = {}
    unmatched_staff: list[str] = []
    unrecognized_tokens: set[str] = set()
    total_fto_rows = 0
    total_entries = 0
    anchor_entries = 0
    soft_request_entries = 0

    for row in grid:
        if not row or len(row) < 5:
            continue

        header_days = _parse_day_header(row)
        if header_days is not None:
            active_day_cols = header_days
            all_days_seen.update(header_days.values())
            continue

        if not active_day_cols:
            continue

        c0 = str(row[0] if row[0] is not None else "").strip()
        c1 = str(row[1] if row[1] is not None else "").strip()
        c2 = str(row[2] if row[2] is not None else "").strip()

        # Staff rows have a numeric S/N in col 0, grade in col 1, name in col 2
        if not (re.fullmatch(r"\d+(?:\.0)?", c0) and c1 and c2):
            continue

        total_fto_rows += 1
        matched_name = match_staff_name(c2, known_names)
        if matched_name is None:
            if c2 not in unmatched_staff:
                unmatched_staff.append(c2)
            continue

        if matched_name != c2:
            name_mappings[c2] = matched_name

        staff_days = parsed_by_staff.setdefault(matched_name, {})
        for col_idx, day_num in active_day_cols.items():
            if col_idx >= len(row):
                continue
            token, is_anchor, recognized = clean_fto_cell(row[col_idx])
            if not recognized:
                unrecognized_tokens.add(str(row[col_idx]).strip())
                continue
            if token is None:
                continue
            staff_days[day_num] = token
            total_entries += 1
            if is_anchor:
                anchor_entries += 1
            else:
                soft_request_entries += 1

    # Assemble clean DataFrame matching the Google Sheet "Requests" tab schema
    day_columns = [str(d) for d in range(1, 32)]
    ordered_names = known_names if known_names else list(parsed_by_staff.keys())
    rows_out = []
    for name in ordered_names:
        row_dict = {"Name of Staff": name}
        staff_days = parsed_by_staff.get(name, {})
        for d in range(1, 32):
            row_dict[str(d)] = staff_days.get(d, "")
        rows_out.append(row_dict)

    requests_df = pd.DataFrame(rows_out, columns=["Name of Staff", *day_columns])

    return FtoImportResult(
        requests_df=requests_df,
        period_label=period_label,
        year=year,
        month=month,
        days_imported=sorted(all_days_seen),
        matched_staff_count=len(parsed_by_staff),
        total_fto_rows=total_fto_rows,
        total_entries=total_entries,
        anchor_entries=anchor_entries,
        soft_request_entries=soft_request_entries,
        name_mappings=name_mappings,
        unmatched_staff=unmatched_staff,
        unrecognized_tokens=sorted(unrecognized_tokens),
    )


def main():
    parser = argparse.ArgumentParser(
        description="Import a WorkforceOptimizer / FTO Excel export into the Google Sheet Requests tab."
    )
    parser.add_argument("excel_file", help="Path to the .xls or .xlsx FTO export file")
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write the parsed requests to the Google Sheet 'Requests' tab (default is dry-run).",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Parse without connecting to Google Sheets (skips Staff List name matching).",
    )
    args = parser.parse_args()

    known_names: list[str] = []
    loader = None
    if not args.offline:
        from api.loader import SpreadsheetLoader

        loader = SpreadsheetLoader()
        staff = loader.load_staff()
        known_names = [s.name for s in staff]

    result = parse_fto_excel(args.excel_file, known_staff_names=known_names)
    summary = result.to_summary_dict()
    summary["written_to_sheets"] = False

    if args.write:
        if loader is None:
            raise ValueError("Cannot use --write together with --offline")
        loader.write_requests(result.requests_df)
        summary["written_to_sheets"] = True

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
