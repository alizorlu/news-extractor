"""Official holding company news and press releases."""

from app.institutions.catalog import Institution


HOLDINGS = {
    "anadolugrubu": Institution("Anadolu Grubu", 3, ("https://www.anadolugroup.com/medya-merkezi/anadoludan-haberler",)),
    "sabancı": Institution("Sabancı Holding", 3, ("https://www.sabanci.com/tr/medya/basin-liste/basin-bultenleri/53/0/0",)),
    "koc": Institution("Koç Holding", 3, ("https://www.koc.com.tr/medya-merkezi/haberler",)),
    "yıldız": Institution("Yıldız Holding", 3, ("https://yildizholding.com.tr/medya-merkezi/basin-bultenleri/",)),
    "borusan": Institution("Borusan", 3, ("https://www.borusan.com/haberler",)),
    "enka": Institution("ENKA", 3, ("https://www.enka.com/tr/hakkimizda/enka-haberler/",)),
    "kibar": Institution("Kibar Holding", 3, ("https://www.kibar.com/tr-tr/medya-merkezi/basin-bultenleri",)),
    "oyak": Institution("OYAK", 3, (
        "https://www.oyak.com.tr/cms/api/haberler?p=1&s=17&cat=oyak-tan-haberler&l=tr",
        "https://www.oyak.com.tr/cms/api/haberler?p=1&s=17&cat=sirketlerden-haberler&l=tr",
    ), total=3),
    "tekfen": Institution("Tekfen Holding", 3, ("https://www.tekfen.com.tr/haberler",)),
    "alarko": Institution("Alarko Holding", 3, ("https://www.alarko.com.tr/basin/alarkodan-haberler/",)),
    "dogan": Institution("Doğan Holding", 3, ("https://www.doganholding.com.tr/haberler-ve-bultenler/haberler-ve-bultenler/",)),
    "calik": Institution("Çalık Holding", 3, ("https://calik.com/haberler",)),
    "ronesans": Institution("Rönesans Holding", 3, ("https://ronesans.com/haberler",)),
    "sanko": Institution("SANKO Holding", 3, ("https://sanko.com.tr/medya-merkezi/",)),
    "yasar": Institution("Yaşar Holding", 3, ("https://www.yasar.com.tr/tr/medya/liste/Basin-Bultenleri/43/0/0",)),
}
