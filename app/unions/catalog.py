"""Labor unions and confederations."""

from app.institutions.catalog import Institution


UNIONS = {
    "turkis": Institution("TÜRK-İŞ", 2, ("https://www.turkis.org.tr/category/arsiv/",)),
    "hakis": Institution("HAK-İŞ", 2, ("https://hakis.org.tr/haberler.php?action=haberler",)),
    "memursen": Institution("Memur-Sen", 2, ("https://memursen.org.tr/api/haberler.php?lang=1&limit=0",)),
    "disk": Institution("DİSK", 2, ("https://disk.org.tr/category/haberler/",)),
    "kamusen": Institution("Türkiye Kamu-Sen", 2, ("https://www.kamusen.org.tr/kategori/turkiye-kamu-sen",)),
    "kesk": Institution("KESK", 2, (
        "https://kesk.org.tr/category/manset", "https://kesk.org.tr/category/basin-aciklamalari-42",
    )),
    "birlesikkamuis": Institution("Birleşik Kamu-İş", 2, ("https://www.birlesikkamuis.org.tr/duyurular",)),
    "tisk": Institution("TİSK", 2, ("https://www.tisk.org.tr/basin-bultenleri", "https://www.tisk.org.tr/duyurular")),
    "tummetal": Institution("Türk Metal", 2, ("https://www.turkmetal.org.tr/haberler",)),
    "egitimbirsen": Institution("Eğitim-Bir-Sen", 2, ("https://www.ebs.org.tr/haber",)),
    "turkegitimsen": Institution("Türk Eğitim-Sen", 2, (
        "https://www.turkegitimsen.org.tr/duyurular", "https://www.turkegitimsen.org.tr/haberler",
    )),
    "egitimsen": Institution("Eğitim Sen", 2, (
        "https://www.egitimsen.org.tr/basin-aciklamalari", "https://www.egitimsen.org.tr/haberler",
    )),
    "egitimis": Institution("Eğitim-İş", 2, ("https://www.egitimis.org.tr/sendika-haberleri",)),
    "sagliksen": Institution("Sağlık-Sen", 2, ("https://www.sagliksen.org.tr/haberler",)),
}
