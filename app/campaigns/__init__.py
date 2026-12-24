"""Campaign directory with separate bank and shopping groups."""

from fastapi import APIRouter

from app.banks.campaigns import CampaignReader
from app.institutions import directory_items, news_router
from app.models import InstitutionDirectory
from .shopping import ShoppingReader


GROUPS = {"/kampanya/bankalar": CampaignReader, "/kampanya/alisveris": ShoppingReader}
router = APIRouter()


@router.get("/kampanya", tags=["Kampanyalar"], summary="Tüm kampanya kaynakları")
async def campaign_directory() -> InstitutionDirectory:
    items = [item for prefix, reader in GROUPS.items() for item in directory_items(prefix, reader.catalog)]
    return InstitutionDirectory(count=len(items), items=items)


router.add_api_route("/kampanya/", campaign_directory, methods=["GET"], include_in_schema=False)
for prefix, reader in GROUPS.items():
    router.include_router(news_router(prefix, "Kampanyalar", reader))
