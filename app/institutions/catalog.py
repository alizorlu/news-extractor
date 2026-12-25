"""Public institution feeds. Limits apply per source, then to the merged feed."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Institution:
    name: str
    per_source: int | tuple[int, ...]
    sources: tuple[str, ...]
    total: int | None = None

    @property
    def source_limits(self) -> tuple[int, ...]:
        if isinstance(self.per_source, int):
            return (self.per_source,) * len(self.sources)
        return self.per_source

    @property
    def limit(self) -> int:
        return self.total or sum(self.source_limits)


CATALOG = {
    "iletisimbaskanligi": Institution("İletişim Başkanlığı", 5, ("https://www.iletisim.gov.tr/turkce/haberler",)),
    "cumhurbaskanligi": Institution("Cumhurbaşkanlığı", 5, ("https://www.tccb.gov.tr/haberler/",)),
    "tbmm": Institution("Türkiye Büyük Millet Meclisi", 2, (
        "https://www.tbmm.gov.tr/meclis-haber/milletvekili",
        "https://www.tbmm.gov.tr/meclis-haber/komisyon",
        "https://www.tbmm.gov.tr/meclis-haber/yasama",
        "https://www.tbmm.gov.tr/meclis-haber/meclis",
        "https://www.tbmm.gov.tr/meclis-haber/meclis-baskani",
    )),
    "afad": Institution("Afet ve Acil Durum Yönetimi Başkanlığı", 5, ("https://www.afad.gov.tr/haberler",)),
    "btk": Institution("Bilgi Teknolojileri ve İletişim Kurumu", 5, ("https://www.btk.gov.tr/haberler",)),
    "rekabet": Institution("Rekabet Kurumu", 5, ("https://www.rekabet.gov.tr/tr/Haberler",)),
    "epdk": Institution("Enerji Piyasası Düzenleme Kurumu", 5, (
        "https://www.epdk.gov.tr/Detay/Icerik/2-0-2/haberler",
    )),
    "rtuk": Institution("Radyo ve Televizyon Üst Kurulu", 3, (
        "https://www.rtuk.gov.tr/haberler-113",
        "https://www.rtuk.gov.tr/duyurular-118",
        "https://www.rtuk.gov.tr/basin-aciklamalari-4944",
    )),
    "kvkk": Institution("Kişisel Verileri Koruma Kurumu", 3, (
        "https://www.kvkk.gov.tr/veri-ihlali-bildirimi",
        "https://www.kvkk.gov.tr/Icerik/2015/Duyurular",
        "https://www.kvkk.gov.tr/Icerik/2020/Etkinlikler",
    )),
    "anasayasa": Institution("Anayasa Mahkemesi", 3, (
        "https://www.anayasa.gov.tr/tr/haberler/faaliyetler",
        "https://www.anayasa.gov.tr/tr/haberler/bireysel-basvuru-basin-duyurulari",
        "https://www.anayasa.gov.tr/tr/haberler/norm-denetimi-basin-duyurulari",
    )),
    "yargitay": Institution("Yargıtay", 4, (
        "https://www.yargitay.gov.tr/category/21/haberler",
        "https://www.yargitay.gov.tr/category/28/duyurular",
    )),
    "danistay": Institution("Danıştay", 3, (
        "https://www.danistay.gov.tr/haber-arsiv",
        "https://www.danistay.gov.tr/guncel-karar-arsiv",
        "https://www.danistay.gov.tr/duyuru-arsiv",
    )),
    "sayistay": Institution("Sayıştay", 3, ("https://www.sayistay.gov.tr/Duyuru",)),
    "yok": Institution("Yükseköğretim Kurulu", 3, (
        "https://www.yok.gov.tr/tr/news",
        "https://www.yok.gov.tr/tr/announcements",
    )),
    "osym": Institution("Ölçme, Seçme ve Yerleştirme Merkezi", 3, (
        "https://www.osym.gov.tr/Haberler/Index",
        "https://www.osym.gov.tr/BasinDuyuru/Index",
    ), total=3),
    "tubitak": Institution("TÜBİTAK", 3, (
        "https://tubitak.gov.tr/tr/haberler",
        "https://tubitak.gov.tr/tr/duyuru",
    )),
    "who": Institution("Dünya Sağlık Örgütü", 5, ("https://www.who.int/news",)),
}
