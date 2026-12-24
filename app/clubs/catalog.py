"""Official club news pages and per-category limits."""

from app.institutions.catalog import Institution


CLUBS = {
    "fenerbahce": Institution("Fenerbahçe", 5, ("https://www.fenerbahce.org/haberler",)),
    "besiktas": Institution("Beşiktaş", 5, ("https://bjk.com.tr/tr/haber_listesi/100/0",)),
    "trabzonspor": Institution("Trabzonspor", 5, ("https://www.trabzonspor.org.tr/tr/haberler",)),
    "istanbulbasaksehir": Institution("İstanbul Başakşehir", 5, ("https://ibfk.com.tr/haberler",)),
    "samsunspor": Institution("Samsunspor", 5, ("https://www.samsunspor.org.tr/kategori/haberler/",)),
    "konyaspor": Institution("Konyaspor", 5, ("https://www.konyaspor.org.tr/haberler",)),
    "goztepespor": Institution("Göztepe", 3, (
        "https://www.goztepe.org.tr/Haberler/genel",
        "https://www.goztepe.org.tr/Haberler/futbol",
    )),
    "antalyaspor": Institution("Antalyaspor", 5, ("https://www.antalyaspor.com.tr/tr/futbol-haberleri",)),
    "eyupspor": Institution("Eyüpspor", 5, ("https://www.eyupspor.org.tr/haberler",)),
    "galatasaray": Institution("Galatasaray", 2, (
        "https://www.galatasaray.org/haberler/futbol/43",
        "https://www.galatasaray.org/haberler/futbol-takimi/76",
        "https://www.galatasaray.org/haberler/futbol-akademisi/82",
        "https://www.galatasaray.org/haberler/kulup/162",
        "https://www.galatasaray.org/haberler/gs-sportif-a-s/164",
    )),
    "alanyaspor": Institution("Alanyaspor", 5, ("https://www.alanyaspor.org.tr/haberler",)),
    "caykurrizespor": Institution("Çaykur Rizespor", 5, ("https://www.caykurrizespor.org.tr/haberler",)),
    "gaziantepfutbolkulubu": Institution("Gaziantep Futbol Kulübü", 5, ("https://www.gaziantepfk.org/haberler",)),
    "sivasspor": Institution("Sivasspor", 5, ("https://sivasspor.org.tr/haberler",)),
    "kocaelispor": Institution("Kocaelispor", 5, ("https://kocaelispor.com.tr/haberler",)),
    "genclerbirligi": Institution("Gençlerbirliği", 5, ("https://genclerbirligi.org.tr/haberler",)),
    "amed": Institution("Amedspor", 5, ("https://www.amedspor.com.tr/news",)),
}
