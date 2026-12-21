"""Web search for questions asked with the web toggle on (D-011): 3 results through the ddgs
library, which reads public search engines' result pages. Free and needs no API key.

The web is an extra source, never a requirement: if the search fails, finds nothing or
takes longer than 6 seconds, the answer is built from the documents alone.

Why Google first (checked 2026-12-20): Bing-based engines now return relative redirect
links ("/go/v1/...") that ddgs can't turn into real URLs, and several engines often find
nothing. ddgs' Google engine keeps only real links; "auto" (all engines) is the fallback.
Results without a real http(s) link are dropped, so every web source can be opened.
"""

import asyncio
import logging

from ddgs import DDGS

logger = logging.getLogger("documind")

WEB_RESULTS = 3
TIMEOUT_SECONDS = 6


async def search_web(question: str) -> list[dict]:
    """Up to 3 results as {title, url, content}, or [] if the web gave nothing in time."""

    def fetch() -> list[dict]:
        # Blocking network calls: this runs in a thread. Asks for a few extra results,
        # because some are dropped below.
        for backend in ("google", "auto"):
            try:
                results = DDGS(timeout=5).text(question, max_results=WEB_RESULTS * 2, backend=backend)
            except Exception:
                logger.info("Web search (%s) found nothing for %r", backend, question)
                continue
            links = [
                {
                    "title": result.get("title") or result["href"],
                    "url": result["href"],
                    "content": result.get("body", ""),
                }
                for result in results
                if result.get("href", "").startswith(("https://", "http://"))
            ]
            if links:
                return links[:WEB_RESULTS]
        return []

    try:
        return await asyncio.wait_for(asyncio.to_thread(fetch), timeout=TIMEOUT_SECONDS)
    except TimeoutError:
        # The thread can't be stopped, but the answer no longer waits for it.
        logger.warning("Web search took longer than %d s for %r", TIMEOUT_SECONDS, question)
        return []
