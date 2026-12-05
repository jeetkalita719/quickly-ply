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
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import Page, sync_playwright

from quickly_ply.fill_plan import TICKED, UNTICKED, FillPlan, FillPlanEntry, FormField, Kind, PlannedApplication
from quickly_ply.ports import BrowserProvider

_SHOWN_CHOICE_JS = (Path(__file__).parent / "shown_choice.js").read_text(encoding="utf-8")
_EXTRACT_JS = f"""() => (
{(Path(__file__).parent / "extract_fields.js").read_text(encoding="utf-8")}
)(
{_SHOWN_CHOICE_JS}
)"""

# The options an open dropdown shows: inside it (a listbox), in the element it says it controls, or else anywhere
# on the page, since many dropdowns render their menu elsewhere. Each is tagged with `data-qp-option` and its
# index, so the one to choose can be clicked.
_OPEN_OPTIONS_JS = """el => {
  const clean = s => (s || '').replace(/\\s+/g, ' ').trim();
  const visible = o => {
    const r = o.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && getComputedStyle(o).visibility !== 'hidden';
  };
  const ids = (el.getAttribute('aria-controls') || el.getAttribute('aria-owns') || '').split(/\\s+/).filter(Boolean);
  const scopes = [el, ...ids.map(id => document.getElementById(id)).filter(Boolean)];
  let options = scopes.flatMap(s => [...s.querySelectorAll('[role=option]')]).filter(visible);
  if (!options.length) options = [...document.querySelectorAll('[role=option]')].filter(visible);
  document.querySelectorAll('[data-qp-option]').forEach(o => o.removeAttribute('data-qp-option'));
  options.forEach((o, i) => o.setAttribute('data-qp-option', String(i)));
  return options.map(o => clean(o.innerText || o.getAttribute('data-value')));
}"""

# The text a dropdown shows when nothing is chosen, which is never an option to choose.
_PLACEHOLDER = re.compile(r"^(select|choose|--)", re.IGNORECASE)
# How long an opened dropdown gets to show its options.
_DROPDOWN_TIMEOUT_MS = 2_000


class Blocked(Exception):
    """The page is Blocked: something Form work can't get past. It is raised before the final button is
    pressed, so nothing was sent.

    `filled` is the Fill Plan and screenshot, if filling had got as far as planning.
    """

    def __init__(self, reason: str, filled: FillOutcome | None = None) -> None:
        super().__init__(reason)
        self.filled = filled


class JobClosed(Exception):
    """The job no longer accepts applications."""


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


@dataclass(frozen=True)
class PageLink:
    text: str
    href: str


@dataclass(frozen=True)
class PageRead:
    """What a page shows before anything is typed into it: its form fields, its text and its links."""

    fields: list[FormField]
    text: str
    links: list[PageLink]
    closed: bool  # The page says the job no longer accepts applications.


class _ExtractedField(FormField):
    ref: str


# Every visible link on the page, as an absolute address with its text.
_LINKS_JS = """() => [...document.querySelectorAll('a[href]')]
  .filter(a => a.getClientRects().length > 0 && /^https?:/.test(a.href))
  .map(a => ({text: (a.innerText || '').replace(/\\s+/g, ' ').trim(), href: a.href}))"""


def read_page(browser: BrowserProvider, url: str) -> PageRead:
    """Open the page in a fresh browser session and read it, without typing into or pressing anything. Unlike
    filling, any page that loads can be read, form or not.

    Raises `Blocked` if the page won't load.
    """
    with _open_page(browser, url) as (page, fields, text):
        links: list[dict[str, str]] = page.evaluate(_LINKS_JS)
        return PageRead([FormField.model_validate(f.model_dump()) for f in fields], text,
                        [PageLink(link["text"], link["href"]) for link in links], _closed(page.url, fields, text))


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
        return _fill_planned(page, fields, planned)


def fill_answered(browser: BrowserProvider, apply_url: str, planned: PlannedApplication) -> FillOutcome:
    """Fill a Fill Plan completed by the user's answers into a fresh browser and screenshot the result.

    Raises `JobClosed` if the job has closed since, and `Blocked` if the form can't take the Fill Plan, such as
    when it no longer has one of the planned fields.
    """
    assert planned.question is None, "every Missing Answer must be answered before filling"
    with _open_form(browser, apply_url) as (page, fields, _):
        return _fill_planned(page, fields, planned)


def _fill_planned(page: Page, fields: list[_ExtractedField], planned: PlannedApplication) -> FillOutcome:
    """Fill every entry into the form and screenshot it. A `Blocked` carries the Fill Plan and screenshot."""
    by_label = {f.label: f for f in fields}
    try:
        for entry in planned.fill_plan.entries:
            if entry.label not in by_label:
                raise Blocked(f"the form no longer has the field {entry.label!r}")
            _fill(page, by_label[entry.label], entry)
    except Blocked as e:
        raise Blocked(str(e), FillOutcome(planned, page.screenshot(full_page=True))) from e
    return FillOutcome(planned, page.screenshot(full_page=True))


@contextmanager
def _open_form(browser: BrowserProvider, apply_url: str) -> Iterator[tuple[Page, list[_ExtractedField], str]]:
    """Open the Apply URL in a fresh browser session and read its fields and text.

    Raises `JobClosed` or `Blocked` if the page isn't a form that can be filled in.
    """
    with _open_page(browser, apply_url) as (page, fields, text):
        if not fields and not _closed(page.url, fields, text) and (form_page := _follow_apply(page)) is not None:
            page = form_page
            fields, text = _extract(page)
        if _closed(page.url, fields, text):
            raise JobClosed()
        if not fields:
            raise Blocked("the page has no form I can fill in")
        yield page, [_with_options(page, f) for f in fields], text


def _with_options(page: Page, field: _ExtractedField) -> _ExtractedField:
    """The field with its options read, opening a dropdown that shows them only while open. A dropdown whose
    options still can't be read keeps none, so the Fill Plan builder can't choose for it and asks the user."""
    if field.kind is not Kind.SELECT or field.options:
        return field
    try:
        shown = _open_dropdown(page, field)
    except Blocked:
        return field
    finally:
        page.keyboard.press("Escape")  # Close it again, even half-open, so it can't cover the next one.
    return field.model_copy(update={"options": [o for o in shown if o and not _PLACEHOLDER.match(o)]})


def _open_dropdown(page: Page, field: _ExtractedField) -> list[str]:
    """Open a dropdown and return the options it shows, each tagged with its index (see `_OPEN_OPTIONS_JS`)."""
    box = page.locator(f'[data-qp-ref="{field.ref}"]')
    try:
        box.click(timeout=_DROPDOWN_TIMEOUT_MS)
        page.wait_for_function(f"el => ({_OPEN_OPTIONS_JS})(el).length > 0", arg=box.element_handle(),
                               timeout=_DROPDOWN_TIMEOUT_MS)
        shown: list[str] = box.evaluate(_OPEN_OPTIONS_JS)
    except PlaywrightError as e:
        raise Blocked(f"{field.label!r} shows no options I can choose from") from e
    return shown


@contextmanager
def _open_page(browser: BrowserProvider, url: str) -> Iterator[tuple[Page, list[_ExtractedField], str]]:
    """Open the page in a fresh browser session and read its fields and text.

    Raises `Blocked` if the page won't load.
    """
    session = browser.start_session()
    try:
        with sync_playwright() as pw:
            context = pw.chromium.connect_over_cdp(session.cdp_url).contexts[0]
            page = context.pages[0] if context.pages else context.new_page()
            try:
                page.goto(url, wait_until="load")
            except PlaywrightError as e:
                raise Blocked("the page wouldn't load") from e
            yield page, *_extract(page)
    finally:
        session.close()


def _extract(page: Page) -> tuple[list[_ExtractedField], str]:
    """The page's fields and text. Raises `Blocked` if it crashes or navigates away while being read."""
    try:
        read: dict[str, Any] = page.evaluate(_EXTRACT_JS)
    except PlaywrightError as e:
        raise Blocked("the page wouldn't load") from e
    return [_ExtractedField.model_validate(f) for f in read["fields"]], str(read["text"])


# A job description page's Apply button, which only opens the form.
_APPLY = re.compile(r"^\s*apply(\s+(now|here|manually|for this (job|role|position)))?\s*$", re.IGNORECASE)
# Visible links that go to another address. A link can only navigate, never send anything, unlike a button.
_ADDRESS_LINKS = "a[href]:not([href^='javascript:']):not([href^='#']):visible"
# How long the Apply button gets to open the form in a new tab before it counts as opening it in the same one.
_NEW_TAB_TIMEOUT_MS = 3_000


def _follow_apply(page: Page) -> Page | None:
    """Follow the Apply link of a job description page and return the page the form opened in: the newest tab, if
    it opened one. None if the page has no Apply link.

    Only called for a page without form fields, and only a link to another address is followed, never a button, so
    a one-click "Apply" that sends an application can't be pressed.
    """
    apply = page.locator(_ADDRESS_LINKS).filter(has_text=_APPLY)
    if apply.count() == 0:
        return None
    try:
        with page.context.expect_page(timeout=_NEW_TAB_TIMEOUT_MS) as new_tab:
            apply.first.click()
        page = new_tab.value
    except PlaywrightTimeoutError:
        pass  # It opened the form in the same tab.
    except PlaywrightError as e:
        raise Blocked("the Apply link wouldn't open the form") from e
    try:
        page.wait_for_load_state("load")
    except PlaywrightError as e:
        raise Blocked("the page wouldn't load") from e
    return page


# What a job page says once it stops taking applications. It only counts on a page with no form, so a job
# description that mentions closed applications ("no longer accepting applications from agencies") can't close it.
_CLOSED = re.compile(
    r"no longer (accepting|taking) (applications|responses)|"
    r"(job|position|posting|role|opening|vacancy) (is|has been) (closed|filled|removed)|"
    r"(job|position|posting|role|opening|vacancy) (is )?no longer (available|open)|"
    r"applications (are|have) (now )?closed|(job|posting) has expired",
    re.IGNORECASE,
)


def _closed(url: str, fields: list[_ExtractedField], text: str) -> bool:
    # A closed Google Form redirects to /closedform, whose text is in the viewer's language.
    return urlsplit(url).path.endswith("/closedform") or (not fields and _CLOSED.search(text) is not None)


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

    Raises `JobClosed`, or `Blocked` if anything else stops it before the final button is pressed.
    """
    with _open_form(browser, apply_url) as (page, extracted, _):
        fields = {f.label: f for f in extracted}
        for entry in fill_plan.entries:
            if entry.label not in fields:
                raise Blocked(f"the form no longer has the field {entry.label!r}")
            _fill(page, fields[entry.label], entry)
        for entry in fill_plan.entries:
            if (actual := _read(page, fields[entry.label], entry)) != entry.value:
                raise Blocked(f"{entry.label!r} holds {actual!r} instead of {entry.value!r}")
        final = page.get_by_role("button", name=_FINAL_BUTTON)
        if final.count() != 1:
            raise Blocked("I couldn't tell which button sends the application")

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
        box = page.locator(f'[data-qp-ref="{field.ref}"]')
        native = box.evaluate("el => el.tagName") == "SELECT"
        # A custom dropdown is opened and checked against what it shows now, so a typed answer to one whose options
        # couldn't be read while planning can still be chosen if they show up.
        shown = field.options if native else _open_dropdown(page, field)
        if entry.value not in shown:
            raise Blocked(f"{entry.label!r} doesn't offer {entry.value!r}")
        if native:
            box.select_option(label=entry.value)
        else:
            page.locator(f'[data-qp-option="{shown.index(entry.value)}"]').click()
    elif entry.kind is Kind.CHECKBOX and not field.options:
        box = page.locator(f'[data-qp-ref="{field.ref}"]')
        if box.evaluate(_IS_CHECKED) != (entry.value == TICKED):
            box.click()
    else:
        raise _unsupported(entry)


def _read(page: Page, field: _ExtractedField, entry: FillPlanEntry) -> str:
    """The value a filled field holds now, in the same terms as its Fill Plan entry."""
    if entry.kind in (Kind.TEXT, Kind.LONG_TEXT, Kind.LINK, Kind.DATE):
        return page.locator(f'[data-qp-ref="{field.ref}"]').input_value()
    if entry.kind is Kind.RADIO:
        checked = [option for i, option in enumerate(field.options)
                   if page.locator(f'[data-qp-ref="{field.ref}-{i}"]').evaluate(_IS_CHECKED)]
        return checked[0] if len(checked) == 1 else ""
    if entry.kind is Kind.SELECT:
        shown: str = page.locator(f'[data-qp-ref="{field.ref}"]').evaluate(_SHOWN_CHOICE_JS)
        return "" if _PLACEHOLDER.match(shown) else shown
    if entry.kind is Kind.CHECKBOX and not field.options:
        return TICKED if page.locator(f'[data-qp-ref="{field.ref}"]').evaluate(_IS_CHECKED) else UNTICKED
    raise _unsupported(entry)


def _unsupported(entry: FillPlanEntry) -> Blocked:
    # Checkbox groups and file fields arrive in later tickets.
    return Blocked(f"{entry.label!r} is a {entry.kind}, which I can't fill in yet")
