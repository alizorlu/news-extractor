"""Official energy sector news and announcements."""

from app.institutions.catalog import Institution


ENERGY = {
    "botas": Institution("BOTAŞ", 2, ("https://www.botas.gov.tr/Kategori/guncel-haberler/1",)),
    "tpao": Institution("TPAO", 2, ("https://www.tpao.gov.tr/haberler",)),
    "enerjisa": Institution("Enerjisa", 2, (
        "https://www.enerjisa.com.tr/enerjisa-hakkinda/medya-merkezi/haberler-ve-duyurular",
    )),
    "euas": Institution("EÜAŞ", 2, ("https://www.euas.gov.tr/haberler", "https://www.euas.gov.tr/duyurular")),
    "teias": Institution("TEİAŞ", 2, ("https://www.teias.gov.tr/haberler", "https://www.teias.gov.tr/duyurular")),
    "tedas": Institution("TEDAŞ", 2, (
        "https://www.tedas.gov.tr/tr/1/Haberler/AllNews",
        "https://www.tedas.gov.tr/tr/1/Duyurular/AllAnnouncement",
    )),
    "epias": Institution("EPİAŞ", 2, ("https://www.epias.com.tr/kurumsal/",)),
    "tupras": Institution("Tüpraş", 2, ("https://www.tupras.com.tr/tr/tuprastan-haberler",)),
    "petrolofisi": Institution("Petrol Ofisi", 2, ("https://www.petrolofisi.com.tr/kurumsal/haberler-ve-duyurular",)),
    "opet": Institution("OPET", 2, ("https://www.opet.com.tr/basin-bultenleri",)),
    "socar": Institution("SOCAR Türkiye", 2, ("https://www.socar.com.tr/basin-bultenleri",)),
    "aksa": Institution("Aksa Enerji", 2, ("https://www.aksaenerji.com.tr/medya-merkezi/bultenler",)),
    "zorlu": Institution("Zorlu Enerji", 2, ("https://www.zorluenerji.com.tr/basin-bultenleri",)),
    "aydem": Institution("Aydem Enerji", 2, ("https://www.aydemenerji.com.tr/bizden-haberler/",)),
    "aksadogalgaz": Institution("Aksa Doğalgaz", 2, ("https://www.aksadogalgaz.com.tr/tr/kurumsal/basinda-biz",)),
    "igdas": Institution("İGDAŞ", 2, (
        "https://igdas.istanbul/kurumsal/haberler-duyurular/duyurular",
        "https://igdas.istanbul/kurumsal/haberler-duyurular/haberler",
    )),
    "tenmak": Institution("TENMAK", 2, ("https://www.tenmak.gov.tr/haberler", "https://www.tenmak.gov.tr/duyurular")),
}
