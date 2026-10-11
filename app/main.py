import logging
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import full_origin_regex, settings

logging.getLogger("app").setLevel(logging.INFO)  # uso de tokens e cortes de contexto
if not logging.getLogger().handlers:
    logging.basicConfig(format="%(levelname)s:%(name)s:%(message)s")

app = FastAPI(title=settings.app_name, version=settings.version, debug=settings.debug)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_extra_origins,
    allow_origin_regex=full_origin_regex(),  # localhost, rede privada e tailnet configurada; nunca "*"
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
    expose_headers=["X-Transcript", "X-Response"],  # /voice/chat devolve os textos nesses cabeçalhos
)
app.include_router(router)

STATIC = Path(__file__).parent / "static"
INDEX_HTML = STATIC / "index.html"
PWA_ICONS = {"icon-192.png", "icon-512.png", "icon-maskable-512.png", "apple-touch-icon.png"}


@app.get("/", include_in_schema=False)
@app.get("/ui", include_in_schema=False)
async def ui() -> FileResponse:
    """Painel web (um único HTML, sem dependências externas) para tablet/celular na rede local."""
    return FileResponse(INDEX_HTML, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"})


@app.get("/manifest.webmanifest", include_in_schema=False)
async def manifest() -> FileResponse:
    return FileResponse(STATIC / "pwa" / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js", include_in_schema=False)
async def service_worker() -> FileResponse:
    """Na raiz para que o escopo do service worker cubra o painel inteiro; sem cache para atualizar logo."""
    return FileResponse(STATIC / "pwa" / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/pwa/{name}", include_in_schema=False)
async def pwa_icon(name: str) -> FileResponse:
    if name not in PWA_ICONS:  # lista fixa: nada de caminho vindo do cliente
        raise HTTPException(status_code=404)
    return FileResponse(STATIC / "pwa" / name, media_type="image/png")


if __name__ == "__main__":
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=settings.debug)
