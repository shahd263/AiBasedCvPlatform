import asyncio
import logging
from typing import Any, Optional

from playwright.async_api import (
    Browser,
    Error as PlaywrightError,
    Page,
    Playwright,
    TimeoutError as PlaywrightTimeoutError,
    async_playwright,
)

from Application.Exceptions.autofill_errors import (
    AuthenticationRequiredError,
    AutofillError,
    FormNotFoundError,
    NetworkInstabilityError,
)
from Application.Services.AiService import AiService
from Application.Services.AutoFillService import AutoFillService
from Application.Services.ResumeService import ResumeNotFoundError, ResumeService
from Entites.Resume import Resume
from Infrastructure.Repositories.application_repository import ApplicationRepository
from Utils.connection_errors import is_connection_error

logger = logging.getLogger(__name__)

_FILL_DEADLINE_SECONDS = 240
_REVIEW_IDLE_TIMEOUT_SECONDS = 60 * 30
_POST_NAV_PAUSE_MS = 800
_NETWORKIDLE_TIMEOUT_MS = 8000
_PAGE_GOTO_TIMEOUT_MS = 30000
_MAX_FORM_STEPS = 15
_STEP_TRANSITION_TIMEOUT_MS = 8000

_DETACHED_TASKS: set[asyncio.Task[Any]] = set()


class _Stage:
    LAUNCH = "launch"
    NAVIGATE = "navigate"
    PREPARE = "prepare"
    AUTH_CHECK = "auth_check"
    EXTRACT = "extract"
    FILL = "fill"


class RunAutofillUsecase:
    def __init__(
        self,
        auto_fill_service: AutoFillService,
        ai_service: AiService,
        resume_service: ResumeService,
        application_repo: ApplicationRepository | None = None,
    ) -> None:
        self._auto_fill_service = auto_fill_service
        self._ai_service = ai_service
        self._resume_service = resume_service
        self._application_repo = application_repo

    async def preview_autofill(self, url: str, resume_id: int) -> list[dict[str, Any]]:
        resume = await self._resume_service.get_resume_by_id(resume_id)
        if not resume:
            raise ResumeNotFoundError(resume_id)

        playwright_inst: Optional[Playwright] = None
        browser: Optional[Browser] = None
        page: Optional[Page] = None

        try:
            playwright_inst = await async_playwright().start()
            browser = await playwright_inst.chromium.launch(headless=True)
            page = await browser.new_page()

            try:
                await page.goto(url, timeout=_PAGE_GOTO_TIMEOUT_MS)
                await page.wait_for_load_state("domcontentloaded")
                try:
                    await page.wait_for_load_state("networkidle", timeout=_NETWORKIDLE_TIMEOUT_MS)
                except PlaywrightTimeoutError:
                    pass
            except (PlaywrightTimeoutError, PlaywrightError, OSError) as e:
                if is_connection_error(e):
                    raise NetworkInstabilityError(str(e)) from e
                raise NetworkInstabilityError(f"Could not load {url}: {e}") from e

            await page.wait_for_timeout(_POST_NAV_PAUSE_MS)
            await self._auto_fill_service.ensure_form_visible(page)
            await page.wait_for_timeout(_POST_NAV_PAUSE_MS)

            auth = await self._auto_fill_service.detect_auth_required(page)
            if auth.get("is_auth"):
                raise AuthenticationRequiredError(
                    f"This page requires sign-in ({auth.get('reason') or 'authentication page detected'})."
                )

            await self._auto_fill_service.make_all_inputs_visible(page)

            from Utils.form_field_inventory import extract_form_field_inventory
            inventory = await extract_form_field_inventory(page)
            actions = await self._ai_service.generate_actions_with_llm(page, resume.CvJson or {})

            if not actions:
                raise FormNotFoundError("No fillable form fields could be detected on the page.")

            label_map: dict[str, str] = {
                f.get("selector", ""): (f.get("label") or f.get("placeholder") or f.get("name") or "")
                for f in inventory
                if f.get("selector")
            }

            return [
                {
                    "selector": a.get("selector", ""),
                    "label": label_map.get(a.get("selector", "")) or a.get("label") or "",
                    "value": a.get("value"),
                    "type": a.get("type", "text"),
                    "available": bool(a.get("value")),
                }
                for a in actions
            ]
        finally:
            await self._safe_close(browser, playwright_inst)

    async def run_autofill(self, url: str, resume_id: int, overrides: list[dict] | None = None) -> dict[str, Any]:
        resume = await self._resume_service.get_resume_by_id(resume_id)
        if not resume:
            raise ResumeNotFoundError(resume_id)
        result = await self._run_autofill_session(url, resume, overrides=overrides)
        if self._application_repo is not None:
            fill = result.get("fill", {})
            succeeded = fill.get("succeeded", 0)
            failed = fill.get("failed", 0)
            status = "filled" if failed == 0 and succeeded > 0 else "partial" if succeeded > 0 else "failed"
            try:
                await self._application_repo.create(
                    user_id=resume.user_id,
                    resume_id=resume_id,
                    job_url=url,
                    status=status,
                    fields_succeeded=succeeded,
                    fields_failed=failed,
                    fields_skipped=fill.get("skipped", 0),
                    pages_filled=fill.get("pages_filled", 1),
                )
            except Exception:
                logger.warning("Failed to save application record", exc_info=True)
        return result

    async def _run_autofill_session(self, url: str, resume: Resume, overrides: list[dict] | None = None) -> dict[str, Any]:
        cv_json = resume.CvJson or {}
        stage = [_Stage.LAUNCH]
        playwright_inst: Optional[Playwright] = None
        browser: Optional[Browser] = None
        page: Optional[Page] = None
        detached = False

        try:
            async def _do_fill() -> tuple[list[dict[str, Any]], dict[str, Any]]:
                nonlocal playwright_inst, browser, page

                playwright_inst = await async_playwright().start()
                browser = await playwright_inst.chromium.launch(headless=True)
                page = await browser.new_page()

                stage[0] = _Stage.NAVIGATE
                try:
                    await page.goto(url, timeout=_PAGE_GOTO_TIMEOUT_MS)
                    await page.wait_for_load_state("domcontentloaded")
                    try:
                        await page.wait_for_load_state(
                            "networkidle", timeout=_NETWORKIDLE_TIMEOUT_MS
                        )
                    except PlaywrightTimeoutError:
                        pass
                except (PlaywrightTimeoutError, PlaywrightError, OSError) as e:
                    if is_connection_error(e):
                        raise NetworkInstabilityError(
                            "The connection to the application page was interrupted. "
                            "Please check your network and try again."
                        ) from e
                    raise NetworkInstabilityError(
                        f"Could not load {url}: {e}"
                    ) from e

                await page.wait_for_timeout(_POST_NAV_PAUSE_MS)

                stage[0] = _Stage.PREPARE
                await self._auto_fill_service.ensure_form_visible(page)
                await page.wait_for_timeout(_POST_NAV_PAUSE_MS)

                stage[0] = _Stage.AUTH_CHECK
                auth = await self._auto_fill_service.detect_auth_required(page)
                if auth.get("is_auth"):
                    raise AuthenticationRequiredError(
                        "This application requires sign-in before it can be filled "
                        f"({auth.get('reason') or 'authentication page detected'}). "
                        "Autofill is not supported for pages that require authentication."
                    )

                await self._auto_fill_service.handle_dynamic_sections(page, cv_json)
                await self._auto_fill_service.make_all_inputs_visible(page)

                stage[0] = _Stage.EXTRACT
                if overrides:
                    first_actions = overrides
                else:
                    first_actions = await self._ai_service.generate_actions_with_llm(
                        page, cv_json
                    )
                if not first_actions:
                    raise FormNotFoundError(
                        "No fillable form fields could be detected on the page."
                    )

                stage[0] = _Stage.FILL
                return await self._run_multi_step_fill(page, resume, first_actions)

            try:
                actions, fill_dict = await asyncio.wait_for(
                    _do_fill(), timeout=_FILL_DEADLINE_SECONDS
                )
            except asyncio.TimeoutError as e:
                if stage[0] in (_Stage.LAUNCH, _Stage.NAVIGATE):
                    raise NetworkInstabilityError(
                        f"Page failed to load within {_FILL_DEADLINE_SECONDS}s."
                    ) from e
                raise FormNotFoundError(
                    f"Form could not be filled within {_FILL_DEADLINE_SECONDS}s "
                    f"(stage: {stage[0]})."
                ) from e
            except Exception as e:
                logger.error("Autofill fill exception (stage=%s): %s", stage[0], e, exc_info=True)
                if is_connection_error(e):
                    raise NetworkInstabilityError(
                        "A network or browser connection error occurred while filling "
                        "the form. Please check your connection and try again."
                    ) from e
                raise

            pages = fill_dict.get("pages_filled", 1)
            pages_label = f"{pages} page{'s' if pages != 1 else ''}"
            msg = (
                f"Form filled across {pages_label}. "
                "Review the browser window and submit when ready."
            )
            if fill_dict.get("failed"):
                msg = (
                    f"Form partially filled across {pages_label} "
                    f"({fill_dict.get('succeeded', 0)} ok, "
                    f"{fill_dict.get('failed', 0)} failed). "
                    "Review and complete in the browser window."
                )

            self._schedule_detached_cleanup(playwright_inst, browser, page)
            detached = True

            return {
                "ok": True,
                "actions": actions,
                "fill": fill_dict,
                "message": msg,
            }
        finally:
            if not detached:
                await self._safe_close(browser, playwright_inst)

    async def _run_multi_step_fill(
        self,
        page: Page,
        resume: Resume,
        first_actions: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Fill a (possibly) multi-page form, advancing via Next until the final step."""
        all_actions: list[dict[str, Any]] = []
        all_items: list[dict[str, Any]] = []
        total_succeeded = 0
        total_failed = 0
        total_skipped = 0
        pages_filled = 0
        visited_signatures: set[str] = set()

        actions_for_step: list[dict[str, Any]] = first_actions

        for step in range(1, _MAX_FORM_STEPS + 1):
            if page.is_closed():
                logger.warning("Multi-step fill stopped: browser page was closed.")
                break

            try:
                await self._auto_fill_service.scroll_form_into_view(page)

                if actions_for_step is None:
                    actions_for_step = await self._ai_service.generate_actions_with_llm(
                        page, cv_json
                    )

                if actions_for_step:
                    fill_result = await self._auto_fill_service.fill_form(
                        page, actions_for_step, resume.file_path, resume.file_name
                    )
            except Exception as e:
                if is_connection_error(e) or page.is_closed():
                    if pages_filled > 0:
                        logger.warning(
                            "Connection lost after step %s; returning partial fill.", step
                        )
                        break
                    raise NetworkInstabilityError(
                        "The browser connection was lost while filling the form. "
                        "Please check your network and try again."
                    ) from e
                raise

            if actions_for_step:
                total_succeeded += fill_result.succeeded
                total_failed += fill_result.failed
                total_skipped += fill_result.skipped
                for item in fill_result.items:
                    enriched = dict(item)
                    enriched["step"] = step
                    all_items.append(enriched)
                for action in actions_for_step:
                    tagged = dict(action)
                    tagged["step"] = step
                    all_actions.append(tagged)

            try:
                pages_filled += 1

                signature_before = await self._auto_fill_service.page_field_signature(page)
                if signature_before in visited_signatures:
                    logger.info("Step %s: page signature repeated, stopping loop.", step)
                    break
                visited_signatures.add(signature_before)

                has_submit = await self._auto_fill_service.has_submit_button(page)
                clicked_next = await self._auto_fill_service.click_next_button(page)

                if not clicked_next:
                    if has_submit:
                        logger.info(
                            "Step %s: final step (Submit detected, no Next).", step
                        )
                    else:
                        logger.info(
                            "Step %s: no Next/Submit button found; assuming form complete.",
                            step,
                        )
                    break

                advanced = await self._auto_fill_service.wait_for_step_change(
                    page, signature_before, timeout_ms=_STEP_TRANSITION_TIMEOUT_MS
                )
                if not advanced:
                    logger.info(
                        "Step %s: clicked Next but page did not change; stopping.", step
                    )
                    break

                actions_for_step = None
            except Exception as e:
                if is_connection_error(e) or page.is_closed():
                    if pages_filled > 0 or total_succeeded > 0:
                        logger.warning(
                            "Connection lost during step %s navigation; returning partial fill.",
                            step,
                        )
                        break
                    raise NetworkInstabilityError(
                        "The browser connection was lost while navigating the form. "
                        "Please check your network and try again."
                    ) from e
                raise

        fill_dict: dict[str, Any] = {
            "succeeded": total_succeeded,
            "failed": total_failed,
            "skipped": total_skipped,
            "items": all_items,
            "pages_filled": pages_filled,
            "all_succeeded": total_failed == 0
            and total_skipped == 0
            and total_succeeded > 0,
        }
        return all_actions, fill_dict

    @staticmethod
    async def _safe_close(
        browser: Optional[Browser], playwright_inst: Optional[Playwright]
    ) -> None:
        if browser is not None:
            try:
                await browser.close()
            except Exception:
                logger.debug("safe_close: browser.close failed", exc_info=True)
        if playwright_inst is not None:
            try:
                await playwright_inst.stop()
            except Exception:
                logger.debug("safe_close: playwright.stop failed", exc_info=True)

    @classmethod
    def _schedule_detached_cleanup(
        cls,
        playwright_inst: Optional[Playwright],
        browser: Optional[Browser],
        page: Optional[Page],
    ) -> None:
        if browser is None or playwright_inst is None or page is None:
            return
        task = asyncio.create_task(
            cls._detached_cleanup(playwright_inst, browser, page)
        )
        _DETACHED_TASKS.add(task)
        task.add_done_callback(_DETACHED_TASKS.discard)

    @staticmethod
    async def _detached_cleanup(
        playwright_inst: Playwright, browser: Browser, page: Page
    ) -> None:
        closed_event = asyncio.Event()
        page.on("close", lambda *_: closed_event.set())
        try:
            if page.is_closed():
                return
            try:
                await asyncio.wait_for(
                    closed_event.wait(), timeout=_REVIEW_IDLE_TIMEOUT_SECONDS
                )
            except asyncio.TimeoutError:
                logger.info(
                    "Autofill review window timed out after %ss; closing browser.",
                    _REVIEW_IDLE_TIMEOUT_SECONDS,
                )
        finally:
            await RunAutofillUsecase._safe_close(browser, playwright_inst)
