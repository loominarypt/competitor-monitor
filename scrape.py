"""Playwright scraper with retries, noise filtering, and pricing extraction."""
import hashlib
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

log = logging.getLogger("scrape")

SCREENSHOT_DIR = Path("screenshots")
SCREENSHOT_DIR.mkdir(exist_ok=True)

# Strip noise that changes between requests but isn't a real content change.
NOISE_PATTERNS = [
    re.compile(r"<!--.*?-->", re.DOTALL),
    re.compile(r'data-session="[^"]*"'),
    re.compile(r'data-(?:request|trace|build)-id="[^"]*"'),
    re.compile(r"\b\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[^<\s\"']*"),
    re.compile(r"csrf[_-]?token[\"']?\s*[:=]\s*[\"'][^\"']+[\"']", re.IGNORECASE),
    re.compile(r'nonce="[^"]*"'),
]

# Selectors that usually contain pricing/plan information.
# Order matters — more specific first.
PRICING_HINTS = [
    "[id*='pricing' i]",
    "[class*='pricing' i]",
    "[class*='price-tier' i]",
    "[class*='plan-card' i]",
    "[data-testid*='pricing' i]",
]


def normalize(html: str) -> str:
    for pat in NOISE_PATTERNS:
        html = pat.sub("", html)
    return html


def extract_pricing_text(page) -> str:
    chunks = []
    seen = set()
    for selector in PRICING_HINTS:
        try:
            elements = page.locator(selector).all()
        except Exception:
            continue
        for el in elements[:5]:
            try:
                txt = el.inner_text(timeout=1500).strip()
            except (PWTimeout, Exception):
                continue
            if txt and len(txt) < 4000 and txt not in seen:
                seen.add(txt)
                chunks.append(txt)
    return "\n---\n".join(chunks)


def fetch_once(url: str) -> dict:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_name = re.sub(r"[^a-z0-9]+", "_", url.lower())[:60]
    screenshot_path = SCREENSHOT_DIR / f"{safe_name}_{timestamp}.png"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            viewport={"width": 1440, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
            ),
        )
        page = ctx.new_page()
        try:
            page.goto(url, wait_until="networkidle", timeout=30000)
            page.wait_for_timeout(1500)  # let lazy/animated content settle
            html = page.content()
            page.screenshot(path=str(screenshot_path), full_page=True)
            pricing_text = extract_pricing_text(page)
        finally:
            browser.close()

    normalized = normalize(html)
    return {
        "html_hash": hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
        "pricing_text": pricing_text,
        "screenshot_path": str(screenshot_path),
    }


def fetch_with_retry(url: str, max_attempts: int = 3) -> dict:
    last_err = None
    for attempt in range(1, max_attempts + 1):
        try:
            return fetch_once(url)
        except Exception as e:
            last_err = e
            backoff = 2 ** attempt
            log.warning(
                "attempt %d/%d failed for %s: %s (sleeping %ds)",
                attempt, max_attempts, url, e, backoff,
            )
            time.sleep(backoff)
    raise RuntimeError(f"all {max_attempts} attempts failed: {last_err}")
