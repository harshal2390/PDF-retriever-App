"""Web search for questions asked with the web toggle on (D-011, D-029): 3 results from
Tavily, a search API built for AI apps. Each result comes with the relevant text of the page,
not only a short snippet. Free plan: 1,000 credits a month; a basic search costs 1.

The web is an extra source, never a requirement: without an API key, or if the search fails
or takes longer than 6 seconds, the answer is built from the documents alone.
"""

import logging
from functools import cache

from tavily import AsyncTavilyClient

from app.core.config import get_settings

logger = logging.getLogger("documind")

WEB_RESULTS = 3
TIMEOUT_SECONDS = 6


@cache
def get_tavily_client() -> AsyncTavilyClient:
    """One client for the whole app (it keeps its connections open between searches)."""
    return AsyncTavilyClient(api_key=get_settings().tavily_api_key)


async def search_web(question: str) -> list[dict]:
    """Up to 3 results as {title, url, content}, or [] if the web gave nothing in time."""
    if not get_settings().tavily_api_key:
        logger.warning("Web search is on but TAVILY_API_KEY is not set: answering from documents only")
        return []
    try:
        response = await get_tavily_client().search(
            question, search_depth="basic", max_results=WEB_RESULTS, timeout=TIMEOUT_SECONDS
        )
    except Exception:
        # Out of credits, a bad key, a timeout or a network error: all end the same way.
        logger.warning("Web search failed for %r", question, exc_info=True)
        return []
    return [
        {
            "title": result.get("title") or result["url"],
            "url": result["url"],
            "content": result.get("content", ""),
        }
        for result in response.get("results", [])
        if result.get("url", "").startswith(("https://", "http://"))
    ][:WEB_RESULTS]
