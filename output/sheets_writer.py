"""Google Sheets output writer."""

import os
import gspread
from google.oauth2.service_account import Credentials
from rich.console import Console

from models.job import Job

console = Console()

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


class SheetsWriter:
    def __init__(self, config: dict):
        self.config = config
        self.sheets_config = config["google_sheets"]
        self.client = self._authenticate()

    def _authenticate(self) -> gspread.Client:
        """Authenticate with Google Sheets API."""
        creds_path = os.getenv(
            "GOOGLE_CREDENTIALS_PATH",
            self.sheets_config["credentials_file"],
        )

        if not os.path.exists(creds_path):
            raise FileNotFoundError(
                f"Google credentials not found at: {creds_path}\n"
                "See README.md for setup instructions."
            )

        credentials = Credentials.from_service_account_file(creds_path, scopes=SCOPES)
        return gspread.authorize(credentials)

    def _get_or_create_sheet(self):
        """Get existing sheet or create a new one."""
        spreadsheet_name = self.sheets_config["spreadsheet_name"]
        worksheet_name = self.sheets_config["worksheet_name"]

        try:
            spreadsheet = self.client.open(spreadsheet_name)
        except gspread.SpreadsheetNotFound:
            console.print(f"[yellow]Spreadsheet '{spreadsheet_name}' not found. Creating...[/yellow]")
            spreadsheet = self.client.create(spreadsheet_name)
            # Share with yourself
            email = self.config["profile"]["email"]
            spreadsheet.share(email, perm_type="user", role="writer")
            console.print(f"[green]Created and shared with {email}[/green]")

        # Get or create worksheet
        try:
            worksheet = spreadsheet.worksheet(worksheet_name)
        except gspread.WorksheetNotFound:
            worksheet = spreadsheet.add_worksheet(
                title=worksheet_name, rows=1000, cols=15
            )
            # Add headers
            worksheet.update("A1:L1", [Job.sheet_headers()])
            # Format header row (bold)
            worksheet.format("A1:L1", {
                "textFormat": {"bold": True},
                "backgroundColor": {"red": 0.9, "green": 0.9, "blue": 0.95},
            })

        return worksheet

    def write_jobs(self, jobs: list[Job]) -> int:
        """Write filtered jobs to Google Sheets. Returns count of new jobs added."""
        worksheet = self._get_or_create_sheet()

        # Get existing links to avoid duplicates
        existing_links = set()
        try:
            all_values = worksheet.get_all_values()
            if len(all_values) > 1:  # Has data beyond headers
                link_col_idx = Job.sheet_headers().index("Apply Link")
                existing_links = {
                    row[link_col_idx]
                    for row in all_values[1:]
                    if len(row) > link_col_idx and row[link_col_idx]
                }
        except Exception:
            pass

        # Filter out duplicates
        new_jobs = [
            job for job in jobs
            if job.apply_link and job.apply_link not in existing_links
        ]

        if not new_jobs:
            console.print("[dim]No new jobs to add (all already in sheet)[/dim]")
            return 0

        # Prepare rows
        rows = [job.to_sheet_row() for job in new_jobs]

        # Append to sheet
        worksheet.append_rows(rows, value_input_option="USER_ENTERED")

        # Auto-resize columns (best effort)
        try:
            spreadsheet = worksheet.spreadsheet
            sheet_id = worksheet.id
            spreadsheet.batch_update({
                "requests": [{
                    "autoResizeDimensions": {
                        "dimensions": {
                            "sheetId": sheet_id,
                            "dimension": "COLUMNS",
                            "startIndex": 0,
                            "endIndex": 12,
                        }
                    }
                }]
            })
        except Exception:
            pass

        return len(new_jobs)
