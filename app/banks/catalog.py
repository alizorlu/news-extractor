"""Public bank announcements and campaign lists."""

from app.institutions.catalog import Institution


BANKS = {
    "ziraat": Institution("Ziraat Bankası", 2, (
        "https://www.ziraatbank.com.tr/tr/bankamiz/basin-odasi/basin-bultenleri",
        "https://www.ziraatbank.com.tr/tr/bankamiz/ziraatten-duyurular/duyurular",
    )),
    "halkbank": Institution("Halkbank", 3, (
        "https://www.halkbank.com.tr/tr/bankamiz/bizi-taniyin/haberler-ve-duyurular",
    )),
}

CAMPAIGNS = {
    "vakifbank": Institution("VakıfBank", 3, tuple(
        "https://www.vakifbank.com.tr/plugins/GetCampaigns?langId=bf2689d9-071e-4a20-9450-b1dbdd39778f"
        f"&language=tr&tab={tab}-kampanyalar&pageIndex=1&pageSize=6"
        for tab in ("ticari", "bireysel")
    ), total=3),
    "ziraatdinamik": Institution("Ziraat Dinamik", 2, ("https://www.ziraatdinamik.com.tr/tr/kendim-icin/kampanyalar",)),
    "ziraat": Institution("Ziraat Bankası", 2, ("https://www.ziraatbank.com.tr/tr/super-platform",)),
    "ziraatkatilim": Institution("Ziraat Katılım", 3, ("https://www.ziraatkatilim.com.tr/kart-kampanyalari",)),
    "vakifkatilim": Institution("Vakıf Katılım", 3, ("https://www.vakifkatilim.com.tr/tr/kendim-icin/kampanyalar",)),
    "emlakkatilim": Institution("Emlak Katılım", 3, ("https://www.emlakkatilim.com.tr/tr/bireysel/kampanyalar",)),
    "alternatifbank": Institution("Alternatif Bank", 3, (
        "https://www.alternatifbank.com.tr/api/PageServices/kampanyalar?lang=tr",
    )),
}

ALTERNATIF_QUERY = {"page": 1, "pageSize": 200, "status": True, "type": "", "sector": ""}
