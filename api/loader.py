"""Load request data from Google Sheets into pandas."""

from dataclasses import dataclass
import enum
import json
import calendar
import logging
import os
from pathlib import Path

import gspread
import pandas as pd
from dotenv import load_dotenv
from google.oauth2.service_account import Credentials

from api.schema.shift import Shift
from api.schema.staff import Staff

SPREADSHEETS_AUTH_URL = "https://www.googleapis.com/auth/spreadsheets"


class LoadMethod(enum.Enum):
	"""Enum for different loading methods."""
	GOOGLE_SHEETS = "google_sheets"
	EXCEL_FILE = "excel_file"


DEFAULT_LAYER_ORDER: tuple[str, ...] = (
	"daily",
	"night_recovery",
	"monthly_hours",
	"ward_staffing",
	"skill_mix",
	"staff_restrictions",
	"weekly_off",
	"weekend_off",
	"post_leave_no_nd",
	"post_nd_pm",
	"no_pm_to_am",
	"preceptor_pairing",
	"prefer_standard_shifts",
)

DEFAULT_OCCASIONAL_SHIFT_IDS: tuple[str, ...] = ("A1", "A10")


@dataclass
class RosterConfig:
	min_staff_per_shift: int = 6
	max_staff_per_shift: int = 14
	min_am_staff: int = 6
	min_pm_staff: int = 6
	min_nd_staff: int = 4
	max_nd_staff: int = 5
	min_rn_per_shift: int = 3
	hours_target: float = 160.0
	hours_variance: float = 5.0
	# Reversible shift-preference configuration (set prefer_standard_shifts=False or occasional_shift_ids=() to revert)
	prefer_standard_shifts: bool = True
	occasional_shift_ids: tuple[str, ...] = DEFAULT_OCCASIONAL_SHIFT_IDS
	# Configurable incremental layer pipeline
	layer_order: tuple[str, ...] = DEFAULT_LAYER_ORDER
	disabled_layers: tuple[str, ...] = ()
	mandatory_layers: tuple[str, ...] | None = None
	# Request priority direction for codes like "OFF:1" vs "OFF:5"
	request_priority_higher_is_more_important: bool = True


def _parse_csv_tuple(raw, default: tuple[str, ...]) -> tuple[str, ...]:
	if raw is None or (isinstance(raw, float) and pd.isna(raw)):
		return default
	cleaned = str(raw).strip()
	if not cleaned:
		return default
	return tuple(item.strip() for item in cleaned.split(",") if item.strip())


def _parse_optional_bool(raw, default: bool) -> bool:
	if raw is None or (isinstance(raw, float) and pd.isna(raw)):
		return default
	cleaned = str(raw).strip().lower()
	if not cleaned:
		return default
	return cleaned in {"yes", "true", "1", "y"}


def parse_config(config_df: pd.DataFrame | None) -> RosterConfig:
	"""Parse the Config worksheet DataFrame into a typed RosterConfig."""
	if config_df is None or config_df.empty:
		return RosterConfig()

	row = config_df.iloc[0]

	def _int_val(key: str, default: int) -> int:
		raw = row.get(key, default)
		if raw is None or (isinstance(raw, float) and pd.isna(raw)) or str(raw).strip() == "":
			return default
		return int(float(str(raw).strip()))

	def _float_val(key: str, default: float) -> float:
		raw = row.get(key, default)
		if raw is None or (isinstance(raw, float) and pd.isna(raw)) or str(raw).strip() == "":
			return default
		return float(str(raw).strip())

	mandatory_raw = row.get("Mandatory layers", None)
	mandatory_layers = (
		_parse_csv_tuple(mandatory_raw, ())
		if mandatory_raw is not None and not (isinstance(mandatory_raw, float) and pd.isna(mandatory_raw)) and str(mandatory_raw).strip()
		else None
	)

	return RosterConfig(
		min_staff_per_shift=_int_val("Minimum staff per shift", 6),
		max_staff_per_shift=_int_val("Maximum staff per shift", 14),
		min_am_staff=_int_val("Minimum AM staff", 6),
		min_pm_staff=_int_val("Minimum PM staff", 6),
		min_nd_staff=_int_val("Minimum ND staff", 4),
		max_nd_staff=_int_val("Maximum ND staff", 5),
		min_rn_per_shift=_int_val("Minimum RN per shift", 3),
		hours_target=_float_val("Hours target", 160.0),
		hours_variance=_float_val("Hours variance", 5.0),
		prefer_standard_shifts=_parse_optional_bool(row.get("Prefer standard shifts"), True),
		occasional_shift_ids=_parse_csv_tuple(
			row.get("Occasional shifts"), DEFAULT_OCCASIONAL_SHIFT_IDS
		),
		layer_order=_parse_csv_tuple(row.get("Layer order"), DEFAULT_LAYER_ORDER),
		disabled_layers=_parse_csv_tuple(row.get("Disabled layers"), ()),
		mandatory_layers=mandatory_layers,
		request_priority_higher_is_more_important=_parse_optional_bool(
			row.get("Higher request priority wins"), True
		),
	)


class SpreadsheetLoader:
	"""Authenticate with Google Sheets and load spreadsheet data."""

	def __init__(self):
		load_dotenv()
		api_env = Path(__file__).resolve().parent / ".env"
		if api_env.exists():
			load_dotenv(api_env)

		self.sheet_id = os.environ.get("SHEET_ID", "").strip()
		self.google_creds = os.environ.get("GOOGLE_CREDS", "").strip()
		self.client = self._authorize()

	def _authorize(self):
		if not self.google_creds:
			raise ValueError("GOOGLE_CREDS environment variable is not set")
		info = json.loads(self.google_creds)
		creds = Credentials.from_service_account_info(
			info,
			scopes=[SPREADSHEETS_AUTH_URL],
		)
		return gspread.authorize(creds)

	def _get_df_from_excel(self, file_path, sheet_name="Sheet1") -> pd.DataFrame:
		"""Load a DataFrame from an Excel file."""
		sheet = pd.read_excel(file_path, sheet_name=sheet_name)
		return pd.DataFrame(sheet)

	def _get_df_from_google_sheets(self, sheet_name="Sheet1") -> pd.DataFrame:
		"""Load a DataFrame from a Google Sheets worksheet."""
		sheet = self.client.open_by_key(self.sheet_id).worksheet(sheet_name)
		df = pd.DataFrame(sheet.get_all_records())
		df.columns = [str(col).strip() for col in df.columns]
		return df

	def load_requests(self) -> pd.DataFrame:
		"""Load the Requests worksheet into a pandas DataFrame."""
		requests = self._get_df_from_google_sheets(sheet_name="Requests")
		if "Name of Staff" in requests.columns:
			requests["Name of Staff"] = (
				requests["Name of Staff"].astype(str).str.strip()
			)
			requests = requests[requests["Name of Staff"] != ""].reset_index(drop=True)
		return requests

	def load_staff(self, default_hours_per_month: float = 160.0) -> list[Staff]:
		"""Load the Staff worksheet into a list of Staff objects."""
		staff_df = self._get_df_from_google_sheets(sheet_name="Staff List")
		staff: list[Staff] = []
		for row in staff_df.to_dict(orient="records"):
			name = str(row.get("Name of Staff", "")).strip()
			if not name:
				continue
			staff_member = Staff(
				ward_sn=row.get("S/N", ""),
				name=name,
				designation=row.get("Designation", ""),
				is_chinese_speaking=row.get("Chinese-speaking", False),
				is_clinical_instructor=row.get("Clinical Instructor", False),
				has_picc=row.get("PICC", False),
				has_grn=row.get("GRN", False),
				has_hlip=row.get("HLIP", False),
				is_paeds_enabled=row.get("Paeds enabled", False),
				hours_per_month=row.get("Hours per month", ""),
				is_probation=row.get("Probation", False),
				default_hours_per_month=default_hours_per_month,
			)
			staff.append(staff_member)
		return staff

	def load_shifts(self) -> list[Shift]:
		"""Load shifts; the optional Kind column defaults via Shift inference."""
		shifts_df = self._get_df_from_google_sheets(sheet_name="Shifts")
		shifts: list[Shift] = []

		for row in shifts_df.to_dict(orient="records"):
			shift_id = str(row.get("ShiftID", "")).strip()
			if not shift_id:
				continue
			try:
				kind = row.get("Kind", None)
				if kind is not None and (pd.isna(kind) or not str(kind).strip()):
					kind = None
				shift = Shift(
					shift_id=shift_id,
					start_time=row.get("StartTime", ""),
					end_time=row.get("EndTime", ""),
					shift_type=row.get("Type", ""),
					kind=kind,
				)
				shifts.append(shift)
			except ValueError as e:
				logging.warning("Error processing shift %s: %s", shift_id, e)

		return shifts

	def load_config(self) -> pd.DataFrame:
		"""Load general configuration parameters into a pandas DataFrame."""
		config = self._get_df_from_google_sheets(sheet_name="Config")
		return config

	def load_roster_config(self) -> RosterConfig:
		"""Load and parse the Config worksheet into a RosterConfig."""
		return parse_config(self.load_config())

	def load_saved_roster(self, year: int, month: int) -> list[dict] | None:
		"""Load an already-generated Roster_YYYY_MM worksheet if it exists."""
		spreadsheet = self.client.open_by_key(self.sheet_id)
		sheet_title = f"Roster_{year}_{month:02d}"
		try:
			sheet = spreadsheet.worksheet(sheet_title)
		except gspread.exceptions.WorksheetNotFound:
			# Fallback for legacy non-zero-padded tab titles (e.g. Roster_2027_1)
			legacy_title = f"Roster_{year}_{month}"
			if legacy_title == sheet_title:
				return None
			try:
				sheet = spreadsheet.worksheet(legacy_title)
			except gspread.exceptions.WorksheetNotFound:
				return None

		values = sheet.get_all_values()
		if len(values) < 2:
			return []

		headers = [h.strip() for h in values[0]]
		num_days = calendar.monthrange(year, month)[1]
		rows: list[dict] = []
		for raw_row in values[1:]:
			if not raw_row or not str(raw_row[0]).strip():
				continue
			padded = raw_row + [""] * max(0, len(headers) - len(raw_row))
			mapped = dict(zip(headers, padded))
			entry = {"name": str(mapped.get("Employee") or mapped.get("Name of Staff") or "").strip()}
			days: dict[str, str] = {}
			for d in range(1, num_days + 1):
				days[str(d)] = str(mapped.get(f"Day {d}") or mapped.get(str(d)) or "").strip()
			entry["days"] = days
			raw_hours = str(mapped.get("Total Hours") or mapped.get("TotalHours") or "0").strip()
			try:
				entry["total_hours"] = round(float(raw_hours), 2)
			except ValueError:
				entry["total_hours"] = 0.0
			rows.append(entry)
		return rows

	def write_requests(self, requests_df: pd.DataFrame):
		"""Overwrite the Requests worksheet with normalized request rows."""
		spreadsheet = self.client.open_by_key(self.sheet_id)
		sheet_title = "Requests"
		day_columns = [str(day) for day in range(1, 32)]
		ordered_cols = ["Name of Staff", *day_columns]
		out_df = requests_df.copy()
		for col in ordered_cols:
			if col not in out_df.columns:
				out_df[col] = ""
		out_df = out_df[ordered_cols].fillna("")

		required_rows = max(100, len(out_df) + 1)
		required_cols = len(ordered_cols)
		try:
			req_sheet = spreadsheet.worksheet(sheet_title)
			if req_sheet.row_count < required_rows or req_sheet.col_count < required_cols:
				req_sheet.resize(
					rows=max(req_sheet.row_count, required_rows),
					cols=max(req_sheet.col_count, required_cols),
				)
		except gspread.exceptions.WorksheetNotFound:
			req_sheet = spreadsheet.add_worksheet(
				title=sheet_title,
				rows=required_rows,
				cols=required_cols,
			)

		req_sheet.clear()
		req_sheet.update(
			[out_df.columns.tolist()] + out_df.values.tolist(),
			"A1",
		)

	def write_roster(self, result_df, year, month):
		"""Write a solved roster to its monthly worksheet."""
		spreadsheet = self.client.open_by_key(self.sheet_id)
		sheet_title = f"Roster_{year}_{month:02d}"
		day_columns = [
			str(day)
			for day in range(1, calendar.monthrange(year, month)[1] + 1)
		]
		sheet_df = result_df[["Name of Staff", *day_columns, "TotalHours"]].copy()
		sheet_df.columns = [
			"Employee",
			*[f"Day {day}" for day in day_columns],
			"Total Hours",
		]
		required_rows = max(100, len(sheet_df) + 1)
		required_cols = len(sheet_df.columns)
		try:
			out_sheet = spreadsheet.add_worksheet(
				title=sheet_title,
				rows=required_rows,
				cols=required_cols,
			)
		except gspread.exceptions.APIError:
			out_sheet = spreadsheet.worksheet(sheet_title)
			if out_sheet.row_count < required_rows or out_sheet.col_count < required_cols:
				out_sheet.resize(
					rows=max(out_sheet.row_count, required_rows),
					cols=max(out_sheet.col_count, required_cols),
				)

		out_sheet.clear()
		out_sheet.update(
			[sheet_df.columns.tolist()] + sheet_df.values.tolist(),
			"A1",
		)
