"""Official defense industry newsrooms."""

from app.institutions.catalog import Institution


DEFENSE = {
    "havelsan": Institution("HAVELSAN", 2, ("https://www.havelsan.com/tr/haberler",)),
    "stm": Institution("STM", 2, ("https://www.stm.com.tr/tr/haberler",)),
    "mke": Institution("MKE", 2, ("https://www.mke.gov.tr/Haberler",)),
    "asfat": Institution("ASFAT", 2, ("https://asfat.com.tr/haberler",)),
    "fnss": Institution("FNSS", 2, ("https://www.fnss.com.tr/tr/medya/haberler",)),
    "otokar": Institution("Otokar", 2, ("https://www.otokar.com.tr/haberler/guncel-haberler",)),
    "bmc": Institution("BMC", 2, ("https://www.bmc.com.tr/kurumsal/haberler",)),
    "nurol": Institution("Nurol Makina", 2, ("https://www.nurolmakina.com.tr/tr/haberler",)),
    "tei": Institution("TEI", 2, ("https://www.tei.com.tr/medya/basin-bultenleri",)),
    "alp": Institution("Alp Havacılık", 2, ("https://www.alp.com.tr/Haberler/",)),
    "tubitaksage": Institution("TÜBİTAK SAGE", 2, ("https://www.sage.tubitak.gov.tr/gundem/haberler/",)),
    "sarsilmaz": Institution("Sarsılmaz", 2, ("https://www.sarsilmaz.com/tr/haberler",)),
    "tisarms": Institution("TİSAŞ", 2, ("https://tisasarms.com/haberler",)),
    "aspilsan": Institution("ASPİLSAN Enerji", 2, ("https://www.aspilsan.com/medya-merkezi/haberler/",)),
    "baykar": Institution("Baykar", 2, ("https://baykartech.com/tr/haberler",)),
}
