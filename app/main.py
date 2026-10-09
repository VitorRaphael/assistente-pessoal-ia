import logging
from pathlib import Path

import uvicorn
from fastapi import FastAPI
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

INDEX_HTML = Path(__file__).parent / "static" / "index.html"


@app.get("/", include_in_schema=False)
@app.get("/ui", include_in_schema=False)
async def ui() -> FileResponse:
    """Painel web (um único HTML, sem dependências externas) para tablet/celular na rede local."""
    return FileResponse(INDEX_HTML, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"})


if __name__ == "__main__":
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=settings.debug)
