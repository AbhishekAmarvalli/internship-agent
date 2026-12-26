"""HTTP helpers built on the standard library only (urllib)."""
from __future__ import annotations

import gzip
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class HttpError(RuntimeError):
    """Raised when an HTTP request ultimately fails."""

    def __init__(self, message: str, status: int | None = None, url: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.url = url


def fetch_bytes(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
    timeout: float = 25.0,
    retries: int = 2,
    max_bytes: int = 12_000_000,
    accept_encoding_gzip: bool = True,
) -> bytes:
    """Fetch *url* with retries, size cap and gzip support. Raises HttpError."""
    req_headers = {
        "User-Agent": DEFAULT_USER_AGENT,
        "Accept": "application/json, text/html, application/xml;q=0.9, */*;q=0.8",
        "Accept-Language": "en-US,en;q=0.8",
    }
    if accept_encoding_gzip:
        req_headers["Accept-Encoding"] = "gzip"
    if headers:
        req_headers.update(headers)

    last_err: Exception | None = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(
            url, method=method, data=data, headers=req_headers
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    raw = raw[:max_bytes]
                if (resp.headers.get("Content-Encoding") or "").lower() == "gzip":
                    try:
                        raw = gzip.decompress(raw)
                    except OSError:
                        pass
                return raw
        except urllib.error.HTTPError as exc:
            last_err = exc
            status = exc.code
            # Retry only on transient server/rate-limit errors.
            if status in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(0.8 * (attempt + 1))
                continue
            raise HttpError(
                f"HTTP {status} for {url}", status=status, url=url
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(0.6 * (attempt + 1))
                continue
            raise HttpError(f"Network error for {url}: {exc}", url=url) from exc

    raise HttpError(f"Request failed for {url}: {last_err}", url=url)


def fetch_text(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 25.0,
    retries: int = 2,
    max_bytes: int = 12_000_000,
    encoding: str | None = None,
) -> str:
    raw = fetch_bytes(
        url,
        headers=headers,
        timeout=timeout,
        retries=retries,
        max_bytes=max_bytes,
    )
    if encoding:
        return raw.decode(encoding, errors="replace")
    return raw.decode("utf-8-sig", errors="replace")


def fetch_json(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 25.0,
    retries: int = 2,
    max_bytes: int = 12_000_000,
) -> Any:
    hdrs = {"Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    text = fetch_text(
        url,
        headers=hdrs,
        timeout=timeout,
        retries=retries,
        max_bytes=max_bytes,
    )
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise HttpError(f"Invalid JSON from {url}: {exc}", url=url) from exc


def url_encode(value: str) -> str:
    return urllib.parse.quote(value, safe="")
