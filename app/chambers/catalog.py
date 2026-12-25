"""Chambers of commerce, industry and business associations."""

from app.institutions.catalog import Institution


CHAMBERS = {
    "tobb": Institution("TOBB", 2, ("https://www.tobb.org.tr/Sayfalar/Arsiv.php?lst=Haberler",)),
    "deik": Institution("DEİK", 2, (
        "https://www.deik.org.tr/basin-basin-aciklamalari", "https://www.deik.org.tr/duyurular",
    )),
    "tim": Institution("TİM", 2, ("https://tim.org.tr/tr/haberler",)),
    "tusiad": Institution("TÜSİAD", 2, ("https://www.tusiad.org/tr/tum",)),
    "musiad": Institution("MÜSİAD", 2, ("https://musiad.org.tr/tr/bilgi-merkezi/duyurular",)),
    "ito": Institution("İstanbul Ticaret Odası", 2, (
        "https://www.ito.org.tr/tr/haberler", "https://www.ito.org.tr/tr/duyurular",
    )),
    "iso": Institution("İstanbul Sanayi Odası", 2, ("https://www.iso.org.tr/haberler/",)),
    "ato": Institution("Ankara Ticaret Odası", 2, (
        "https://www.atonet.org.tr/haberler/", "https://www.atonet.org.tr/duyurular/",
    )),
    "aso": Institution("Ankara Sanayi Odası", 2, ("https://www.aso.org.tr/haberler", "https://www.aso.org.tr/duyurular")),
    "izto": Institution("İzmir Ticaret Odası", 2, (
        "https://www.izto.org.tr/tr/duyurular/genel-duyurular",
        "https://www.izto.org.tr/tr/duyurular/oda-duyurulari",
        "https://www.izto.org.tr/tr/duyurular/dis-ticaret-duyurulari",
    )),
    "ebso": Institution("Ege Bölgesi Sanayi Odası", 2, (
        "https://www.ebso.org.tr/basin-yayin/diger-haberler",
        "https://www.ebso.org.tr/basin-yayin/haberler",
        "https://www.ebso.org.tr/duyurular/ebso-duyurulari",
    )),
    "kto": Institution("Konya Ticaret Odası", 2, ("https://www.kto.org.tr/haberler",)),
}
