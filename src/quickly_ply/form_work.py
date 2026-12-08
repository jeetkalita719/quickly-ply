"""Form work: everything that touches the browser for one Application.

During filling it types into fields and picks options, and walks a multi-page form a page at a time. Under the
final-button rule, the only controls it presses are known non-final ones: a dropdown's own trigger, a job page's
Apply link, and the Next, Continue or "Save and Continue" button that moves a form on to its next page. Any other
button might send the application, so nothing can be sent before the user approves. Only `submit_application`,
run after approval, presses the final button.

A CAPTCHA pauses the work with its browser left open, so the user can solve it in the live view, and the work
carries on from the same page afterwards. So does a login wall, any page asking for a password: the user logs in, or
signs up, in the live view, in a browser started from the tenant's Portal Session so the login is saved into it, and
the work starts over from the Apply URL, logged in. Form work never reads or types a password (ADR-0003, ADR-0008).
"""

from __future__ import annotations

import mimetypes
import re
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from enum import StrEnum
from functools import partial
from pathlib import Path
from typing import Any, Generic, TypeVar
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import BrowserType, FilePayload, Page, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from quickly_ply.fill_plan import (TICKED, UNTICKED, FillPlan, FillPlanEntry, FormField, Kind, PlannedApplication,
                                   asks)
from quickly_ply.ports import BrowserProvider, BrowserSession, FileStore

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


class FormChanged(Exception):
    """The form being submitted no longer has the fields its Fill Plan was planned from: some were added, removed
    or relabelled, or offer other options. It is raised before the final button is pressed, so nothing was sent."""


class Wait(StrEnum):
    """What Form work waits on the user for in the live view."""

    CAPTCHA = "CAPTCHA"
    LOGIN = "login"


@dataclass(frozen=True)
class Portal:
    """The Portal Session of an Apply URL's portal tenant, by its name with the browser provider. `saved` says
    whether one has been saved for the work to start from. A login wall met without one is shown in a browser started
    from it anyway, so the login made there is saved into it."""

    session: str
    saved: bool


class LiveViewNeeded(Exception):
    """A CAPTCHA or a login wall is in the way. It is raised before the final button is pressed, so nothing was sent.

    The browser is left open on it, so the user can clear it in the live view, and `hold` carries on from there.
    """

    def __init__(self, hold: LiveViewHold[Any]) -> None:
        super().__init__(f"a {hold.wait} is in the way")
        self.hold = hold


@dataclass(frozen=True)
class _Work(Generic[T]):
    """A piece of Form work: `start` run on `url` in a fresh browser, starting from `portal` if it is saved."""

    browser: BrowserProvider
    url: str
    start: Callable[[Page], T]
    portal: Portal | None


class LiveViewHold(Generic[T]):
    """Form work stopped at a CAPTCHA or a login wall, with its browser left open on it. `from_portal` says whether
    the browser was started from the tenant's Portal Session."""

    def __init__(self, work: _Work[T], session: BrowserSession, from_portal: bool, wait: Wait,
                 then: Callable[[Page], T]) -> None:
        self._work = work
        self._session = session
        self._from_portal = from_portal
        self._then = then
        self.wait = wait

    @property
    def live_view_url(self) -> str:
        url = self._session.live_view_url
        assert url is not None, "Form work only pauses in a browser with a live view"
        return url

    @property
    def portal_session(self) -> str | None:
        """The Portal Session the held browser started from, and saves back into when it closes."""
        return self._work.portal.session if self._from_portal and self._work.portal is not None else None

    def waiting(self) -> bool:
        """Whether the CAPTCHA is still there to be solved, or the login wall to be got past. A browser that has
        closed, such as when its session timed out, has nothing left to wait for: resuming it raises `Blocked`."""
        with sync_playwright() as pw:
            try:
                page = _page(pw.chromium, self._session)
            except PlaywrightError:
                return False
            try:
                return _captcha(page) if self.wait is Wait.CAPTCHA else _login_wall(page)
            except PlaywrightError:
                return True  # Mid-navigation, as a page often is just after its CAPTCHA is solved or a login.

    def resume(self) -> T:
        """Carry on: from the same page once a CAPTCHA is solved, or from the Apply URL again once logged in.

        Like the work that paused, it may raise `LiveViewNeeded` again, `JobClosed` or `Blocked`. It raises `Blocked`
        too if the browser closed while waiting.
        """
        with sync_playwright() as pw:
            try:
                page = _page(pw.chromium, self._session)
            except PlaywrightError as e:
                self.close()
                raise Blocked(f"the browser closed before {_CLEARED[self.wait]}") from e
            with _closing_unless_held(self._session):
                if self.wait is Wait.LOGIN:
                    _goto(page, self._work.url)
                return _run_step(self._work, self._session, self._from_portal, page, self._then)

    def close(self) -> None:
        """Give up waiting and close the browser, or whatever is left of it."""
        with suppress(Exception):  # It may have closed already, such as when its session timed out.
            self._session.close()


# How a hold's wait ends, for saying it didn't.
_CLEARED = {Wait.CAPTCHA: "the CAPTCHA was solved", Wait.LOGIN: "you logged in"}


class _UserNeeded(Exception):
    """Raised by a step of Form work that meets a CAPTCHA or a login wall. `then` is what to do once a CAPTCHA is
    solved; None means the step again from the start. After a login the work always starts over."""

    def __init__(self, wait: Wait, then: Callable[[Page], Any] | None = None) -> None:
        self.wait = wait
        self.then = then


@dataclass(frozen=True)
class FillOutcome:
    """The planned Application, and a screenshot of each page of the filled form once its Fill Plan is complete.
    While Missing Answers remain, the fill stops there and there are no screenshots."""

    planned: PlannedApplication
    screenshots: list[bytes]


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
    planned: PlannedApplication | None = None,
    portal: Portal | None = None,
) -> FillOutcome:
    """Open the Apply URL and fill in its form a page at a time, screenshotting each page. A page's Fill Plan comes
    from `planned` if it covers that page, as it does once the user has answered the Missing Answers that stopped
    an earlier fill; otherwise `plan` builds it from the page's fields and the text of the pages so far. The fill
    stops at the first page whose plan leaves Missing Answers.

    Raises `JobClosed`, `Blocked`, or `LiveViewNeeded` if a CAPTCHA or a login wall hides the form.
    """
    assert planned is None or planned.question is None, "every Missing Answer must be answered before filling"
    return _in_fresh_browser(browser, apply_url, partial(_fill_pages, files, plan, _Walk(planned)), portal)


@dataclass(frozen=True)
class _Walk:
    """How far a fill has got through a multi-page form: the page it is on, counting from 0, what is planned, the
    screenshots of the pages filled, the text of the pages read and the field labels of the page it left."""

    planned: PlannedApplication | None
    number: int = 0
    screenshots: tuple[bytes, ...] = ()
    texts: tuple[str, ...] = ()
    left: tuple[str, ...] = ()


def _fill_pages(files: FileStore, plan: Callable[[list[FormField], str], PlannedApplication], walk: _Walk,
                page: Page) -> FillOutcome:
    """Fill the form from the page `walk` has reached to its last page. A `Blocked` carries the Fill Plan so far
    and the screenshots, once anything is planned."""
    planned = walk.planned
    try:
        while True:
            if walk.number == 0:
                page, fields, text = _read_form(page)
            else:
                fields, text = _read_later_page(page, walk.number, walk.left,
                                                partial(_fill_pages, files, plan, walk))
            texts = (*walk.texts, text)
            if fields and not (planned and any(f.page == walk.number for f in planned.fields)):
                page_planned = plan([FormField.model_validate(f.model_dump()) for f in fields], "\n\n".join(texts))
                planned = page_planned if planned is None else planned.with_page(page_planned)
            assert planned is not None, "the first page of a form has fields"
            if planned.question is not None:
                return FillOutcome(planned, [])
            _fill_page(page, files, fields, [e for e in planned.fill_plan.entries if e.page == walk.number])
            screenshots = (*walk.screenshots, page.screenshot(full_page=True))
            if not _press_next(page, walk.number):
                return FillOutcome(planned, list(screenshots))
            walk = _Walk(planned, walk.number + 1, screenshots, texts, tuple(f.label for f in fields))
    except Blocked as e:
        if e.filled is not None or planned is None:
            raise
        try:
            screenshots = (*walk.screenshots, page.screenshot(full_page=True))
        except PlaywrightError:
            screenshots = walk.screenshots
        raise Blocked(str(e), FillOutcome(planned, list(screenshots)) if screenshots else None) from e


def _fill_page(page: Page, files: FileStore, fields: list[_ExtractedField], entries: list[FillPlanEntry]) -> None:
    """Fill a page's entries into its fields."""
    by_label = {f.label: f for f in fields}
    for entry in entries:
        if entry.label not in by_label:
            raise Blocked(f"the form no longer has the field {entry.label!r}")
        _fill(page, files, by_label[entry.label], entry)


def _in_fresh_browser(browser: BrowserProvider, url: str, then: Callable[[Page], T],
                      portal: Portal | None = None) -> T:
    """Open the page in a fresh browser session, started from `portal` if it is saved, and do `then` on it. The
    session is closed afterwards, unless `then` met a CAPTCHA or a login wall: `LiveViewNeeded` leaves it open for the
    live view.

    Raises `Blocked` if the page won't load.
    """
    from_portal = portal is not None and portal.saved
    session = browser.start_session(portal.session if portal is not None and from_portal else None)
    with _closing_unless_held(session), sync_playwright() as pw:
        page = _page(pw.chromium, session)
        _goto(page, url)
        return _run_step(_Work(browser, url, then, portal), session, from_portal, page, then)


def _goto(page: Page, url: str) -> None:
    try:
        page.goto(url, wait_until="load")
    except PlaywrightError as e:
        raise Blocked("the page wouldn't load") from e


def _run_step(work: _Work[T], session: BrowserSession, from_portal: bool, page: Page, then: Callable[[Page], T]) -> T:
    """Do `then` on the page, turning a CAPTCHA or login wall it meets into `LiveViewNeeded`, or into `Blocked` in a
    browser with no live view for the user to clear it in.

    A login wall in a browser not started from the tenant's Portal Session is shown again in one that is, so the
    login is saved, and this browser is closed.
    """
    try:
        return then(page)
    except _UserNeeded as e:
        if session.live_view_url is None:
            raise Blocked(_NO_LIVE_VIEW[e.wait]) from None
        if e.wait is Wait.CAPTCHA:
            raise LiveViewNeeded(LiveViewHold(work, session, from_portal, e.wait, e.then or then)) from None
        if work.portal is None:
            raise Blocked("the page asks you to log in") from None  # Only reading a page has no portal.
        if not from_portal:
            login_page, connected = page.url, page.context.browser
            assert connected is not None, "a page reached over CDP belongs to a connected browser"
            session.close()
            session = _open_from_portal(work.browser, work.portal, connected.browser_type, login_page)
        raise LiveViewNeeded(LiveViewHold(work, session, True, e.wait, work.start)) from None


_NO_LIVE_VIEW = {
    Wait.CAPTCHA: "the page shows a CAPTCHA, and this browser has no live view to solve it in",
    Wait.LOGIN: "the page asks you to log in, and this browser has no live view to log in through",
}


def _open_from_portal(browser: BrowserProvider, portal: Portal, chromium: BrowserType, url: str) -> BrowserSession:
    """A fresh browser started from the Portal Session, open on `url`."""
    session = browser.start_session(portal.session)
    try:
        _goto(_page(chromium, session), url)
    except BaseException:
        session.close()
        raise
    return session


@contextmanager
def _closing_unless_held(session: BrowserSession) -> Iterator[None]:
    try:
        yield
    except LiveViewNeeded:
        raise  # The browser stays open for the live view.
    except BaseException:
        session.close()
        raise
    session.close()


def _page(chromium: BrowserType, session: BrowserSession) -> Page:
    """The session's newest tab, which is the form's once a job page's Apply link has opened it in a new one."""
    context = chromium.connect_over_cdp(session.cdp_url).contexts[0]
    return context.pages[-1] if context.pages else context.new_page()


def _extract(page: Page) -> tuple[list[_ExtractedField], str]:
    """The page's form fields and text.

    Raises `Blocked` if the page crashes or navigates away while being read.
    """
    try:
        read: dict[str, Any] = page.evaluate(_EXTRACT_JS)
    except PlaywrightError as e:
        raise Blocked("the page wouldn't load") from e
    return [_ExtractedField.model_validate(f) for f in read["fields"]], str(read["text"])


def _read_form(page: Page) -> tuple[Page, list[_ExtractedField], str]:
    """The page holding a form that can be filled in, with the form's fields, their options read, and its text. A
    job description page's Apply link is followed to the form, into the newest tab if it opens one.

    Raises `JobClosed` or `Blocked` if there is no such form. A CAPTCHA standing in front of the form pauses the step
    reading it, which starts again once the CAPTCHA is solved. One inside the form is left for the submit, since the
    form is filled again in a fresh browser then. A page asking for a password is a login wall, which pauses the work
    for the user to log in.

    Only the first page a fill opens is read this way. A later page of a multi-page form is never a job page, and
    its Apply button may well be the final one.
    """
    fields, text = _extract(page)
    for _ in range(_MAX_APPLY_LINKS):
        if fields or _closed(page.url, fields, text) or _captcha(page) or (form_page := _follow_apply(page)) is None:
            break
        page = form_page
        fields, text = _extract(page)
    if _closed(page.url, fields, text):
        raise JobClosed()
    if not fields:
        if _captcha(page):
            raise _UserNeeded(Wait.CAPTCHA)
        raise Blocked("the page has no form I can fill in")
    _stop_at_login_wall(fields)
    return page, [_with_options(page, f) for f in fields], text


# A job description page's Apply button, which only opens the form.
_APPLY = re.compile(r"^\s*apply(\s+(now|here|manually|for this (job|role|position)))?\s*$", re.IGNORECASE)
# Visible links that go to another address. A link can only navigate, never send anything, unlike a button.
_ADDRESS_LINKS = "a[href]:not([href^='javascript:']):not([href^='#']):visible"
# How long the Apply button gets to open the form in a new tab before it counts as opening it in the same one.
_NEW_TAB_TIMEOUT_MS = 3_000
# How many Apply links in a row may lead to a form: a job page's Apply, then a portal's choice of how to apply, such
# as Workday's Apply Manually.
_MAX_APPLY_LINKS = 3


def _read_later_page(page: Page, number: int, left: tuple[str, ...],
                     then: Callable[[Page], Any]) -> tuple[list[_ExtractedField], str]:
    """The fields of a later page of a multi-page form, numbered with the page, their options read, and its text.
    A page may have none, such as one that only reviews the answers. A CAPTCHA standing in front of the page pauses
    the work, which carries on with `then` once it is solved, and a page asking for a password is a login wall.

    `left` is the field labels of the page Next was pressed on. A page with the very same fields is that page drawn
    again, as one that redraws itself to show an error, so the form didn't move on: that raises `Blocked`.
    """
    fields, text = _extract(page)
    if not fields and _captcha(page):
        raise _UserNeeded(Wait.CAPTCHA, then)
    _stop_at_login_wall(fields)
    if fields and tuple(f.label for f in fields) == left:
        raise Blocked(f"the form wouldn't go past page {number}")
    return [_with_options(page, f.model_copy(update={"page": number})) for f in fields], text


# The buttons that move a multi-page form on to its next page. The final-button rule counts them as non-final, so
# they're the only buttons Form work presses before Submitting. A form's last page is the one without one.
_NEXT = re.compile(r"^\s*(next|continue|save\s+(and|&)\s+continue)(\s+(page|step))?\s*[›>→»]?\s*$", re.IGNORECASE)
# The most pages a form may have, in case pressing Next never reaches its end.
_MAX_PAGES = 20
# How long the next page gets to show after Next is pressed.
_NEXT_PAGE_SECONDS = 10
# Whether the page shown before Next was pressed has gone: none of the fields read from it shows any more, and the
# page's text has changed. A page that stays, with an error saying a field needs an answer, hasn't.
_LEFT_PAGE_JS = """before => !!document.body && document.body.innerText !== before &&
  ![...document.querySelectorAll('[data-qp-ref]')].some(el => el.getClientRects().length > 0)"""


def _press_next(page: Page, number: int) -> bool:
    """Press the button that moves a multi-page form on from page `number` and wait for the next page. False if
    the page has no such button, which makes it the form's last page.

    Raises `Blocked` if the form won't move on, such as when it says a field needs an answer.
    """
    buttons = [b for b in page.get_by_role("button", name=_NEXT).all() if b.is_visible()]
    if not buttons:
        return False
    if number + 1 >= _MAX_PAGES:
        raise Blocked(f"the form goes on for more than {_MAX_PAGES} pages")
    before = page.inner_text("body")
    try:
        buttons[0].click()
    except PlaywrightError as e:
        raise Blocked(f"page {number + 1}'s Next button wouldn't press") from e
    deadline = time.monotonic() + _NEXT_PAGE_SECONDS
    while not _left_page(page, before):
        if time.monotonic() > deadline:
            raise Blocked(f"the form wouldn't go past page {number + 1}")
        page.wait_for_timeout(100)
    try:
        page.wait_for_load_state("load")
    except PlaywrightError as e:
        raise Blocked("the page wouldn't load") from e
    return True


def _left_page(page: Page, before: str) -> bool:
    try:
        return bool(page.evaluate(_LEFT_PAGE_JS, before))
    except PlaywrightError:
        return False  # Mid-navigation to the next page.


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


def _stop_at_login_wall(fields: list[_ExtractedField]) -> None:
    """Pause for the user to log in if the page asks for a password, before anything is planned or typed. Typing it
    would need it asked in chat, and kept as a Saved Answer the LLM reads."""
    if any(f.kind is Kind.PASSWORD for f in fields):
        raise _UserNeeded(Wait.LOGIN)


# Whether the page still asks for a password: a login wall not yet got past. A page still loading, as one is between
# the redirects that follow a login, counts as the wall until it shows what comes next.
_LOGIN_WALL_JS = """() => document.readyState !== 'complete' || location.href === 'about:blank' ||
  [...document.querySelectorAll('input[type=password]')].some(el => el.getClientRects().length > 0)"""


def _login_wall(page: Page) -> bool:
    return bool(page.evaluate(_LOGIN_WALL_JS))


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


# Labels of the final button, pressed only in Submitting, on the form's last page. Before then no button is pressed
# but the known non-final ones above, so one labelled like this, or one Form work can't classify, never is.
_FINAL_BUTTON = re.compile(r"^\s*(submit|apply|send|finish)\b", re.IGNORECASE)

# Text a result page shows when the site confirms the application went through. Anything else counts as
# unconfirmed, so a page the agent doesn't recognise can never mark an Application Submitted.
_CONFIRMATION = re.compile(
    r"response has been recorded|thank you for (applying|your application)|"
    r"application (has been )?(received|submitted)|we('ve| have) received your application",
    re.IGNORECASE,
)


def submit_application(browser: BrowserProvider, files: FileStore, apply_url: str,
                       fill_plan: FillPlan, portal: Portal | None = None) -> SubmitOutcome:
    """Replay an approved Fill Plan in a fresh browser, verify every field, press the final button and
    classify the result page.

    Raises `JobClosed`, `LiveViewNeeded`, `FormChanged` if the form no longer has the fields the Fill Plan was
    planned from, or `Blocked` if anything else stops it before the final button is pressed.
    """
    return _in_fresh_browser(browser, apply_url, partial(_replay, files, fill_plan, 0, ()), portal)


def _replay(files: FileStore, fill_plan: FillPlan, number: int, left: tuple[str, ...], page: Page) -> SubmitOutcome:
    """Replay the Fill Plan from page `number` of the form, verifying each page before moving on from it, and press
    the final button on the last page. `left` is the field labels of the page before, if any."""
    while True:
        if number == 0:
            page, extracted, _ = _read_form(page)
        else:
            extracted, _ = _read_later_page(page, number, left, partial(_replay, files, fill_plan, number, left))
        planned_fields = [f for f in fill_plan.fields if f.page == number]
        if fill_plan.fields and [asks(f) for f in extracted] != [asks(f) for f in planned_fields]:
            raise FormChanged()
        fields = {f.label: f for f in extracted}
        entries = [e for e in fill_plan.entries if e.page == number]
        _fill_page(page, files, extracted, entries)
        _verify(entries, fields, page)
        if not _press_next(page, number):
            break
        number, left = number + 1, tuple(f.label for f in extracted)
    if any(f.page > number for f in fill_plan.fields):
        raise FormChanged()  # It has fewer pages than it had.
    if later := next((e for e in fill_plan.entries if e.page > number), None):
        raise Blocked(f"the form no longer has the field {later.label!r}")
    return _press_final(entries, fields, page)


def _verify(entries: list[FillPlanEntry], fields: dict[str, _ExtractedField], page: Page) -> None:
    """Raise `Blocked` unless every filled field holds its planned value."""
    for entry in entries:
        if (actual := _read(page, fields[entry.label], entry)) != entry.value:
            raise Blocked(f"{entry.label!r} holds {actual!r} instead of {entry.value!r}")


def _press_final(entries: list[FillPlanEntry], fields: dict[str, _ExtractedField], page: Page) -> SubmitOutcome:
    """Press the final button on the form's last page and classify the result page.

    A CAPTCHA still to be solved pauses it just before the final button. Solving it comes back to verify the last
    page's fields again, in case they changed in the live view, before anything is sent.
    """
    final = page.get_by_role("button", name=_FINAL_BUTTON)
    if final.count() != 1:
        raise Blocked("I couldn't tell which button sends the application")
    if _captcha(page):
        raise _UserNeeded(Wait.CAPTCHA, partial(_verify_and_press, entries, fields))

    before = page.inner_text("body")
    final.click()
    return _result(page, before)


def _verify_and_press(entries: list[FillPlanEntry], fields: dict[str, _ExtractedField], page: Page) -> SubmitOutcome:
    """Verify the last page's fields and press the final button. Only the last page is still there to verify; the
    earlier ones were verified before Next took the form past them."""
    _verify(entries, fields, page)
    return _press_final(entries, fields, page)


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
        shown: str = page.locator(f'[data-qp-ref="{field.ref}"]').evaluate(_SHOWN_CHOICE_JS)
        return "" if _PLACEHOLDER.match(shown) else shown
    if entry.kind is Kind.CHECKBOX and not field.options:
        return TICKED if page.locator(f'[data-qp-ref="{field.ref}"]').evaluate(_IS_CHECKED) else UNTICKED
    if entry.kind is Kind.FILE:
        return str(page.locator(f'[data-qp-ref="{field.ref}"]').evaluate("el => el.files[0]?.name ?? ''"))
    raise _unsupported(entry)


def _unsupported(entry: FillPlanEntry) -> Blocked:
    # Checkbox groups arrive in a later ticket, and file fields other than a resume or cover letter too.
    return Blocked(f"{entry.label!r} is a {entry.kind}, which I can't fill in yet")
