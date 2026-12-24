"""Site templates applied only to the resolved host and a unique detail page."""

import re
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime
from urllib.parse import urlsplit

from lxml import etree
from lxml.html import Element, HtmlElement


@dataclass(frozen=True)
class SiteRule:
    prefer_heading = False
    require_heading = True
    dated_min_words = None
    illustrated_minimum = None
    scope_engines_to_body = False
    check_last_paragraph = False
    title_source = None
    image_source = None
    description_source = None
    name: str
    container: str | None
    title: str
    body: str
    closing_phrase: str | None = None

    def publication_date(self, root: HtmlElement, body: HtmlElement) -> tuple[str, str] | None:
        raise NotImplementedError

    def find_body(self, root: HtmlElement) -> HtmlElement | None:
        return _unique(root, self.body)

    def missing_section(self, body: HtmlElement, content: str) -> str | None:
        return None

    def image(self, root: HtmlElement) -> str | None:
        return None

    def description(self, body: HtmlElement) -> str | None:
        return None

    def heading_text(self, heading: HtmlElement) -> str:
        for group in heading.find_class("share-buttons"):
            group.drop_tree()
        return heading.text_content().strip()


@dataclass(frozen=True)
class CardDateRule(SiteRule):
    date_wrapper: str = "dateandtag"
    date_class: str = "card-date"
    date_format: str = "%d.%m.%Y"

    def publication_date(self, root: HtmlElement, body: HtmlElement) -> tuple[str, str] | None:
        wrapper = _unique(root, self.date_wrapper)
        original = _unique(root, self.body)
        if wrapper is None or original is None or wrapper.getparent() != original.getparent():
            return None
        node = _unique(wrapper, self.date_class)
        if node is None:
            return None
        try:
            return datetime.strptime(node.text_content().strip(), self.date_format).date().isoformat(), self.date_class
        except ValueError:
            return None


MONTHS = "ocak şubat mart nisan mayıs haziran temmuz ağustos eylül ekim kasım aralık".split()


def _turkish_date(text: str) -> str | None:
    text = " ".join(text.split()).replace("İ", "i").replace("I", "ı").lower()
    try:
        if re.fullmatch(r"[0-9]{1,2}\.[0-9]{1,2}\.[0-9]{4}", text):
            return datetime.strptime(text, "%d.%m.%Y").date().isoformat()
        match = re.fullmatch(
            r"([0-9]{1,2}) (\w+) ([0-9]{4})(?:(?:, ?| )(?:pazartesi|salı|çarşamba|perşembe|cuma|cumartesi|pazar))?",
            text,
        )
        if match:
            day, month, year = match.groups()
            return date(int(year), MONTHS.index(month) + 1, int(day)).isoformat()
    except ValueError:
        return None
    return None


ENERJI_DATE_CLASSES = {"-f14", "font-weight-bold", "text-warning"}
ENERJI_DATE_SELECTOR = "span.-f14.font-weight-bold.text-warning"


def _enerji_date(tree: HtmlElement) -> tuple[str, str] | None:
    # The summary and cover image separate the headline from the date/share row.
    wrappers = [node for node in tree.find_class("page-wrapper") if node.find("h1") is not None]
    if len(wrappers) != 1:
        return None
    dates = {
        parsed
        for span in wrappers[0].findall("./div/span")
        if ENERJI_DATE_CLASSES.issubset(span.classes) and (parsed := _turkish_date(span.text_content()))
    }
    return (dates.pop(), f"custom.enerji.{ENERJI_DATE_SELECTOR}") if len(dates) == 1 else None


NEWS_DATE_SELECTORS = {
    "aile.gov.tr": ("aile", "span.date"),
    "csgb.gov.tr": ("csgb", "p.text-center"),
}


def news_publication_date(tree: HtmlElement, url: str) -> tuple[str, str] | None:
    """Read the news date independently of the body extractor and heading markup."""
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    if host == "enerji.gov.tr" and parts.path.rstrip("/").lower() == "/haber-detay":
        return _enerji_date(tree)
    rule = NEWS_DATE_SELECTORS.get(host)
    if not rule or not re.fullmatch(r"/haberler/[^/]+/?", parts.path, re.I):
        return None
    name, selector = rule
    if name == "csgb":
        sections = _elements(tree, "section.news-item")
        if len(sections) > 1:
            return None
        if sections:
            heading = _unique(sections[0], "h2.page-title")
            if heading is None:
                return None
            # Ignore comments between the headline and its date, and skip nested stories.
            siblings = heading.xpath("following-sibling::*[1][self::p]")
            if not siblings or "text-center" not in siblings[0].classes:
                return None
            parsed = _turkish_date(siblings[0].text_content())
            return (parsed, f"custom.{name}.{selector}") if parsed else None

    dates = set()
    for node in _elements(tree, selector):
        if node.xpath("ancestor::aside | ancestor::nav | ancestor::footer | ancestor::a"):
            continue
        if any(
            re.search(r"(?:^|[\s_-])(?:related|sidebar|recommended|latest|other)(?:$|[\s_-])",
                      parent.get("class", ""), re.I)
            for parent in node.iterancestors()
        ):
            continue
        if parsed := _turkish_date(node.text_content()):
            dates.add(parsed)
    return (dates.pop(), f"custom.{name}.{selector}") if len(dates) == 1 else None


def _clock_date(node: HtmlElement) -> str | None:
    paragraphs = node.findall("p")
    if len(paragraphs) != 1 or not paragraphs[0].find_class("bi-clock"):
        return None
    stamp = " ".join(paragraphs[0].text_content().split())
    day, _, clock = stamp.rpartition(" ")
    if re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", clock) and (parsed := _turkish_date(day)):
        return f"{parsed}T{clock}:00"
    return None


def government_header(tree: HtmlElement, url: str) -> tuple[str | None, tuple[str, str] | None]:
    """Read only the primary headline area, never a document-wide date."""
    if not (urlsplit(url).hostname or "").endswith(".gov.tr"):
        return None, None
    headings = tree.xpath("//h1[not(ancestor::aside or ancestor::nav or ancestor::footer)]")
    if len(headings) != 1:
        return None, None
    heading = headings[0]
    parent = heading.getparent()
    if parent is None:
        return None, None

    title = None
    dates = {}
    if "haber-detay-baslik-wrapper" in parent.classes:
        title = " ".join(heading.text_content().split()) or None
        for info in parent.findall("div"):
            if "info" in info.classes:
                for span in info.findall("./ul/li/span"):
                    if parsed := _turkish_date(span.text_content()):
                        dates[parsed] = "haber-detay-baslik-wrapper.info"

    for node in (heading.getprevious(), heading.getnext()):
        if node is None:
            continue
        if node.tag == "div" and "news_detail_top_date" in node.classes:
            source = "div.news_detail_top_date"
        elif node.tag == "div" and "date" in node.classes:
            if stamp := _clock_date(node):
                dates.setdefault(stamp, "div.date.p")
            continue
        elif node.tag == "p" and "text-center" in node.classes:
            source = "p.text-center"
        elif node.tag == "span" and ENERJI_DATE_CLASSES.issubset(node.classes):
            source = ENERJI_DATE_SELECTOR
        else:
            continue
        if parsed := _turkish_date(node.text_content()):
            dates.setdefault(parsed, source)
    return title, next(iter(dates.items())) if len(dates) == 1 else None


class AdaletRule(SiteRule):
    prefer_heading = True

    def heading_text(self, heading: HtmlElement) -> str:
        # The date is a child of the headline. Only the direct text is the title.
        return " ".join(heading.xpath("./text()")).strip()

    def publication_date(self, root: HtmlElement, body: HtmlElement) -> tuple[str, str] | None:
        heading = _unique(root, self.title)
        if heading is None or heading.getparent() != body.getparent():
            return None
        dates = {}
        for node in heading.xpath("./div"):
            if parsed := _turkish_date(node.text_content()):
                dates[parsed] = "icbaslik.div"
        for node in root.find_class("date"):
            if node.tag == "span" and node.getparent() in (heading, body.getparent()):
                if parsed := _turkish_date(node.text_content()):
                    dates.setdefault(parsed, "span.date")
        return next(iter(dates.items())) if len(dates) == 1 else None


class HmbRule(SiteRule):
    prefer_heading = True
    title_source = "page-title"

    def publication_date(self, root: HtmlElement, body: HtmlElement) -> tuple[str, str] | None:
        nodes = [
            node for node in root.find_class("haber-detay-meta")
            if node.tag == "div" and body not in node.iterancestors()
            and not node.xpath("ancestor::aside | ancestor::nav | ancestor::footer")
        ]
        if len(nodes) == 1 and (parsed := _turkish_date(nodes[0].text_content())):
            return parsed, "haber-detay-meta"
        return None


class MinistryRule(SiteRule):
    check_last_paragraph = True
    prefer_heading = True
    date_selector: str

    def publication_date(self, root: HtmlElement, body: HtmlElement) -> tuple[str, str] | None:
        dates = {}
        for node in _elements(root, self.date_selector):
            if body in node.iterancestors() or node.xpath("ancestor::aside | ancestor::nav | ancestor::footer"):
                continue
            text = " ".join(node.text_content().split())
            if self.date_selector == "span.itemDateCreated":
                text = text.removesuffix("/").strip()
            else:
                label, separator, text = text.partition(":")
                if not separator or label.strip().casefold() != "tarih":
                    continue
            if parsed := _turkish_date(text):
                dates[parsed] = self.date_selector
        return next(iter(dates.items())) if len(dates) == 1 else None


class MsbRule(MinistryRule):
    date_selector = "small.date"


class SanayiRule(MinistryRule):
    image_source = "news-img"
    date_selector = "p.c-5a"

    def image(self, root: HtmlElement) -> str | None:
        image = _unique(root, "img.news-img")
        return image.get("src") if image is not None else None

    def find_body(self, root: HtmlElement) -> HtmlElement | None:
        record = _unique(root, "article.sanayi-news-body")
        if record is not None:
            return record
        # HTML parsers close an outer <p> as soon as another <p> starts.
        # Collect the consecutive paragraphs after the marker, stopping at the next section.
        candidates = []
        for node in _elements(root, self.body):
            if re.match(r"^\s*Tarih\s*:", node.text_content(), re.I):
                continue
            if node.text_content().strip():
                candidates.append(node)
            elif node.getnext() is not None and node.getnext().tag == "p":
                candidates.append(node)
        if len(candidates) != 1:
            return None
        marker = candidates[0]
        if marker.text_content().strip():
            return marker
        body = Element("div")
        for paragraph in marker.itersiblings():
            if paragraph.tag != "p" or "c-5a" in paragraph.classes:
                break
            copy = deepcopy(paragraph)
            copy.tail = None
            body.append(copy)
        return body if len(body) else None


class TarimRule(MinistryRule):
    title_source = "h3.page-title"
    date_selector = "span.itemDateCreated"

    def find_body(self, root: HtmlElement) -> HtmlElement | None:
        body = super().find_body(root)
        if body is None:
            return None
        for group in body.find_class("latest_posts"):
            group.drop_tree()
        sections = [
            node for node in body.iter("div")
            if any(name.startswith("ExternalClass") for name in node.classes)
        ]
        return sections[0] if len(sections) == 1 else body


class TicaretRule(SiteRule):
    require_heading = False
    title_source = "h1"

    def publication_date(self, root: HtmlElement, body: HtmlElement) -> tuple[str, str] | None:
        # Bare spans are only meaningful next to this announcement, never inside its text.
        spans = body.xpath("../span | ../header/span | preceding-sibling::*[1][self::div]/span")
        dates = {parsed for span in spans if not span.get("class") and (parsed := _turkish_date(span.text_content()))}
        return (dates.pop(), "span") if len(dates) == 1 else None

    def missing_section(self, body: HtmlElement, content: str) -> str | None:
        normalized = " ".join(content.split())
        if self.closing_phrase and self.closing_phrase not in normalized:
            if " ".join(body.text_content().split()).endswith(self.closing_phrase):
                return "missing_closing_paragraph"
        for table in body.iter("table"):
            cells = table.xpath(".//td | .//th")
            if len(cells) == 1:
                heading = " ".join(cells[0].text_content().split())
                if heading and heading not in normalized:
                    return "missing_table_heading"
        return None


class GovernorateRule(CardDateRule):
    dated_min_words = 35
    illustrated_minimum = (140, 18)
    # The final sentence can be a text node before a nested gallery, outside any paragraph.
    scope_engines_to_body = True
    prefer_heading = True
    image_source = "icerik.img"
    description_source = "icerik.lead"

    def description(self, body: HtmlElement) -> str | None:
        for node in body.xpath(".//p | .//div[not(div or p)]"):
            text = " ".join(node.text_content().split())
            if text:
                return text if 50 <= len(text) <= 500 else None
        return None

    def missing_section(self, body: HtmlElement, content: str) -> str | None:
        ending = "".join(body.text_content().replace("\u200b", "").split())[-80:]
        if ending and ending not in "".join(content.split()):
            return "missing_closing_paragraph"
        return None

    def find_body(self, root: HtmlElement) -> HtmlElement | None:
        original = super().find_body(root)
        if original is None:
            return None
        # Keep the original gallery for image selection, but never parse its captions as news.
        body = deepcopy(original)
        etree.strip_elements(body, "script", "style", "noscript", "iframe", with_tail=False)
        for name in ("twitter-tweet", "twitter-video", "instagram-media", "swiper-gallery", "popupGallery", "zgLarge"):
            for group in body.find_class(name):
                group.drop_tree()
        for cell in body.find_class("custom-table-cell"):
            if cell.get("data-header") in {"Dosya Boyutu", "Kaynak"}:
                cell.drop_tree()
        for link in body.xpath(".//a[@href='/haberler']"):
            block = link.getparent()
            if block is not body and " ".join(block.text_content().split()).startswith("Tüm haberler için"):
                block.drop_tree()

        heading = _unique(root, self.title)
        if heading is not None:
            title = " ".join(heading.text_content().split()).replace("i", "İ").upper().rstrip(" .!")
            for paragraph in body.xpath(".//p | .//div[not(div or p)]"):
                text = " ".join(paragraph.text_content().split())
                if text:
                    if text.replace("i", "İ").upper().rstrip(" .!") == title:
                        paragraph.drop_tree()
                    break

        # Some editors repeat the card date as the final standalone block.
        published = self.publication_date(root, original)
        if published:
            for block in reversed(body.xpath(".//p | .//div[not(div or p)]")):
                text = block.text_content().strip()
                if text:
                    if _turkish_date(text) == published[0] and not (block.tail or "").strip():
                        block.drop_tree()
                    break
        return body

    def image(self, root: HtmlElement) -> str | None:
        body = _unique(root, self.body)
        if body is not None:
            for image in body.iter("img"):
                src = image.get("data-src") or image.get("src")
                if src and "/logolar/" not in src.lower():
                    return src
        return None


class MebRule(SiteRule):
    require_heading = False
    scope_engines_to_body = True

    def find_body(self, root: HtmlElement) -> HtmlElement | None:
        article = super().find_body(root)
        if article is None:
            return None
        body = deepcopy(article)
        for header in body.find_class("content-image"):
            header.drop_tree()
        return body

    def publication_date(self, root: HtmlElement, body: HtmlElement) -> tuple[str, str] | None:
        article = _unique(root, self.body)
        header = _unique(article, "content-image") if article is not None else None
        node = _unique(header, "div.date") if header is not None else None
        if node is not None and (stamp := _clock_date(node)):
            return stamp, "div.date.p"
        return None


class GsbRule(SiteRule):
    image_source = "news_detail_img"
    description_source = "news_detail_text.p"

    def publication_date(self, root: HtmlElement, body: HtmlElement) -> tuple[str, str] | None:
        header = _unique(root, "news_detail_top")
        if header is None or header.getparent() != body.getparent():
            return None
        node = _unique(header, "news_detail_top_date")
        if node is not None and (parsed := _turkish_date(node.text_content())):
            return parsed, "news_detail_top_date"
        return None

    def image(self, root: HtmlElement) -> str | None:
        container = _unique(root, self.image_source)
        if container is None:
            return None
        images = container.findall("img")
        return images[0].get("src") if len(images) == 1 else None

    def description(self, body: HtmlElement) -> str | None:
        for paragraph in body.findall("p"):
            text = paragraph.text_content().strip()
            if text:
                return text
        return None


RULES = {
    "meb.gov.tr": MebRule("meb", None, "h2.main-title", "div.article-detay"),
    "gsb.gov.tr": GsbRule("gsb", "news_detail", "h1.news_detail_title", "news_detail_text"),
    "ticaret.gov.tr": TicaretRule(
        "ticaret", None, ".//h1[not(ancestor::aside or ancestor::nav or ancestor::footer)]",
        "div.__content", closing_phrase="Kamuoyuna saygıyla duyurulur.",
    ),
    "msb.gov.tr": MsbRule("msb", None, "h1.haber-title", "div.haber-content"),
    "sanayi.gov.tr": SanayiRule("sanayi", None, "span.c-5a", "p.c-5a"),
    "tarimorman.gov.tr": TarimRule(
        "tarimorman", None, ".//h3[@itemprop='name'][contains(concat(' ',normalize-space(@class),' '),' page-title ')]",
        "div.itemBody",
    ),
    "hmb.gov.tr": HmbRule(
        "hmb", None, ".//h1[@id='page-title']",
        ".//div[@itemprop='articleBody'][not(ancestor::aside or ancestor::nav or ancestor::footer)]",
    ),
    "basin.adalet.gov.tr": AdaletRule("adalet", None, "icbaslik", "icmetinalan"),
    "adalet.gov.tr": AdaletRule("adalet", "icalan", "icbaslik", "icmetinalan"),
    **{
        f"{city}.gov.tr": GovernorateRule(city, "detail-content-container", "page-title", "icerik")
        for city in (
            "adana", "adiyaman", "afyonkarahisar", "agri", "aksaray", "amasya",
            "ankara", "antalya", "ardahan", "artvin", "aydin", "balikesir",
            "bartin", "batman", "bayburt", "bilecik", "bingol", "bitlis",
            "bolu", "burdur", "bursa", "canakkale", "cankiri", "corum",
            "denizli", "diyarbakir", "duzce", "edirne", "elazig", "erzincan",
            "erzurum", "eskisehir", "gaziantep", "giresun", "gumushane", "hakkari",
            "hatay", "igdir", "isparta", "istanbul", "izmir", "kahramanmaras",
            "karabuk", "karaman", "kars", "kastamonu", "kayseri", "kilis",
            "kirikkale", "kirklareli", "kirsehir", "kocaeli", "konya", "kutahya",
            "malatya", "manisa", "mardin", "mersin", "mugla", "mus",
            "nevsehir", "nigde", "ordu", "osmaniye", "rize", "sakarya",
            "samsun", "sanliurfa", "siirt", "sinop", "sirnak", "sivas",
            "tekirdag", "tokat", "trabzon", "tunceli", "usak", "van",
            "yalova", "yozgat", "zonguldak",
        )
    },
    "icisleri.gov.tr": CardDateRule(
        "icisleri", "detail-content-container", "page-title", "icerik",
        closing_phrase="Kamuoyuna saygıyla duyurulur.",
    ),
}


def _elements(root: HtmlElement, selector: str) -> list[HtmlElement]:
    if selector.startswith(".//"):
        return root.xpath(selector)
    tag, _, name = selector.rpartition(".")
    return [node for node in root.find_class(name) if not tag or node.tag == tag]


def _unique(root: HtmlElement, selector: str) -> HtmlElement | None:
    nodes = _elements(root, selector)
    return nodes[0] if len(nodes) == 1 else None


@dataclass
class SiteArticle:
    rule: SiteRule
    root: HtmlElement
    body: HtmlElement

    def title(self) -> str:
        heading = _unique(self.root, self.rule.title)
        if heading is None:
            return ""
        return self.rule.heading_text(heading)

    def announcement_image(self) -> str | None:
        if not isinstance(self.rule, GovernorateRule) or self.body.text_content().strip():
            return None
        if not self.title() or not self.rule.publication_date(self.root, self.body):
            return None
        original = _unique(self.root, self.rule.body)
        if original is None:
            return None
        images = {img.get("data-src") or img.get("src") for img in original.iter("img")}
        images.discard(None)
        return images.pop() if len(images) == 1 else None

    def rejection_reason(self, content: str) -> str | None:
        missing = self.rule.missing_section(self.body, content)
        if missing:
            return missing
        if self.missing_closing(content):
            return "missing_closing_paragraph"
        if isinstance(self.rule, MinistryRule):
            first = content.split("\n", 1)[0]
            if re.fullmatch(r"Tarih\s*:\s*\d{1,2}\.\d{1,2}\.\d{4}", first, re.I) or first == self.title():
                return "header_in_content"
        return None

    def missing_closing(self, content: str) -> bool:
        phrase = self.rule.closing_phrase
        if self.rule.check_last_paragraph:
            paragraphs = self.body.xpath(".//p")
            for paragraph in reversed(paragraphs):
                words = paragraph.text_content().replace("\u200b", "").split()
                if words:
                    ending = " ".join(words[-8:])
                    return len(words) >= 4 and ending not in " ".join(content.split())
            return False
        if not phrase or phrase in " ".join(content.split()):
            return False
        for paragraph in reversed(self.body.xpath(".//p")):
            text = " ".join(paragraph.text_content().split())
            if text:
                return text == phrase
        return False

    def extract(self) -> dict[str, str]:
        etree.strip_elements(self.body, "script", "style", "video", "iframe", "noscript", with_tail=False)
        for table in self.body.iter("table"):
            table.text = "\n" + (table.text or "")
            table.tail = "\n" + (table.tail or "")
        for node in self.body.iter("p", "br", "div", "li", "h2", "h3"):
            if node is not self.body:
                node.tail = "\n" + (node.tail or "")
        return {"content": self.body.text_content(), "title": self.title()}


def match_site(tree: HtmlElement, url: str) -> SiteArticle | None:
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    rule = RULES.get(host)
    if rule is None:
        return None
    root = _unique(tree, rule.container) if rule.container else tree
    if root is None:
        return None
    if rule.container is None and rule.require_heading and _unique(root, rule.title) is None:
        return None
    body = rule.find_body(root)
    return SiteArticle(rule, root, body) if body is not None else None
