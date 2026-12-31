"""Fetch Groww scheme pages and extract the embedded scheme data."""

import json
import time
from collections.abc import Callable

import httpx
from bs4 import BeautifulSoup

from app.ingest import IngestError
from app.models import Scheme

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
)
TIMEOUT_SECONDS = 20
RETRIES = 2
DELAY_SECONDS = 1.0


def make_client() -> httpx.Client:
    return httpx.Client(
        timeout=TIMEOUT_SECONDS,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
    )


def fetch_page(
    client: httpx.Client, url: str, sleep: Callable[[float], None] = time.sleep
) -> str:
    error = ""
    for attempt in range(RETRIES + 1):
        if attempt:
            sleep(2**attempt)
        try:
            response = client.get(url)
        except httpx.HTTPError as exc:
            error = type(exc).__name__
            continue
        if response.status_code == 200:
            return response.text
        error = f"HTTP {response.status_code}"
        if response.status_code < 500 and response.status_code not in (403, 408, 429):
            break
    raise IngestError(f"Could not fetch {url}: {error}")


def parse_page(html: str, scheme: Scheme) -> dict:
    tag = BeautifulSoup(html, "html.parser").find("script", id="__NEXT_DATA__")
    if tag is None:
        raise IngestError(f"{scheme.id}: __NEXT_DATA__ not found")
    try:
        data = json.loads(tag.get_text())["props"]["pageProps"]["mfServerSideData"]
    except (ValueError, KeyError, TypeError) as exc:
        raise IngestError(f"{scheme.id}: unexpected page data layout") from exc
    if not isinstance(data, dict):
        raise IngestError(f"{scheme.id}: unexpected page data layout")

    expected = {
        "search_id": scheme.url.rstrip("/").rsplit("/", 1)[-1],
        "amc": "HDFC",
        "plan_type": "Direct",
        "scheme_type": "Growth",
    }
    for key, value in expected.items():
        if data.get(key) != value:
            raise IngestError(f"{scheme.id}: {key} is {data.get(key)!r}, expected {value!r}")
    if data.get("closed_scheme"):
        raise IngestError(f"{scheme.id}: scheme is marked closed")
    return data
