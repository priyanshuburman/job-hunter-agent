"""Job data model."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Job:
    title: str
    company: str
    location: str
    apply_link: str
    source: str  # "linkedin", "naukri", "indeed"
    description: str = ""
    posted_date: str = ""
    yoe_required: Optional[str] = None
    match_score: int = 0  # 0-100
    key_requirements: str = ""
    is_easy_apply: bool = False
    scraped_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_sheet_row(self) -> list[str]:
        """Convert to a row for Google Sheets."""
        return [
            self.title,
            self.company,
            self.location,
            self.source,
            self.posted_date,
            self.yoe_required or "Not specified",
            self.apply_link,
            str(self.match_score),
            self.key_requirements[:200],  # Truncate for sheet
            "Easy Apply" if self.is_easy_apply else "External",
            "",  # Status column (user fills manually)
            self.scraped_at,
        ]

    @staticmethod
    def sheet_headers() -> list[str]:
        return [
            "Job Title",
            "Company",
            "Location",
            "Source",
            "Posted Date",
            "YOE Required",
            "Apply Link",
            "Match Score",
            "Key Requirements",
            "Apply Type",
            "Status",
            "Scraped At",
        ]
