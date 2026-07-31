
from typing import Any
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from Core.config import settings
from api.schemas.linkedinSchema import LinkedInJobCard
import asyncio
from urllib.parse import urlencode
from playwright.async_api import Browser, TimeoutError as PlaywrightTimeoutError

class LinkedinScraperService:

    def _clean_linkedin_url(self,url: str | None) -> str | None:
        if not url:
            return None

        if "/jobs/view/" not in url:
            return url

        parsed = urlparse(url)
        path = parsed.path
        parts = path.split("/")
        if len(parts) < 4:
            return url

        job_id = parts[-1]
        return f"https://www.linkedin.com/jobs/view/{job_id}"


    def _linkedin_fields_from_card(self, card) -> LinkedInJobCard:
        """Extract structured fields from a single LinkedIn job card."""

        def _location_line() -> str | None:
            meta = card.select_one("div.base-search-card__metadata")
            if meta:
                spans = meta.select("span.job-search-card__location")
                if len(spans) > 1:
                    line = " ".join(sp.get_text(separator=" ", strip=True) for sp in spans).strip()
                    if line:
                        return line

            loc = card.select_one("span.job-search-card__location") or (
                meta.select_one("span.job-search-card__location") if meta else None
            )
            if not loc:
                meta2 = card.select_one("div.base-search-card__metadata")
                if not meta2:
                    return None
                clone = BeautifulSoup(str(meta2), "html.parser").find("div")
                if not clone:
                    return None
                for t in clone.find_all("time"):
                    t.decompose()
                return clone.get_text(separator=" ", strip=True) or None

            parts = [loc.get_text(separator=" ", strip=True)]
            for sib in loc.find_next_siblings():
                if getattr(sib, "name", None) == "time":
                    break
                if not hasattr(sib, "get_text"):
                    continue
                if sib.name == "div" and sib.get("class"):
                    cls = " ".join(sib.get("class", [])).lower()
                    if "alumni" in cls or "insight" in cls:
                        break
                txt = sib.get_text(separator=" ", strip=True)
                if txt:
                    parts.append(txt)
            line = " ".join(p for p in parts if p).strip()
            return line or None

        title_el = card.select_one("h3.base-search-card__title") or card.find("h3")
        company_el = card.select_one("h4.base-search-card__subtitle") or card.find("h4")
        location_text = _location_line()

        time_el = (
            card.select_one("time.job-search-card__listdate")
            or card.select_one(".base-search-card__metadata time")
            or card.find("time")
        )
        posted_time = time_el.get_text(strip=True) if time_el else None

        link_el = (
            card.select_one("a.base-card__full-link")
            or card.select_one("a[href*='/jobs/view/']")
            or card.find("a")
        )

        href = link_el.get("href") if link_el else None

        if href and href.startswith("/"):
            href = "https://www.linkedin.com" + href

        href = self._clean_linkedin_url(href)

        payload = {
            "title": title_el.get_text(strip=True) if title_el else None,
            "company": company_el.get_text(strip=True) if company_el else None,
            "location": location_text,
            "posted_time": posted_time,
            "link": href,
        }

        if all(v is None for v in payload.values()):
            # logger.warning("Job card returned all-None fields — LinkedIn HTML may have changed.")
            pass

        return LinkedInJobCard.model_validate(payload)


    def _parse_linkedin_job_cards(self, html: str) -> list[LinkedInJobCard]:
        """Parse up to MAX_CARDS job cards from raw HTML (CPU-bound; run via asyncio.to_thread)."""
        soup = BeautifulSoup(html, "html.parser")
        cards = soup.find_all("div", class_="base-card")[:settings.MAX_CARDS]
        return [self._linkedin_fields_from_card(c) for c in cards]
    

    async def scrape_linkedin_jobs( self,
    browser: Browser,
    semaphore: asyncio.Semaphore,
    params: dict[str, Any],
    ) -> list[LinkedInJobCard]:
        keyword = (params["query"] or "").strip() or None
        experience_levels = params["experience_levels"]
        date_posted = params["date_posted"]
        workplace_types = params["workplace_types"]
        job_types = params["job_types"]
        location = params["location"]

        query_params: dict[str, str] = {}
        if keyword:
            query_params["keywords"] = keyword

        if experience_levels:
            query_params["f_E"] = ",".join(map(str, experience_levels))

        if date_posted in settings.DATE_POSTED_MAP:
            query_params["f_TPR"] = settings.DATE_POSTED_MAP[date_posted]

        if workplace_types:
            query_params["f_WT"] = ",".join(map(str, workplace_types))

        if job_types:
            query_params["f_JT"] = ",".join(jt.value for jt in job_types)

        if location:
            query_params["location"] = location

        url = f"https://www.linkedin.com/jobs/search/?{urlencode(query_params, doseq=True)}"

        async with semaphore:
            context = None
            try:
                context = await browser.new_context(user_agent=settings.DEFAULT_USER_AGENT)
                page = await context.new_page()
                await page.route(
                    "**/*",
                    lambda route: route.abort()
                    if route.request.resource_type in {"image", "media", "font", "stylesheet"}
                    else route.continue_(),
                )

                await page.goto(url, wait_until="domcontentloaded", timeout=15000)

                try:
                    await page.wait_for_selector("div.base-card", timeout=5000)
                except PlaywrightTimeoutError:
                    html = await page.content()
                    return await asyncio.to_thread(self._parse_linkedin_job_cards, html)

                html = await page.content()
                return await asyncio.to_thread(self._parse_linkedin_job_cards, html)

            finally:
                if context is not None:
                    await context.close()


    
