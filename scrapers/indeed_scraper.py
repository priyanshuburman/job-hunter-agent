"""Indeed job scraper using Playwright."""

from typing import List
from urllib.parse import quote_plus
from playwright.async_api import Page, TimeoutError as PlaywrightTimeout
from rich.console import Console

from scrapers.base_scraper import BaseScraper
from models.job import Job

console = Console()


class IndeedScraper(BaseScraper):
    BASE_URL = "https://in.indeed.com"  # India

    def __init__(self, config: dict):
        super().__init__(config)
        self.max_pages = config["sources"]["indeed"]["max_pages"]

    async def scrape(self) -> List[Job]:
        """Scrape Indeed jobs (no login required)."""
        jobs: List[Job] = []
        pw, browser, page = await self.get_browser()

        try:
            for role in self.target_roles:
                if len(jobs) >= self.scraping_config["max_jobs_per_source"]:
                    break

                role_jobs = await self._search_role(page, role)
                jobs.extend(role_jobs)
                await self.human_delay()

        finally:
            await browser.close()
            await pw.stop()

        return jobs

    async def _search_role(self, page: Page, role: str) -> List[Job]:
        """Search for a specific role on Indeed."""
        jobs: List[Job] = []

        # Indeed URL with filters
        # fromage=1 means last 1 day
        # explvl=entry_level for entry level
        search_url = (
            f"{self.BASE_URL}/jobs"
            f"?q={quote_plus(role)}"
            f"&fromage=1"  # Last 24 hours
            f"&explvl=entry_level"
            f"&sort=date"
        )

        try:
            await page.goto(search_url, timeout=self.scraping_config["timeout"])
            await page.wait_for_load_state("domcontentloaded", timeout=10000)
            await self.human_delay()

            for page_num in range(self.max_pages):
                page_jobs = await self._extract_jobs(page)
                jobs.extend(page_jobs)

                if page_num < self.max_pages - 1:
                    has_next = await self._go_next_page(page)
                    if not has_next:
                        break
                    await self.human_delay()

        except PlaywrightTimeout:
            console.print(f"[dim]Indeed timeout for: {role}[/dim]")
        except Exception as e:
            console.print(f"[dim]Indeed error for {role}: {e}[/dim]")

        return jobs

    async def _extract_jobs(self, page: Page) -> List[Job]:
        """Extract jobs from Indeed search results."""
        jobs: List[Job] = []

        try:
            await page.wait_for_selector(".job_seen_beacon, .jobsearch-ResultsList", timeout=5000)
            cards = await page.query_selector_all(".job_seen_beacon, .result")

            for card in cards[:15]:
                try:
                    # Title
                    title_el = await card.query_selector("h2.jobTitle a, .jobTitle a")
                    title = ""
                    link = ""
                    if title_el:
                        title_span = await title_el.query_selector("span")
                        title = (await title_span.inner_text()).strip() if title_span else (await title_el.inner_text()).strip()
                        href = await title_el.get_attribute("href")
                        link = f"{self.BASE_URL}{href}" if href and not href.startswith("http") else (href or "")

                    if not title or self.should_exclude(title):
                        continue

                    # Company
                    company_el = await card.query_selector("[data-testid='company-name'], .companyName")
                    company = (await company_el.inner_text()).strip() if company_el else ""

                    # Location
                    location_el = await card.query_selector("[data-testid='text-location'], .companyLocation")
                    location = (await location_el.inner_text()).strip() if location_el else ""

                    # Posted date
                    date_el = await card.query_selector(".date, [data-testid='myJobsStateDate']")
                    posted = (await date_el.inner_text()).strip() if date_el else ""

                    # Snippet/description
                    desc_el = await card.query_selector(".job-snippet, [data-testid='job-snippet']")
                    description = (await desc_el.inner_text()).strip() if desc_el else ""

                    # Try to get full description by clicking the card
                    full_desc = await self._get_full_description(page, card)
                    if full_desc:
                        description = full_desc

                    job = Job(
                        title=title,
                        company=company,
                        location=location,
                        apply_link=link,
                        source="Indeed",
                        description=description,
                        posted_date=posted or "Today",
                    )
                    jobs.append(job)

                except Exception:
                    continue

        except PlaywrightTimeout:
            pass
        except Exception as e:
            console.print(f"[dim]Indeed extraction error: {e}[/dim]")

        return jobs

    async def _get_full_description(self, page: Page, card) -> str:
        """Try to get full job description from side panel."""
        try:
            title_link = await card.query_selector("h2.jobTitle a, .jobTitle a")
            if title_link:
                await title_link.click()
                await page.wait_for_selector("#jobDescriptionText, .jobsearch-JobComponent-description", timeout=3000)
                desc_el = await page.query_selector("#jobDescriptionText, .jobsearch-JobComponent-description")
                if desc_el:
                    return (await desc_el.inner_text()).strip()
        except Exception:
            pass
        return ""

    async def _go_next_page(self, page: Page) -> bool:
        """Navigate to next page."""
        try:
            next_btn = await page.query_selector('a[data-testid="pagination-page-next"]')
            if not next_btn:
                next_btn = await page.query_selector('a[aria-label="Next Page"]')
            if next_btn:
                await next_btn.click()
                await page.wait_for_load_state("domcontentloaded", timeout=10000)
                return True
        except Exception:
            pass
        return False
