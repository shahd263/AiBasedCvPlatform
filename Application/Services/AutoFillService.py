import asyncio
import logging
import mimetypes
import os
import re
from dataclasses import dataclass, field
from html import unescape
from typing import Any, Literal, TypedDict

logger = logging.getLogger(__name__)

_NAME_VALUE_SELECTOR_RE = re.compile(
    r"""(?:input|select|textarea)\[name=(['"])(?P<name>.*?)\1\]"""
    r"""(?:\[value=(['"])(?P<value>.*?)\2\])?""",
    re.I,
)


class FillAction(TypedDict, total=False):
    """One field instruction produced by the LLM or rules engine."""

    selector: str
    value: Any
    type: str
    required: bool


@dataclass(frozen=True)
class AutoFillTimings:
    """Durations used across Playwright steps (tune per environment)."""

    after_zenhr_apply_ms: int = 800
    after_generic_apply_click_ms: int = 1200
    after_application_tab_ms: int = 800
    smart_select_pause_ms: int = 350
    simple_dropdown_open_ms: int = 250
    simple_dropdown_option_timeout_ms: int = 2500
    multi_select_open_ms: int = 200
    multi_select_between_ms: int = 250
    file_chooser_timeout_ms: int = 3000
    wait_selector_ms: int = 800
    wait_selector_retry_ms: int = 800
    scroll_pause_ms: int = 150
    add_row_click_sleep_s: float = 0.4
    smart_select_type_delay_ms: int = 15
    default_type_delay_ms: int = 0
    multi_select_type_delay_ms: int = 15


@dataclass
class FillFormResult:
    succeeded: int = 0
    failed: int = 0
    skipped: int = 0
    items: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "succeeded": self.succeeded,
            "failed": self.failed,
            "skipped": self.skipped,
            "items": self.items,
            "all_succeeded": self.failed == 0 and self.skipped == 0 and self.succeeded > 0,
        }


class AutoFillService:
    def __init__(self, timings: AutoFillTimings | None = None) -> None:
        self._t = timings or AutoFillTimings()

    @staticmethod
    def normalize_actions(raw: list[dict[str, Any]]) -> list[FillAction]:
        out: list[FillAction] = []
        for i, row in enumerate(raw):
            if not isinstance(row, dict):
                logger.warning("Skipping non-dict action at index %s", i)
                continue
            if "selector" not in row:
                logger.warning("Skipping action at index %s: missing selector", i)
                continue
            selector = unescape(str(row["selector"])).replace("\u00a0", " ")
            raw_value = row.get("value", "")
            if isinstance(raw_value, str):
                value: Any = AutoFillService.normalize_field_value(raw_value)
            elif raw_value is None:
                value = None
            else:
                value = raw_value
            action: FillAction = {
                "selector": selector,
                "value": value if value is not None else raw_value,
                "type": str(row.get("type", "text")),
            }
            if "required" in row:
                action["required"] = bool(row["required"])
            out.append(action)
        return out

    @staticmethod
    def normalize_field_value(value: Any) -> str | None:
        if value is None:
            return None
        text = unescape(str(value)).replace("\u00a0", " ").strip()
        return text if text else None

    @staticmethod
    def escape_selector(selector: str) -> str:
        if not selector.startswith("#"):
            return selector
        field_id = selector[1:]
        if not field_id:
            return selector
        if '"' not in field_id:
            return f'[id="{field_id}"]'
        if "'" not in field_id:
            return f"[id='{field_id}']"
        return selector

    @staticmethod
    def parse_name_value_from_selector(selector: str) -> tuple[str | None, str | None]:
        match = _NAME_VALUE_SELECTOR_RE.search(selector)
        if not match:
            return None, None
        name = match.group("name")
        value = match.group("value")
        return name, value

    _NEXT_KEYWORDS = (
        "next",
        "continue",
        "proceed",
        "save and continue",
        "save & continue",
        "next step",
        "next page",
        "next section",
        "forward",
        "go to next",
        "continue to",
    )
    _SUBMIT_KEYWORDS = (
        "submit",
        "submit application",
        "send application",
        "complete application",
        "finish application",
        "finish",
        "review and submit",
        "send",
        "apply now",
    )
    _BACK_KEYWORDS = (
        "back",
        "previous",
        "go back",
        "return",
        "cancel",
        "close",
        "save and exit",
    )

    async def _find_nav_button(self, page, kind: str) -> Any | None:
        """Return an ElementHandle for a Next or Submit button, or None."""
        try:
            handle = await page.evaluate_handle(
                """
                ({ wantKind, nextKeywords, submitKeywords, backKeywords }) => {
                    const isVisible = (el) => {
                        const s = window.getComputedStyle(el);
                        if (s.display === "none" || s.visibility === "hidden") return false;
                        if (el.disabled || el.getAttribute("aria-disabled") === "true") return false;
                        const r = el.getBoundingClientRect();
                        return r.width > 0 && r.height > 0;
                    };
                    const norm = (s) =>
                        (s || "")
                            .replace(/\\u00a0/g, " ")
                            .replace(/\\s+/g, " ")
                            .trim()
                            .toLowerCase();

                    const candidates = Array.from(
                        document.querySelectorAll(
                            'button, input[type="submit"], input[type="button"], [role="button"], a[role="button"]'
                        )
                    ).filter(isVisible);

                    let best = null;
                    let bestScore = 0;

                    for (const el of candidates) {
                        const text = norm(
                            (el.innerText || el.value || el.getAttribute("aria-label") || "") + ""
                        );
                        if (!text || text.length > 60) continue;

                        const isBack = backKeywords.some((k) => text === k || text.startsWith(k + " "));
                        if (isBack) continue;

                        const matchesSubmit = submitKeywords.some(
                            (k) => text === k || text.endsWith(" " + k) || text === k + " application"
                        );
                        const matchesNext = nextKeywords.some(
                            (k) => text === k || text.startsWith(k + " ") || text.endsWith(" " + k) || text === k
                        );

                        let score = 0;
                        if (wantKind === "submit") {
                            if (matchesSubmit && !matchesNext) score = text.length < 30 ? 3 : 2;
                            else if (matchesSubmit) score = 1;
                        } else {
                            if (matchesNext && !matchesSubmit) score = text.length < 30 ? 3 : 2;
                        }

                        if (score > bestScore) {
                            bestScore = score;
                            best = el;
                        }
                    }
                    return best;
                }
                """,
                {
                    "wantKind": kind,
                    "nextKeywords": list(self._NEXT_KEYWORDS),
                    "submitKeywords": list(self._SUBMIT_KEYWORDS),
                    "backKeywords": list(self._BACK_KEYWORDS),
                },
            )
            return handle.as_element() if handle else None
        except Exception as e:
            logger.debug("_find_nav_button(%s) failed: %s", kind, e)
            return None

    async def has_submit_button(self, page) -> bool:
        el = await self._find_nav_button(page, "submit")
        return el is not None

    async def click_next_button(self, page) -> bool:
        """Click a Next/Continue button if present. Returns True if clicked."""
        el = await self._find_nav_button(page, "next")
        if not el:
            return False
        try:
            try:
                await el.scroll_into_view_if_needed(timeout=1000)
            except Exception:
                pass
            await el.click()
            return True
        except Exception as e:
            logger.debug("click_next_button .click failed, trying force: %s", e)
            try:
                await el.click(force=True)
                return True
            except Exception as e2:
                logger.debug("click_next_button force-click failed: %s", e2)
                try:
                    await el.evaluate("node => node.click()")
                    return True
                except Exception as e3:
                    logger.warning("click_next_button all attempts failed: %s", e3)
                    return False

    async def page_field_signature(self, page) -> str:
        """Stable signature of the current page's visible form fields."""
        try:
            sig = await page.evaluate(
                """
                () => {
                    const visible = (el) => {
                        const s = window.getComputedStyle(el);
                        if (s.display === "none" || s.visibility === "hidden") return false;
                        if (el.getAttribute("aria-hidden") === "true") return false;
                        const r = el.getBoundingClientRect();
                        return r.width > 0 && r.height > 0;
                    };
                    const parts = Array.from(
                        document.querySelectorAll(
                            'input:not([type="hidden"]):not([disabled]), select:not([disabled]), textarea:not([disabled]), [role="radio"], [role="checkbox"], [role="combobox"], [role="listbox"]'
                        )
                    )
                        .filter(visible)
                        .map((el) =>
                            [
                                el.tagName.toLowerCase(),
                                el.getAttribute("type") || "",
                                el.id || "",
                                el.name || "",
                                el.getAttribute("aria-labelledby") || "",
                                el.getAttribute("aria-label") || "",
                                el.getAttribute("role") || "",
                            ].join("|")
                        );
                    parts.sort();
                    return parts.join(";");
                }
                """
            )
            return str(sig or "")
        except Exception as e:
            logger.debug("page_field_signature failed: %s", e)
            return ""

    async def wait_for_step_change(
        self,
        page,
        previous_signature: str,
        *,
        timeout_ms: int = 8000,
        poll_ms: int = 300,
    ) -> bool:
        """Wait for the visible field set to change after clicking Next."""
        try:
            await page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
        except Exception:
            pass
        try:
            await page.wait_for_load_state("networkidle", timeout=min(timeout_ms, 4000))
        except Exception:
            pass

        elapsed = 0
        while elapsed < timeout_ms:
            current = await self.page_field_signature(page)
            if current and current != previous_signature:
                return True
            await page.wait_for_timeout(poll_ms)
            elapsed += poll_ms
        return False

    async def detect_auth_required(self, page) -> dict[str, Any]:
        """Heuristically determine if the current page is a sign-in / auth page.

        Returns ``{"is_auth": bool, "reason": str, "url": str}``.
        """
        try:
            result = await page.evaluate(
                """
                () => {
                    const url = (window.location.href || "").toLowerCase();
                    const title = (document.title || "").toLowerCase();

                    const visibleField = (el) => {
                        const s = window.getComputedStyle(el);
                        if (s.display === "none" || s.visibility === "hidden") return false;
                        if (el.getAttribute("aria-hidden") === "true") return false;
                        const r = el.getBoundingClientRect();
                        return r.width > 0 && r.height > 0;
                    };

                    const inputs = Array.from(
                        document.querySelectorAll(
                            'input:not([type="hidden"]):not([disabled]), select:not([disabled]), textarea:not([disabled])'
                        )
                    ).filter(visibleField);

                    const hasPassword = inputs.some(
                        (i) => (i.type || "").toLowerCase() === "password"
                    );

                    const submitLabels = Array.from(
                        document.querySelectorAll(
                            'button, [role="button"], input[type="submit"], input[type="button"]'
                        )
                    )
                        .filter(visibleField)
                        .map((b) =>
                            ((b.innerText || b.value || b.getAttribute("aria-label") || "") + "")
                                .toLowerCase()
                                .trim()
                        )
                        .filter(Boolean)
                        .join(" | ");

                    const wellKnownAuth =
                        /accounts\\.google\\.com|login\\.microsoftonline\\.com|github\\.com\\/login|facebook\\.com\\/login|linkedin\\.com\\/(login|checkpoint|uas)|workdayjobs\\.com\\/.*\\/login|auth0\\.com|okta\\.com|appleid\\.apple\\.com|amazon\\.com\\/ap\\/signin|account\\.live\\.com|login\\.yahoo\\.com/.test(
                            url
                        );

                    const urlSignals =
                        wellKnownAuth ||
                        /(^|[\\/?&#])(login|signin|sign-in|signup|sign-up|auth|oauth|sso|consent)([\\/?&#]|$)/.test(
                            url
                        );

                    const titleSignals =
                        /\\b(sign in|log in|signin|login|sign-in|log-in|sign up|create (an )?account)\\b/.test(
                            title
                        );

                    const submitSignals =
                        /\\b(sign in|log in|login|continue with|sign up|verify|next)\\b/.test(
                            submitLabels
                        );

                    const inputCount = inputs.length;

                    if (wellKnownAuth) {
                        return {
                            is_auth: true,
                            reason: "well-known authentication provider URL",
                            url,
                        };
                    }
                    if (hasPassword && inputCount <= 4) {
                        return {
                            is_auth: true,
                            reason: "visible password field on a small form",
                            url,
                        };
                    }
                    if (urlSignals && inputCount <= 4) {
                        return {
                            is_auth: true,
                            reason: "auth-style URL with a login-shaped form",
                            url,
                        };
                    }
                    if (titleSignals && (hasPassword || (submitSignals && inputCount <= 3))) {
                        return {
                            is_auth: true,
                            reason: "sign-in title with login-shaped form",
                            url,
                        };
                    }

                    return { is_auth: false, reason: "", url };
                }
                """
            )
            if isinstance(result, dict):
                return {
                    "is_auth": bool(result.get("is_auth")),
                    "reason": str(result.get("reason") or ""),
                    "url": str(result.get("url") or ""),
                }
        except Exception as e:
            logger.debug("detect_auth_required failed: %s", e)
        return {"is_auth": False, "reason": "", "url": ""}

    async def make_all_inputs_visible(self, page) -> None:
        await page.evaluate(
            """
            () => {
                document.querySelectorAll('input, textarea, select').forEach(el => {
                    if (el.type === 'hidden') return;
                    el.style.display = 'block';
                    el.style.visibility = 'visible';
                    el.style.opacity = '1';
                    el.style.height = 'auto';
                    el.style.width = 'auto';
                    el.removeAttribute('hidden');
                    el.removeAttribute('aria-hidden');
                });
            }
        """
        )

    async def ensure_form_visible(self, page) -> None:
        form = await page.query_selector("#application, form#new_candidate")
        if form and await form.is_visible():
            return

        zenhr_apply_btn = await page.query_selector(".overview-apply-btn, .apply-btn button")
        if zenhr_apply_btn:
            try:
                await zenhr_apply_btn.click(force=True)
                await page.wait_for_timeout(self._t.after_zenhr_apply_ms)
            except Exception as e:
                logger.debug("ZenHR apply click failed: %s", e)

        keywords = (
            "apply",
            "apply now",
            "i'm interested",
            "start application",
            "apply for this job",
            "start now",
            "start application",
            "start",
        )

        buttons = await page.query_selector_all("a, button, div[role='button'], .zenhr-btn")

        for btn in buttons:
            try:
                if not await btn.is_visible():
                    continue

                text = (await btn.inner_text()).lower().strip()
                if not any(k in text for k in keywords):
                    continue

                await btn.click(force=True)
                await page.wait_for_timeout(self._t.after_generic_apply_click_ms)

                form_exists = await page.query_selector("input[name*='candidate'], #application")
                if form_exists and await form_exists.is_visible():
                    return
            except Exception as e:
                logger.debug("Apply button iteration failed: %s", e)
                continue

        app_tab = await page.query_selector("a[href='#application'], [id='application-tab']")
        if app_tab:
            try:
                await app_tab.click()
                await page.wait_for_timeout(self._t.after_application_tab_ms)
            except Exception as e:
                logger.debug("Application tab click failed: %s", e)

    async def click_add_in_section(self, page, section_keywords: list[str], count: int) -> bool:
        if count <= 1:
            return True

        try:
            all_add_btns = await page.query_selector_all(
                "button.tabular-group-add, "
                "button[id*='tabular-add-btn'], "
                "button[aria-label*='Add an entry']"
            )

            matched_btn = None
            for btn in all_add_btns:
                try:
                    label = (await btn.get_attribute("aria-label") or "").lower()
                    if any(k.lower() in label for k in section_keywords):
                        matched_btn = btn
                        break
                except Exception as e:
                    logger.debug("add-row button label read failed: %s", e)
                    continue

            if not matched_btn and all_add_btns:
                matched_btn = all_add_btns[0]

            if not matched_btn:
                return False

            for _ in range(count - 1):
                await matched_btn.scroll_into_view_if_needed()
                try:
                    await matched_btn.evaluate("el => el.click()")
                except Exception as e:
                    logger.debug("add-row evaluate click failed, using force: %s", e)
                    try:
                        await matched_btn.click(force=True)
                    except Exception as e2:
                        logger.warning("add-row click failed: %s", e2)
                        return False
                await asyncio.sleep(self._t.add_row_click_sleep_s)

            return True

        except Exception as e:
            logger.warning("click_add_in_section failed: %s", e)
            return False

    async def handle_dynamic_sections(self, page, user_data: dict[str, Any]) -> None:
        edu_list = user_data.get("education", [])
        if not isinstance(edu_list, list):
            edu_list = [edu_list]

        if edu_list:
            await self.click_add_in_section(page, ["educational", "education"], len(edu_list))

        exp_list = user_data.get("experience", [])
        if not isinstance(exp_list, list):
            exp_list = [exp_list]

        if exp_list:
            await self.click_add_in_section(page, ["experience"], len(exp_list))

    async def handle_file_upload(self, page, selector: str, file_path: str, file_name: str = "") -> bool:
        try:
            safe_selector = self.escape_selector(selector)

            display_name = file_name.strip() if file_name and file_name.strip() else os.path.basename(file_path)
            if not os.path.splitext(display_name)[1]:
                _, ext = os.path.splitext(file_path)
                if ext:
                    display_name = f"{display_name}{ext}"
            mime_type, _ = mimetypes.guess_type(display_name)
            if not mime_type:
                mime_type = "application/octet-stream"
            with open(file_path, "rb") as f:
                upload_file = {"name": display_name, "mimeType": mime_type, "buffer": f.read()}

            upload_btn = await page.query_selector(
                "button:has-text('Upload'), button:has-text('Browse'), "
                "button:has-text('Choose'), .cf-file-field button"
            )

            if upload_btn:
                try:
                    async with page.expect_file_chooser(timeout=self._t.file_chooser_timeout_ms) as fc_info:
                        await upload_btn.click()
                    file_chooser = await fc_info.value
                    await file_chooser.set_files(upload_file)
                    return True
                except Exception as e:
                    logger.debug("File chooser path failed: %s", e)

            el = await page.query_selector(safe_selector)
            if el:
                await el.set_input_files(upload_file)
                return True

            file_inputs = await page.query_selector_all("input[type='file']")
            for inp in file_inputs:
                try:
                    await inp.set_input_files(upload_file)
                    return True
                except Exception as e:
                    logger.debug("set_input_files on generic file input failed: %s", e)
                    continue

            return False

        except Exception as e:
            logger.warning("handle_file_upload failed: %s", e)
            return False

    async def smart_select(self, page, selector: str, value: str) -> bool:
        try:
            await page.click(selector)
            await page.fill(selector, "")
            await page.type(selector, value, delay=self._t.smart_select_type_delay_ms)
            await page.wait_for_timeout(self._t.smart_select_pause_ms)
            await page.keyboard.press("ArrowDown")
            await page.keyboard.press("Enter")
            return True
        except Exception as e:
            logger.debug("smart_select failed: %s", e)
            return False

    async def handle_simple_dropdown(self, page, selector: str, value: str) -> bool:
        try:
            safe_selector = self.escape_selector(selector)
            await page.click(safe_selector)
            await page.wait_for_timeout(self._t.simple_dropdown_open_ms)
            await page.click(f"text={value}", timeout=self._t.simple_dropdown_option_timeout_ms)
            return True
        except Exception as e:
            logger.debug("handle_simple_dropdown failed: %s", e)
            return False

    async def smart_multi_select(self, page, selector: str, values: list[Any]) -> bool:
        try:
            safe_selector = self.escape_selector(selector)
            await page.click(safe_selector)
            await page.wait_for_timeout(self._t.multi_select_open_ms)

            for value in values:
                v = str(value)
                await page.keyboard.type(v, delay=self._t.multi_select_type_delay_ms)
                await page.wait_for_timeout(self._t.multi_select_between_ms)

                options = await page.query_selector_all(
                    "[role='option'], .select__option, div[role='option']"
                )

                matched = False
                for opt in options:
                    text = (await opt.inner_text()).strip()
                    if v.lower() in text.lower():
                        await opt.click(force=True)
                        matched = True
                        break
                if not matched:
                    logger.info("smart_multi_select: no option matched for value %r", v)

            return True
        except Exception as e:
            logger.debug("smart_multi_select failed: %s", e)
            return False

    async def _set_text_with_fallback(self, page, el, safe_selector: str, value: str) -> bool:
        is_editable = False
        try:
            is_editable = bool(
                await el.evaluate(
                    "node => node.isContentEditable || node.getAttribute('contenteditable') === 'true'"
                )
            )
        except Exception:
            pass

        if is_editable:
            try:
                await el.click()
                await page.keyboard.press("Control+A")
                await page.keyboard.press("Delete")
                await page.keyboard.type(value, delay=self._t.default_type_delay_ms)
                return True
            except Exception as e:
                logger.debug("contenteditable type failed: %s", e)
                try:
                    await el.evaluate(
                        """(node, val) => {
                            node.focus();
                            node.innerText = val;
                            node.dispatchEvent(new InputEvent('input', { bubbles: true }));
                            node.dispatchEvent(new Event('change', { bubbles: true }));
                        }""",
                        value,
                    )
                    return True
                except Exception as e2:
                    logger.debug("contenteditable evaluate set failed: %s", e2)
                    return False

        try:
            await el.fill(value)
            try:
                await el.evaluate("node => node.blur && node.blur()")
            except Exception:
                pass
            return True
        except Exception as e:
            logger.debug("element.fill failed, trying page.fill: %s", e)

        try:
            await page.fill(safe_selector, value, timeout=self._t.wait_selector_ms)
            return True
        except Exception as e:
            logger.debug("page.fill failed, trying evaluate on element: %s", e)

        try:
            await el.evaluate(
                """(node, val) => {
                    const proto =
                        node.tagName === 'TEXTAREA'
                            ? window.HTMLTextAreaElement.prototype
                            : window.HTMLInputElement.prototype;
                    const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
                    setter.call(node, val);
                    node.dispatchEvent(new Event('input', { bubbles: true }));
                    node.dispatchEvent(new Event('change', { bubbles: true }));
                    node.dispatchEvent(new Event('blur', { bubbles: true }));
                }""",
                value,
            )
            return True
        except Exception as e2:
            logger.warning("Could not set value on %s: %s", safe_selector, e2)
            return False

    def _record(
        self,
        result: FillFormResult,
        selector: str,
        field_type: str,
        status: Literal["ok", "failed", "skipped"],
        error: str | None = None,
    ) -> None:
        item: dict[str, Any] = {"selector": selector, "type": field_type, "status": status}
        if error:
            item["error"] = error
        result.items.append(item)
        if status == "ok":
            result.succeeded += 1
        elif status == "failed":
            result.failed += 1
        else:
            result.skipped += 1

    async def scroll_form_into_view(self, page) -> None:
        """Scroll through the page so lazy-loaded fields become visible."""
        try:
            await page.evaluate(
                """
                async () => {
                    const step = Math.max(200, window.innerHeight * 0.85);
                    const maxY = Math.max(
                        document.body.scrollHeight,
                        document.documentElement.scrollHeight
                    );
                    for (let y = 0; y <= maxY; y += step) {
                        window.scrollTo(0, y);
                        await new Promise((r) => setTimeout(r, 120));
                    }
                    window.scrollTo(0, 0);
                }
                """
            )
            await page.wait_for_timeout(self._t.scroll_pause_ms)
        except Exception as e:
            logger.debug("scroll_form_into_view failed: %s", e)

    async def _find_in_frames(self, page, safe_selector: str) -> Any | None:
        for frame in page.frames:
            try:
                if frame == page.main_frame:
                    continue
                el = await frame.query_selector(safe_selector)
                if el:
                    return el
            except Exception:
                continue
        return None

    async def _find_element(
        self,
        page,
        selector: str,
        field_type: str,
        value: str | None,
    ) -> Any | None:
        safe_selector = self.escape_selector(selector)

        el = await page.query_selector(safe_selector)
        if el:
            return el

        try:
            await page.wait_for_selector(
                safe_selector,
                timeout=self._t.wait_selector_ms,
                state="attached",
            )
            el = await page.query_selector(safe_selector)
            if el:
                return el
        except Exception:
            pass

        el = await self._find_in_frames(page, safe_selector)
        if el:
            return el

        name, attr_value = self.parse_name_value_from_selector(selector)
        if name and field_type in ("checkbox", "radio"):
            el = await self._find_choice_by_name_value(page, name, attr_value or value, field_type)
            if el:
                return el

        if field_type == "text" and value:
            el = await self._find_text_by_label_hint(page, selector, value)
            if el:
                return el

        return None

    async def _find_choice_by_name_value(
        self,
        page,
        name: str,
        desired_value: str | None,
        field_type: str,
    ) -> Any | None:
        if not desired_value:
            return None
        desired = self.normalize_field_value(desired_value)
        if not desired:
            return None

        handle = await page.evaluate_handle(
            """
            ({ name, desired, fieldType }) => {
                const norm = (s) =>
                    (s || "")
                        .replace(/\\u00a0/g, " ")
                        .replace(/\\s+/g, " ")
                        .trim()
                        .toLowerCase();

                const want = norm(desired);
                const inputs = Array.from(document.querySelectorAll("input")).filter(
                    (el) => el.name === name && (el.type || "").toLowerCase() === fieldType
                );

                const score = (el) => {
                    const val = norm(el.getAttribute("value") || el.value || "");
                    if (val === want) return 3;
                    if (val.includes(want) || want.includes(val)) return 2;

                    const id = el.id;
                    if (id) {
                        const lbl = document.querySelector(`label[for="${id}"]`);
                        const text = norm(lbl ? (lbl.innerText || lbl.textContent) : "");
                        if (text === want || text.includes(want) || want.includes(text)) return 2;
                    }

                    let node = el.parentElement;
                    for (let d = 0; d < 5 && node; d++) {
                        const text = norm(node.innerText || node.textContent || "");
                        if (text.length > 160) break;
                        if (text === want || text.includes(want)) return 1;
                        node = node.parentElement;
                    }
                    return 0;
                };

                let best = null;
                let bestScore = 0;
                for (const el of inputs) {
                    const s = score(el);
                    if (s > bestScore) {
                        bestScore = s;
                        best = el;
                    }
                }
                return bestScore > 0 ? best : null;
            }
            """,
            {"name": name, "desired": desired, "fieldType": field_type},
        )
        el = handle.as_element() if handle else None
        if el:
            try:
                await el.scroll_into_view_if_needed()
            except Exception:
                pass
        return el

    async def _find_text_by_label_hint(self, page, selector: str, _value: str) -> Any | None:
        labelled_match = re.search(r"aria-labelledby\*=['\"]([^'\"]+)['\"]", selector, re.I)
        if labelled_match:
            token = labelled_match.group(1)
            el = await page.query_selector(f"[aria-labelledby*='{token}']")
            if el:
                return el

        placeholder_match = re.search(r"placeholder=['\"]([^'\"]+)['\"]", selector, re.I)
        if placeholder_match:
            ph = placeholder_match.group(1)
            el = await page.query_selector(f"[placeholder='{ph}']")
            if el:
                return el

        name_match = re.search(r"name=['\"]([^'\"]+)['\"]", selector, re.I)
        if name_match:
            return await page.query_selector(f"[name='{name_match.group(1)}']")

        return None

    async def _is_choice_checked(self, el) -> bool:
        try:
            return bool(await el.is_checked())
        except Exception:
            pass
        try:
            aria = await el.get_attribute("aria-checked")
            if aria in ("true", "mixed"):
                return True
            cls = (await el.get_attribute("class") or "").lower()
            if "checked" in cls or "selected" in cls or "active" in cls:
                return True
        except Exception:
            pass
        return False

    async def _fill_choice_field(self, page, el, field_type: str) -> bool:
        if await self._is_choice_checked(el):
            return True

        try:
            await el.check(force=True)
            if await self._is_choice_checked(el):
                return True
        except Exception as e:
            logger.debug("%s check failed, trying click: %s", field_type, e)

        for click_fn in (
            lambda: el.click(force=True),
            lambda: el.evaluate("node => node.click()"),
        ):
            try:
                await click_fn()
                if await self._is_choice_checked(el):
                    return True
            except Exception as e2:
                logger.debug("%s click fallback failed: %s", field_type, e2)

        return await self._is_choice_checked(el)

    async def select_native_option_fuzzy(self, page, el, value: str) -> bool:
        """Pick the option whose label or value best matches ``value`` on a native <select>."""
        try:
            chosen = await el.evaluate(
                """(node, want) => {
                    if (node.tagName !== 'SELECT') return null;
                    const norm = (s) =>
                        (s || "")
                            .replace(/\\u00a0/g, " ")
                            .replace(/\\s+/g, " ")
                            .trim()
                            .toLowerCase();
                    const w = norm(want);
                    if (!w) return null;
                    const opts = Array.from(node.options);
                    const score = (o) => {
                        const lv = norm(o.value);
                        const lt = norm(o.text);
                        if (lv === w || lt === w) return 4;
                        if (lt.startsWith(w) || lv.startsWith(w)) return 3;
                        if (lt.includes(w) || lv.includes(w)) return 2;
                        if (w.includes(lt) && lt.length > 2) return 1;
                        return 0;
                    };
                    let best = null;
                    let bestScore = 0;
                    for (const o of opts) {
                        const s = score(o);
                        if (s > bestScore) {
                            bestScore = s;
                            best = o;
                        }
                    }
                    if (!best) return null;
                    node.value = best.value;
                    node.dispatchEvent(new Event('input', { bubbles: true }));
                    node.dispatchEvent(new Event('change', { bubbles: true }));
                    return { value: best.value, text: best.text };
                }""",
                value,
            )
            return chosen is not None
        except Exception as e:
            logger.debug("select_native_option_fuzzy failed: %s", e)
            return False

    async def handle_aria_combobox(self, page, el, value: str) -> bool:
        """Open an ARIA combobox/listbox and click the option matching ``value``."""
        try:
            await el.click()
            await page.wait_for_timeout(self._t.simple_dropdown_open_ms)

            try:
                await el.fill(value)
            except Exception:
                try:
                    await page.keyboard.type(value, delay=self._t.smart_select_type_delay_ms)
                except Exception:
                    pass

            await page.wait_for_timeout(self._t.smart_select_pause_ms)

            clicked = await page.evaluate(
                """(want) => {
                    const norm = (s) =>
                        (s || "")
                            .replace(/\\u00a0/g, " ")
                            .replace(/\\s+/g, " ")
                            .trim()
                            .toLowerCase();
                    const w = norm(want);
                    if (!w) return false;
                    const opts = Array.from(
                        document.querySelectorAll('[role="option"], li[role="option"]')
                    ).filter((o) => {
                        const s = window.getComputedStyle(o);
                        if (s.display === 'none' || s.visibility === 'hidden') return false;
                        const r = o.getBoundingClientRect();
                        return r.width > 0 && r.height > 0;
                    });
                    let best = null;
                    let bestScore = 0;
                    for (const o of opts) {
                        const t = norm(o.innerText || o.textContent);
                        let score = 0;
                        if (t === w) score = 4;
                        else if (t.startsWith(w)) score = 3;
                        else if (t.includes(w)) score = 2;
                        else if (w.includes(t) && t.length > 2) score = 1;
                        if (score > bestScore) {
                            bestScore = score;
                            best = o;
                        }
                    }
                    if (best) {
                        best.scrollIntoView({ block: 'center' });
                        best.click();
                        return true;
                    }
                    return false;
                }""",
                value,
            )
            if clicked:
                return True

            try:
                await page.keyboard.press("ArrowDown")
                await page.keyboard.press("Enter")
                return True
            except Exception:
                return False
        except Exception as e:
            logger.debug("handle_aria_combobox failed: %s", e)
            return False

    async def fill_form(self, page, actions: list[dict[str, Any]], file_path: str , file_name: str = "Documnet") -> FillFormResult:
        result = FillFormResult()
        normalized = self.normalize_actions(actions)
        if not normalized:
            logger.warning("fill_form: no valid actions after normalization")
            return result

        for action in normalized:
            selector = action["selector"]
            raw_value = action["value"]
            field_type = action.get("type", "text")
            safe_selector = self.escape_selector(selector)

            if action.get("skip"):
                self._record(result, selector, field_type, "skipped", "not_in_cv")
                continue

            try:
                if field_type == "file":
                    ok = await self.handle_file_upload(page, safe_selector, file_path, file_name)
                    self._record(
                        result,
                        selector,
                        field_type,
                        "ok" if ok else "failed",
                        None if ok else "file upload failed",
                    )
                    continue

                normalized_value = self.normalize_field_value(raw_value)
                if normalized_value is None and field_type != "checkbox":
                    self._record(result, selector, field_type, "skipped", "empty value")
                    continue

                if field_type == "checkbox" and normalized_value is None:
                    self._record(result, selector, field_type, "skipped", "unchecked")
                    continue

                el = await self._find_element(
                    page,
                    selector,
                    field_type,
                    normalized_value,
                )
                if not el:
                    self._record(result, selector, field_type, "failed", "selector not found")
                    continue

                if field_type in ("checkbox", "radio"):
                    ok = await self._fill_choice_field(page, el, field_type)
                    self._record(
                        result,
                        selector,
                        field_type,
                        "ok" if ok else "failed",
                        None if ok else f"{field_type} click failed",
                    )
                    continue

                if isinstance(raw_value, list):
                    ok = await self.smart_multi_select(page, safe_selector, raw_value)
                    self._record(
                        result,
                        selector,
                        field_type,
                        "ok" if ok else "failed",
                        None if ok else "multi_select failed",
                    )
                    continue

                if field_type == "simple_select":
                    ok = await self.handle_simple_dropdown(
                        page, selector, normalized_value or ""
                    )
                    self._record(
                        result,
                        selector,
                        field_type,
                        "ok" if ok else "failed",
                        None if ok else "simple_select failed",
                    )
                    continue

                if field_type in ("select", "select_input", "dropdown", "combobox"):
                    val = normalized_value or ""
                    tag_name = (await el.evaluate("node => node.tagName") or "").upper()
                    aria_role = (await el.get_attribute("role") or "").lower()

                    if tag_name == "SELECT":
                        try:
                            await el.select_option(label=val)
                            self._record(result, selector, field_type, "ok")
                            continue
                        except Exception:
                            pass
                        try:
                            await el.select_option(value=val)
                            self._record(result, selector, field_type, "ok")
                            continue
                        except Exception:
                            pass
                        ok = await self.select_native_option_fuzzy(page, el, val)
                        self._record(
                            result,
                            selector,
                            field_type,
                            "ok" if ok else "failed",
                            None if ok else "select fuzzy match failed",
                        )
                        continue

                    if aria_role in ("combobox", "listbox") or field_type in (
                        "select_input",
                        "combobox",
                    ):
                        ok = await self.handle_aria_combobox(page, el, val)
                        self._record(
                            result,
                            selector,
                            field_type,
                            "ok" if ok else "failed",
                            None if ok else "aria combobox failed",
                        )
                        continue

                    ok = await self.smart_select(page, safe_selector, val)
                    self._record(
                        result,
                        selector,
                        field_type,
                        "ok" if ok else "failed",
                        None if ok else "select/smart_select failed",
                    )
                    continue

                ok = await self._set_text_with_fallback(
                    page, el, safe_selector, normalized_value or ""
                )
                self._record(
                    result,
                    selector,
                    field_type,
                    "ok" if ok else "failed",
                    None if ok else "text fill failed",
                )

            except Exception as e:
                if page.is_closed():
                    self._record(result, selector, field_type, "failed", "page closed")
                    break
                logger.exception("fill_form unexpected error for %s", selector)
                self._record(result, selector, field_type, "failed", str(e))

        logger.info(
            "fill_form finished: succeeded=%s failed=%s skipped=%s",
            result.succeeded,
            result.failed,
            result.skipped,
        )
        return result
