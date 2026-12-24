"""Extract a news article from already downloaded HTML, without network I/O.

Try Newspaper4k, a matching site template, then Trafilatura.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime
from html import unescape
from typing import Any
from urllib.parse import urldefrag, urljoin, urlsplit

from lxml import html as lxml_html
from newspaper import Article
from newspaper.article import ArticleDownloadState
from trafilatura import bare_extraction

from .ocr import read_announcement
from .site_rules import government_header, match_site, news_publication_date

logger = logging.getLogger(__name__)
ARTICLE_TYPES = {"Article", "NewsArticle", "BlogPosting", "Report", "AnalysisNewsArticle", "OpinionNewsArticle"}
BODY_FIELDS = ("title", "description", "image", "authors", "publisher", "language")
WORD_RE = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*", re.UNICODE)
CHALLENGE_TITLES = (
    "just a moment", "access denied", "attention required", "verify you are human",
    "checking your browser", "erişim engellendi", "insan olduğunuzu doğrulayın",
)


class ExtractionError(Exception):
    def __init__(self, message: str, attempts: list[dict[str, Any]], image: str | None = None):
        self.image = image
        super().__init__(message)
        self.attempts = attempts


def _string(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    value = re.sub(r"\s+", " ", unescape(value)).strip()
    return value or None


def _body(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    # Preserve paragraphs; do not concatenate bodies from separate extractors.
    lines = [re.sub(r"[^\S\n]+", " ", line).strip() for line in value.replace("\r", "\n").split("\n")]
    return "\n\n".join(line for line in lines if line)


def _http_url(value: Any, base: str) -> str | None:
    value = _string(value)
    if not value:
        return None
    try:
        absolute = urljoin(base, value)
        parts = urlsplit(absolute)
        if parts.scheme in {"http", "https"} and parts.hostname and not parts.username and not parts.password:
            return absolute
    except ValueError:
        pass
    return None


def _identity(value: str) -> str:
    """Ignore only fragments and the terminal slash when matching article IDs."""
    return urldefrag(value)[0].rstrip("/")


def _date_value(value: Any) -> tuple[str | None, str | None]:
    value = _string(value)
    if not value:
        return None, None
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return date.fromisoformat(value).isoformat(), "date"
        if re.match(r"^\d{4}-\d{2}-\d{2}[Tt ]\d{2}:\d{2}", value):
            return datetime.fromisoformat(value.replace("Z", "+00:00").replace("z", "+00:00")).isoformat(), "datetime"
    except ValueError:
        pass
    return None, None


def _top_nodes(value: Any, depth: int = 0) -> list[dict[str, Any]]:
    """Read root/@graph/mainEntity nodes, excluding related-item lists."""
    if depth > 8:
        return []
    if isinstance(value, list):
        return [node for item in value for node in _top_nodes(item, depth + 1)]
    if not isinstance(value, dict):
        return []
    result = [value]
    for key in ("@graph", "mainEntity"):
        result.extend(_top_nodes(value.get(key), depth + 1))
    return result


def _scoped_date_values(tree: Any, url: str, target_ids: set[str], property_name: str) -> list[str]:
    """Return date microdata owned by one identifiable primary article.

    A document-wide search would incorrectly borrow a recommendation's date.
    Explicit matching itemids take precedence; structural article/main roots are
    accepted only when unambiguous, without intervening nested item scopes.
    """
    def types(element: Any) -> set[str]:
        return {item.rstrip("/").rsplit("/", 1)[-1] for item in element.get("itemtype", "").split()}

    def excluded(element: Any) -> bool:
        for node in (element, *element.iterancestors()):
            if node.tag in {"aside", "nav", "footer"} or node.get("role") in {"complementary", "navigation", "contentinfo"}:
                return True
            if types(node).intersection({"ItemList", "BreadcrumbList"}) or "itemListElement" in node.get("itemprop", "").split():
                return True
            labels = f"{node.get('id', '')} {node.get('class', '')}"
            if re.search(r"(?:^|[\s_-])(?:related|recommended|recommendation|recommendations|sidebar|also-read)(?:$|[\s_-])", labels, re.I):
                return True
        return False

    def matching_id(element: Any) -> bool:
        identity = _http_url(element.get("itemid"), url)
        return bool(identity and _identity(identity) in target_ids)

    def conflicting_article_id(element: Any) -> bool:
        return any(
            types(node).intersection(ARTICLE_TYPES) and node.get("itemid") and not matching_id(node)
            for node in (element, *element.iterancestors())
        )

    matching = [
        node for node in tree.xpath("//*[@itemscope][@itemtype][@itemid]")
        if types(node).intersection(ARTICLE_TYPES) and matching_id(node)
        and not excluded(node) and not conflicting_article_id(node)
    ]
    if matching:
        roots = matching
    else:
        articles = [
            node for node in tree.xpath("//article")
            if not excluded(node) and not any(parent.tag == "article" for parent in node.iterancestors())
        ]
        mains = [node for node in tree.xpath("//main") if not excluded(node)]
        roots = articles if len(articles) == 1 else mains if not articles and len(mains) == 1 else []
        roots = [node for node in roots if not conflicting_article_id(node)]

    found: dict[str, str] = {}
    for element in tree.xpath("//*[@itemprop]"):
        if property_name not in element.get("itemprop", "").split() or excluded(element):
            continue
        chain = [element, *element.iterancestors()]
        root = next((node for node in chain if node in roots), None)
        if root is None:
            continue
        if root.get("itemscope") is not None and not types(root).intersection(ARTICLE_TYPES):
            continue
        if any(node.get("itemscope") is not None for node in chain[:chain.index(root)]):
            continue
        raw = element.get("content") or element.get("datetime") or element.text_content()
        normalized, _ = _date_value(raw)
        if normalized:
            found[normalized] = raw
    # Conflicting equally scoped dates are ambiguous; never choose arbitrarily.
    return list(found.values()) if len(found) == 1 else []


def _explicit_metadata(tree: lxml_html.HtmlElement, url: str) -> tuple[dict[str, Any], dict[str, str], list[str]]:
    values: dict[str, Any] = {}
    sources: dict[str, str] = {}
    warnings: list[str] = []

    def put(key: str, value: Any, source: str) -> None:
        if value and not values.get(key):
            values[key] = value
            sources[key] = source

    metas: dict[str, str] = {}
    # Body metadata can belong to nested recommendations. Document-level tags
    # come from <head>; body date microdata is handled by scoped lookup below.
    for element in tree.xpath("//head/meta[@content]"):
        for attribute in ("property", "name", "itemprop"):
            key = element.get(attribute, "").strip().lower()
            if key and key not in metas:
                metas[key] = element.get("content", "")

    nodes: list[dict[str, Any]] = []
    for script in tree.xpath("//script[contains(translate(@type, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'ld+json')]"):
        try:
            nodes.extend(_top_nodes(json.loads(script.text or "")))
        except (json.JSONDecodeError, ValueError, RecursionError):
            continue
    by_id = {item["@id"]: item for item in nodes if isinstance(item.get("@id"), str)}

    def resolve(value: Any) -> Any:
        if isinstance(value, dict) and len(value) == 1 and isinstance(value.get("@id"), str):
            return by_id.get(value["@id"], value)
        return value

    def names(value: Any, depth: int = 0) -> list[str]:
        if depth > 4:
            return []
        value = resolve(value)
        if isinstance(value, list):
            return list(dict.fromkeys(name for item in value for name in names(item, depth + 1)))
        if isinstance(value, dict):
            value = value.get("name")
        name = _string(value)
        return [name] if name else []

    def picture(value: Any, depth: int = 0) -> str | None:
        if depth > 4:
            return None
        value = resolve(value)
        if isinstance(value, list):
            return next((found for item in value if (found := picture(item, depth + 1))), None)
        if isinstance(value, dict):
            return picture(value.get("url") or value.get("contentUrl"), depth + 1)
        return _http_url(value, url)

    target_ids = {_identity(url)}
    for canonical in tree.xpath("//link[contains(concat(' ', normalize-space(@rel), ' '), ' canonical ')]/@href"):
        if (absolute := _http_url(canonical, url)) and urlsplit(absolute).hostname == urlsplit(url).hostname:
            target_ids.add(_identity(absolute))

    candidates = []
    for node in nodes:
        node_types = node.get("@type", [])
        if isinstance(node_types, str):
            node_types = [node_types]
        if not isinstance(node_types, list):
            continue
        types = {item.rstrip("/").rsplit("/", 1)[-1] for item in node_types if isinstance(item, str)}
        if not types.intersection(ARTICLE_TYPES):
            continue
        identities = [node.get("url"), node.get("mainEntityOfPage")]
        if not any(identities):
            identities.append(node.get("@id"))
        identities = [item.get("@id") if isinstance(item, dict) else item for item in identities]
        explicit_ids = [_identity(absolute) for item in identities if (absolute := _http_url(item, url))]
        if explicit_ids and not target_ids.intersection(explicit_ids):
            continue
        score = 100 * bool(target_ids.intersection(explicit_ids)) + 10 * ("NewsArticle" in types) + bool(node.get("headline"))
        candidates.append((score, node))
    article = max(candidates, key=lambda pair: pair[0])[1] if candidates else {}

    put("title", _string(article.get("headline") or article.get("name")), "jsonld.headline")
    put("description", _string(article.get("description")), "jsonld.description")
    put("image", picture(article.get("image")), "jsonld.image")
    put("authors", names(article.get("author")), "jsonld.author")
    put("publisher", next(iter(names(article.get("publisher"))), None), "jsonld.publisher")
    put("language", _string(article.get("inLanguage")), "jsonld.inLanguage")

    for field, keys in {
        "title": ("og:title", "twitter:title"),
        "description": ("og:description", "description", "twitter:description"),
        "image": ("og:image", "og:image:secure_url", "twitter:image", "twitter:image:src"),
        "publisher": ("og:site_name", "application-name"),
        "authors": ("author", "article:author"),
    }.items():
        for key in keys:
            value: Any = _string(metas.get(key))
            if field == "image":
                value = _http_url(value, url)
            if field == "authors":
                value = [value] if value else []
            put(field, value, f"meta.{key}")
    language = _string(tree.get("lang"))
    if language and language[0] in ("'", '"') and language.endswith(language[0]):
        language = language[1:-1].strip()
    put("language", language, "html.lang")

    for field, json_key, meta_keys in (
        ("publishDate", "datePublished", ("article:published_time", "og:published_time", "datepublished", "pubdate", "publishdate", "parsely-pub-date", "dc.date.issued", "sailthru.date")),
        ("modifiedDate", "dateModified", ("article:modified_time", "og:updated_time", "datemodified", "last-modified")),
    ):
        choices = [(article.get(json_key), f"jsonld.{json_key}")]
        choices.extend((metas.get(key), f"meta.{key}") for key in meta_keys)
        choices.extend((raw, f"microdata.{json_key}") for raw in _scoped_date_values(tree, url, target_ids, json_key))
        for raw, source in choices:
            parsed, precision = _date_value(raw)
            if parsed:
                put(field, parsed, source)
                if field == "publishDate":
                    values["publishDatePrecision"] = precision
                    if precision == "datetime" and datetime.fromisoformat(parsed).tzinfo is None:
                        warnings.append("publish_date_timezone_missing")
                break
    return values, sources, warnings


def _newspaper(html: str, url: str, language: str | None) -> dict[str, Any]:
    options: dict[str, Any] = {
        "fetch_images": False,
        "follow_meta_refresh": False,
        "max_text": max(len(html), 100000),
        "max_title": max(len(html), 10000),
    }
    if language:
        options["language"] = language
    article = Article(url=url, **options)
    # Supplying HTML and marking its state avoids download(), read-more fetches,
    # and extra site requests. Image downloading is explicitly disabled above.
    article.html = html
    article.download_state = ArticleDownloadState.SUCCESS
    article.parse()
    return {
        "content": article.text,
        "title": article.title,
        "description": article.meta_description,
        "image": article.top_image,
        "authors": article.authors,
        "publisher": getattr(article, "meta_site_name", None),
        "language": article.meta_lang,
    }


def _trafilatura(html: str, url: str, language: str | None) -> dict[str, Any]:
    doc = bare_extraction(
        html, url=url, with_metadata=True, include_comments=False,
        include_tables=True, include_images=False, deduplicate=False,
        date_extraction_params={"original_date": True, "extensive_search": False},
    )
    if doc is None:
        return {}
    data = doc if isinstance(doc, dict) else doc.as_dict()
    author = data.get("author")
    return {
        "content": data.get("text"),
        "title": data.get("title"),
        "description": data.get("description"),
        "image": data.get("image"),
        "authors": [part.strip() for part in author.split(";") if part.strip()] if isinstance(author, str) else [],
        "publisher": data.get("sitename"),
        "language": data.get("language"),
    }


def _rejection(content: str, title: Any, min_chars: int, min_words: int) -> str | None:
    if not content:
        return "empty_content"
    normal_title = (_string(title) or "").casefold().rstrip(" .!…")
    if len(content) < 4000 and any(normal_title == item or normal_title.startswith(item + " |") for item in CHALLENGE_TITLES):
        return "challenge_page"
    if len(content) < min_chars:
        return "insufficient_text_chars"
    if len(WORD_RE.findall(content)) < min_words:
        return "insufficient_word_count"
    return None


def extract_article(
    html: str,
    url: str,
    language: str | None = "tr",
    min_text_chars: int = 200,
    min_word_count: int = 40,
    announcement: bytes | None = None,
) -> dict[str, Any]:
    """Return the first acceptable article body, or raise ExtractionError.

    The thresholds are heuristics, not proof of completeness. Missing metadata
    does not reject an otherwise usable body. Dates never come from heuristics.
    """
    if min_text_chars < 1 or min_word_count < 1:
        raise ValueError("Extraction thresholds must be positive")
    try:
        tree = lxml_html.fromstring(html, parser=lxml_html.HTMLParser(no_network=True, recover=True))
    except (ValueError, TypeError, lxml_html.etree.ParserError):
        tree = lxml_html.fromstring("<html></html>")
    explicit, field_sources, warnings = _explicit_metadata(tree, url)
    if not explicit.get("publishDate") and (news_date := news_publication_date(tree, url)):
        explicit.update(publishDate=news_date[0], publishDatePrecision="date")
        field_sources["publishDate"] = news_date[1]
    site = match_site(tree, url)
    if site and site.rule.scope_engines_to_body:
        # Keep the original document metadata but never pass the recommendations to a body parser.
        html = lxml_html.tostring(site.body, encoding="unicode", with_tail=False)
        if site.rule.name == "meb" and urlsplit(url).path.rstrip("/").endswith("/tr"):
            explicit["language"] = "tr"
            field_sources["language"] = "custom.meb.url"
    engines = [("newspaper4k", lambda: _newspaper(html, url, language))]
    published = None
    if site:
        if announcement is not None:
            engines.append(("custom", lambda: {"content": read_announcement(announcement, site.title())}))
        else:
            engines.append(("custom", site.extract))
        if not explicit.get("image") and (image := _http_url(site.rule.image(site.root), url)):
            explicit["image"] = image
            field_sources["image"] = f"custom.{site.rule.name}.{site.rule.image_source}"
        if not explicit.get("description") and (description := _string(site.rule.description(site.body))):
            explicit["description"] = description
            field_sources["description"] = f"custom.{site.rule.name}.{site.rule.description_source}"
        if not explicit.get("publishDate"):
            published = site.rule.publication_date(site.root, site.body)
    elif not explicit.get("publishDate") or not explicit.get("title"):
        headline, published = government_header(tree, url)
        if headline and not explicit.get("title"):
            explicit["title"] = headline
            field_sources["title"] = "custom.gov.tr.haber-detay-baslik-wrapper.h1"
    if published and not explicit.get("publishDate"):
        value, precision = _date_value(published[0])
        if value:
            explicit.update(publishDate=value, publishDatePrecision=precision)
            source = site.rule.name if site else "gov.tr"
            field_sources["publishDate"] = f"custom.{source}.{published[1]}"
            if precision == "datetime" and datetime.fromisoformat(value).tzinfo is None:
                warnings.append("publish_date_timezone_missing")
    engines.append(("trafilatura", lambda: _trafilatura(html, url, language)))

    attempts: list[dict[str, Any]] = []
    previous: dict[str, Any] = {}
    for index, (name, run) in enumerate(engines):
        try:
            candidate = run()
            content = _body(candidate.get("content"))
            if site:
                content = content.replace("\u200b", "").strip()
            required_chars, required_words = min_text_chars, min_word_count
            if (name == "custom" and site and site.rule.dated_min_words and min_word_count == 40
                    and explicit.get("publishDate") and _string(candidate.get("title"))):
                required_words = site.rule.dated_min_words
                if (min_text_chars == 200 and site.rule.illustrated_minimum
                        and _http_url(site.rule.image(site.root), url)):
                    required_chars, required_words = site.rule.illustrated_minimum
            reason = _rejection(content, explicit.get("title") or candidate.get("title"), required_chars, required_words)
            if not reason and index == 0 and site:
                reason = site.rejection_reason(content)
            attempts.append({"extractor": name, "status": "rejected" if reason else "accepted", "reason": reason,
                             "charCount": len(content), "wordCount": len(WORD_RE.findall(content))})
        except Exception as exc:
            # Exception text can contain raw HTML or sensitive query strings.
            # Expose its type only, while retaining a useful reason for fallback.
            logger.warning("%s extraction failed: %s", name, type(exc).__name__)
            attempts.append({"extractor": name, "status": "error", "reason": f"parser_exception:{type(exc).__name__}",
                             "charCount": 0, "wordCount": 0})
            continue
        if reason:
            if index == 0:
                previous = candidate
            continue

        result: dict[str, Any] = {}
        for field in BODY_FIELDS:
            value = explicit.get(field)
            if not value:
                for source_name, data in ((name, candidate), ("newspaper4k", previous)):
                    item = data.get(field)
                    if field == "image":
                        item = _http_url(item, url)
                    elif field == "authors":
                        item = [_string(author) for author in item or [] if _string(author)] if isinstance(item, list) else []
                    else:
                        item = _string(item)
                    if item:
                        value = item
                        field_sources[field] = f"{source_name}.{field}"
                        break
            result[field] = value or ([] if field == "authors" else None)
        if site and not explicit.get("title") and (not result["title"] or site.rule.prefer_heading):
            title = _string(site.title())
            if title:
                result["title"] = title
                selector = site.rule.title_source or site.rule.title
                field_sources["title"] = f"custom.{site.rule.name}.{selector}"
        if not explicit.get("publishDate"):
            warnings.append("publish_date_not_found")
        for field in ("title", "description", "image"):
            if not result[field]:
                warnings.append(f"{field}_not_found")
        field_sources["content"] = name
        if announcement is not None and name == "custom":
            field_sources["content"] = "custom.ocr"
            warnings.append("content_from_ocr")
        result.update({
            "publishDate": explicit.get("publishDate"),
            "modifiedDate": explicit.get("modifiedDate"),
            "publishDateSource": field_sources.get("publishDate"),
            "publishDatePrecision": explicit.get("publishDatePrecision"),
            "content": content,
            "extractor": name,
            "fallbackUsed": index > 0,
            "fallbackReason": attempts[0]["reason"] if index > 0 else None,
            "wordCount": len(WORD_RE.findall(content)),
            "charCount": len(content),
            "attempts": attempts,
            "warnings": list(dict.fromkeys(warnings)),
            "fieldSources": field_sources,
        })
        return result
    image = site.announcement_image() if site and announcement is None else None
    raise ExtractionError("No extractor produced article text meeting the configured quality thresholds.", attempts, image)
