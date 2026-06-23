"""
Job Hunter - Semi-Automated Job Search Agent
Finds jobs matching your profile, filters with LLM, outputs to Google Sheets.
"""

import asyncio
import yaml
from typing import List
from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn

from scrapers.linkedin_scraper import LinkedInScraper
from scrapers.naukri_scraper import NaukriScraper
from scrapers.indeed_scraper import IndeedScraper
from filters.llm_filter import LLMFilter
from output.sheets_writer import SheetsWriter
from output.csv_writer import CSVWriter
from models.job import Job

console = Console()


def load_config() -> dict:
    with open("config.yaml", "r") as f:
        return yaml.safe_load(f)


async def scrape_jobs(config: dict) -> List[Job]:
    """Scrape jobs from all enabled sources."""
    all_jobs: List[Job] = []
    sources = config["sources"]

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:

        # LinkedIn
        if sources["linkedin"]["enabled"]:
            task = progress.add_task("[cyan]Scraping LinkedIn...", total=None)
            try:
                scraper = LinkedInScraper(config)
                jobs = await scraper.scrape()
                all_jobs.extend(jobs)
                progress.update(task, description=f"[green]LinkedIn: {len(jobs)} jobs found")
            except Exception as e:
                progress.update(task, description=f"[red]LinkedIn failed: {e}")

        # Naukri
        if sources["naukri"]["enabled"]:
            task = progress.add_task("[cyan]Scraping Naukri...", total=None)
            try:
                scraper = NaukriScraper(config)
                jobs = await scraper.scrape()
                all_jobs.extend(jobs)
                progress.update(task, description=f"[green]Naukri: {len(jobs)} jobs found")
            except Exception as e:
                progress.update(task, description=f"[red]Naukri failed: {e}")

        # Indeed
        if sources["indeed"]["enabled"]:
            task = progress.add_task("[cyan]Scraping Indeed...", total=None)
            try:
                scraper = IndeedScraper(config)
                jobs = await scraper.scrape()
                all_jobs.extend(jobs)
                progress.update(task, description=f"[green]Indeed: {len(jobs)} jobs found")
            except Exception as e:
                progress.update(task, description=f"[red]Indeed failed: {e}")

    return all_jobs


def display_results(jobs: List[Job], filtered_jobs: List[Job]):
    """Display a summary table of filtered jobs."""
    console.print(f"\n[bold]Total scraped: {len(jobs)} | Passed filters: {len(filtered_jobs)}[/bold]\n")

    if not filtered_jobs:
        console.print("[yellow]No jobs matched your criteria today. Try broadening your filters.[/yellow]")
        return

    table = Table(title="Qualified Jobs", show_lines=True)
    table.add_column("Title", style="cyan", max_width=30)
    table.add_column("Company", style="green", max_width=20)
    table.add_column("Location", max_width=15)
    table.add_column("YOE", justify="center", max_width=5)
    table.add_column("Score", justify="center", style="magenta", max_width=5)
    table.add_column("Source", max_width=10)

    for job in filtered_jobs[:20]:  # Show top 20
        table.add_row(
            job.title,
            job.company,
            job.location,
            job.yoe_required or "?",
            str(job.match_score),
            job.source,
        )

    console.print(table)


async def main():
    load_dotenv()
    console.print("[bold blue]🔍 Job Hunter Agent[/bold blue]")
    console.print("=" * 50)

    # Load config
    config = load_config()
    console.print(f"[dim]Targeting: {', '.join(config['target_roles'][:5])}...[/dim]")
    console.print(f"[dim]Max YOE: {config['profile']['max_yoe']}[/dim]")
    console.print(f"[dim]Jobs posted within: {config['scraping']['posted_within_hours']}h[/dim]\n")

    # Step 1: Scrape jobs
    console.print("[bold]Step 1: Scraping job sources...[/bold]")
    jobs = await scrape_jobs(config)
    console.print(f"[green]✓ Found {len(jobs)} raw jobs[/green]\n")

    if not jobs:
        console.print("[yellow]No jobs found. Check your internet connection and credentials.[/yellow]")
        return

    # Step 2: Filter with LLM
    console.print("[bold]Step 2: Filtering with LLM (this may take a few minutes)...[/bold]")
    llm_filter = LLMFilter(config)
    filtered_jobs = await llm_filter.filter_jobs(jobs)
    console.print(f"[green]✓ {len(filtered_jobs)} jobs passed all filters[/green]\n")

    # Step 3: Display results
    display_results(jobs, filtered_jobs)

    # Step 4: Write to Google Sheets (or CSV fallback)
    if filtered_jobs:
        console.print("\n[bold]Step 3: Saving results...[/bold]")

        # Try Google Sheets first
        sheets_ok = False
        try:
            writer = SheetsWriter(config)
            written = writer.write_jobs(filtered_jobs)
            console.print(f"[green]✓ {written} new jobs added to Google Sheets[/green]")
            sheets_ok = True
        except FileNotFoundError:
            console.print("[yellow]Google Sheets credentials not found. Using CSV fallback.[/yellow]")
        except Exception as e:
            console.print(f"[yellow]Google Sheets failed ({e}). Using CSV fallback.[/yellow]")

        # CSV fallback (always write CSV as backup too)
        csv_writer = CSVWriter(config)
        csv_written = csv_writer.write_jobs(filtered_jobs)
        if not sheets_ok:
            console.print(f"[green]✓ {csv_written} new jobs saved to CSV[/green]")
        else:
            console.print(f"[dim]Also backed up to CSV ({csv_written} jobs)[/dim]")

    console.print("\n[bold green]Done! Check your Google Sheet and apply when ready. 🚀[/bold green]")


if __name__ == "__main__":
    asyncio.run(main())
