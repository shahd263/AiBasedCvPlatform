"""FastAPI lifespan: Playwright browser and scrape concurrency."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from playwright.async_api import async_playwright

from Core.config import settings
from Core.firebase_admin_app import init_firebase
from Infrastructure.Database.database import create_tables, seed_templates
from Utils.connection_errors import is_connection_error

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Prevents duplicate Playwright instances when uvicorn --reload is used.
    if not hasattr(app.state, "playwright"):
        app.state.playwright = await async_playwright().start()
        app.state.browser = await app.state.playwright.chromium.launch(headless=True)

    if not hasattr(app.state, "scrape_semaphore"):
        app.state.scrape_semaphore = asyncio.Semaphore(settings.MAX_CONCURRENT_SCRAPES)

    try:
        init_firebase()
        await create_tables()
        await seed_templates()
        yield
    finally:
        if hasattr(app.state, "browser"):
            try:
                await app.state.browser.close()
            except Exception as e:
                if not is_connection_error(e):
                    logger.warning("lifespan: browser.close failed: %s", e)
        if hasattr(app.state, "playwright"):
            try:
                await app.state.playwright.stop()
            except Exception as e:
                if not is_connection_error(e):
                    logger.warning("lifespan: playwright.stop failed: %s", e)
