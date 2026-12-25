"""Official automotive newsrooms and press kits."""

from app.institutions.catalog import Institution


AUTOMOTIVE = {
    "fordotosan": Institution("Ford Otosan", 2, ("https://www.fordotosan.com.tr/tr/medya/basin-kitleri",)),
    "tofas": Institution("Tofaş", 2, ("https://www.tofas.com.tr/basin-odasi",)),
    "oyak-renault": Institution("Oyak Renault", 2, ("https://www.oyak-renault.com/basin-odasi#bultenler",)),
    "hyundai": Institution("Hyundai", 2, ("https://www.hyundai.com/tr/tr/hyundai-hakkinda/haber-merkezi.html",)),
    "anadoluisuzu": Institution("Anadolu Isuzu", 2, ("https://anadoluisuzu.com.tr/haberler",)),
    "karsan": Institution("Karsan", 2, ("https://www.karsan.com/tr/basin-odasi/guncel-haberler",)),
    "dogusoto": Institution("Doğuş Oto", 2, ("https://www.dogusoto.com.tr/haberler",)),
}
