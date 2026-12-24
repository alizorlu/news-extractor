import pytest

from app import extraction
from app.models import ExtractResponse


URL = "https://www.icisleri.gov.tr/duyuru"
TEXT = "Başvuru tarihleri ve gerekli belgeler bugün kamuoyuyla paylaşıldı. " * 6
END = "Kamuoyuna saygıyla duyurulur."
HTML = f"""
<div class="card-date">01.01.2001</div>
<div class="row detail-content-container">
  <div><h2 class="page-title"><span>Duyuru</span><div class="share-buttons">Paylaş</div></h2></div>
  <div>
    <div class="dateandtag"><div class="card-date">21.12.2026</div></div>
    <div class="icerik"><video>Video</video><script>kod</script>
      <div><p>{TEXT}</p><p><strong>{END}</strong></p><p>&nbsp;</p></div>
    </div>
  </div>
</div>"""


@pytest.mark.parametrize("body,reason", [("", "empty_content"), (TEXT, "missing_closing_paragraph")])
def test_custom_body(monkeypatch, body, reason):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": body})
    result = extraction.extract_article(HTML, URL)
    response = ExtractResponse(url=URL, resolvedUrl=URL, fetchedAt="2026-12-21", durationMs=1, **result)
    assert response.extractor == "custom"
    assert response.fallbackReason == reason
    assert response.title == "Duyuru"
    assert response.content == TEXT.strip() + "\n\n" + END
    assert response.publishDate == "2026-12-21"
    assert response.publishDatePrecision == "date"
    assert response.publishDateSource == "custom.icisleri.card-date"


def test_complete_newspaper_body_kept_and_date_supplemented(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT + END})
    result = extraction.extract_article(HTML, URL.replace("www.", ""))
    assert result["extractor"] == "newspaper4k"
    assert not result["fallbackUsed"]
    assert result["publishDate"] == "2026-12-21"
    meta = '<meta property="article:published_time" content="2026-12-20">'
    assert extraction.extract_article(meta + HTML, URL)["publishDate"] == "2026-12-20"


@pytest.mark.parametrize("html,url", [
    (HTML, "https://icisleri.gov.tr.example.org/"),
    (HTML + HTML, URL),
    (HTML.replace("21.12", "31.02"), URL),
])
def test_untrusted_date_ignored(monkeypatch, html, url):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT + END})
    assert extraction.extract_article(html, url)["publishDate"] is None


def test_custom_rejected_before_trafilatura(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {})
    monkeypatch.setattr(extraction, "_trafilatura", lambda *args: {"content": TEXT})
    result = extraction.extract_article(HTML.replace(TEXT, ""), URL)
    assert [a["extractor"] for a in result["attempts"]] == ["newspaper4k", "custom", "trafilatura"]
    assert result["fallbackUsed"] and result["fallbackReason"] == "empty_content"
    assert result["extractor"] == "trafilatura"


ADALET_URL = "https://www.adalet.gov.tr/e-doktor"
BASIN_URL = (
    "http://basin.adalet.gov.tr/adalet-bakani-akin-gurlek-e-doktor-sistemiyle-"
    "48-bin-100-hukumlu-ve-tutuklu-uzaktan-muayene-edildi"
)
HEADLINE = 'ADALET BAKANI AKIN GÜRLEK: "E-DOKTOR SİSTEMİYLE 48 BİN 100 HÜKÜMLÜ VE TUTUKLU UZAKTAN MUAYENE EDİLDİ"'
ADALET = f"""
<div class="ortala speak-area" id="sayfaicerik"><div class="icalan">
<div class="icbaslik">{HEADLINE}<div style="float:right">19.12.2026</div></div>
<hr class="bhr1"><div class="icmetinalan">
<p><span>Adalet Bakanı Akın Gürlek, sosyal medya hesabından yaptığı açıklamada, Sağlık Bakanlığı iş birliğiyle hayata geçirilen E-Doktor sistemiyle bugüne kadar 48 bin 100 hükümlü ve tutuklunun uzaktan muayene edildiğini bildirdi.</span></p>
<p><span>\u200bHizmeti bir adım daha ileri taşıdıklarını belirten Bakan Gürlek, "Şimdi bu hizmeti bir adım daha ileri taşıyor, E-Doktor bünyesinde oluşturduğumuz Sigara Bırakma Polikliniğiyle tütün bağımlılığıyla mücadele eden hükümlü ve tutukluların uzman hekim desteğine erişimini sağlıyoruz" dedi.</span></p>
<p><span>\u200bCeza infaz kurumlarında yalnızca güvenliği değil, hükümlü ve tutukluların iyileştirilmesini ve topluma yeniden kazandırılmasını da temel sorumluluklarından biri olarak gördüklerini ifade eden Bakan Gürlek, "Bağımlılıkla mücadeleyi, hükümlü ve tutukluların iyileştirilerek topluma yeniden kazandırılmasını esas alan infaz anlayışımızın önemli bir parçası olarak görüyor, bu alandaki çalışmalarımızı kararlılıkla sürdürüyoruz" ifadelerini kullandı.</span></p>
<style>@media print{{.icust{{display:none}}}}</style><div class="temizle"></div></div></div></div>
"""


@pytest.mark.parametrize("force_custom", [False, True])
@pytest.mark.parametrize("url,html", [
    (ADALET_URL, ADALET),
    (BASIN_URL, ADALET.replace('class="icalan"', 'class="press"')),
    (BASIN_URL.replace("http:", "https:"), ADALET),
])
def test_adalet_article(monkeypatch, force_custom, url, html):
    if force_custom:
        monkeypatch.setattr(extraction, "_newspaper", lambda *args: {})
    result = extraction.extract_article(html, url)
    if force_custom:
        assert result["extractor"] == "custom"
    assert result["title"] == HEADLINE
    assert result["publishDate"] == "2026-12-19"
    assert result["publishDateSource"] == "custom.adalet.icbaslik.div"
    assert result["publishDatePrecision"] == "date"
    assert "publish_date_not_found" not in result["warnings"]
    assert "@media" not in result["content"]
    assert result["content"].startswith("Adalet Bakanı")
    assert result["content"].endswith("ifadelerini kullandı.")
    assert len(result["content"].split("\n\n")) == 3
    assert "\u200b" not in result["content"]


@pytest.mark.parametrize("raw,expected", [
    ("19 Aralık 2026, Cumartesi", "2026-12-19"),
    ("1 MAYIS 2026, Cuma", "2026-05-01"),
    ("31 Şubat 2026", None),
])
def test_adalet_span_date(monkeypatch, raw, expected):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT, "title": HEADLINE + raw})
    html = ADALET.replace('<div style="float:right">19.12.2026</div>', "")
    html = html.replace("<hr", f'<span class="date">\n{raw}\n\n</span><hr')
    result = extraction.extract_article(html, ADALET_URL)
    assert result["title"] == HEADLINE
    assert result["publishDate"] == expected
    assert result["publishDateSource"] == ("custom.adalet.span.date" if expected else None)
    assert not result["fallbackUsed"]


def test_adalet_dates_scoped_to_heading(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT})
    other = '<span class="date">20 Aralık 2026, Pazar</span>'
    assert extraction.extract_article(other + ADALET, ADALET_URL)["publishDate"] == "2026-12-19"
    assert extraction.extract_article(ADALET.replace("<hr", other + "<hr"), ADALET_URL)["publishDate"] is None
    assert extraction.extract_article(ADALET, "https://example.org/")["publishDate"] is None


GOV_URL = "https://www.ornek.gov.tr/haber"
CENTER = '<p class="text-center">17 Aralık 2026, Perşembe</p>'
WARNING = '<span class="-f14 font-weight-bold text-warning">19.12.2026</span>'
WRAPPER = """
<div class="haber-detay-baslik-wrapper">
  <div class="info"><ul data-aos="fade-up"><li><span>19 Aralık 2026</span></li></ul></div>
  <h1 class="general-content-wrapper aos-init aos-animate">
    YAPI MÜTEAHHİTLİĞİ YETERLİK SİSTEMİNDE YENİ DÜZENLEMELER RESMİ GAZETE’DE YAYIMLANDI
  </h1>
</div>
"""


@pytest.mark.parametrize("header,expected,source", [
    ("<h1>Haber</h1>" + CENTER, "2026-12-17", "p.text-center"),
    (WARNING + "<h1>Haber</h1>", "2026-12-19", "span.-f14.font-weight-bold.text-warning"),
    (WRAPPER, "2026-12-19", "haber-detay-baslik-wrapper.info"),
])
def test_government_headers(monkeypatch, header, expected, source):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT})
    result = extraction.extract_article(header + "<p>" + TEXT + "</p>", GOV_URL)
    assert result["publishDate"] == expected
    assert result["publishDatePrecision"] == "date"
    assert result["publishDateSource"] == "custom.gov.tr." + source
    assert not result["fallbackUsed"]
    if header == WRAPPER:
        assert result["title"] == "YAPI MÜTEAHHİTLİĞİ YETERLİK SİSTEMİNDE YENİ DÜZENLEMELER RESMİ GAZETE’DE YAYIMLANDI"


@pytest.mark.parametrize("html,url", [
    (WRAPPER, "https://ornek.gov.tr.example.com/"),
    (CENTER + "<h1>Haber</h1>" + WARNING, GOV_URL),
    ("<h1>Haber</h1><aside>" + CENTER + "</aside>", GOV_URL),
    (WRAPPER + WRAPPER, GOV_URL),
    ("<h1>Haber</h1>" + WARNING.replace("19.12", "31.02"), GOV_URL),
])
def test_government_header_ignores_unrelated_dates(monkeypatch, html, url):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT})
    assert extraction.extract_article(html, url)["publishDate"] is None


def test_government_header_preserves_metadata_on_fallback(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {})
    monkeypatch.setattr(extraction, "_trafilatura", lambda *args: {"content": TEXT})
    meta = '<meta property="article:published_time" content="2026-12-18T12:00:00+03:00">'
    result = extraction.extract_article(meta + WRAPPER, GOV_URL)
    assert result["publishDate"] == "2026-12-18T12:00:00+03:00"
    assert result["extractor"] == "trafilatura"
    assert result["title"].startswith("YAPI MÜTEAHHİTLİĞİ")


HMB_URL = "https://www.hmb.gov.tr/duyuru/hazine-ve-maliye-bakanligi-stajyer-muhasebat-kontroloru-alimina-iliskin-duyuru-3"
HMB_TITLE = "Hazine ve Maliye Bakanlığı Stajyer Muhasebat Kontrolörü Alımına İlişkin Duyuru"
HMB = f"""
<div class="haber-detay-meta">11 Aralık 2026</div>
<h1 id="page-title">{HMB_TITLE}</h1>
<div itemprop="articleBody">
<p>Hazine ve Maliye Bakanlığı Muhasebat Genel Müdürlüğü Muhasebat Kontrolörleri Başkanlığında istihdam edilmek üzere 10 (On) Stajyer Muhasebat Kontrolörü alımı amacıyla giriş sınavı yapılacaktır.</p>
<p>Sınav, yazılı ve sözlü olmak üzere iki aşamada yapılacak olup sınavın yazılı bölümü <strong>11/04/2027</strong> tarihinde sabah ve öğleden sonra olmak üzere iki ayrı oturumda <b>Ankara’da </b>yapılacaktır.</p>
<p>Adaylar başvurularını, <b>28/12/2026 – 08/01/2027</b> tarihleri arasında <strong>E-Devlet</strong> (<a href="https://www.turkiye.gov.tr/">https://www.turkiye.gov.tr/</a>) üzerinden veya <strong>Kariyer Kapısı Platformu</strong> (<a href="https://kariyerkapisi.gov.tr/">https://kariyerkapisi.gov.tr/</a>) üzerinden<b> </b>elektronik ortamda yapacaktır.</p>
<p>Sınavla ilgili diğer hususların yer aldığı duyuru için <strong><a href="/ilan.pdf">tıklayınız.</a></strong></p>
<p>Söz konusu sınavın yazılı bölümüne katılacak adaylar ile sınavın yeri ve saatine ilişkin duyuru bilahare yapılacaktır.</p>
</div>
"""


@pytest.mark.parametrize("force_custom", [False, True])
def test_hmb(monkeypatch, force_custom):
    if force_custom:
        monkeypatch.setattr(extraction, "_newspaper", lambda *args: {})
    result = extraction.extract_article(HMB, HMB_URL)
    assert result["title"] == HMB_TITLE
    assert result["publishDate"] == "2026-12-11"
    assert result["publishDateSource"] == "custom.hmb.haber-detay-meta"
    assert result["publishDatePrecision"] == "date"
    if force_custom:
        assert result["extractor"] == "custom"
    assert "11/04/2027" in result["content"]
    assert "28/12/2026" in result["content"]
    assert "tıklayınız." in result["content"]
    assert result["content"].endswith("bilahare yapılacaktır.")
    assert len(result["content"].split("\n\n")) == 5


def test_hmb_rejects_unrelated_date(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT})
    html = HMB.replace("11 Aralık 2026", "31 Şubat 2026")
    other = '<aside><div class="haber-detay-meta">19 Aralık 2026</div></aside>'
    assert extraction.extract_article(other + html, HMB_URL)["publishDate"] is None


CLOCK = '<div class="date"><p><i class="bi bi-clock watch pe-2"></i>21 Aralık 2026 11:31</p></div>'


@pytest.mark.parametrize("markup,expected", [
    ('<div class="news_detail_top_date">19 Aralık 2026 Cumartesi</div>', "2026-12-19"),
    (CLOCK, "2026-12-21T11:31:00"),
    (CLOCK.replace("11:31", "25:61"), None),
])
def test_government_time(monkeypatch, markup, expected):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT})
    result = extraction.extract_article("<h1>Haber</h1>" + markup, GOV_URL)
    assert result["publishDate"] == expected
    if markup == CLOCK:
        assert result["publishDatePrecision"] == "datetime"
        assert "publish_date_timezone_missing" in result["warnings"]


MSB = """
<small class="date"><strong>Tarih: </strong>20.12.2026</small>
<div class="haber-content">
<p></p><p><span>Ali Şahan Hd.Krk. (Başkale/Van) sorumluluk sahasında görevli kahraman silah arkadaşımız P. Er Mehmet Emin TOPUZ 15 Aralık 2026 tarihinde rahatsızlanarak hastaneye sevk edilmiş, &nbsp;yapılan tüm müdahalelere rağmen kurtarılamayarak 20 Aralık 2026 tarihinde şehit olmuştur.&nbsp;</span></p>
<p><span>Bizleri derin bir acı ve üzüntüye boğan bu olayda hayatını kaybeden aziz şehidimize Allah’tan rahmet; kederli ailesine, Türk Silahlı Kuvvetleri ile asil milletimize başsağlığı ve sabır dileriz.</span></p>
<p></p></div><h1 class="haber-title">Bir Kahraman Silah Arkadaşımız Şehit Oldu</h1>
"""
SANAYI = f"""
<p class="c-5a">Tarih:<b> 18.12.2026</b></p>
<span class="c-5a">BAKAN KACIR, HASAT 2026 PROGRAMINA KATILDI</span>
<div><img class="full-img news-img" src="/files/images/news/kacir.jpg"></div>
<p _ngcontent-other="" class="c-5a"><p><span>{TEXT}</span></p><p>&nbsp;</p>
<p><strong>Tüm girişimcilerimizi gönülden tebrik ediyorum.</strong></p></p>
<footer><p>Diğer haberler</p></footer>
"""
TARIM = """
<span class="itemDateCreated"><span class="far fa-calendar-alt"></span> 18.12.2026 / </span>
<h3 id="degisken_detaybaslik" class="page-title black" itemprop="name">Tarım ve Orman Bakanlığı Sözleşmeli Gemi Adamı Alım İlanı</h3>
<div class="itemBody"><div class="hoverBorder"></div>
<div class="ExternalClass6B3F746"><p><span>Tarım ve Orman Bakanlığı </span><span>Taşra teşkilatı hizmet birimlerine 657 sayılı Devlet Memurları Kanunu'nun 4/B maddesi ve Sözleşmeli Personel Çalıştırılmasına İlişkin Esaslar çerçevesinde istihdam edilmek üzere </span><span>uygulamalı sınav yöntemiyle sözleşmeli Gemi Adamı alımı yapılacaktır.</span></p>
<p>Adaylar başvurularını 21.12.2026-27.12.2026 tarihleri arasında son gün saat 23:59'a kadar Kariyer Kapısı (<a href="https://kariyerkapisi.gov.tr/isealim">https://kariyerkapisi.gov.tr/isealim​</a>) üzerinden e-Devlet şifresi ile giriş yaparak gerçekleştireceklerdir. Belirtilen süre içinde Kariyer Kapısı haricinde şahsen, posta yoluyla vb. şekilde yapılan başvurular ve eksik belge ibraz edenlerin başvuruları kabul edilmeyecektir. <br><br></p></div>
<div class="latest_posts"><p>Diğer haberler</p></div></div>
"""


@pytest.mark.parametrize("host,html,title,published,last", [
    ("msb", MSB, "Bir Kahraman", "2026-12-20", "sabır dileriz."),
    ("sanayi", SANAYI, "BAKAN KACIR", "2026-12-18", "tebrik ediyorum."),
    ("tarimorman", TARIM, "Tarım ve Orman", "2026-12-18", "kabul edilmeyecektir."),
])
@pytest.mark.parametrize("force_custom", [True, False])
def test_ministry_templates(monkeypatch, host, html, title, published, last, force_custom):
    if force_custom:
        monkeypatch.setattr(extraction, "_newspaper", lambda *args: {})
    result = extraction.extract_article(html, f"https://www.{host}.gov.tr/haber")
    if force_custom:
        assert result["extractor"] == "custom"
    assert result["title"].startswith(title)
    assert result["publishDate"] == published
    assert result["publishDateSource"].startswith(f"custom.{host}.")
    assert result["content"].endswith(last)
    assert "Diğer haberler" not in result["content"]
    assert "Tarih:" not in result["content"]
    assert len(result["content"].split("\n\n")) == 2
    if host == "sanayi":
        assert result["image"] == "https://www.sanayi.gov.tr/files/images/news/kacir.jpg"


def test_sanayi_incomplete_newspaper_body(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT})
    result = extraction.extract_article(SANAYI, "https://sanayi.gov.tr/haber")
    assert result["fallbackReason"] == "missing_closing_paragraph"
    assert result["content"].endswith("tebrik ediyorum.")


def test_tarim_date_conflict_and_host_scope(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {})
    monkeypatch.setattr(extraction, "_trafilatura", lambda *args: {"content": TEXT})
    duplicate = '<span class="itemDateCreated">17.12.2026 /</span>'
    result = extraction.extract_article(duplicate + TARIM, "https://tarimorman.gov.tr/ilan")
    assert result["publishDate"] is None
    assert "21.12.2026-27.12.2026" in result["content"]
    assert extraction.extract_article(TARIM, "https://example.org/")["extractor"] == "trafilatura"


TICARET_URL = "https://www.ticaret.gov.tr/haberler/serbest-bolgeler"
TICARET_DATE = "<span>21 Aralık 2026</span>"
TICARET_HEADINGS = (
    "KASIM 2026 SONU İTİBARIYLA 19 SERBEST BÖLGEDE KULLANICI FİRMA, İSTİHDAM VE FAALİYET RUHSAT SAYILARININ DURUMU",
    "ÖNE ÇIKAN SERBEST BÖLGELERİMİZİN İHRACAT VE TİCARET PERFORMANSI",
)
TICARET_BODY = f"""
<div class="__content">
<p>Ticaret Bakanlığına bağlı 19 serbest bölgenin toplam ihracatı, <strong>2026 yılının Ocak-Kasım döneminde bir önceki yılın aynı dönemine göre %6,9 artışla 12,08 milyar dolara ulaştı.</strong><br>
&nbsp;<br>
Serbest bölgelerden gerçekleştirilen ihracat<strong>, Kasım ayında bir önceki yılın aynı ayına göre %22,0 artışla 1,12 milyar dolar seviyesine yükseldi.</strong></p>
<div><table><tbody><tr><td><div><strong>{TICARET_HEADINGS[0]}</strong></div></td></tr></tbody></table>
<div><br>Kasım 2026 sonu itibarıyla <strong>19 serbest bölgede 454’ü yabancı olmak üzere toplam bin 921 kullanıcı firma faaliyet gösteriyor.</strong><br>
&nbsp;<br>Üretim konulu 1.244 faaliyet ruhsatı, toplam ruhsatların %44,8’ini oluşturdu.<br>
&nbsp;<table><tbody><tr><td><div><strong>{TICARET_HEADINGS[1]}</strong></div></td></tr></tbody></table>
<div><br><strong>Ege Serbest Bölgesi,</strong> Ocak-Kasım döneminde ihracatını bir önceki yılın aynı dönemine göre 185,7 milyon dolar (%6,3) artırarak 3,136 milyar dolara yükseltti.<br>
&nbsp;<br>Kamuoyuna saygıyla duyurulur.</div>
<div>&nbsp;</div></div><div>&nbsp;</div><div><br>&nbsp;</div></div></div>
"""


@pytest.mark.parametrize("mode", ["real", "empty", "missing_end", "missing_table"])
def test_ticaret_sections(monkeypatch, mode):
    if mode != "real":
        text = {"empty": "", "missing_end": TEXT, "missing_table": TEXT + END}[mode]
        monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": text})
    result = extraction.extract_article(TICARET_BODY + TICARET_DATE, TICARET_URL)
    assert result["publishDate"] == "2026-12-21"
    assert result["publishDateSource"] == "custom.ticaret.span"
    assert result["publishDatePrecision"] == "date"
    if mode != "real":
        assert result["extractor"] == "custom"
        assert result["fallbackReason"] == {
            "missing_end": "missing_closing_paragraph",
            "missing_table": "missing_table_heading",
            "empty": "empty_content",
        }[mode]
    paragraphs = result["content"].split("\n\n")
    assert paragraphs[2] == TICARET_HEADINGS[0]
    assert paragraphs[5] == TICARET_HEADINGS[1]
    assert paragraphs[-1] == END
    assert "12,08 milyar" in paragraphs[0]
    assert "21 Aralık" not in result["content"]


@pytest.mark.parametrize("extra,expected", [
    ("<aside><span>10 Aralık 2026</span></aside>", None),
    (TICARET_DATE + "<span>20 Aralık 2026</span>", None),
    ("<header>" + TICARET_DATE + "</header>", "2026-12-21"),
    ('<meta property="article:published_time" content="2026-12-20">' + TICARET_DATE, "2026-12-20"),
])
def test_ticaret_date_scope(monkeypatch, extra, expected):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {})
    body = TICARET_BODY.replace("<p>", "<p><span>01 Aralık 2026</span>")
    result = extraction.extract_article(extra + body, TICARET_URL)
    assert result["publishDate"] == expected


AILE_URL = (
    "https://www.aile.gov.tr/haberler/"
    "bakan-goktas-bursada-sosyal-belediyecilik-destekleri-tanitim-programinda-konustu/"
)
AILE_DATE = '<span class="date">\n19 Aralık 2026, Cumartesi\n\n\n   </span>'


@pytest.mark.parametrize("url", [AILE_URL, AILE_URL.replace("www.", "").rstrip("/")])
def test_aile_date_supplements_newspaper_without_heading(monkeypatch, url):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT})
    html = AILE_DATE + '<aside><span class="date">18 Aralık 2026</span></aside>'
    result = extraction.extract_article(html, url)
    assert result["publishDate"] == "2026-12-19"
    assert result["publishDatePrecision"] == "date"
    assert result["publishDateSource"] == result["fieldSources"]["publishDate"] == "custom.aile.span.date"
    assert "publish_date_not_found" not in result["warnings"]
    assert result["extractor"] == "newspaper4k"
    assert not result["fallbackUsed"]
    assert result["content"] == TEXT.strip()


@pytest.mark.parametrize("html,url", [
    (AILE_DATE, "https://www.aile.gov.tr/haberler/"),
    (AILE_DATE, "https://other.gov.tr/haberler/ornek/"),
    (AILE_DATE + '<span class="date">18 Aralık 2026</span>', AILE_URL),
    ('<div class="related-news">' + AILE_DATE + '</div>', AILE_URL),
    (AILE_DATE.replace("19 Aralık", "31 Şubat"), AILE_URL),
])
def test_aile_unrelated_or_ambiguous_date(monkeypatch, html, url):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT})
    assert extraction.extract_article(html, url)["publishDate"] is None


def test_aile_preserves_explicit_date(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT})
    meta = '<meta property="article:published_time" content="2026-12-19T11:30:00+03:00">'
    result = extraction.extract_article(meta + AILE_DATE, AILE_URL)
    assert result["publishDate"] == "2026-12-19T11:30:00+03:00"
    assert result["publishDateSource"] == "meta.article:published_time"


CSGB_URL = "https://www.csgb.gov.tr/haberler/bakanligimizin-2027-yili-butcesi-tbmm-genel-kurulunda-kabul-edildi/"
CSGB_HEADER = """
<section class="content mb-15 news-item"><div class="container">
<h2 class="page-title text-center font-weight-bold">Bakanlığımızın 2027 Yılı Bütçesi TBMM Genel Kurulunda Kabul Edildi</h2>
<!--Date-->
<!--pre-next-->
<p class="text-center">17 Aralık 2026, Perşembe</p>
<div class="custom-container"><p class="text-center">21 Aralık 2026</p></div>
</div></section>
"""


@pytest.mark.parametrize("html", [CSGB_HEADER, CENTER])
def test_csgb_news_date_without_h1(monkeypatch, html):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT})
    result = extraction.extract_article(html, CSGB_URL)
    assert result["publishDate"] == "2026-12-17"
    assert result["publishDateSource"] == result["fieldSources"]["publishDate"] == "custom.csgb.p.text-center"
    assert result["publishDatePrecision"] == "date"
    assert result["fallbackUsed"] is False
    assert result["content"] == TEXT.strip()
    assert "publish_date_not_found" not in result["warnings"]


@pytest.mark.parametrize("html,url", [
    (CSGB_HEADER.replace(CENTER, ""), CSGB_URL),
    (CSGB_HEADER, "https://www.csgb.gov.tr/haberler/"),
    (CSGB_HEADER, "https://other.gov.tr/haberler/test/"),
    (CSGB_HEADER * 2, CSGB_URL),
])
def test_csgb_ignores_unrelated_dates(monkeypatch, html, url):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT})
    assert extraction.extract_article(html, url)["publishDate"] is None


ENERJI_URL = "https://enerji.gov.tr/haber-detay?id=32004"
ENERJI_HEADER = f"""
<div class="page-wrapper mt-3 mb-5">
  <h1>Enerji Verimliliği Desteklerinde 2027 Yılı Üst Limitleri Belli Oldu</h1>
  <h4><p>Enerji verimliliği destek bedelleri artırıldı.</p></h4>
  <img class="w-100 shadow" src="/dynupload_202612191649.png">
  <div class="d-flex align-items-center mb-4">{WARNING}<ul><li>Paylaş</li></ul></div>
</div>
"""


def test_enerji_date_after_summary_and_image(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT})
    html = ENERJI_HEADER + "<aside>" + WARNING.replace("19.12", "20.12") + "</aside>"
    result = extraction.extract_article(html, ENERJI_URL)
    assert result["publishDate"] == "2026-12-19"
    assert result["publishDatePrecision"] == "date"
    assert result["publishDateSource"] == "custom.enerji.span.-f14.font-weight-bold.text-warning"
    assert result["fieldSources"]["publishDate"] == result["publishDateSource"]
    assert "publish_date_not_found" not in result["warnings"]
    assert result["content"] == TEXT.strip()
    assert result["extractor"] == "newspaper4k"
    assert not result["fallbackUsed"]


@pytest.mark.parametrize("html,url", [
    (ENERJI_HEADER, "https://enerji.gov.tr/haberler"),
    (ENERJI_HEADER, "https://other.gov.tr/haber-detay?id=32004"),
    (ENERJI_HEADER.replace(WARNING, WARNING + WARNING.replace("19.12", "18.12")), ENERJI_URL),
    (ENERJI_HEADER.replace("19.12.2026", "31.02.2026"), ENERJI_URL),
])
def test_enerji_date_scope(monkeypatch, html, url):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT})
    assert extraction.extract_article(html, url)["publishDate"] is None


GSB_URL = "https://www.gsb.gov.tr/tr/haber-detay/306292-bakan-bak-ailelere-seslendi-lutfen-cocuklarinizi-spor-tesislerine-getirin-tesislerimiz-ucretsiz"
GSB_DATE = '<div class="news_detail_top_date">19 Aralık 2026 Cumartesi</div>'
GSB_HTML = f"""
<div class="news_detail">
  <div class="news_detail_top"><a>HABER</a>{GSB_DATE}</div>
  <div class="a2a_kit">Paylaş</div><script>var config = 1;</script>
  <h1 class="news_detail_title">Bakan Bak ailelere seslendi</h1>
  <div class="news_detail_img"><img src="/kapak.jpg"></div>
  <div class="news_detail_text"><p><span>Gençlik</span>&nbsp;ve Spor Bakanı konuştu.</p><p>{TEXT}</p></div>
  <div class="news_detail_gallery"><img src="/other.jpg">Galeri</div>
</div>
<aside><div class="news_detail_top_date">14 Aralık 2026</div></aside>
"""


@pytest.mark.parametrize("fallback", [True, False])
def test_gsb_metadata_and_body(monkeypatch, fallback):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {} if fallback else {"content": TEXT})
    result = extraction.extract_article(GSB_HTML, GSB_URL)
    assert result["publishDate"] == "2026-12-19"
    assert result["publishDateSource"] == "custom.gsb.news_detail_top_date"
    assert result["publishDatePrecision"] == "date"
    assert result["title"] == "Bakan Bak ailelere seslendi"
    assert result["description"] == "Gençlik ve Spor Bakanı konuştu."
    assert result["image"] == "https://www.gsb.gov.tr/kapak.jpg"
    assert result["fieldSources"]["image"] == "custom.gsb.news_detail_img"
    assert result["fieldSources"]["description"] == "custom.gsb.news_detail_text.p"
    assert result["warnings"] == []
    assert result["fallbackUsed"] is fallback
    if fallback:
        assert result["extractor"] == "custom"
        assert result["content"] == result["description"] + "\n\n" + TEXT.strip()
    else:
        assert result["content"] == TEXT.strip()


def test_gsb_respects_explicit_metadata(monkeypatch):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT})
    meta = """<meta property="article:published_time" content="2026-12-19T08:00:00+03:00">
    <meta property="og:image" content="/og.jpg"><meta property="og:description" content="Özet">"""
    result = extraction.extract_article(meta + GSB_HTML, GSB_URL)
    assert result["publishDate"] == "2026-12-19T08:00:00+03:00"
    assert result["description"] == "Özet"
    assert result["image"] == "https://www.gsb.gov.tr/og.jpg"


@pytest.mark.parametrize("html", [GSB_HTML.replace(GSB_DATE, ""), GSB_HTML.replace(GSB_DATE, GSB_DATE * 2)])
def test_gsb_ignores_sidebar_and_ambiguous_dates(monkeypatch, html):
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT})
    assert extraction.extract_article(html, GSB_URL)["publishDate"] is None


MEB_URL = "https://www.meb.gov.tr/veli-randevu-sisteminden-400-binden-fazla-veli-randevu-olusturdu/haber/42916/tr"
MEB_HTML = f"""
<html lang="en"><head><meta property="og:title" content="Veli Randevu Sistemi"></head>
<body><h2 class="main-title">Veli Randevu Sistemi</h2>
<div class="content article-detay">
  <div class="content-image"><img src="/x.jpg"><div>{CLOCK}</div></div>
  <p>{TEXT}</p><p>Son başvuru işlemi gerçekleştirildi.</p>
</div>
<aside>Güncel Haberler<p>Başka bir haber</p>{CLOCK.replace("11:31", "10:58")}</aside>
</body></html>
"""


@pytest.mark.parametrize("force_custom", [True, False])
def test_meb_scoped_body(monkeypatch, force_custom):
    if force_custom:
        monkeypatch.setattr(extraction, "_newspaper", lambda *args: {})
    result = extraction.extract_article(MEB_HTML, MEB_URL)
    assert result["publishDate"] == "2026-12-21T11:31:00"
    assert result["publishDatePrecision"] == "datetime"
    assert result["publishDateSource"] == "custom.meb.div.date.p"
    assert "publish_date_timezone_missing" in result["warnings"]
    assert result["language"] == "tr"
    assert result["title"] == "Veli Randevu Sistemi"
    assert result["content"].startswith("Başvuru")
    assert "Güncel Haberler" not in result["content"]
    assert "11:31" not in result["content"]
    assert "10:58" not in result["content"]
    if force_custom:
        assert result["extractor"] == "custom"
        assert result["content"].endswith("gerçekleştirildi.")


def test_istanbul_excludes_cookie_policy_and_keeps_last_paragraph(monkeypatch):
    url = "https://www.istanbul.gov.tr/istanbulun-39-ilcesinde-sifir-atik-calistaylari-duzenlenecek"
    html = f"""<html lang=&#39;tr&#39;><body>
    <div>WEB SİTESİ GİZLİLİK VE ÇEREZ POLİTİKASI {TEXT}</div>
    <div class="row detail-content-container">
      <h2 class="page-title"><span>Sıfır Atık Çalıştayları</span></h2>
      <div class="dateandtag"><div class="card-date">08.12.2026</div></div>
      <div class="icerik"><div><img src="/sifiratik/1.jpg"></div>
        <p>{TEXT}</p><p>Program hatıra fotoğrafı çekiminin ardından sona erdi.</p>
        <blockquote class="twitter-tweet"><p>Paylaşım</p></blockquote>
      </div>
    </div></body></html>"""

    def incomplete(scoped, *args):
        assert "ÇEREZ" not in scoped and "Paylaşım" not in scoped
        return {"content": TEXT}

    monkeypatch.setattr(extraction, "_newspaper", incomplete)
    result = extraction.extract_article(html, url)
    assert result["fallbackReason"] == "missing_closing_paragraph"
    assert result["content"].endswith("sona erdi.")
    assert "ÇEREZ" not in result["content"]
    assert result["publishDate"] == "2026-12-08"
    assert result["language"] == "tr"
    assert result["image"] == "https://www.istanbul.gov.tr/sifiratik/1.jpg"


@pytest.mark.parametrize("city", [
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
])
def test_governorate_news_with_nested_gallery(monkeypatch, city):
    url = f"https://www.{city}.gov.tr/haber"
    html = f"""<html><body>
    <div>WEB SİTESİ GİZLİLİK VE ÇEREZ POLİTİKASI {TEXT}</div>
    <div class="row detail-content-container">
      <h2 class="page-title"><span>Vali İlimizi Ziyaret Etti</span></h2>
      <div class="col-12"><div class="dateandtag"><div class="card-date">19.12.2026</div></div>
        <div class="icerik">
          <div>Tüm haberler için <a href="/haberler">tıklayınız</a>...</div>
          <p>VALİ İLİMİZİ ZİYARET ETTİ</p>
          <div>{TEXT}</div>
          <div>Etkinlik hatıra fotoğrafı çekimiyle sona erdi.
            <div class="swiper-gallery"><img data-src="/original.jpg" src="/small.jpg">Fotoğraf 01</div>
            <div class="modal popupGallery">Galeri</div>
            <script>swiper()</script>
          </div>
        </div>
      </div>
    </div></body></html>"""
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": TEXT})
    result = extraction.extract_article(html, url)
    assert result["content"] == TEXT.strip() + "\n\nEtkinlik hatıra fotoğrafı çekimiyle sona erdi."
    assert result["publishDate"] == "2026-12-19"
    assert result["publishDateSource"] == f"custom.{city}.card-date"
    assert result["image"] == f"https://www.{city}.gov.tr/original.jpg"
    assert result["fallbackReason"] == "missing_closing_paragraph"


@pytest.mark.parametrize("date,minimum,accepted", [
    ("21.12.2026", 40, True),
    ("", 40, False),
    ("21.12.2026", 50, False),
])
def test_short_governorate_visit(monkeypatch, date, minimum, accepted):
    text = (
        "Vali Osman Hacıbektaşoğlu, hayırlı olsun ziyaretinde bulunan Çanakkale Organize Sanayi Bölgesi "
        "(OSB) Yönetim Kurulu Başkanı Harun Erkan, Bölge Müdürü İlçin Ayan, Yönetim Kurulu Üyeleri Erol "
        "Bayındır ve Ahmet Üsten ile Denetim Kurulu Üyesi Melih Ateşcan’ı makamında kabul etti."
    )
    html = f"""<div class="detail-content-container">
    <h2 class="page-title">Ziyaret</h2>
    <div class="dateandtag"><div class="card-date">{date}</div></div>
    <div class="icerik"><div>Ziyaret !</div><div>{text}</div></div></div>"""
    url = "https://canakkale.gov.tr/ziyaret"
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": text})
    monkeypatch.setattr(extraction, "_trafilatura", lambda *args: {})
    if accepted:
        result = extraction.extract_article(html, url, min_word_count=minimum)
        assert result["extractor"] == "custom"
        assert result["wordCount"] == 38 and result["content"] == text
    else:
        with pytest.raises(extraction.ExtractionError):
            extraction.extract_article(html, url, min_word_count=minimum)


@pytest.mark.parametrize("image,date,minimum,accepted", [
    ("/gallery.jpg", "10.11.2026", 200, True),
    ("", "10.11.2026", 200, False),
    ("/gallery.jpg", "", 200, False),
    ("/gallery.jpg", "10.11.2026", 250, False),
    ("javascript:void(0)", "10.11.2026", 200, False),
])
def test_illustrated_governorate_announcement(monkeypatch, image, date, minimum, accepted):
    text = (
        "Türkiye Cumhuriyeti'nin kurucusu, Büyük Önder Gazi Mustafa Kemal Atatürk'ü, "
        "ebediyete irtihalinin 88. yıl dönümünde saygı, minnet ve rahmetle anıyoruz."
    )
    url = "https://www.elazig.gov.tr/anma"
    html = f"""<div class="detail-content-container">
      <h2 class="page-title">Saygıyla Anıyoruz</h2>
      <div class="dateandtag"><div class="card-date">{date}</div></div>
      <div class="icerik"><div class="swiper-gallery"><img src="{image}"></div>
      <div>{text}</div><blockquote class="twitter-video">{TEXT}</blockquote></div></div>"""
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {})
    monkeypatch.setattr(extraction, "_trafilatura", lambda *args: {})
    if accepted:
        result = extraction.extract_article(html, url, min_text_chars=minimum)
        assert result["extractor"] == "custom"
        assert result["content"] == text
        assert result["wordCount"] == 19
    else:
        with pytest.raises(extraction.ExtractionError):
            extraction.extract_article(html, url, min_text_chars=minimum)


@pytest.mark.parametrize("footer,keep", [("18 Aralık 2026", False), ("19 Aralık 2026", True)])
def test_governorate_date_footer_and_instagram(monkeypatch, footer, keep):
    lead = "Ulaştırma ve Altyapı Bakanlığı tarafından düzenlenen festival başladı."
    html = f"""<div class="detail-content-container">
      <h2 class="page-title">Festival</h2>
      <div class="dateandtag"><div class="card-date">18.12.2026</div></div>
      <div class="icerik">
        <div>{lead}</div><div>{TEXT}</div><div><span>{footer}</span></div>
        <blockquote class="instagram-media"><p>Instagram paylaşımı</p></blockquote>
      </div></div>"""
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {})
    result = extraction.extract_article(html, "https://www.tokat.gov.tr/festival")
    assert result["description"] == lead
    assert result["fieldSources"]["description"] == "custom.tokat.icerik.lead"
    assert "Instagram" not in result["content"]
    assert (footer in result["content"]) is keep


def test_image_only_governorate_announcement(monkeypatch):
    from app.runner import extraction_job

    html = """<div class="detail-content-container">
      <h2 class="page-title">Valimizin Mesajı</h2>
      <div class="dateandtag"><div class="card-date">26.06.2026</div></div>
      <div class="icerik"><div class="swiper-gallery">
      <img data-src="/kurumlar/sirnak.gov.tr/news.jpg" src="/thumb.jpg">
      </div></div></div>"""
    url = "https://www.sirnak.gov.tr/haber"
    result = extraction_job(html, url, "tr", 200, 40)
    assert result["image"] == "/kurumlar/sirnak.gov.tr/news.jpg"
    monkeypatch.setattr(extraction, "read_announcement", lambda image, title: TEXT)
    data = extraction_job(html, url, "tr", 200, 40, b"image")["data"]
    assert data["fieldSources"]["content"] == "custom.ocr"
    assert data["publishDate"] == "2026-06-26"
    assert "content_from_ocr" in data["warnings"]
    for other in (html.replace("26.06.2026", ""), html.replace("<img", '<img src="/other.jpg"><img')):
        assert extraction_job(other, url, "tr", 200, 40)["image"] is None
