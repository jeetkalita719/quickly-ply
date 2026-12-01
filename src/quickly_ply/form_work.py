"""Form work: everything that touches the browser for one Application.

During filling it only types into fields and picks options. It never presses a button, so nothing can be
sent before the user approves.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, sync_playwright

from quickly_ply.fill_plan import FillPlanEntry, FormField, Kind, PlannedApplication
from quickly_ply.ports import BrowserProvider

_EXTRACT_JS = (Path(__file__).parent / "extract_fields.js").read_text(encoding="utf-8")


class UnsupportedField(Exception):
    """A Fill Plan entry whose kind of field Form work can't fill yet."""


@dataclass(frozen=True)
class FillOutcome:
    planned: PlannedApplication
    screenshot: bytes


class _ExtractedField(FormField):
    ref: str


def fill_application(
    browser: BrowserProvider,
    apply_url: str,
    plan: Callable[[list[FormField], str], PlannedApplication],
) -> FillOutcome:
    """Open the Apply URL, build a Fill Plan for its fields, fill them in and screenshot the result."""
    session = browser.start_session()
    try:
        with sync_playwright() as pw:
            context = pw.chromium.connect_over_cdp(session.cdp_url).contexts[0]
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(apply_url, wait_until="load")
            read: dict[str, Any] = page.evaluate(_EXTRACT_JS)
            fields = [_ExtractedField.model_validate(f) for f in read["fields"]]
            planned = plan([FormField.model_validate(f.model_dump()) for f in fields], str(read["text"]))
            for entry in planned.fill_plan.entries:
                _fill(page, next(f for f in fields if f.label == entry.label), entry)
            return FillOutcome(planned, page.screenshot(full_page=True))
    finally:
        session.close()


def _fill(page: Page, field: _ExtractedField, entry: FillPlanEntry) -> None:
    if entry.kind in (Kind.TEXT, Kind.LONG_TEXT, Kind.LINK, Kind.DATE):
        page.locator(f'[data-qp-ref="{field.ref}"]').fill(entry.value)
    elif entry.kind is Kind.RADIO:
        page.locator(f'[data-qp-ref="{field.ref}-{field.options.index(entry.value)}"]').click()
    elif entry.kind is Kind.SELECT:
        # A Google-Forms-style ARIA listbox: open it, then pick the option. Native selects and custom
        # dropdowns arrive with ticket 22.
        box = page.locator(f'[data-qp-ref="{field.ref}"][role=listbox]')
        box.click()
        box.locator("[role=option]").filter(has_text=re.compile(f"^{re.escape(entry.value)}$")).click()
    else:
        raise UnsupportedField(f"can't fill {entry.label!r}: {entry.kind} fields arrive in a later ticket")
