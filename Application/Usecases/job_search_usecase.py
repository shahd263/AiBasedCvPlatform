# app/services/linkedin_service.py

from typing import Any
from Application.Services.ResumeService import ResumeNotFoundError, ResumeService
from Application.Services.linkedinScraperService import LinkedinScraperService
from Core.cache import build_cache_key , linkedin_job_cache
from api.schemas.linkedinSchema import LinkedInSearchQuery
from playwright.async_api import Browser
import asyncio


class JobSearchUsecase:
    def __init__(self, scraper: LinkedinScraperService , browser: Browser, semaphore: asyncio.Semaphore , resume_service: ResumeService):
        self.scraper = scraper
        self.browser = browser
        self.semaphore = semaphore
        self.resume_service = resume_service


    async def search(self, query_obj: LinkedInSearchQuery) -> dict[str, Any]:
        # 1. normalize input
        resume = await self.resume_service.get_resume_by_id(query_obj.cv_id)
        if not resume:
            raise ResumeNotFoundError(query_obj.cv_id)
        
        normalized = {
            "query": (resume.keyword or "").strip() if resume.keyword else None,
            "location": (query_obj.location or "").strip() if query_obj.location else resume.location if resume.location else None,
            "date_posted": query_obj.date_posted if query_obj.date_posted else None,
            "experience_levels": sorted(set(query_obj.experience_levels)) if query_obj.experience_levels else None,
            "workplace_types": sorted(set(query_obj.workplace_types)) if query_obj.workplace_types else None,
            "job_types": sorted(set(query_obj.job_types)) if query_obj.job_types else None,
        }

        # 2. build cache key
        cache_key = build_cache_key(normalized)

        # 3. check cache
        if cache_key in linkedin_job_cache:
            return linkedin_job_cache[cache_key]

        # 4. scrape if miss
        data = await self.scraper.scrape_linkedin_jobs(self.browser, self.semaphore, normalized)
        # 5. store in cache
        linkedin_job_cache[cache_key] = data
        return data