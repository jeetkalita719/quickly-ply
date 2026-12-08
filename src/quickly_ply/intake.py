"""Intake: turns a Batch into new Leads and a receipt, and each new Lead into an Application.

A Batch is split into posts at WhatsApp's message prefixes, and every link in a post becomes a Lead that keeps
the post's text as a fallback job description. Each link is resolved to its Apply URL by following its
redirects (through the link resolver) and dropping tracking parameters. There is only ever one Application per
Apply URL, so a Lead that is already tracked, or repeated within the Batch, is dropped and the receipt says which.

A post with no link but an email address is an Email-apply Lead. It has no page, so it is never opened: its
Application is prepared as an email for the user to send. One address often takes CVs for many roles, so its Apply URL
is a `mailto:` link to the address tagged with a fingerprint of the post (ADR-0008).

A new Lead whose page is a Listing never becomes an Application. Its roles are offered to the user instead, and
each role they choose becomes a Lead of its own, under the same dedup rules.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from quickly_ply.lifecycle import Application, RoleChoice, Tracker
from quickly_ply.listings import Role
from quickly_ply.ports import LinkResolver

_LINK = re.compile(r"https?://[^\s<>\"']+")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_MAILTO = "mailto:"
# How a post asks for the CV at an address, in the words before it: "Send your CV to", "Mail your resume to".
_ASKS_FOR_CV = re.compile(r"\b(cv|resume|résumé|apply|application)s?\b", re.IGNORECASE)

# What WhatsApp puts before each copied message: "[01/12/2026, 10:15] Sender: " (copied from the app)
# or "01/12/2026, 10:15 - Sender: " (from an export).
_PREFIX = re.compile(
    r"^(?:\[[^\]\n]*\d{1,2}[:.]\d{2}[^\]\n]*\]"
    r"|\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4},? \d{1,2}[:.]\d{2}(?:[:.]\d{2})?(?:\s?[AaPp]\.?[Mm]\.?)? -)"
    r" ?[^:\n]{1,60}?: ?",
    re.MULTILINE,
)

# Query parameters that only say where a click came from, never which job it is. `ref` is left alone: some
# job boards use it to name the job.
_TRACKING = re.compile(
    r"^(utm_.*|fbclid|gclid|dclid|msclkid|igshid|mc_cid|mc_eid|gh_src|lever-source|ref_src|usp)$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Lead:
    apply_url: str
    post_text: str


@dataclass(frozen=True)
class Drop:
    """A Lead that created no Application: `existing` already has its Apply URL, or, if None, an earlier Lead
    in the same Batch did."""

    apply_url: str
    existing: Application | None


@dataclass(frozen=True)
class Receipt:
    """What became of a Batch. Posts with neither a link nor an email address create nothing and are only listed,
    in `no_way_to_apply`."""

    found: int
    new: list[Lead]
    drops: list[Drop]
    no_way_to_apply: list[str]


def take_batch(text: str, tracker: Tracker, links: LinkResolver) -> Receipt:
    """Find the Batch's new Leads, and account for everything else in it. Nothing is created yet: each new Lead
    goes to `take_lead`, which may have to open its page."""
    leads: list[Lead] = []
    no_way_to_apply: list[str] = []
    for post in _posts(text):
        if found := _LINK.findall(post):
            leads += [Lead(_apply_url(links.resolve(_trim(link))), post) for link in found]
        elif _EMAIL.search(post):
            leads.append(Lead(_email_apply_url(post), post))
        else:
            no_way_to_apply.append(post)

    new: list[Lead] = []
    drops: list[Drop] = []
    for lead in leads:
        if any(a.apply_url == lead.apply_url for a in new) or any(d.apply_url == lead.apply_url for d in drops):
            drops.append(Drop(lead.apply_url, None))
        elif existing := tracker.find(lead.apply_url):
            drops.append(Drop(lead.apply_url, existing))
        else:
            new.append(lead)
    return Receipt(len(leads), new, drops, no_way_to_apply)


@dataclass(frozen=True)
class Listing:
    """A new Lead whose page lists several roles. It never becomes an Application; its roles are offered to the
    user instead."""

    url: str
    choices: list[RoleChoice]


FindRoles = Callable[[str], list[Role]]


def take_lead(lead: Lead, tracker: Tracker, find_roles: FindRoles) -> Application | Listing:
    """A Queued Application for a new Lead, or, if its page is a Listing, the roles it offers. An Email-apply Lead
    has no page, so it always becomes an Application."""
    if email_address(lead.apply_url) is not None:
        return tracker.create(lead.apply_url, lead.post_text)
    # A listing often links to itself ("All jobs"), sometimes tracking-tagged; that link isn't one of its roles.
    roles = [r for r in find_roles(lead.apply_url) if _apply_url(r.link) != lead.apply_url]
    if len(roles) >= 2:  # A page linking to just one role is that job's own page.
        return Listing(lead.apply_url, tracker.offer_roles(lead.post_text, roles))
    return tracker.create(lead.apply_url, lead.post_text)


def take_role(choice: RoleChoice, tracker: Tracker, links: LinkResolver) -> Application | Drop:
    """A role the user chose from a Listing, as a new Lead: a Queued Application, or a Drop if its Apply URL is
    already tracked."""
    apply_url = _apply_url(links.resolve(choice.link))
    if existing := tracker.find(apply_url):
        return Drop(apply_url, existing)
    return tracker.create(apply_url, choice.post_text)


def holds_lead(text: str) -> bool:
    """Whether a message holds what makes a Lead, a link or an email address, which makes it a Batch."""
    return _LINK.search(text) is not None or _EMAIL.search(text) is not None


def email_address(apply_url: str) -> str | None:
    """The address an Email-apply Lead's CV goes to, or None for a Lead with a page to apply on."""
    return apply_url.removeprefix(_MAILTO).partition("?")[0] if apply_url.startswith(_MAILTO) else None


def _email_apply_url(post: str) -> str:
    """An Email-apply Lead's Apply URL: the address the post asks for the CV at, the first if it doesn't say, tagged
    with the post's fingerprint. A post pasted again, prefix, spacing or case aside, has the same one."""
    found, start = list(_EMAIL.finditer(post)), 0
    address = found[0][0]
    for match in found:
        if _ASKS_FOR_CV.search(post, start, match.start()):
            address = match[0]
            break
        start = match.end()
    fingerprint = hashlib.sha256(" ".join(post.split()).casefold().encode()).hexdigest()[:8]
    return f"{_MAILTO}{address.lower()}?post={fingerprint}"


def pasted_text(post_text: str) -> str:
    """What the user pasted around a Lead's link, without the links, which can serve as its job description."""
    return _LINK.sub("", post_text).strip()


def _trim(link: str) -> str:
    """The link without the sentence punctuation that follows it in a post. A closing parenthesis stays when the
    link opened one, as Wikipedia-style links do."""
    link = link.rstrip(".,;:!?")
    while link.endswith(")") and link.count(")") > link.count("("):
        link = link[:-1].rstrip(".,;:!?")
    return link


def _apply_url(resolved: str) -> str:
    """The resolved link without tracking parameters, its query in a fixed order so that two links to one job
    that differ only in parameter order are one Apply URL."""
    parts = urlsplit(resolved)
    query = sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _TRACKING.match(k))
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, urlencode(query), parts.fragment))


def _posts(text: str) -> list[str]:
    """The Batch's posts with their prefixes stripped. A paste with no prefixes is one post."""
    starts = [m.start() for m in _PREFIX.finditer(text)] or [0]
    chunks = [text[:starts[0]], *(text[a:b] for a, b in zip(starts, [*starts[1:], len(text)]))]
    return [post for chunk in chunks if (post := _PREFIX.sub("", chunk, count=1).strip())]
