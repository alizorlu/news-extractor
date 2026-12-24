from pathlib import Path
import socket

import pytest

from app import extraction


URL = "https://example.com/haber/ornek"
FIXTURE = (Path(__file__).parent / "fixtures" / "article_tr.html").read_text(encoding="utf-8")
GOOD_TEXT = (
    "Araştırma merkezindeki çalışma ekipleri bugün yeni projelerini kamuoyuyla paylaştı. "
    "Uzmanlar açıklamalarında eğitim programının kapsamını ve başvuru koşullarını anlattı. "
    "Öğrenciler farklı alanlarda uygulama yapabilecek ve çalışmaların sonuçlarını birlikte değerlendirecek. "
    "Merkez yönetimi toplantı sonunda bütün soruları yanıtladı. "
    "Gelecek ay yapılacak açık oturumlarda ise katılımcıların önerileri ayrıca ele alınacak."
)


def candidate(text=GOOD_TEXT, **kwargs):
    return {"content": text, "title": "Araştırma merkezi açıldı", **kwargs}


def test_success_skips_fallback_and_keeps_explicit_metadata(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: candidate())

    def unexpected(*args):
        pytest.fail("Trafilatura must not run after Newspaper4k succeeds")

    monkeypatch.setattr(extraction, "_trafilatura", unexpected)
    result = extraction.extract_article(FIXTURE, URL)
    assert result["extractor"] == "newspaper4k"
    assert result["fallbackUsed"] is False
    assert result["fallbackReason"] is None
    assert len(result["attempts"]) == 1
    assert result["publishDate"] == "2026-10-26T10:30:00+03:00"
    assert result["modifiedDate"] == "2026-10-26T12:15:00+03:00"
    assert result["publishDateSource"] == "jsonld.datePublished"
    assert result["publishDatePrecision"] == "datetime"
    assert result["authors"] == ["Ayşe Yılmaz"]
    assert result["image"] == "https://example.com/images/arastirma.jpg"
    assert result["publisher"] == "Örnek Haber"


def test_exception_falls_back_with_identical_html_and_hides_exception_text(monkeypatch):
    received = []

    def first(html, url, language):
        received.append(html)
        raise RuntimeError("secret token should never reach the response")

    def second(html, url, language):
        received.append(html)
        return candidate()

    monkeypatch.setattr(extraction, "_newspaper", first)
    monkeypatch.setattr(extraction, "_trafilatura", second)
    result = extraction.extract_article(FIXTURE, URL)
    assert received[0] is received[1]
    assert result["extractor"] == "trafilatura"
    assert result["fallbackUsed"] is True
    assert result["fallbackReason"] == "parser_exception:RuntimeError"
    assert "secret token" not in str(result)


def test_short_first_body_preserves_metadata_without_concatenating(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: candidate("Kısa metin.", description="İlk motordan açıklama.", image="/first.jpg"))
    monkeypatch.setattr(extraction, "_trafilatura", lambda *args: candidate())
    result = extraction.extract_article("<html><body></body></html>", URL)
    assert result["content"] == GOOD_TEXT
    assert "Kısa metin" not in result["content"]
    assert result["description"] == "İlk motordan açıklama."
    assert result["image"] == "https://example.com/first.jpg"
    assert result["fieldSources"]["description"] == "newspaper4k.description"
    assert result["fallbackReason"] == "insufficient_text_chars"


def test_two_failures_are_reported_without_success(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: candidate(""))
    monkeypatch.setattr(extraction, "_trafilatura", lambda *args: candidate("Kısa."))
    with pytest.raises(extraction.ExtractionError) as caught:
        extraction.extract_article(FIXTURE, URL)
    assert [entry["extractor"] for entry in caught.value.attempts] == ["newspaper4k", "trafilatura"]
    assert [entry["reason"] for entry in caught.value.attempts] == ["empty_content", "insufficient_text_chars"]


def test_modified_date_never_becomes_publication_date(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: candidate(publishDate="2026-10-26"))
    html = '<html><head><meta property="article:modified_time" content="2026-10-26T12:00:00+03:00"></head><body></body></html>'
    result = extraction.extract_article(html, URL)
    assert result["publishDate"] is None
    assert result["publishDateSource"] is None
    assert result["publishDatePrecision"] is None
    assert result["modifiedDate"] == "2026-10-26T12:00:00+03:00"
    assert "publish_date_not_found" in result["warnings"]


@pytest.mark.parametrize("raw,expected,precision,warning", [
    ("2026-10-26", "2026-10-26", "date", False),
    ("2026-10-26T10:30:00", "2026-10-26T10:30:00", "datetime", True),
    ("2026-10-26T10:30:00Z", "2026-10-26T10:30:00+00:00", "datetime", False),
])
def test_date_precision_and_timezone_are_not_invented(monkeypatch, raw, expected, precision, warning):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: candidate())
    html = f'<html><head><meta property="article:published_time" content="{raw}"></head><body></body></html>'
    result = extraction.extract_article(html, URL)
    assert result["publishDate"] == expected
    assert result["publishDatePrecision"] == precision
    assert ("publish_date_timezone_missing" in result["warnings"]) == warning


def test_unrelated_jsonld_is_not_used_and_invalid_metadata_is_safe(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: candidate())
    html = '''<html><head>
      <script type="application/ld+json">{"@type":null}</script>
      <script type="application/ld+json">{"@type":"ItemList","itemListElement":[{"@type":"NewsArticle","datePublished":"2001-01-01"}]}</script>
      <script type="application/ld+json">{"@type":"NewsArticle","url":"https://example.com/other","datePublished":"2002-01-01"}</script>
      <meta property="article:published_time" content="not-a-date">
      <meta property="og:image" content="javascript:alert(1)">
    </head><body></body></html>'''
    result = extraction.extract_article(html, URL)
    assert result["publishDate"] is None
    assert result["image"] is None


@pytest.mark.parametrize("date_markup", [
    '<time itemprop="datePublished" datetime="2001-01-01">2001</time>',
    '<meta itemprop="datePublished" content="2001-01-01">',
])
def test_related_article_microdata_never_supplies_current_date(monkeypatch, date_markup):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: candidate())
    html = f'''<html><head></head><body>
      <main itemscope itemtype="https://schema.org/NewsArticle" itemid="{URL}"><p>Current article has no date.</p></main>
      <aside><article itemscope itemtype="https://schema.org/NewsArticle" itemid="https://example.com/other">{date_markup}</article></aside>
    </body></html>'''
    assert extraction.extract_article(html, URL)["publishDate"] is None


@pytest.mark.parametrize("date_markup", [
    '<time itemprop="datePublished" datetime="2026-10-26T10:30:00+03:00">26 Ekim</time>',
    '<meta itemprop="datePublished" content="2026-10-26T10:30:00+03:00">',
])
def test_current_article_scoped_date_is_used(monkeypatch, date_markup):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: candidate())
    html = f'''<html><head></head><body>
      <main itemscope itemtype="https://schema.org/NewsArticle" itemid="{URL}">
        {date_markup}<time itemprop="dateModified" datetime="2026-10-27"></time>
        <article itemscope itemtype="https://schema.org/NewsArticle" itemid="https://example.com/other">
          <meta itemprop="datePublished" content="2001-01-01">
        </article>
      </main>
    </body></html>'''
    result = extraction.extract_article(html, URL)
    assert result["publishDate"] == "2026-10-26T10:30:00+03:00"
    assert result["modifiedDate"] == "2026-10-27"
    assert result["publishDateSource"] == "microdata.datePublished"


def test_unambiguous_article_date_excludes_unscoped_related_dates(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: candidate())
    html = '''<html><head></head><body><main><article>
      <time itemprop="datePublished" datetime="2026-10-26"></time>
      <div class="related-news"><time itemprop="datePublished" datetime="2001-01-01"></time></div>
      <div itemscope itemtype="https://schema.org/ItemList"><time itemprop="datePublished" datetime="2002-01-01"></time></div>
    </article></main></body></html>'''
    assert extraction.extract_article(html, URL)["publishDate"] == "2026-10-26"


def test_short_legitimate_article_can_use_lower_thresholds(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: candidate("Kısa haber metni burada yer alıyor."))
    result = extraction.extract_article(FIXTURE, URL, min_text_chars=20, min_word_count=5)
    assert result["extractor"] == "newspaper4k"


def test_obvious_challenge_is_not_success_even_with_long_text(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: candidate(title="Just a moment..."))
    monkeypatch.setattr(extraction, "_trafilatura", lambda *args: candidate(title="Just a moment..."))
    with pytest.raises(extraction.ExtractionError) as caught:
        extraction.extract_article("<html><body>challenge</body></html>", URL)
    assert all(item["reason"] == "challenge_page" for item in caught.value.attempts)


@pytest.mark.parametrize("engine", [extraction._newspaper, extraction._trafilatura])
def test_real_extractors_keep_final_paragraph_without_network(monkeypatch, engine):
    def deny_network(*args, **kwargs):
        pytest.fail("Extraction must not open sockets or download images")

    monkeypatch.setattr(socket, "create_connection", deny_network)
    monkeypatch.setattr(socket.socket, "connect", deny_network)
    result = engine(FIXTURE, URL, "tr")
    assert "Haberin son paragrafı bu özgün cümleyle tamamlanıyor." in result["content"]
    assert "MENÜ İŞARETİ" not in result["content"]
    assert "YAN PANEL İŞARETİ" not in result["content"]
    assert "YORUM İŞARETİ" not in result["content"]
