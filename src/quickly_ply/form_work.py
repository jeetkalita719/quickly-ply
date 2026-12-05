"""Form work: everything that touches the browser for one Application.

During filling it only types into fields and picks options. It never presses a button, so nothing can be
sent before the user approves. Only `submit_application`, run after approval, presses the final button.

A CAPTCHA pauses the work with its browser left open, so the user can solve it in the live view, and the work
carries on from the same page afterwards.
"""

from __future__ import annotations

import mimetypes
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any, Generic, TypeVar
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import FilePayload, Page, Playwright, sync_playwright

from quickly_ply.fill_plan import TICKED, UNTICKED, FillPlan, FillPlanEntry, FormField, Kind, PlannedApplication
from quickly_ply.ports import BrowserProvider, BrowserSession, FileStore

_EXTRACT_JS = (Path(__file__).parent / "extract_fields.js").read_text(encoding="utf-8")

T = TypeVar("T")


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


class CaptchaFound(Exception):
    """A CAPTCHA is in the way. It is raised before the final button is pressed, so nothing was sent.

    The browser is left open on it, so the user can solve it in the live view, and `hold` carries on from there.
    """

    def __init__(self, hold: CaptchaHold[Any]) -> None:
        super().__init__("a CAPTCHA is in the way")
        self.hold = hold


class CaptchaHold(Generic[T]):
    """Form work stopped at a CAPTCHA, with its browser left open on it."""

    def __init__(self, session: BrowserSession, then: Callable[[Page], T]) -> None:
        self._session = session
        self._then = then

    @property
    def live_view_url(self) -> str:
        url = self._session.live_view_url
        assert url is not None, "Form work only pauses in a browser with a live view"
        return url

    def unsolved(self) -> bool:
        """Whether the CAPTCHA is still there to be solved. A browser that has closed, such as when its session
        timed out, has nothing left to wait for: resuming it raises `Blocked`."""
        with sync_playwright() as pw:
            try:
                page = _page(pw, self._session)
            except PlaywrightError:
                return False
            try:
                return _captcha(page)
            except PlaywrightError:
                return True  # Mid-navigation, as a page often is just after its CAPTCHA is solved.

    def resume(self) -> T:
        """Carry on from the same page, once the CAPTCHA is solved.

        Like the work that paused, it may raise `CaptchaFound` again, `JobClosed` or `Blocked`. It raises `Blocked`
        too if the browser closed before the CAPTCHA was solved.
        """
        with sync_playwright() as pw:
            try:
                page = _page(pw, self._session)
            except PlaywrightError as e:
                self.close()
                raise Blocked("the browser closed before the CAPTCHA was solved") from e
            with _closing_unless_held(self._session):
                return _run_step(self._session, page, self._then)

    def close(self) -> None:
        """Give up on the CAPTCHA and close its browser, or whatever is left of it."""
        with suppress(Exception):  # It may have closed already, such as when its session timed out.
            self._session.close()


class _CaptchaShowing(Exception):
    """Raised by a step of Form work that meets an unsolved CAPTCHA. `then` is what to do once it is solved; None
    means the step again from the start."""

    def __init__(self, then: Callable[[Page], Any] | None = None) -> None:
        self.then = then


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
    return _in_fresh_browser(browser, url, _read_page)


def _read_page(page: Page) -> PageRead:
    fields, text = _extract(page)
    links: list[dict[str, str]] = page.evaluate(_LINKS_JS)
    return PageRead([FormField.model_validate(f.model_dump()) for f in fields], text,
                    [PageLink(link["text"], link["href"]) for link in links], _closed(page.url, fields, text))


def fill_application(
    browser: BrowserProvider,
    files: FileStore,
    apply_url: str,
    plan: Callable[[list[FormField], str], PlannedApplication],
) -> FillOutcome:
    """Open the Apply URL and build a Fill Plan for its fields. If it is complete, fill them in and screenshot the
    result.

    Raises `JobClosed`, `Blocked`, or `CaptchaFound` if a CAPTCHA hides the form.
    """
    return _in_fresh_browser(browser, apply_url, partial(_plan_and_fill, files, plan))


def _plan_and_fill(files: FileStore, plan: Callable[[list[FormField], str], PlannedApplication],
                   page: Page) -> FillOutcome:
    fields, text = _read_form(page)
    planned = plan([FormField.model_validate(f.model_dump()) for f in fields], text)
    if planned.question is not None:
        return FillOutcome(planned, None)
    return _fill_planned(page, files, fields, planned)


def fill_answered(browser: BrowserProvider, files: FileStore, apply_url: str,
                  planned: PlannedApplication) -> FillOutcome:
    """Fill a Fill Plan completed by the user's answers into a fresh browser and screenshot the result.

    Raises `JobClosed` if the job has closed since, `Blocked` if the form can't take the Fill Plan, such as when it
    no longer has one of the planned fields, and `CaptchaFound` if a CAPTCHA hides the form.
    """
    assert planned.question is None, "every Missing Answer must be answered before filling"
    return _in_fresh_browser(browser, apply_url,
                             lambda page: _fill_planned(page, files, _read_form(page)[0], planned))


def _fill_planned(page: Page, files: FileStore, fields: list[_ExtractedField],
                  planned: PlannedApplication) -> FillOutcome:
    """Fill every entry into the form and screenshot it. A `Blocked` carries the Fill Plan and screenshot."""
    by_label = {f.label: f for f in fields}
    try:
        for entry in planned.fill_plan.entries:
            if entry.label not in by_label:
                raise Blocked(f"the form no longer has the field {entry.label!r}")
            _fill(page, files, by_label[entry.label], entry)
    except Blocked as e:
        raise Blocked(str(e), FillOutcome(planned, page.screenshot(full_page=True))) from e
    return FillOutcome(planned, page.screenshot(full_page=True))


def _in_fresh_browser(browser: BrowserProvider, url: str, then: Callable[[Page], T]) -> T:
    """Open the page in a fresh browser session and do `then` on it. The session is closed afterwards, unless
    `then` met a CAPTCHA: `CaptchaFound` leaves it open for the live view.

    Raises `Blocked` if the page won't load.
    """
    session = browser.start_session()
    with _closing_unless_held(session), sync_playwright() as pw:
        page = _page(pw, session)
        try:
            page.goto(url, wait_until="load")
        except PlaywrightError as e:
            raise Blocked("the page wouldn't load") from e
        return _run_step(session, page, then)


def _run_step(session: BrowserSession, page: Page, then: Callable[[Page], T]) -> T:
    """Do `then` on the page, turning a CAPTCHA it meets into `CaptchaFound`, or into `Blocked` in a browser with no
    live view for the user to solve it in."""
    try:
        return then(page)
    except _CaptchaShowing as e:
        if session.live_view_url is None:
            raise Blocked("the page shows a CAPTCHA, and this browser has no live view to solve it in") from None
        raise CaptchaFound(CaptchaHold(session, e.then or then)) from None


@contextmanager
def _closing_unless_held(session: BrowserSession) -> Iterator[None]:
    try:
        yield
    except CaptchaFound:
        raise  # The browser stays open on the CAPTCHA.
    except BaseException:
        session.close()
        raise
    session.close()


def _page(pw: Playwright, session: BrowserSession) -> Page:
    context = pw.chromium.connect_over_cdp(session.cdp_url).contexts[0]
    return context.pages[0] if context.pages else context.new_page()


def _extract(page: Page) -> tuple[list[_ExtractedField], str]:
    """The page's form fields and text.

    Raises `Blocked` if the page crashes or navigates away while being read.
    """
    try:
        read: dict[str, Any] = page.evaluate(_EXTRACT_JS)
    except PlaywrightError as e:
        raise Blocked("the page wouldn't load") from e
    return [_ExtractedField.model_validate(f) for f in read["fields"]], str(read["text"])


def _read_form(page: Page) -> tuple[list[_ExtractedField], str]:
    """The fields and text of a form that can be filled in.

    Raises `JobClosed` or `Blocked` if the page isn't one. A CAPTCHA standing in front of the form pauses the step
    reading it, which starts again once the CAPTCHA is solved. One inside the form is left for the submit, since the
    form is filled again in a fresh browser then.
    """
    fields, text = _extract(page)
    if _closed(page.url, fields, text):
        raise JobClosed()
    if not fields:
        if _captcha(page):
            raise _CaptchaShowing()
        raise Blocked("the page has no form I can fill in")
    return fields, text


# Whether the page shows a CAPTCHA still to be solved. reCAPTCHA, hCaptcha and Turnstile each keep their response
# token in a field named for them, empty until the CAPTCHA is solved. An invisible widget, such as reCAPTCHA's
# badge, has nothing for the user to solve, so only a widget that shows on the page counts.
_CAPTCHA_JS = """() => [...document.querySelectorAll(
    '[name="g-recaptcha-response"], [name="h-captcha-response"], [name="cf-turnstile-response"]')]
  .some(token => {
    const widget = token.closest('.g-recaptcha, .h-captcha, .cf-turnstile, [data-sitekey]') || token.parentElement;
    return !token.value && !widget.closest('.grecaptcha-badge, [data-size=invisible]') &&
      widget.getClientRects().length > 0;
  })"""


def _captcha(page: Page) -> bool:
    return bool(page.evaluate(_CAPTCHA_JS))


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


def submit_application(browser: BrowserProvider, files: FileStore, apply_url: str,
                       fill_plan: FillPlan) -> SubmitOutcome:
    """Replay an approved Fill Plan in a fresh browser, verify every field, press the final button and
    classify the result page.

    Raises `JobClosed`, `CaptchaFound`, or `Blocked` if anything else stops it before the final button is pressed.
    """
    return _in_fresh_browser(browser, apply_url, partial(_replay, files, fill_plan))


def _replay(files: FileStore, fill_plan: FillPlan, page: Page) -> SubmitOutcome:
    extracted, _ = _read_form(page)
    fields = {f.label: f for f in extracted}
    for entry in fill_plan.entries:
        if entry.label not in fields:
            raise Blocked(f"the form no longer has the field {entry.label!r}")
        _fill(page, files, fields[entry.label], entry)
    return _verify_and_press(fill_plan, fields, page)


def _verify_and_press(fill_plan: FillPlan, fields: dict[str, _ExtractedField], page: Page) -> SubmitOutcome:
    """Verify every filled field, press the final button and classify the result page.

    A CAPTCHA still to be solved pauses it just before the final button. Solving it comes back here, so every field
    is verified again, in case it changed in the live view, before anything is sent.
    """
    for entry in fill_plan.entries:
        if (actual := _read(page, fields[entry.label], entry)) != entry.value:
            raise Blocked(f"{entry.label!r} holds {actual!r} instead of {entry.value!r}")
    final = page.get_by_role("button", name=_FINAL_BUTTON)
    if final.count() != 1:
        raise Blocked("I couldn't tell which button sends the application")
    if _captcha(page):
        raise _CaptchaShowing(partial(_verify_and_press, fill_plan, fields))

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


def _fill(page: Page, files: FileStore, field: _ExtractedField, entry: FillPlanEntry) -> None:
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
    elif entry.kind is Kind.FILE and entry.file_id is not None:
        content_type = mimetypes.guess_type(entry.value)[0] or "application/octet-stream"
        page.locator(f'[data-qp-ref="{field.ref}"]').set_input_files(
            FilePayload(name=entry.value, mimeType=content_type, buffer=files.get(entry.file_id)))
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
        selected = page.locator(f'[data-qp-ref="{field.ref}"] [role=option][aria-selected=true]')
        return selected.inner_text().strip() if selected.count() == 1 else ""
    if entry.kind is Kind.CHECKBOX and not field.options:
        return TICKED if page.locator(f'[data-qp-ref="{field.ref}"]').evaluate(_IS_CHECKED) else UNTICKED
    if entry.kind is Kind.FILE:
        return str(page.locator(f'[data-qp-ref="{field.ref}"]').evaluate("el => el.files[0]?.name ?? ''"))
    raise _unsupported(entry)


def _unsupported(entry: FillPlanEntry) -> Blocked:
    # Checkbox groups arrive with ticket 22, and file fields other than the resume with ticket 13.
    return Blocked(f"{entry.label!r} is a {entry.kind}, which I can't fill in yet")
