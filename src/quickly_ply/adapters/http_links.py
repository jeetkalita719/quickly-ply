"""Resolves links over plain HTTP, following redirects the way a link shortener sends them."""

from __future__ import annotations

import httpx

_TIMEOUT = httpx.Timeout(10.0)


class HttpLinkResolver:
    def resolve(self, link: str) -> str:
        try:
            with httpx.Client(follow_redirects=True, timeout=_TIMEOUT,
                              headers={"User-Agent": "Mozilla/5.0 (compatible; quickly-ply)"}) as client:
                # Streaming reads only the headers, so a big page is never downloaded just to learn its address.
                with client.stream("GET", link) as response:
                    return str(response.url)
        except httpx.HTTPError:
            return link
