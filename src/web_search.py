"""Recherche Web : DuckDuckGo (sans clé) ou Tavily si TAVILY_API_KEY est définie."""

from __future__ import annotations

import json
import os
import time
from urllib.request import Request, urlopen

MAX_RESULTS = 4
SNIPPET_CHARS = 350
ATTEMPTS = 3          # le fournisseur renvoie parfois une liste vide de façon transitoire
RETRY_DELAY = 1.5


class WebSearchError(RuntimeError):
    """La recherche Web n'a pas pu aboutir."""


def _tavily(query: str, api_key: str) -> list[dict]:
    request = Request(
        "https://api.tavily.com/search",
        data=json.dumps({"query": query, "max_results": MAX_RESULTS}).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    with urlopen(request, timeout=15) as response:
        payload = json.load(response)
    return [{"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")}
            for r in payload.get("results", [])]


def _duckduckgo(query: str) -> list[dict]:
    from ddgs import DDGS
    from ddgs.exceptions import DDGSException

    try:
        with DDGS(timeout=15) as client:
            results = client.text(query, region="fr-fr", max_results=MAX_RESULTS)
    except DDGSException as exc:
        if "no results" in str(exc).lower():
            return []
        raise
    return [{"title": r.get("title", ""), "url": r.get("href", ""), "snippet": r.get("body", "")}
            for r in results]


def search_web(query: str) -> list[dict]:
    """Retourne [{title, url, snippet}]. Lève WebSearchError en cas de panne."""
    query = " ".join((query or "").split())[:300]
    if not query:
        return []
    api_key = os.getenv("TAVILY_API_KEY", "").strip()
    results, failure = [], None
    for attempt in range(ATTEMPTS):
        try:
            results, failure = (_tavily(query, api_key) if api_key else _duckduckgo(query)), None
        except Exception as exc:
            failure = exc
        if results:
            break
        if attempt < ATTEMPTS - 1:
            time.sleep(RETRY_DELAY * (attempt + 1))
    if failure is not None:
        raise WebSearchError(f"Recherche Web indisponible ({type(failure).__name__}).") from failure
    return [
        {"title": r["title"].strip(), "url": r["url"], "snippet": r["snippet"].strip()[:SNIPPET_CHARS]}
        for r in results if r.get("url", "").startswith(("http://", "https://"))
    ][:MAX_RESULTS]
