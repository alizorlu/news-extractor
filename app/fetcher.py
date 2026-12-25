"""Download a public article without letting extractors fetch resources.

DNS validation runs in the connector's resolver, so the socket uses the same
addresses that were checked. Redirects are explicit and revalidated. This module
does not render JavaScript, forward cookies, or bypass upstream access controls.
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import socket
import ssl
import zlib
from dataclasses import dataclass
from functools import cache
from html import escape
from pathlib import Path

import aiohttp
from aiohttp.abc import AbstractResolver
from aiohttp.resolver import ThreadedResolver
from w3lib.encoding import html_to_unicode
from yarl import URL


@dataclass(frozen=True)
class FetchResult:
    html: str
    url: str
    status_code: int


class FetchError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status_code: int,
        upstream_status: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.upstream_status = upstream_status


def _require_public_ip(value: str) -> None:
    try:
        if "%" in value:
            raise ValueError("Scoped addresses are not public targets")
        address = ipaddress.ip_address(value)
    except ValueError:
        raise FetchError("blocked_address", "Target address is not allowed.", 400) from None

    # IPv4-mapped IPv6 must be checked by the embedded address too.
    mapped = getattr(address, "ipv4_mapped", None)
    if mapped is not None:
        address = mapped
    if (
        not address.is_global
        or address.is_multicast
        or address.is_reserved
        or address.is_loopback
        or address.is_link_local
        or address.is_unspecified
    ):
        raise FetchError("blocked_address", "Only public Internet addresses are allowed.", 400)


def _validate_url(value: str | URL) -> URL:
    try:
        if isinstance(value, str) and any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValueError("Control character in URL")
        url = value if isinstance(value, URL) else URL(value)
        host = url.host
        if (
            url.scheme not in {"http", "https"}
            or not host
            or url.user is not None
            or url.password is not None
            or url.port not in {80, 443}
        ):
            raise ValueError("Unsupported URL")
    except (TypeError, ValueError, UnicodeError):
        raise FetchError(
            "invalid_url", "Use an HTTP(S) URL on port 80 or 443 without credentials.", 400
        ) from None

    normalized_host = host.rstrip(".").lower()
    if normalized_host == "localhost" or normalized_host.endswith(".localhost"):
        raise FetchError("blocked_address", "Only public Internet addresses are allowed.", 400)
    try:
        ipaddress.ip_address(normalized_host)
    except ValueError:
        # DNS names (including alternate numeric spellings) are checked by
        # PublicResolver after resolution, immediately before connection.
        pass
    else:
        _require_public_ip(normalized_host)
    if "%" in host:
        raise FetchError("blocked_address", "Scoped or encoded hostnames are not allowed.", 400)
    return url.with_fragment(None)


class PublicResolver(AbstractResolver):
    """Validate every DNS answer and pass those exact answers to aiohttp."""

    def __init__(self, resolver: AbstractResolver | None = None) -> None:
        self._resolver = resolver if resolver is not None else ThreadedResolver()

    async def resolve(
        self, host: str, port: int = 0, family: int = socket.AF_INET
    ) -> list:
        answers = await self._resolver.resolve(host, port, family)
        if not answers:
            raise FetchError("dns_failed", "The target hostname could not be resolved.", 502)
        for answer in answers:
            _require_public_ip(answer["host"])
        return answers

    async def close(self) -> None:
        await self._resolver.close()


def _too_large() -> FetchError:
    return FetchError("page_too_large", "The HTML document exceeds the configured size limit.", 413)


async def _read_body(response: aiohttp.ClientResponse, max_bytes: int) -> bytes:
    """Bound both network input and decompressed output, including gzip bombs."""
    encoding = response.headers.get("Content-Encoding", "").strip().lower()
    if encoding not in {"", "identity", "gzip", "deflate"}:
        raise FetchError("unsupported_encoding", "Unsupported HTTP content encoding.", 415)
    compressed = encoding in {"gzip", "deflate"}
    decoder = zlib.decompressobj(31 if encoding == "gzip" else 15) if compressed else None
    body = bytearray()
    wire_bytes = 0

    try:
        async for chunk in response.content.iter_chunked(64 * 1024):
            wire_bytes += len(chunk)
            # Compressed data can have a little framing overhead; it may never
            # stream unboundedly while producing no decompressed output.
            if wire_bytes > max_bytes + 64 * 1024:
                raise _too_large()
            pending = chunk
            while pending:
                if decoder is None:
                    body.extend(pending)
                    pending = b""
                else:
                    # RFC gzip permits concatenated members. Every member is
                    # still covered by the same uncompressed size budget.
                    if decoder.eof:
                        if encoding != "gzip":
                            raise zlib.error("Unexpected data after deflate stream")
                        decoder = zlib.decompressobj(31)
                    body.extend(decoder.decompress(pending, max_bytes - len(body) + 1))
                    pending = decoder.unconsumed_tail or decoder.unused_data
                if len(body) > max_bytes:
                    raise _too_large()
        if decoder is not None and not decoder.eof:
            raise zlib.error("Incomplete compressed stream")
    except zlib.error:
        raise FetchError("invalid_compression", "The upstream response could not be decompressed.", 502) from None

    return bytes(body)


_HTML_TAG = re.compile(r"<(?:!doctype\s+html|html\b|head\b|body\b|article\b)", re.IGNORECASE)
_CHALLENGE_TITLE = re.compile(
    r"<title[^>]*>\s*(?:just a moment[.\s…]*|attention required!?\s*\|\s*cloudflare|access denied)\s*</title>",
    re.IGNORECASE,
)


def _is_challenge(response: aiohttp.ClientResponse, html: str) -> bool:
    if response.headers.get("cf-mitigated", "").lower() == "challenge":
        return True
    start = html[:64_000].lower()
    return bool(_CHALLENGE_TITLE.search(start)) and any(
        marker in start for marker in ("/cdn-cgi/challenge-platform/", "_cf_chl_opt", "cf-chl-")
    )


def _sanayi_html(payload: bytes, slug: str) -> str:
    """Adapt the public news record to the same fields as the rendered page."""
    invalid = FetchError("invalid_news_data", "The ministry returned an invalid news record.", 502)
    try:
        data = json.loads(payload)
    except (ValueError, RecursionError):
        raise invalid from None
    if not isinstance(data, dict) or data.get("hid") != slug:
        raise invalid
    if not all(isinstance(data.get(key), str) and data[key].strip() for key in ("title", "content")):
        raise invalid
    title = escape(data["title"])
    published = escape(data["date"]) if isinstance(data.get("date"), str) else ""
    image = data.get("img")
    picture = ""
    if isinstance(image, str) and image.strip():
        src = image if image.startswith(("https://", "http://")) else "/" + image.lstrip("/")
        picture = f'<img class="news-img" src="{escape(src)}">'
    return (
        f'<html lang="tr"><head><title>{title}</title></head><body>'
        f'<span class="c-5a">{title}</span><p class="c-5a">Tarih: {published}</p>{picture}'
        f'<article class="sanayi-news-body">{data["content"]}</article></body></html>'
    )


async def _sanayi_news(session: aiohttp.ClientSession, slug: str, remaining: int) -> str:
    if remaining <= 0:
        raise _too_large()
    endpoint = _validate_url(URL("https://api.sanayi.gov.tr/api/haber/GetHaber").with_query(haberId=slug))
    async with session.get(endpoint, allow_redirects=False, headers={"Accept": "application/json"}) as response:
        if response.status != 200:
            raise FetchError("upstream_http_error", "The ministry news service failed.", 502, response.status)
        mime = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if mime != "application/json":
            raise FetchError("invalid_news_data", "Expected a JSON news record.", 502)
        return _sanayi_html(await _read_body(response, remaining), slug)


async def fetch_announcement_image(
    page: str, path: str, *, max_bytes: int, user_agent: str, timeout_seconds: float,
) -> bytes:
    """Fetch one local ministry image without credentials or redirects."""
    base = _validate_url(page)
    try:
        image = _validate_url(base.join(URL(path)))
    except (ValueError, UnicodeError):
        raise FetchError("invalid_image", "Invalid announcement image URL.", 422) from None
    prefix = "/kurumlar/" + base.host.removeprefix("www.") + "/"
    if (base.scheme != "https" or image.origin() != base.origin()
            or not image.path.startswith(prefix) or ".." in image.path.split("/")
            or not image.path.lower().endswith((".jpg", ".jpeg", ".png"))):
        raise FetchError("invalid_image", "Unsupported announcement image URL.", 422)
    resolver = PublicResolver()
    try:
        async with asyncio.timeout(timeout_seconds):
            connector = aiohttp.TCPConnector(resolver=resolver, use_dns_cache=False, limit=1)
            async with aiohttp.ClientSession(
                connector=connector, cookie_jar=aiohttp.DummyCookieJar(), trust_env=False,
                auto_decompress=False, headers={"User-Agent": user_agent, "Accept": "image/jpeg,image/png"},
            ) as session:
                tls = _istanbul_tls() if base.host in {"istanbul.gov.tr", "www.istanbul.gov.tr"} else True
                async with session.get(image, allow_redirects=False, ssl=tls) as response:
                    if response.status != 200 or response.content_type not in {"image/jpeg", "image/png"}:
                        raise FetchError("invalid_image", "Announcement image unavailable.", 502)
                    return await _read_body(response, min(max_bytes, 5_000_000))
    except (aiohttp.ClientError, TimeoutError, OSError, ValueError):
        raise FetchError("image_fetch_failed", "The announcement image could not be downloaded.", 502) from None
    finally:
        await resolver.close()


@cache
def _issuer_tls(filename: str, *, openssl_defaults: bool = False) -> ssl.SSLContext:
    # Supply a missing intermediate, but still require a trusted system root.
    context = ssl.create_default_context()
    context.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN
    context.load_verify_locations(cafile=Path(__file__).with_name(filename))
    if openssl_defaults:
        context.set_ciphers("DEFAULT")
    return context


def _istanbul_tls() -> ssl.SSLContext:
    return _issuer_tls("gsgccr46ovtlsca2025.pem")


async def fetch_html(
    url: str,
    *,
    timeout_seconds: float = 20,
    max_bytes: int = 5_000_000,
    max_redirects: int = 5,
    user_agent: str = "Brand724NewsExtractor/1.0",
) -> FetchResult:
    """Fetch a public HTML URL once, with bounded redirects and total duration."""
    if timeout_seconds <= 0 or max_bytes <= 0 or max_redirects < 0:
        raise ValueError("Fetch limits must be positive (redirects may be zero).")
    current = _validate_url(url)
    resolver = PublicResolver()
    try:
        async with asyncio.timeout(timeout_seconds):
            connector = aiohttp.TCPConnector(resolver=resolver, use_dns_cache=False, limit=1)
            async with aiohttp.ClientSession(
                connector=connector,
                cookie_jar=aiohttp.DummyCookieJar(),
                trust_env=False,
                auto_decompress=False,
                timeout=aiohttp.ClientTimeout(
                    total=None,
                    sock_connect=min(timeout_seconds, 10),
                    sock_read=min(timeout_seconds, 15),
                ),
                headers={
                    "User-Agent": user_agent,
                    "Accept": "text/html, application/xhtml+xml",
                    "Accept-Encoding": "gzip, deflate",
                },
            ) as session:
                for hop in range(max_redirects + 1):
                    options = {}
                    if current.host == "www.otokar.com.tr":
                        # Otokar sometimes returns an invalid compressed stream.
                        options["headers"] = {"Accept-Encoding": "identity"}
                    if current.scheme == "https":
                        if current.host in {
                            "istanbul.gov.tr", "www.istanbul.gov.tr", "www.afad.gov.tr", "www.kvkk.gov.tr",
                            "www.anadolugroup.com", "www.fordotosan.com.tr",
                        }:
                            options["ssl"] = _istanbul_tls()
                        elif current.host == "anadoluisuzu.com.tr":
                            options["ssl"] = _issuer_tls("gsgccr46alphasslca2025.pem")
                        elif current.host == "www.anayasa.gov.tr":
                            options["ssl"] = _issuer_tls("gsgccr6alphasslca2025.pem")
                        elif current.host == "www.stm.com.tr":
                            options["ssl"] = _issuer_tls("GeoTrustTLSRSACAG1.pem")
                        elif current.host == "www.euas.gov.tr":
                            options["ssl"] = _issuer_tls("GeoTrustG5TLSRSA4096SHA3842022CA1.pem")
                    async with session.get(current, allow_redirects=False, **options) as response:
                        if response.status in {301, 302, 303, 307, 308}:
                            if hop == max_redirects:
                                raise FetchError("too_many_redirects", "The redirect limit was exceeded.", 502)
                            location = response.headers.get("Location")
                            if not location:
                                raise FetchError("invalid_redirect", "The redirect target is missing.", 502)
                            try:
                                # Validate the raw Location too, before yarl can
                                # normalize away CR/LF or other control characters.
                                if any(ord(char) < 32 or ord(char) == 127 for char in location):
                                    raise ValueError("Control character in redirect")
                                current = _validate_url(current.join(URL(location)))
                            except (ValueError, TypeError, UnicodeError):
                                raise FetchError("invalid_redirect", "The redirect target is invalid.", 502) from None
                            continue

                        if response.status < 200 or response.status >= 300 or response.status == 206:
                            raise FetchError(
                                "upstream_http_error", "The news site did not return a complete successful response.",
                                502, upstream_status=response.status,
                            )
                        content_type = response.headers.get("Content-Type", "")
                        mime = content_type.split(";", 1)[0].strip().lower()
                        if mime and mime not in {"text/html", "application/xhtml+xml"}:
                            raise FetchError("unsupported_content_type", "The target did not return an HTML page.", 415)

                        body = await _read_body(response, max_bytes)
                        if not body:
                            raise FetchError("empty_response", "The news site returned an empty response.", 502)
                        _, html = html_to_unicode(content_type or None, body)
                        if not mime and not _HTML_TAG.search(html[:4096]):
                            raise FetchError("unsupported_content_type", "The target did not return an HTML page.", 415)
                        if _is_challenge(response, html):
                            raise FetchError("upstream_blocked", "The news site returned an access challenge.", 502)
                        if current.host in {"sanayi.gov.tr", "www.sanayi.gov.tr"}:
                            route = re.fullmatch(r"/medya/haber(?:-detayi)?/([a-zA-Z0-9_-]+)/?", current.path)
                            if route and "<app-root" in html and "stb-splash" in html and "c-5a" not in html:
                                html = await _sanayi_news(session, route[1], max_bytes - len(body))
                        return FetchResult(html=html, url=str(current), status_code=response.status)
    except FetchError:
        raise
    except TimeoutError:
        raise FetchError("fetch_timeout", "Downloading the news page timed out.", 504) from None
    except aiohttp.ClientConnectorCertificateError:
        raise FetchError("certificate_error", "The news site's TLS certificate could not be verified.", 502) from None
    except (aiohttp.ClientError, OSError, ValueError, UnicodeError):
        # Exception text may contain URLs, credentials, resolved addresses or
        # proxy details. Return a stable public error without those internals.
        raise FetchError("fetch_failed", "The news page could not be downloaded.", 502) from None
    finally:
        await resolver.close()

    raise FetchError("fetch_failed", "The news page could not be downloaded.", 502)
