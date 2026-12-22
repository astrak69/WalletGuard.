"""Point d'entrée de l'API WalletGuard.

Lancement :  .venv\\Scripts\\python -m uvicorn app.main:app --port 8000
Interface :  http://localhost:8000        Documentation interactive : http://localhost:8000/docs
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.routers import admin, auth, cases, wallet
from app.services.operations import anomaly_model, init_counters
from app.sync.neo4j_sync import start_in_background

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
logging.getLogger("neo4j.notifications").setLevel(logging.WARNING)   # « index déjà existant », etc.
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_counters()
    anomaly_model()  # chargement du modèle Isolation Forest une seule fois
    stop = start_in_background() if os.getenv("DISABLE_SYNC") != "1" else None
    yield
    if stop:
        stop.set()


app = FastAPI(
    title="WalletGuard — Détection de fraude",
    description="Portefeuille mobile avec score de fraude en temps réel (MongoDB + Neo4j).",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if not request.url.path.startswith(("/docs", "/redoc", "/openapi")):
        # Aucun script en ligne ni ressource externe : limite fortement l'impact d'une injection XSS.
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


for module in (auth, wallet, cases, admin):
    app.include_router(module.router)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")
