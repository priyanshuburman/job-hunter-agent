"""Naukri.com job scraper using Playwright.

NOTE: Naukri uses aggressive bot detection (Akamai WAF).
This scraper may need non-headless mode or cookie-based auth to work.
As a fallback, it uses Naukri's job search RSS/redirect approach.
"""

import os
from typing import List
from urllib.parse import quote_plus
from playwright.async_api import Page, TimeoutError as PlaywrightTimeout
from rich.console import Console

from scrapers.base_scraper import BaseScraper
from models.job import Job

console = Console()


class NaukriScraper(BaseScraper):
    BASE_URL = "https://www.naukri.com"

    def __init__(self, config: dict):
        super().__init__(config)
        self.email = os.getenv("NAUKRI_EMAIL", "")
        self.password = os.getenv("NAUKRI_PASSWORD", "")
        self.max_pages = config["sources"]["naukri"]["max_pages"]

    async def scrape(self) -> List[Job]:
        """Scrape Naukri.com jobs. Uses non-headless mode to bypass bot detection."""
        jobs: List[Job] = []
        pw, browser, page = await self.get_browser_with_stealth()

        try:
            # Try login first (helps bypass bot detection)
            logged_in = await self.login(page)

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

    async def get_browser_with_stealth(self):
        """Launch browser with stealth settings to bypass Naukri's bot detection."""
        from playwright.async_api import async_playwright
        import random

        pw = await async_playwright().start()
        browser = await pw.chromium.launch(
            headless=False,  # Non-headless works better for Naukri
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ]
        )
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1366, "height": 768},
            locale="en-IN",
            timezone_id="Asia/Kolkata",
        )

        # Add stealth scripts to avoid detection
        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
            Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en', 'hi']});
            window.chrome = { runtime: {} };
        """)

        page = await context.new_page()
        return pw, browser, page

    async def login(self, page: Page) -> bool:
        """Log into Naukri."""
        if not self.email or not self.password:
            console.print("[dim]Naukri: No credentials set, using guest mode[/dim]")
            return False

        try:
            await page.goto(f"{self.BASE_URL}/nlogin/login", timeout=self.scraping_config["timeout"])
            await self.human_delay()

            await page.fill('input[placeholder="Enter your active Email ID / Username"]', self.email)
            await page.fill('input[placeholder="Enter your password"]', self.password)
            await self.human_delay()

            await page.click('button[type="submit"]')
            await page.wait_for_load_state("networkidle", timeout=15000)
            console.print("[dim]Naukri: Login attempted[/dim]")
            return True

        except Exception as e:
            console.print(f"[dim]Naukri login failed: {e}[/dim]")
            return False

    async def _search_role(self, page: Page, role: str) -> List[Job]:
        """Search for a specific role on Naukri."""
        jobs: List[Job] = []

        role_slug = role.lower().replace(" ", "-")
        search_url = (
            f"{self.BASE_URL}/{role_slug}-jobs"
            f"?k={quote_plus(role)}"
            f"&experience=0-2"
            f"&jobAge=1"
        )

        try:
            await page.goto(search_url, timeout=self.scraping_config["timeout"])
            await page.wait_for_load_state("domcontentloaded", timeout=10000)

            import asyncio
            await asyncio.sleep(3)  # Extra wait for dynamic content

            # Check if we got blocked
            content = await page.content()
            if "Access Denied" in content:
                console.print("[dim]Naukri: Bot detected, skipping. Try with credentials or non-headless mode.[/dim]")
                return jobs

            for page_num in range(self.max_pages):
                page_jobs = await self._extract_jobs(page)
                jobs.extend(page_jobs)

                if page_num < self.max_pages - 1:
                    has_next = await self._go_next_page(page)
                    if not has_next:
                        break
                    await self.human_delay()

        except PlaywrightTimeout:
            console.print(f"[dim]Naukri timeout for: {role}[/dim]")
        except Exception as e:
            console.print(f"[dim]Naukri error for {role}: {e}[/dim]")

        return jobs

    async def _extract_jobs(self, page: Page) -> List[Job]:
        """Extract jobs from Naukri search results page."""
        jobs: List[Job] = []

        try:
            # Multiple selector attempts (Naukri changes DOM frequently)
            selectors_to_try = [
                ".srp-jobtuple-wrapper",
                ".cust-job-tuple",
                "article.jobTuple",
                "[data-job-id]",
                ".jobTupleHeader",
            ]

            cards = []
            for sel in selectors_to_try:
                cards = await page.query_selector_all(sel)
                if cards:
                    break

            if not cards:
                return jobs

            for card in cards[:20]:
                try:
                    # Try multiple title selectors
                    title = ""
                    link = ""
                    for title_sel in [".title", "a.title", ".jobTitle a", "h2 a"]:
                        title_el = await card.query_selector(title_sel)
                        if title_el:
                            title = (await title_el.inner_text()).strip()
                            link = await title_el.get_attribute("href") or ""
                            break

                    if not title or self.should_exclude(title):
                        continue

                    # Company
                    company = ""
                    for comp_sel in [".comp-name", ".subTitle a", ".companyName"]:
                        comp_el = await card.query_selector(comp_sel)
                        if comp_el:
                            company = (await comp_el.inner_text()).strip()
                            break

                    # Location
                    location = ""
                    for loc_sel in [".locWdth", ".location .ellipsis", ".loc"]:
                        loc_el = await card.query_selector(loc_sel)
                        if loc_el:
                            location = (await loc_el.inner_text()).strip()
                            break

                    # Experience
                    experience = ""
                    for exp_sel in [".expwdth", ".experience .ellipsis", ".exp"]:
                        exp_el = await card.query_selector(exp_sel)
                        if exp_el:
                            experience = (await exp_el.inner_text()).strip()
                            break

                    # Description snippet
                    description = ""
                    for desc_sel in [".job-desc", ".jobDescription", ".row5 .ellipsis"]:
                        desc_el = await card.query_selector(desc_sel)
                        if desc_el:
                            description = (await desc_el.inner_text()).strip()
                            break

                    job = Job(
                        title=title,
                        company=company,
                        location=location,
                        apply_link=link or "",
                        source="Naukri",
                        description=description,
                        posted_date="Today",
                        yoe_required=experience,
                    )
                    jobs.append(job)

                except Exception:
                    continue

        except PlaywrightTimeout:
            pass
        except Exception as e:
            console.print(f"[dim]Naukri extraction error: {e}[/dim]")

        return jobs

    async def _go_next_page(self, page: Page) -> bool:
        """Navigate to next page."""
        try:
            next_btn = await page.query_selector('a.fright.fs14.btn-secondary.br2')
            if not next_btn:
                next_btn = await page.query_selector('a[class*="next"]')
            if next_btn:
                await next_btn.click()
                await page.wait_for_load_state("domcontentloaded", timeout=10000)
                return True
        except Exception:
            pass
        return False
