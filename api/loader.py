"""Load request data from Google Sheets into pandas."""

import json
import calendar
import os

import gspread
import pandas as pd
from dotenv import load_dotenv
from google.oauth2.service_account import Credentials

SPREADSHEETS_AUTH_URL = "https://www.googleapis.com/auth/spreadsheets"

class SpreadsheetLoader:
	"""Authenticate with Google Sheets and load spreadsheet data."""

	def __init__(self):
		load_dotenv()
		self.sheet_id = os.environ.get("SHEET_ID", "")
		self.google_creds = os.environ.get("GOOGLE_CREDS", '''
''')
		self.client = self._authorize()

	def _authorize(self):
		info = json.loads(self.google_creds)
		creds = Credentials.from_service_account_info(
			info,
			scopes=[SPREADSHEETS_AUTH_URL],
		)
		return gspread.authorize(creds)
	
	def load_requests(self):
		"""Load the Requests worksheet into a pandas DataFrame."""
		sheet = self.client.open_by_key(self.sheet_id).worksheet("Requests")
		requests_df = pd.DataFrame(sheet.get_all_records())
		return requests_df
	
	def load_staff(self):
		"""Load the Staff worksheet into a pandas DataFrame."""
		sheet = self.client.open_by_key(self.sheet_id).worksheet("Staff List")
		staff_df = pd.DataFrame(sheet.get_all_records())
		return staff_df

	def load_shifts(self) -> pd.DataFrame:
		"""Load the Shifts worksheet into a pandas DataFrame."""
		sheet = self.client.open_by_key(self.sheet_id).worksheet("Shifts")
		shifts_df = pd.DataFrame(sheet.get_all_records())
		return shifts_df

	def load_config(self):
		"""Load general configuration parameters into a pandas DataFrame."""
		sheet = self.client.open_by_key(self.sheet_id).worksheet("Config")
		config_df = pd.DataFrame(sheet.get_all_records())
		return config_df

	def write_roster(self, result_df, year, month):
		"""Write a solved roster to its monthly worksheet."""
		spreadsheet = self.client.open_by_key(self.sheet_id)
		sheet_title = f"Roster_{year}_{month}"
		try:
			out_sheet = spreadsheet.add_worksheet(
				title=sheet_title,
				rows=max(100, len(result_df) + 1),
				cols=len(result_df.columns),
			)
		except:
			out_sheet = spreadsheet.worksheet(sheet_title)

		day_columns = [
			str(day)
			for day in range(1, calendar.monthrange(year, month)[1] + 1)
		]
		sheet_df = result_df[["StaffName", *day_columns, "TotalHours"]].copy()
		sheet_df.columns = [
			"Employee",
			*[f"Day {day}" for day in day_columns],
			"Total Hours",
		]
		out_sheet.clear()
		out_sheet.update(
			[sheet_df.columns.tolist()] + sheet_df.values.tolist(),
			"A1",
		)