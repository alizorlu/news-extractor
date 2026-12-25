"""Official political party news and announcement sources."""

from app.institutions.catalog import Institution


PARTIES = {
    "akparti": Institution("AK Parti", 3, ("https://www.akparti.org.tr/haberler/",)),
    "chp": Institution("CHP", 2, (
        "https://chp.org.tr/gundem/myk-haberleri",
        "https://chp.org.tr/gundem/basin-aciklamalari",
        "https://chp.org.tr/gundem/etkinlik-konusmalari",
    )),
    "demparti": Institution("DEM Parti", (3, 2), (
        "https://www.demparti.org.tr/tr/haberler/17553/",
        "https://www.demparti.org.tr/tr/basin-aciklamalari/6034/",
    )),
    "mhp": Institution("MHP", 2, (
        "https://www.mhp.org.tr/htmldocs/genel_baskan/1573/konusmalari/Devlet_Bahceli_2026_yili_konusmalari.html",
    )),
    "iyiparti": Institution("İYİ Parti", 2, ("https://www.iyiparti.org.tr/gundem/",)),
    "yenidenrefahpartisi": Institution("Yeniden Refah Partisi", 3, ("https://yenidenrefahpartisi.org.tr/cat/haberler/4",)),
    "devapartisi": Institution("DEVA Partisi", 3, ("https://devapartisi.org.tr/parti/e-arsiv",)),
    "saadet": Institution("Saadet Partisi", 3, ("https://www.saadet.org.tr/haberler",)),
    "zaferpartisi": Institution("Zafer Partisi", 2, ("https://www.zaferpartisi.org.tr/haberler",)),
    "tip": Institution("TİP", 2, ("https://www.tip.org.tr/parti-aciklamalari/",)),
    "bbp": Institution("BBP", 1, ("https://www.bbp.org.tr/haberler/baskandan", "https://www.bbp.org.tr/duyurular")),
    "hudapar": Institution("HÜDA PAR", 2, ("https://www.hudapar.org/haberler",)),
    "dp": Institution("Demokrat Parti", 1, (
        "https://www.dp.org.tr/kategori/genel-baskan",
        "https://www.dp.org.tr/kategori/gundem",
        "https://www.dp.org.tr/kategori/genel-merkez",
    )),
    "dsp": Institution("DSP", 2, ("https://www.dsp.org.tr/genel-baskanimizdan-haberler",)),
    "emekpartisi": Institution("Emek Partisi", 2, ("https://www.emep.org/haberler",)),
    "tkp": Institution("TKP", 2, ("https://www.tkp.org.tr/aciklamalar/", "https://www.tkp.org.tr/haberler/")),
    "anahtarparti": Institution("Anahtar Parti", 2, ("https://www.anahtarparti.org/haberler/",)),
}
