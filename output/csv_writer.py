"""CSV fallback output writer (works without Google Sheets setup)."""

import csv
import os
from datetime import datetime
from rich.console import Console

from models.job import Job

console = Console()

OUTPUT_DIR = "output_data"


class CSVWriter:
    def __init__(self, config: dict):
        self.config = config
        os.makedirs(OUTPUT_DIR, exist_ok=True)

    def write_jobs(self, jobs: list[Job]) -> int:
        """Write filtered jobs to a CSV file. Returns count of jobs written."""
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
        filename = f"{OUTPUT_DIR}/jobs_{timestamp}.csv"

        # Also maintain a master file with deduplication
        master_file = f"{OUTPUT_DIR}/all_jobs_master.csv"
        existing_links = set()

        if os.path.exists(master_file):
            with open(master_file, "r") as f:
                reader = csv.reader(f)
                next(reader, None)  # Skip header
                for row in reader:
                    if len(row) > 6:
                        existing_links.add(row[6])  # Apply Link column

        new_jobs = [j for j in jobs if j.apply_link not in existing_links]

        if not new_jobs:
            console.print("[dim]No new jobs to add (all already in master CSV)[/dim]")
            return 0

        # Write to daily file
        with open(filename, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(Job.sheet_headers())
            for job in new_jobs:
                writer.writerow(job.to_sheet_row())

        # Append to master file
        file_exists = os.path.exists(master_file)
        with open(master_file, "a", newline="") as f:
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow(Job.sheet_headers())
            for job in new_jobs:
                writer.writerow(job.to_sheet_row())

        console.print(f"[dim]CSV saved: {filename}[/dim]")
        console.print(f"[dim]Master file: {master_file}[/dim]")
        return len(new_jobs)
