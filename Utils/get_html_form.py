import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

_FORM_ROOT_SELECTORS = (
    "form#application",
    "form#new_candidate",
    "form[action*='candidate']",
    "form[action*='apply']",
    "form",
    "[role='form']",
)

# Containers seen on common hosts (Google Forms, Microsoft Forms, etc.)
_FORM_CONTAINER_HINTS = (
    "form",
    "[role='form']",
    "#question-list",
    "[class*='Formviewer']",
    "[class*='freebirdFormviewer']",
    "main",
    "article",
)

_NOISE_TAGS = re.compile(
    r"<script\b[^>]*>[\s\S]*?</script>|<style\b[^>]*>[\s\S]*?</style>|<svg\b[^>]*>[\s\S]*?</svg>",
    re.I,
)

# Split truncation on likely per-question / per-field wrappers (any platform)
_BLOCK_BOUNDARY_PATTERNS = (
    r'(?=<motion[^>]*data-automation-id="questionItem")',
    r'(?=<div[^>]*data-automation-id="questionItem")',
    r'(?=<motion[^>]*role="listitem")',
    r'(?=<div[^>]*role="listitem")',
    r'(?=<fieldset\b)',
    r'(?=<div[^>]*class="[^"]*freebirdFormviewerViewItemsItem)',
)

_SCROLL_AND_COUNT_JS = """
async (opts) => {
    const {
        fieldSelector,
        pauseMs = 600,
        maxRounds = 25,
        stableRounds = 2,
    } = opts;
    const countFields = () =>
        document.querySelectorAll(fieldSelector).length;

    let previousCount = -1;
    let stable = 0;

    for (let round = 0; round < maxRounds; round++) {
        window.scrollTo(0, document.body.scrollHeight);
        await new Promise((r) => setTimeout(r, pauseMs));

        const count = countFields();
        if (count === previousCount) {
            stable += 1;
            if (stable >= stableRounds) break;
        } else {
            stable = 0;
            previousCount = count;
        }

        window.scrollBy(0, -window.innerHeight * 0.4);
        await new Promise((r) => setTimeout(r, Math.max(200, pauseMs / 2)));
    }

    window.scrollTo(0, 0);
    await new Promise((r) => setTimeout(r, pauseMs / 2));

    return countFields();
}
"""

_EXTRACT_JS = """
(opts) => {
    const { rootSelectors, containerHints } = opts;
    const FIELD_SELECTOR = [
        'input:not([type="hidden"]):not([disabled])',
        'select:not([disabled])',
        'textarea:not([disabled])',
        '[role="radio"]:not([aria-disabled="true"])',
        '[role="checkbox"]:not([aria-disabled="true"])',
        '[role="combobox"]:not([aria-disabled="true"])',
        '[contenteditable="true"]',
    ].join(", ");

    const BLOCK_SELECTOR = [
        "fieldset",
        '[role="listitem"]',
        '[data-automation-id="questionItem"]',
        '[class*="question"]',
        '[class*="form-group"]',
        '[class*="field-item"]',
        '[class*="FormviewerViewItemsItem"]',
        "li",
    ].join(", ");

    const isVisible = (el) => {
        if (!el || el.nodeType !== 1) return false;
        const style = window.getComputedStyle(el);
        if (style.display === "none" || style.visibility === "hidden") return false;
        if (el.getAttribute("aria-hidden") === "true") return false;
        const rect = el.getBoundingClientRect();
        return rect.width > 0 && rect.height > 0;
    };

    const countFieldsIn = (root) =>
        root
            ? root.querySelectorAll(FIELD_SELECTOR).length
            : 0;

    const visibleFields = () =>
        Array.from(document.querySelectorAll(FIELD_SELECTOR)).filter(isVisible);

    const collectFieldBlocks = () => {
        const seen = new Set();
        const blocks = [];

        for (const field of visibleFields()) {
            let block = field.closest(BLOCK_SELECTOR);

            if (!block) {
                let node = field.parentElement;
                for (let depth = 0; node && depth < 8; depth += 1) {
                    const fieldsHere = Array.from(
                        node.querySelectorAll(FIELD_SELECTOR)
                    ).filter(isVisible);
                    if (fieldsHere.length === 1 && fieldsHere[0] === field) {
                        block = node;
                        break;
                    }
                    node = node.parentElement;
                }
            }

            block = block || field.parentElement;
            if (!block || seen.has(block)) continue;
            seen.add(block);
            blocks.push(block.outerHTML);
        }

        return blocks.join("\\n");
    };

    // 1) Prefer explicit application forms
    for (const sel of rootSelectors) {
        const form = document.querySelector(sel);
        if (form && countFieldsIn(form) > 0) {
            return form.outerHTML;
        }
    }

    // 2) Best known container by visible field count
    let bestContainer = null;
    let bestCount = 0;

    for (const sel of containerHints) {
        for (const node of document.querySelectorAll(sel)) {
            const count = countFieldsIn(node);
            if (count > bestCount) {
                bestCount = count;
                bestContainer = node;
            }
        }
    }

    const totalVisible = visibleFields().length;
    const blockHtml = collectFieldBlocks();
    const blockFieldEstimate = (blockHtml.match(/<input\\b|<select\\b|<textarea\\b/gi) || [])
        .length;

    // 3) Field blocks when fields are spread outside one container
    if (
        blockHtml &&
        (blockFieldEstimate >= totalVisible ||
            (bestCount > 0 && blockFieldEstimate >= bestCount * 0.9))
    ) {
        return blockHtml;
    }

    if (bestContainer) {
        return bestContainer.outerHTML;
    }

    // 4) Largest input-rich section
    let best = null;
    let maxInputs = 0;
    for (const c of document.querySelectorAll("form, section, main, article, div")) {
        const count = countFieldsIn(c);
        if (count > maxInputs) {
            maxInputs = count;
            best = c;
        }
    }

    return best ? best.outerHTML : document.body.innerHTML;
}
"""


def _compress_ws(html: str) -> str:
    return re.sub(r"\s+", " ", html).strip()


def _split_into_blocks(html: str) -> list[str]:
    for pattern in _BLOCK_BOUNDARY_PATTERNS:
        chunks = re.split(pattern, html, flags=re.I)
        if len(chunks) > 1:
            return [c for c in chunks if c.strip()]
    return [html]


def _truncate_preserving_blocks(html: str, max_chars: int) -> str:
    if len(html) <= max_chars:
        return html

    chunks = _split_into_blocks(html)
    if len(chunks) <= 1:
        truncated = html[:max_chars]
        logger.warning(
            "get_form_html: hard-truncated %s -> %s chars (no block boundaries)",
            len(html),
            len(truncated),
        )
        return truncated

    kept: list[str] = []
    size = 0
    for chunk in chunks:
        if size + len(chunk) > max_chars and kept:
            break
        kept.append(chunk)
        size += len(chunk)

    result = "".join(kept)
    if len(result) < len(html):
        logger.warning(
            "get_form_html: truncated %s -> %s chars (%s blocks kept of %s)",
            len(html),
            len(result),
            len(kept),
            len(chunks),
        )
    return result


async def _scroll_until_fields_stable(
    page: Any,
    *,
    pause_ms: int = 300,
    max_rounds: int = 12,
    stable_rounds: int = 2,
) -> int:
    field_selector = (
        'input:not([type="hidden"]), select, textarea, '
        '[role="radio"], [role="checkbox"], [role="combobox"]'
    )
    try:
        count = await page.evaluate(
            _SCROLL_AND_COUNT_JS,
            {
                "fieldSelector": field_selector,
                "pauseMs": pause_ms,
                "maxRounds": max_rounds,
                "stableRounds": stable_rounds,
            },
        )
        return int(count or 0)
    except Exception:
        logger.debug("get_form_html: scroll-until-stable failed, using fallback scroll")
        for _ in range(8):
            await page.evaluate("window.scrollBy(0, window.innerHeight)")
            await page.wait_for_timeout(pause_ms)
        return 0


async def get_form_html(
    page: Any,
    *,
    max_chars: int = 80000,
    strip_scripts_and_styles: bool = True,
    scroll_steps: int = 3,
) -> str:
    """
    Extract form HTML for LLM autofill (any host: custom ATS, Google Forms, Microsoft Forms, etc.).

    - Scrolls until visible field count stops growing (lazy-loaded sections)
    - Picks a native form, the richest container, or grouped field blocks
    - Truncates at whole field-block boundaries when over ``max_chars``
    """

    try:
        field_count = await _scroll_until_fields_stable(page)

        if field_count == 0 and scroll_steps > 0:
            for _ in range(scroll_steps):
                await page.evaluate("window.scrollBy(0, window.innerHeight)")
                await page.wait_for_timeout(300)

        form_html = await page.evaluate(
            _EXTRACT_JS,
            {
                "rootSelectors": list(_FORM_ROOT_SELECTORS),
                "containerHints": list(_FORM_CONTAINER_HINTS),
            },
        )

        if not form_html:
            logger.warning("get_form_html: empty result")
            return ""

        logger.debug("get_form_html: %s visible fields on page", field_count)

        html = form_html
        if strip_scripts_and_styles:
            html = _NOISE_TAGS.sub("", html)

        html = _compress_ws(html)
        return _truncate_preserving_blocks(html, max_chars)

    except Exception as e:
        logger.exception("Failed to get form HTML")
        raise RuntimeError("Failed to get form HTML") from e
