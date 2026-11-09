from __future__ import annotations

import ipaddress
import logging
import os
import socket
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import requests

from .config import refresh_project_environment
from .validator import Source

ZEN_SERP_URL = "https://app.zenserp.com/api/v2/search"
_MAX_RESULTS = 5
_MAX_PAGE_BYTES = 250_000
_MAX_EXCERPT_CHARS = 2200


class _PageTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._ignored_depth = 0
        self._in_title = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg", "nav", "footer", "header"}:
            self._ignored_depth += 1
        elif tag == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg", "nav", "footer", "header"}:
            self._ignored_depth = max(0, self._ignored_depth - 1)
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if not text:
            return
        if self._in_title:
            self.title_parts.append(text)
        elif self._ignored_depth == 0:
            self.text_parts.append(text)


def _validate_public_http_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    if parsed.username or parsed.password:
        return False
    try:
        default_port = 443 if parsed.scheme == "https" else 80
        addresses = socket.getaddrinfo(parsed.hostname, parsed.port or default_port)
    except (OSError, ValueError):
        return False
    return bool(addresses) and all(
        ipaddress.ip_address(address[4][0]).is_global for address in addresses
    )


def fetch_page_excerpt(url: str) -> tuple[str | None, str]:
    """Fetch a small public HTML page excerpt with bounded, validated redirects."""
    current_url = url
    for _ in range(4):
        if not _validate_public_http_url(current_url):
            return None, ""
        try:
            response = requests.get(
                current_url,
                headers={"User-Agent": "LearnAI-Studio/1.0 (educational research)"},
                timeout=(4, 10),
                allow_redirects=False,
                stream=True,
            )
        except requests.RequestException as exc:
            logging.getLogger(__name__).info("Research page fetch failed: %s", exc)
            return None, ""

        if response.is_redirect or response.is_permanent_redirect:
            location = response.headers.get("location")
            response.close()
            if not location:
                return None, ""
            current_url = urljoin(current_url, location)
            continue
        if not response.ok or "text/html" not in response.headers.get(
            "content-type", ""
        ).lower():
            response.close()
            return None, ""

        chunks: list[bytes] = []
        total_bytes = 0
        try:
            for chunk in response.iter_content(chunk_size=16_384):
                if not chunk:
                    continue
                total_bytes += len(chunk)
                if total_bytes > _MAX_PAGE_BYTES:
                    break
                chunks.append(chunk)
        finally:
            response.close()

        parser = _PageTextParser()
        parser.feed(b"".join(chunks).decode(response.encoding or "utf-8", errors="replace"))
        title = " ".join(parser.title_parts).strip() or None
        excerpt = " ".join(parser.text_parts).strip()[:_MAX_EXCERPT_CHARS]
        return title, excerpt
    return None, ""


def search_zenserp(topic: str, api_key: str) -> list[dict[str, str]]:
    try:
        response = requests.get(
            ZEN_SERP_URL,
            params={"q": topic},
            headers={"apikey": api_key, "User-Agent": "LearnAI-Studio/1.0"},
            timeout=(5, 20),
        )
    except requests.exceptions.Timeout as exc:
        raise ConnectionError("Zenserp search timed out.") from exc
    except requests.exceptions.ConnectionError as exc:
        raise ConnectionError("Could not reach the Zenserp search API.") from exc
    if response.status_code in (401, 403):
        raise EnvironmentError("Zenserp API key is invalid or unauthorised.")
    if response.status_code == 429:
        raise RuntimeError("Zenserp rate limit reached. Check the Zenserp account quota.")
    if not response.ok:
        raise ConnectionError(f"Zenserp search returned HTTP {response.status_code}.")
    try:
        data = response.json()
    except ValueError as exc:
        raise ValueError("Zenserp returned an invalid response.") from exc
    if not isinstance(data, dict):
        raise ValueError("Zenserp returned an invalid response.")

    organic = data.get("organic", [])
    if not isinstance(organic, list):
        raise ValueError("Zenserp response did not contain an organic results list.")

    results: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for item in organic:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title", "")).strip()
        url = str(item.get("url", item.get("link", ""))).strip()
        description = str(item.get("description", item.get("snippet", ""))).strip()
        if not title or not url or url in seen_urls:
            continue
        seen_urls.add(url)
        results.append({"title": title, "url": url, "description": description[:600]})
        if len(results) >= _MAX_RESULTS:
            break
    return results


def collect_web_research(topic: str) -> tuple[list[Source], list[str]]:
    """Use Zenserp when configured; preserve Groq/Wikipedia fallbacks."""
    refresh_project_environment()
    logger = logging.getLogger(__name__)
    results: list[dict[str, str]] = []
    warnings: list[str] = []
    zenserp_key = os.environ.get("ZENSERP_API_KEY", "").strip()
    if zenserp_key:
        try:
            results = search_zenserp(topic, zenserp_key)
        except (ConnectionError, EnvironmentError, RuntimeError, ValueError) as exc:
            logger.warning("Zenserp search failed; trying configured fallbacks: %s", exc)
            warnings.append(f"Zenserp search unavailable: {exc}")
    else:
        warnings.append(
            "ZENSERP_API_KEY is not configured; using the configured search fallback."
        )

    gemini_configured = bool(os.environ.get("GEMINI_API_KEY", "").strip())
    if (
        not results
        and not gemini_configured
        and os.environ.get("GROQ_API_KEY", "").strip()
    ):
        from .lesson_gen import _parse_json_response, _request_groq

        try:
            raw = _request_groq(
                f"""Research the topic for an educational lesson. Return JSON with
"research_summary" and "sources", where sources is a list of exact titles and URLs
from web search. Do not invent URLs.

Topic: {topic}""",
                os.environ["GROQ_API_KEY"].strip(),
                max_tokens=1200,
                temperature=0.2,
                role="web researcher",
                use_browser_search=True,
            )
            data = _parse_json_response(raw, "Groq web research")
            candidates = data.get("sources", []) if isinstance(data, dict) else []
            if isinstance(candidates, list):
                for item in candidates[:_MAX_RESULTS]:
                    if isinstance(item, dict):
                        title = str(item.get("title", "")).strip()
                        url = str(item.get("url", "")).strip()
                        if title and url:
                            results.append({
                                "title": title,
                                "url": url,
                                "description": str(item.get("description", ""))[:600],
                            })
        except (ConnectionError, EnvironmentError, RuntimeError, ValueError) as exc:
            logger.warning("Groq web search failed; using Wikipedia if available: %s", exc)
            warnings.append(f"Groq web search unavailable: {exc}")
    elif not results and gemini_configured:
        warnings.append(
            "Gemini is preferred for generation; using Wikipedia instead of Groq web search."
        )

    sources: list[Source] = []
    for result in results:
        title, excerpt = fetch_page_excerpt(result["url"])
        sources.append(
            Source(
                title=title or result["title"],
                url=result["url"],
                description=result.get("description") or None,
                content_excerpt=excerpt or None,
            )
        )
    return sources, warnings


def collect_wikipedia_research(topic: str) -> list[Source]:
    from .lesson_gen import _fetch_wikipedia_pages

    result = _fetch_wikipedia_pages(topic)
    return [
        Source(
            title=page["title"],
            url=page["url"],
            content_excerpt=page.get("extract") or None,
        )
        for page in result["pages"]
    ]
