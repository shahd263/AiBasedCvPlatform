"""Extract a structured field inventory from any web form for LLM autofill."""

import json
import logging
from html import unescape
from typing import Any

logger = logging.getLogger(__name__)

_EXTRACT_FIELDS_JS = """
() => {
    const FIELD_INPUT_SELECTOR = [
        'input:not([type="hidden"]):not([disabled])',
        'select:not([disabled])',
        'textarea:not([disabled])',
        '[role="combobox"]:not([aria-disabled="true"])',
        '[role="listbox"]:not([aria-disabled="true"])',
        '[role="textbox"]:not([aria-disabled="true"])',
        '[contenteditable="true"]',
    ].join(", ");

    const isVisible = (el) => {
        if (!el || el.nodeType !== 1) return false;
        const style = window.getComputedStyle(el);
        if (style.display === "none" || style.visibility === "hidden") return false;
        if (el.getAttribute("aria-hidden") === "true") return false;
        const rect = el.getBoundingClientRect();
        return rect.width > 0 && rect.height > 0;
    };

    const normalizeText = (s) =>
        (s || "")
            .replace(/\\u00a0/g, " ")
            .replace(/\\s+/g, " ")
            .trim();

    const labelFor = (el) => {
        const id = el.id;
        if (id) {
            const lbl = document.querySelector(`label[for="${CSS.escape(id)}"]`);
            if (lbl) return normalizeText(lbl.innerText || lbl.textContent);
        }
        const labelledBy = el.getAttribute("aria-labelledby");
        if (labelledBy) {
            const parts = labelledBy
                .split(/\\s+/)
                .map((lid) => document.getElementById(lid))
                .filter(Boolean)
                .map((n) => normalizeText(n.innerText || n.textContent))
                .filter(Boolean);
            if (parts.length) return parts.join(" ");
        }
        const aria = el.getAttribute("aria-label");
        if (aria) return normalizeText(aria);
        const placeholder = el.getAttribute("placeholder");
        if (placeholder) return normalizeText(placeholder);
        const parentLabel = el.closest("label");
        if (parentLabel) return normalizeText(parentLabel.innerText || parentLabel.textContent);
        return "";
    };

    const cssEscape = (value) => {
        if (window.CSS && CSS.escape) return CSS.escape(String(value));
        return String(value).replace(/["\\\\]/g, "\\\\$&");
    };

    const dataAttrSelector = (el) => {
        for (const attr of el.attributes) {
            const n = attr.name.toLowerCase();
            if (
                (n.startsWith("data-") || n === "name" || n === "id") &&
                attr.value &&
                attr.value.length < 100
            ) {
                if (n === "id" || n === "name") continue;
                const sel = `[${n}="${cssEscape(attr.value)}"]`;
                if (document.querySelectorAll(sel).length === 1) return sel;
            }
        }
        return null;
    };

    const nthOfTypePath = (el) => {
        const parts = [];
        let node = el;
        for (let d = 0; d < 6 && node && node.nodeType === 1; d++) {
            if (node.id) {
                parts.unshift(`#${cssEscape(node.id)}`);
                return parts.join(" > ");
            }
            const tag = node.tagName.toLowerCase();
            const parent = node.parentElement;
            if (!parent) {
                parts.unshift(tag);
                break;
            }
            const siblings = Array.from(parent.children).filter(
                (c) => c.tagName === node.tagName
            );
            const idx = siblings.indexOf(node) + 1;
            parts.unshift(`${tag}:nth-of-type(${idx})`);
            node = parent;
        }
        const sel = parts.join(" > ");
        try {
            if (document.querySelectorAll(sel).length === 1) return sel;
        } catch (_) {
            return null;
        }
        return null;
    };

    const buildSelector = (el) => {
        if (el.id) return `#${cssEscape(el.id)}`;

        const name = el.getAttribute("name");
        const type = (el.getAttribute("type") || "").toLowerCase();
        const role = (el.getAttribute("role") || "").toLowerCase();
        const val = el.getAttribute("value");

        if (name && (type === "radio" || type === "checkbox") && val != null && val !== "") {
            return `input[name="${cssEscape(name)}"][value="${cssEscape(val)}"]`;
        }

        if (name) {
            const sameName = Array.from(
                document.querySelectorAll(
                    `input[name="${cssEscape(name)}"], select[name="${cssEscape(name)}"], textarea[name="${cssEscape(name)}"]`
                )
            ).filter(isVisible);
            if (sameName.length === 1) {
                return `${el.tagName.toLowerCase()}[name="${cssEscape(name)}"]`;
            }
        }

        const labelledBy = el.getAttribute("aria-labelledby");
        if (labelledBy) {
            const token = labelledBy.split(/\\s+/).find((t) => /QuestionId_|R\\d+/i.test(t));
            if (token) {
                const ariaLabel = el.getAttribute("aria-label");
                if (ariaLabel) {
                    return `${el.tagName.toLowerCase()}[aria-label="${cssEscape(ariaLabel)}"][aria-labelledby*="${cssEscape(token)}"]`;
                }
                return `${el.tagName.toLowerCase()}[aria-labelledby*="${cssEscape(token)}"]`;
            }
        }

        const ariaLabel = el.getAttribute("aria-label");
        if (ariaLabel) {
            const tag = el.tagName.toLowerCase();
            const sel = role
                ? `${tag}[role="${cssEscape(role)}"][aria-label="${cssEscape(ariaLabel)}"]`
                : `${tag}[aria-label="${cssEscape(ariaLabel)}"]`;
            if (document.querySelectorAll(sel).length === 1) return sel;
        }

        const dataSel = dataAttrSelector(el);
        if (dataSel) return dataSel;

        if (type && el.tagName === "INPUT") {
            const byType = Array.from(
                document.querySelectorAll(`input[type="${cssEscape(type)}"]`)
            ).filter(isVisible);
            if (byType.length === 1) return `input[type="${cssEscape(type)}"]`;
        }

        const placeholder = el.getAttribute("placeholder");
        if (placeholder) {
            const tag = el.tagName.toLowerCase();
            const sel = `${tag}[placeholder="${cssEscape(placeholder)}"]`;
            if (document.querySelectorAll(sel).length === 1) return sel;
        }

        return nthOfTypePath(el);
    };

    const optionLabel = (input) => {
        const id = input.id;
        if (id) {
            const lbl = document.querySelector(`label[for="${CSS.escape(id)}"]`);
            if (lbl) return normalizeText(lbl.innerText || lbl.textContent);
        }
        let node = input.parentElement;
        for (let i = 0; i < 4 && node; i++) {
            const t = normalizeText(node.innerText || node.textContent);
            if (t && t.length < 120) return t;
            node = node.parentElement;
        }
        return normalizeText(input.getAttribute("value") || "");
    };

    const classifyKind = (el, tag, inputType, role) => {
        if (tag === "select") return "select";
        if (inputType === "radio" || role === "radio") return "radio";
        if (inputType === "checkbox" || role === "checkbox" || role === "switch") return "checkbox";
        if (inputType === "file") return "file";
        if (role === "combobox" || role === "listbox") return "select_input";
        return "text";
    };

    const fields = [];
    const groupState = new Map();

    for (const el of document.querySelectorAll(FIELD_INPUT_SELECTOR)) {
        if (!isVisible(el)) continue;

        const tag = el.tagName.toLowerCase();
        const role = (el.getAttribute("role") || "").toLowerCase();
        const inputType = (
            el.getAttribute("type") || (tag === "select" ? "select" : tag === "textarea" ? "textarea" : "text")
        ).toLowerCase();
        if (inputType === "hidden") continue;

        const name = el.getAttribute("name") || "";
        const selector = buildSelector(el);
        const kind = classifyKind(el, tag, inputType, role);

        if (kind === "radio" || kind === "checkbox") {
            const groupAnchor =
                el.closest('[role="radiogroup"], [role="group"], fieldset') || el.parentElement;
            const groupId = groupAnchor && groupAnchor.id ? `#${groupAnchor.id}` : null;
            const groupKey = `${kind}:${name || groupId || (groupAnchor && groupAnchor.outerHTML.slice(0, 60))}`;
            if (!groupState.has(groupKey)) {
                groupState.set(groupKey, {
                    kind,
                    name: name || null,
                    label: labelFor(el) || (groupAnchor ? labelFor(groupAnchor) : ""),
                    options: [],
                    selectors: [],
                });
            }
            const g = groupState.get(groupKey);
            const optVal = normalizeText(el.getAttribute("value") || el.getAttribute("aria-label") || "");
            g.options.push({
                value: optVal,
                label: optionLabel(el),
                selector,
            });
            if (selector) g.selectors.push(selector);
            continue;
        }

        const entry = {
            kind,
            tag,
            inputType,
            role: role || null,
            name: name || null,
            id: el.id || null,
            label: labelFor(el),
            placeholder: el.getAttribute("placeholder") || null,
            autocomplete: el.getAttribute("autocomplete") || null,
            required: Boolean(el.required || el.getAttribute("aria-required") === "true"),
            selector,
        };

        if (tag === "select") {
            entry.options = Array.from(el.options).map((o) => ({
                value: normalizeText(o.value),
                label: normalizeText(o.text),
            }));
        }

        fields.push(entry);
    }

    for (const g of groupState.values()) {
        const uniqueSelectors = [...new Set(g.selectors.filter(Boolean))];
        fields.push({
            kind: g.kind,
            name: g.name,
            label: g.label,
            options: g.options,
            selector: uniqueSelectors.length === 1 ? uniqueSelectors[0] : null,
        });
    }

    return fields;
}
"""


async def extract_form_field_inventory(page: Any) -> list[dict[str, Any]]:
    """Return visible form fields with stable selectors and option lists."""
    try:
        raw = await page.evaluate(_EXTRACT_FIELDS_JS)
        if not isinstance(raw, list):
            return []
        return [_normalize_inventory_row(row) for row in raw if isinstance(row, dict)]
    except Exception:
        logger.exception("extract_form_field_inventory failed")
        return []


def _normalize_inventory_row(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    if isinstance(out.get("label"), str):
        out["label"] = _normalize_display_value(out["label"])
    if isinstance(out.get("options"), list):
        opts = []
        for opt in out["options"]:
            if not isinstance(opt, dict):
                continue
            o = dict(opt)
            if isinstance(o.get("value"), str):
                o["value"] = _normalize_display_value(o["value"])
            if isinstance(o.get("label"), str):
                o["label"] = _normalize_display_value(o["label"])
            opts.append(o)
        out["options"] = opts
    return out


def _normalize_display_value(value: str) -> str:
    text = unescape(value)
    return text.replace("\u00a0", " ").strip()


def inventory_to_prompt_json(inventory: list[dict[str, Any]], *, max_chars: int = 40000) -> str:
    """Serialize inventory for the LLM prompt, trimming if needed."""
    payload = json.dumps(inventory, ensure_ascii=False)
    if len(payload) <= max_chars:
        return payload
    trimmed: list[dict[str, Any]] = []
    size = 2
    for row in inventory:
        chunk = json.dumps(row, ensure_ascii=False)
        if size + len(chunk) > max_chars and trimmed:
            break
        trimmed.append(row)
        size += len(chunk) + 1
    logger.warning(
        "form_field_inventory: truncated inventory %s -> %s fields",
        len(inventory),
        len(trimmed),
    )
    return json.dumps(trimmed, ensure_ascii=False)
