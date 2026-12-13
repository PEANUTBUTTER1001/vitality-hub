import asyncio
import logging
import os
from contextlib import asynccontextmanager

import httpx
import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .catalog import REGIONS, init, refresh
from .search import Request, available, search

logger = logging.getLogger("uvicorn.error")
DAY = 86400


async def scheduler(delay=0):
    """delay초 후 첫 갱신, 이후 직전 수집 종료 24시간 후 반복."""
    while True:
        await asyncio.sleep(delay)
        delay = DAY
        try:
            await asyncio.to_thread(refresh)
            logger.info("공공데이터 갱신 완료")
        except (
            httpx.HTTPError,
            psycopg.Error,
            KeyError,
            TypeError,
            ValueError,
            AttributeError,
            IndexError,
        ) as exc:
            logger.warning("갱신 실패, 기존 자료 유지 (%s)", type(exc).__name__)
        except Exception:
            # 예상하지 못한 오류도 다음 주기 갱신은 유지
            logger.exception("갱신 중 예상하지 못한 오류, 기존 자료 유지")


@asynccontextmanager
async def lifespan(app):
    fetched = await asyncio.to_thread(init)
    job = None
    if os.getenv("DATA_GO_KR_KEY"):
        # 시작 시 API로 막 적재했다면 즉시 재수집하지 않음
        job = asyncio.create_task(scheduler(DAY if fetched else 0))
    try:
        yield
    finally:
        if job:
            job.cancel()


app = FastAPI(title="활력통", lifespan=lifespan)


@app.exception_handler(psycopg.Error)
async def unavailable(request, exc):
    return JSONResponse({"detail": "시설 데이터 조회 실패"}, status_code=503)


@app.get("/livez")
def live():
    return {"ok": True}


@app.get("/api/status")
@app.get("/readyz")
def status():
    with psycopg.connect(connect_timeout=3) as db:
        row = db.execute(
            "SELECT origin,updated,counts,(SELECT count(*) FROM venues) FROM refresh_state"
        ).fetchone()
    if not row or not row[3]:
        return JSONResponse({"detail": "데이터 준비 중"}, 503)
    return {
        "origin": row[0],
        "updated": row[1],
        "counts": row[2],
        "total": row[3],
        "regions": REGIONS,
        "providers": available(),
        "auto": bool(os.getenv("DATA_GO_KR_KEY")),
    }


@app.post("/api/search")
def find(req: Request):
    return search(req)


app.mount("/", StaticFiles(directory="web/dist", html=True, check_dir=False))
