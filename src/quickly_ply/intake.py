"""Intake: turns a Batch into new Applications and a receipt.

A Batch is split into posts at WhatsApp's message prefixes, and every link in a post becomes a Lead that keeps
the post's text as a fallback job description. Each link is resolved to its Apply URL by following its
redirects and dropping tracking parameters. There is only ever one Application per Apply URL, so a Lead that is
already tracked, or repeated within the Batch, is dropped and the receipt says which.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from quickly_ply.lifecycle import Application, Tracker

_LINK = re.compile(r"https?://[^\s<>\"']+")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

# What WhatsApp puts before each copied message: "[01/12/2026, 10:15] Sender: " (copied from the app)
# or "01/12/2026, 10:15 - Sender: " (from an export).
_PREFIX = re.compile(
    r"^(?:\[[^\]\n]*\d{1,2}[:.]\d{2}[^\]\n]*\]"
    r"|\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4},? \d{1,2}[:.]\d{2}(?:[:.]\d{2})?(?:\s?[AaPp]\.?[Mm]\.?)? -)"
    r" ?[^:\n]{1,60}?: ?",
    re.MULTILINE,
)


# Query parameters that only say where a click came from, never which job it is.
_TRACKING = re.compile(
    r"^(utm_.*|fbclid|gclid|dclid|msclkid|igshid|mc_cid|mc_eid|gh_src|lever-source|ref|ref_src|usp)$",
    re.IGNORECASE,
)
_RESOLVE_TIMEOUT = httpx.Timeout(10.0)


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
    """What became of a Batch. Posts without a link create nothing and are only listed: `email_posts` ask for
    a CV by email (Email-apply Leads, ticket 20), and `no_way_to_apply` give no way to apply at all."""

    found: int
    new: list[Application]
    drops: list[Drop]
    email_posts: list[str]
    no_way_to_apply: list[str]


def take_batch(text: str, tracker: Tracker) -> Receipt:
    """Create a Queued Application for each new Lead in the Batch, and account for everything else in it."""
    leads: list[Lead] = []
    email_posts: list[str] = []
    no_way_to_apply: list[str] = []
    for post in _posts(text):
        if links := _LINK.findall(post):
            leads += [Lead(resolve_apply_url(link.rstrip(".,;:!?)")), post) for link in links]
        elif _EMAIL.search(post):
            email_posts.append(post)
        else:
            no_way_to_apply.append(post)

    new: list[Application] = []
    drops: list[Drop] = []
    for lead in leads:
        if any(a.apply_url == lead.apply_url for a in new) or any(d.apply_url == lead.apply_url for d in drops):
            drops.append(Drop(lead.apply_url, None))
        elif existing := tracker.find(lead.apply_url):
            drops.append(Drop(lead.apply_url, existing))
        else:
            new.append(tracker.create(lead.apply_url, lead.post_text))
    return Receipt(len(leads), new, drops, email_posts, no_way_to_apply)


def resolve_apply_url(link: str) -> str:
    """Follow the link's redirects, then drop tracking parameters. An unreachable link is only cleaned."""
    try:
        with httpx.Client(follow_redirects=True, timeout=_RESOLVE_TIMEOUT,
                          headers={"User-Agent": "Mozilla/5.0 (compatible; quickly-ply)"}) as client:
            # Streaming reads only the headers, so a big page is never downloaded just to learn its address.
            with client.stream("GET", link) as response:
                link = str(response.url)
    except httpx.HTTPError:
        pass
    parts = urlsplit(link)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _TRACKING.match(k)]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, urlencode(query), parts.fragment))


def _posts(text: str) -> list[str]:
    """The Batch's posts with their prefixes stripped. A paste with no prefixes is one post."""
    starts = [m.start() for m in _PREFIX.finditer(text)] or [0]
    chunks = [text[:starts[0]], *(text[a:b] for a, b in zip(starts, [*starts[1:], len(text)]))]
    return [post for chunk in chunks if (post := _PREFIX.sub("", chunk, count=1).strip())]
