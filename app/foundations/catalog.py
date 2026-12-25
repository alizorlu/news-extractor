"""Official foundation news and announcement archives."""

from app.institutions.catalog import Institution


FOUNDATIONS = {
    "tev": Institution("Türk Eğitim Vakfı", 2, (
        "https://www.tev.org.tr/kurumsal-duyurular/tr/13/duyurular",
        "https://www.tev.org.tr/kurumsal-haberler/tr/11/haberler",
    )),
    "losev": Institution("LÖSEV", 2, ("https://www.losev.org.tr/duyurular",)),
    "tegv": Institution("Türkiye Eğitim Gönüllüleri Vakfı", 2, ("https://tegv.org/haberler",)),
    "tema": Institution("TEMA Vakfı", 2, (
        "https://www.tema.org.tr/basin-odasi/basin-bultenleri",
        "https://www.tema.org.tr/basin-odasi/bizden-haberler",
    )),
    "sabancivakfi": Institution("Sabancı Vakfı", 2, ("https://www.sabancivakfi.org/basin-bultenleri",)),
    "koc": Institution("Vehbi Koç Vakfı", 2, ("https://www.vkv.org.tr/haberler.aspx?hl=tr",)),
    "mehmetcik": Institution("TSK Mehmetçik Vakfı", 2, ("https://www.mehmetcik.org.tr/vakiftan-guncel-haberler",)),
    "tdv": Institution("Türkiye Diyanet Vakfı", 2, ("https://tdv.org/tr-TR/kategori/haberler/",)),
    "ihh": Institution("İHH İnsani Yardım Vakfı", 2, ("https://ihh.org.tr/haber",)),
    "iksv": Institution("İKSV İstanbul Film Festivali", 2, ("https://film.iksv.org/tr/arsiv/haberler",)),
}
