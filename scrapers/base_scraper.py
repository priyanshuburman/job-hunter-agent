"""Base scraper with shared utilities."""

import asyncio
import random
from playwright.async_api import async_playwright, Browser, Page


class BaseScraper:
    def __init__(self, config: dict):
        self.config = config
        self.scraping_config = config["scraping"]
        self.target_roles = config["target_roles"]
        self.locations = config["locations"]
        self.exclude_keywords = config.get("exclude_keywords", [])

    async def get_browser(self) -> tuple:
        """Launch a browser instance."""
        pw = await async_playwright().start()
        browser = await pw.chromium.launch(
            headless=self.scraping_config["headless"]
        )
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 800},
        )
        page = await context.new_page()
        return pw, browser, page

    async def human_delay(self):
        """Random delay to mimic human behavior."""
        delay = random.uniform(
            self.scraping_config["delay_min"],
            self.scraping_config["delay_max"],
        )
        await asyncio.sleep(delay)

    def should_exclude(self, title: str) -> bool:
        """Check if job title contains exclusion keywords."""
        title_lower = title.lower()
        for keyword in self.exclude_keywords:
            if keyword.lower() in title_lower:
                return True
        return False

    async def scrape(self) -> list:
        """Override in subclass."""
        raise NotImplementedError
