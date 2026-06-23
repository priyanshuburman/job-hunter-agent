"""LinkedIn job scraper using Playwright."""

import os
import asyncio
from typing import List
from urllib.parse import quote_plus
from playwright.async_api import Page, TimeoutError as PlaywrightTimeout
from rich.console import Console

from scrapers.base_scraper import BaseScraper
from models.job import Job

console = Console()


class LinkedInScraper(BaseScraper):
    BASE_URL = "https://www.linkedin.com"
    JOBS_URL = "https://www.linkedin.com/jobs/search/"

    def __init__(self, config: dict):
        super().__init__(config)
        self.email = os.getenv("LINKEDIN_EMAIL", "")
        self.password = os.getenv("LINKEDIN_PASSWORD", "")
        self.max_pages = config["sources"]["linkedin"]["max_pages"]

    async def login(self, page: Page) -> bool:
        """Log into LinkedIn."""
        if not self.email or not self.password:
            console.print("[yellow]LinkedIn credentials not set. Using public search (limited results).[/yellow]")
            return False

        try:
            await page.goto(f"{self.BASE_URL}/login", timeout=self.scraping_config["timeout"])
            await self.human_delay()

            await page.fill('#username', self.email)
            await page.fill('#password', self.password)
            await self.human_delay()

            await page.click('button[type="submit"]')
            await page.wait_for_load_state("networkidle", timeout=15000)

            # Check if login succeeded
            if "feed" in page.url or "jobs" in page.url:
                console.print("[dim]LinkedIn login successful[/dim]")
                return True
            else:
                console.print("[yellow]LinkedIn login may have triggered verification. Check manually.[/yellow]")
                return False

        except PlaywrightTimeout:
            console.print("[yellow]LinkedIn login timed out[/yellow]")
            return False

    async def scrape(self) -> List[Job]:
        """Scrape LinkedIn jobs."""
        jobs: List[Job] = []
        pw, browser, page = await self.get_browser()

        try:
            logged_in = await self.login(page)

            for role in self.target_roles:
                if len(jobs) >= self.scraping_config["max_jobs_per_source"]:
                    break

                role_jobs = await self._search_role(page, role, logged_in)
                jobs.extend(role_jobs)
                await self.human_delay()

        finally:
            await browser.close()
            await pw.stop()

        return jobs

    async def _search_role(self, page: Page, role: str, logged_in: bool) -> List[Job]:
        """Search for a specific role."""
        jobs: List[Job] = []

        # Build search URL with filters
        # f_TPR=r86400 means posted in last 24 hours
        # f_E=2 means entry level
        params = {
            "keywords": role,
            "f_TPR": "r86400",  # Last 24 hours
            "f_E": "2",  # Entry level experience
            "location": "India",
            "sortBy": "DD",  # Most recent
        }

        if logged_in:
            search_url = f"{self.BASE_URL}/jobs/search/?keywords={quote_plus(role)}&f_TPR=r86400&f_E=2&location=India&sortBy=DD"
        else:
            # Public LinkedIn jobs URL (no login needed, but limited)
            search_url = f"{self.BASE_URL}/jobs/search/?keywords={quote_plus(role)}&f_TPR=r86400&location=India&sortBy=DD"

        try:
            await page.goto(search_url, timeout=self.scraping_config["timeout"])
            await page.wait_for_load_state("networkidle", timeout=10000)
            await self.human_delay()

            for page_num in range(self.max_pages):
                page_jobs = await self._extract_jobs_from_page(page, logged_in)
                jobs.extend(page_jobs)

                # Try to go to next page
                if page_num < self.max_pages - 1:
                    has_next = await self._go_next_page(page, page_num + 2)
                    if not has_next:
                        break
                    await self.human_delay()

        except PlaywrightTimeout:
            console.print(f"[dim]LinkedIn timeout for: {role}[/dim]")
        except Exception as e:
            console.print(f"[dim]LinkedIn error for {role}: {e}[/dim]")

        return jobs

    async def _extract_jobs_from_page(self, page: Page, logged_in: bool) -> List[Job]:
        """Extract job listings from current page."""
        jobs: List[Job] = []

        # Selectors differ for logged-in vs public view
        if logged_in:
            job_cards_selector = ".jobs-search-results__list-item"
            title_selector = ".job-card-list__title"
            company_selector = ".job-card-container__primary-description"
            location_selector = ".job-card-container__metadata-item"
            link_selector = ".job-card-list__title"
        else:
            job_cards_selector = ".base-card"
            title_selector = ".base-search-card__title"
            company_selector = ".base-search-card__subtitle"
            location_selector = ".job-search-card__location"
            link_selector = ".base-card__full-link"

        try:
            await page.wait_for_selector(job_cards_selector, timeout=5000)
            cards = await page.query_selector_all(job_cards_selector)

            for card in cards[:15]:  # Limit per page
                try:
                    title_el = await card.query_selector(title_selector)
                    company_el = await card.query_selector(company_selector)
                    location_el = await card.query_selector(location_selector)
                    link_el = await card.query_selector(link_selector)

                    title = (await title_el.inner_text()).strip() if title_el else ""
                    company = (await company_el.inner_text()).strip() if company_el else ""
                    location = (await location_el.inner_text()).strip() if location_el else ""
                    link = await link_el.get_attribute("href") if link_el else ""

                    if not title or self.should_exclude(title):
                        continue

                    # Try to get job description by clicking
                    description = ""
                    if logged_in and title_el:
                        try:
                            await title_el.click()
                            await asyncio.sleep(1.5)
                            desc_el = await page.query_selector(".jobs-description__content")
                            if desc_el:
                                description = (await desc_el.inner_text()).strip()
                        except Exception:
                            pass

                    job = Job(
                        title=title,
                        company=company,
                        location=location,
                        apply_link=link if link else "",
                        source="LinkedIn",
                        description=description,
                        posted_date="Last 24 hours",
                        is_easy_apply=await self._check_easy_apply(card),
                    )
                    jobs.append(job)

                except Exception:
                    continue

        except PlaywrightTimeout:
            pass

        return jobs

    async def _check_easy_apply(self, card) -> bool:
        """Check if job has Easy Apply badge."""
        try:
            easy_apply = await card.query_selector(".job-card-container__apply-method")
            if easy_apply:
                text = await easy_apply.inner_text()
                return "easy apply" in text.lower()
        except Exception:
            pass
        return False

    async def _go_next_page(self, page: Page, page_num: int) -> bool:
        """Navigate to next page of results."""
        try:
            next_btn = await page.query_selector(f'button[aria-label="Page {page_num}"]')
            if next_btn:
                await next_btn.click()
                await page.wait_for_load_state("networkidle", timeout=10000)
                return True
        except Exception:
            pass
        return False
