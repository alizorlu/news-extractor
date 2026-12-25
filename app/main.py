"""HTTP API: fetch once, extract in a bounded worker process, return diagnostics."""

import logging
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from importlib.metadata import version
from time import perf_counter

import anyio
from anyio import to_process
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader

from app import __version__
from app.automotive import router as automotive_router
from app.banks import bank_router
from app.campaigns import router as campaign_router
from app.chambers import router as chamber_router
from app.clubs import router as club_router
from app.config import Settings
from app.defense import router as defense_router
from app.energy import router as energy_router
from app.fetcher import FetchError, fetch_announcement_image, fetch_html
from app.foundations import router as foundation_router
from app.holdings import router as holding_router
from app.institutions import news_endpoint, router as institution_router
from app.kap import KapFeed, kap_news
from app.kap_detail import kap_detail
from app.models import CategoryDirectory, ErrorResponse, ExtractRequest, ExtractResponse
from app.municipalities import MunicipalityReader, router as municipality_router
from app.parties import router as party_router
from app.runner import extraction_job
from app.unions import alias_router as union_alias_router, router as union_router

logger = logging.getLogger("news_extractor")
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def _error(code: str, message: str, **extra: object) -> dict:
    return {"code": code, "message": message, **extra}


async def authenticate(request: Request, supplied: str | None = Depends(api_key_header)) -> None:
    expected = request.app.state.settings.api_key
    if expected and (not supplied or not secrets.compare_digest(supplied.encode(), expected.encode())):
        raise HTTPException(401, detail=_error("unauthorized", "A valid X-API-Key is required."))


async def parse_in_worker(html: str, url: str, language: str | None, request: Request) -> dict:
    settings = request.app.state.settings
    with anyio.fail_after(settings.extraction_timeout_seconds):
        args = (html, url, language, settings.min_text_chars, settings.min_word_count)
        options = {"cancellable": True, "limiter": request.app.state.parser_limiter}
        outcome = await to_process.run_sync(extraction_job, *args, **options)
        if not outcome["ok"] and outcome.get("image"):
            image = await fetch_announcement_image(
                url, outcome["image"], max_bytes=settings.max_html_bytes,
                user_agent=settings.user_agent, timeout_seconds=settings.fetch_timeout_seconds,
            )
            return await to_process.run_sync(extraction_job, *args, image, **options)
        return outcome


def create_app(settings: Settings | None = None) -> FastAPI:
    configured = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = configured
        app.state.kap = KapFeed(configured)
        app.state.feed_cache = {}
        app.state.feed_locks = {}
        app.state.request_limiter = anyio.CapacityLimiter(configured.max_concurrent_requests)
        app.state.parser_limiter = anyio.CapacityLimiter(configured.max_parser_workers)
        yield

    app = FastAPI(
        title="Brand724 News Extractor",
        version=__version__,
        description=(
            "News URL → metadata and article text. Newspaper4k runs first. A matching site template "
            "and then Trafilatura can retry on the same HTML if extraction fails. "
            "Length checks are heuristics, not a guarantee of article completeness."
        ),
        lifespan=lifespan,
    )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        if request.url.path.startswith("/news/kap/"):
            return JSONResponse(status_code=422, content={"detail": _error(
                "invalid_request", "Provide a disclosureIndex between 1 and 999999999."
            )})
        if request.url.path == "/news/kap":
            return JSONResponse(status_code=422, content={"detail": _error(
                "invalid_request", "Check symbol, dates (YYYY-MM-DD), limit (1-200) and afterId (>=0)."
            )})
        # Do not echo submitted URLs, credentials or oversized input back in errors.
        return JSONResponse(
            status_code=422,
            content={"detail": _error("invalid_request", "Provide a valid public URL and a two-letter language code or null.")},
        )

    corporate_routers = (
        holding_router, bank_router, club_router, institution_router, party_router, defense_router, municipality_router,
        energy_router, automotive_router, chamber_router, union_router, foundation_router,
    )
    for router in corporate_routers:
        app.include_router(router, dependencies=[Depends(authenticate)])
    app.include_router(union_alias_router, dependencies=[Depends(authenticate)], include_in_schema=False)
    for slug in ("adanabb", "sanliurfabb"):
        app.add_api_route(f"/belediyler/{slug}", news_endpoint(slug, MunicipalityReader), methods=["GET"],
                          dependencies=[Depends(authenticate)], include_in_schema=False,
                          response_model=MunicipalityReader.response_model)
    app.include_router(campaign_router, dependencies=[Depends(authenticate)])

    @app.get("/nabza-kurumsal", tags=["Nabza Kurumsal"], summary="Kurumsal haber kategorileri",
             dependencies=[Depends(authenticate)])
    @app.get("/nabza-kurumsal/", include_in_schema=False, dependencies=[Depends(authenticate)])
    async def corporate_directory() -> CategoryDirectory:
        items = [router.prefix for router in corporate_routers]
        return CategoryDirectory(count=len(items), items=items)

    app.add_api_route("/news/kap", kap_news, methods=["GET"], tags=["News"],
                      dependencies=[Depends(authenticate)])

    app.add_api_route(
        "/news/kap/{disclosureIndex}", kap_detail, methods=["GET"], tags=["News"],
        summary="KAP bildirim detayı", dependencies=[Depends(authenticate)],
        responses={status: {"model": ErrorResponse} for status in (400, 401, 404, 413, 415, 422, 502, 503, 504)},
    )

    @app.get("/health", tags=["System"])
    async def health():
        return {
            "status": "ok", "version": __version__,
            "extractors": {name: version(name) for name in ("newspaper4k", "trafilatura")},
        }

    @app.post(
        "/news/extract", response_model=ExtractResponse, tags=["News"],
        dependencies=[Depends(authenticate)],
        responses={status: {"model": ErrorResponse} for status in (400, 401, 413, 415, 422, 500, 502, 503, 504)},
    )
    async def extract_news(body: ExtractRequest, request: Request):
        started = perf_counter()
        limiter = request.app.state.request_limiter
        try:
            limiter.acquire_nowait()
        except anyio.WouldBlock as exc:
            raise HTTPException(
                503, detail=_error("busy", "All extraction slots are busy; retry shortly."),
                headers={"Retry-After": "2"},
            ) from exc
        try:
            target = str(body.url)
            if len(target) > 4096:
                raise HTTPException(400, detail=_error("invalid_url", "URL is too long."))
            downloaded = await fetch_html(
                target,
                timeout_seconds=configured.fetch_timeout_seconds,
                max_bytes=configured.max_html_bytes,
                max_redirects=configured.max_redirects,
                user_agent=configured.user_agent,
            )
            fetched_at = datetime.now(timezone.utc).isoformat()
            outcome = await parse_in_worker(downloaded.html, downloaded.url, body.language, request)
            if not outcome["ok"]:
                raise HTTPException(422, detail=_error(
                    "extraction_failed", outcome["message"], attempts=outcome["attempts"],
                ))
            return {
                **outcome["data"], "success": True,
                "url": target, "resolvedUrl": downloaded.url,
                "fetchedAt": fetched_at,
                "durationMs": round((perf_counter() - started) * 1000),
            }
        except FetchError as exc:
            extra = {"upstreamStatus": exc.upstream_status} if exc.upstream_status is not None else {}
            raise HTTPException(exc.status_code, detail=_error(exc.code, exc.message, **extra)) from exc
        except TimeoutError as exc:
            raise HTTPException(504, detail=_error(
                "extraction_timeout", "The parsing time limit was reached; the worker was cancelled.",
            )) from exc
        except HTTPException:
            raise
        except Exception as exc:
            logger.error("Extraction job failed (%s)", type(exc).__name__)
            raise HTTPException(500, detail=_error("internal_error", "The extraction job could not be completed.")) from exc
        finally:
            limiter.release()

    return app


app = create_app()
