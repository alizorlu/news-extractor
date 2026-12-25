"""Official metropolitan municipality news and announcement sources."""

from app.institutions.catalog import Institution


IBB_FEED = (
    "https://webapi.ibb.istanbul/api/icerikler?populate=*&filters[icerik_turu][slug][$eq]={}"
    "&sort=publishedAt:desc&pagination[page]=1&pagination[pageSize]=10&locale=tr"
)

MUNICIPALITIES = {
    "istanbulbb": Institution("İstanbul Büyükşehir Belediyesi", 3, (
        IBB_FEED.format("haberler"), IBB_FEED.format("duyurular"),
    )),
    "ankarabb": Institution("Ankara Büyükşehir Belediyesi", 2, (
        "https://www.ankara.bel.tr/haberler", "https://www.ankara.bel.tr/duyurular",
    )),
    "izmirbb": Institution("İzmir Büyükşehir Belediyesi", 2, ("https://www.izmir.bel.tr/tr/HaberArsivi/157",)),
    "bursabb": Institution("Bursa Büyükşehir Belediyesi", 2, (
        "https://www.bursa.bel.tr/haber", "https://www.bursa.bel.tr/duyuru",
    )),
    "konyabb": Institution("Konya Büyükşehir Belediyesi", 2, ("https://www.konya.bel.tr/haber",)),
    "adanabb": Institution("Adana Büyükşehir Belediyesi", 2, ("https://www.adana.bel.tr/tr/haberler",)),
    "sanliurfabb": Institution("Şanlıurfa Büyükşehir Belediyesi", 2, (
        "https://www.sanliurfa.bel.tr/kategori/21/0/haberler",
    )),
    "gaziantepbb": Institution("Gaziantep Büyükşehir Belediyesi", 2, (
        "https://gaziantep.bel.tr/tr/haberler", "https://gaziantep.bel.tr/tr/basin/duyurular",
    )),
    "kocaelibb": Institution("Kocaeli Büyükşehir Belediyesi", 2, (
        "https://www.kocaeli.bel.tr/haberler/", "https://www.kocaeli.bel.tr/duyurular/",
    )),
}
