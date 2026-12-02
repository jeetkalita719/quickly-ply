"""Form work: everything that touches the browser for one Application.

During filling it only types into fields and picks options. It never presses a button, so nothing can be
sent before the user approves. Only `submit_application`, run after approval, presses the final button.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, sync_playwright

from quickly_ply.fill_plan import TICKED, UNTICKED, FillPlan, FillPlanEntry, FormField, Kind, PlannedApplication
from quickly_ply.ports import BrowserProvider

_EXTRACT_JS = (Path(__file__).parent / "extract_fields.js").read_text(encoding="utf-8")


class UnsupportedField(Exception):
    """A Fill Plan entry whose kind of field Form work can't fill yet."""


class ReplayBlocked(Exception):
    """Filling in a Fill Plan stopped because the form doesn't match it. Nothing was sent."""


@dataclass(frozen=True)
class FillOutcome:
    """The planned Application, and a screenshot of the filled form once its Fill Plan is complete. While Missing
    Answers remain, nothing is filled and there is no screenshot."""

    planned: PlannedApplication
    screenshot: bytes | None


@dataclass(frozen=True)
class SubmitOutcome:
    """The final button was pressed. `confirmed` says whether the result page confirmed it went through."""

    confirmed: bool
    screenshot: bytes


class _ExtractedField(FormField):
    ref: str


def fill_application(
    browser: BrowserProvider,
    apply_url: str,
    plan: Callable[[list[FormField], str], PlannedApplication],
) -> FillOutcome:
    """Open the Apply URL and build a Fill Plan for its fields. If it is complete, fill them in and screenshot the
    result."""
    with _open_form(browser, apply_url) as (page, fields, text):
        planned = plan([FormField.model_validate(f.model_dump()) for f in fields], text)
        if planned.question is not None:
            return FillOutcome(planned, None)
        return FillOutcome(planned, _fill_all(page, fields, planned.fill_plan))


def fill_answered(browser: BrowserProvider, apply_url: str, planned: PlannedApplication) -> FillOutcome:
    """Fill a Fill Plan completed by the user's answers into a fresh browser and screenshot the result.

    Raises `ReplayBlocked` if the form no longer has one of the planned fields.
    """
    assert planned.question is None, "every Missing Answer must be answered before filling"
    with _open_form(browser, apply_url) as (page, fields, _):
        return FillOutcome(planned, _fill_all(page, fields, planned.fill_plan))


def _fill_all(page: Page, fields: list[_ExtractedField], fill_plan: FillPlan) -> bytes:
    """Fill every entry into the form and screenshot it."""
    by_label = {f.label: f for f in fields}
    for entry in fill_plan.entries:
        if entry.label not in by_label:
            raise ReplayBlocked(f"the form no longer has the field {entry.label!r}")
        _fill(page, by_label[entry.label], entry)
    return page.screenshot(full_page=True)


@contextmanager
def _open_form(browser: BrowserProvider, apply_url: str) -> Iterator[tuple[Page, list[_ExtractedField], str]]:
    """Open the Apply URL in a fresh browser session and read its fields and text."""
    session = browser.start_session()
    try:
        with sync_playwright() as pw:
            context = pw.chromium.connect_over_cdp(session.cdp_url).contexts[0]
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(apply_url, wait_until="load")
            read: dict[str, Any] = page.evaluate(_EXTRACT_JS)
            yield page, [_ExtractedField.model_validate(f) for f in read["fields"]], str(read["text"])
    finally:
        session.close()


# Labels of the final button; ticket 09 widens this into the spec's full final-button rule.
_FINAL_BUTTON = re.compile(r"^\s*(submit|apply|send|finish)\b", re.IGNORECASE)

# Text a result page shows when the site confirms the application went through. Anything else counts as
# unconfirmed, so a page the agent doesn't recognise can never mark an Application Submitted.
_CONFIRMATION = re.compile(
    r"response has been recorded|thank you for (applying|your application)|"
    r"application (has been )?(received|submitted)|we('ve| have) received your application",
    re.IGNORECASE,
)


def submit_application(browser: BrowserProvider, apply_url: str, fill_plan: FillPlan) -> SubmitOutcome:
    """Replay an approved Fill Plan in a fresh browser, verify every field, press the final button and
    classify the result page.

    Raises `ReplayBlocked` if anything stops it before the final button is pressed.
    """
    with _open_form(browser, apply_url) as (page, extracted, _):
        fields = {f.label: f for f in extracted}
        for entry in fill_plan.entries:
            if entry.label not in fields:
                raise ReplayBlocked(f"the form no longer has the field {entry.label!r}")
            _fill(page, fields[entry.label], entry)
        for entry in fill_plan.entries:
            if (actual := _read(page, fields[entry.label], entry)) != entry.value:
                raise ReplayBlocked(f"{entry.label!r} holds {actual!r} instead of {entry.value!r}")
        final = page.get_by_role("button", name=_FINAL_BUTTON)
        if final.count() != 1:
            raise ReplayBlocked("I couldn't tell which button sends the application")

        before = page.inner_text("body")
        final.click()
        return _result(page, before)


def _result(page: Page, before: str) -> SubmitOutcome:
    try:
        page.wait_for_function("before => document.body && document.body.innerText !== before",
                               arg=before, timeout=15_000)
        page.wait_for_load_state("load")
        after = page.inner_text("body")
    except PlaywrightError:
        after = before  # The page never changed, or vanished mid-navigation: no confirmation was seen.
    confirmed = after != before and _CONFIRMATION.search(after) is not None
    return SubmitOutcome(confirmed, page.screenshot(full_page=True))


# Whether a radio option or checkbox is checked, natively or as an ARIA widget.
_IS_CHECKED = "el => el.checked === true || el.getAttribute('aria-checked') === 'true'"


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
    elif entry.kind is Kind.CHECKBOX and not field.options:
        box = page.locator(f'[data-qp-ref="{field.ref}"]')
        if box.evaluate(_IS_CHECKED) != (entry.value == TICKED):
            box.click()
    else:
        raise UnsupportedField(f"can't fill {entry.label!r}: {entry.kind} fields arrive in a later ticket")


def _read(page: Page, field: _ExtractedField, entry: FillPlanEntry) -> str:
    """The value a filled field holds now, in the same terms as its Fill Plan entry."""
    if entry.kind in (Kind.TEXT, Kind.LONG_TEXT, Kind.LINK, Kind.DATE):
        return page.locator(f'[data-qp-ref="{field.ref}"]').input_value()
    if entry.kind is Kind.RADIO:
        checked = [option for i, option in enumerate(field.options)
                   if page.locator(f'[data-qp-ref="{field.ref}-{i}"]').evaluate(_IS_CHECKED)]
        return checked[0] if len(checked) == 1 else ""
    if entry.kind is Kind.SELECT:
        selected = page.locator(f'[data-qp-ref="{field.ref}"] [role=option][aria-selected=true]')
        return selected.inner_text().strip() if selected.count() == 1 else ""
    if entry.kind is Kind.CHECKBOX and not field.options:
        return TICKED if page.locator(f'[data-qp-ref="{field.ref}"]').evaluate(_IS_CHECKED) else UNTICKED
    raise UnsupportedField(f"can't read {entry.label!r}: {entry.kind} fields arrive in a later ticket")
