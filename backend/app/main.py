from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import auth, migration, projects, reports, sse, system, uploads, verification
from app.config import settings
from app.database import init_db

logger = logging.getLogger("ec2rust")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title="EC2Rust API",
    version=settings.APP_VERSION,
    description=(
        "Hardware-Aware Embedded C → Rust Migration Platform combining C2Rust IR, "
        "CMSIS-SVD semantic register mapping, constrained LLM refactoring, "
        "compiler-in-the-loop repair, and QEMU bare-metal verification."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled backend exception: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal server error occurred."},
    )


@app.get("/api/health", tags=["system"])
def health_check():
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.APP_ENV,
    }


app.include_router(system.router)
app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(uploads.router)
app.include_router(migration.router)
app.include_router(sse.router)
app.include_router(verification.router)
app.include_router(reports.router)
