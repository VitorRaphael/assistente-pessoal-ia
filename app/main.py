import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import full_origin_regex, settings
from app.core.security import extract_token, token_required, token_valid

logging.getLogger("app").setLevel(logging.INFO)  # uso de tokens e cortes de contexto
if not logging.getLogger().handlers:
    logging.basicConfig(format="%(levelname)s:%(name)s:%(message)s")

@asynccontextmanager
async def lifespan(_: FastAPI):
    """Tarefas de fundo do Jarvis: o modo sono confere o relógio a cada 30 s (entra/sai do modo noite, encerra às 05:00);
    a vigia do tablet confere o adb a cada 5 min e avisa no notebook se cair."""
    from app.services.skills.sleep import sleep
    from app.services.skills.presence import tablet_watch
    tasks = [asyncio.create_task(sleep.run_forever()), asyncio.create_task(tablet_watch.run_forever())]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(title=settings.app_name, version=settings.version, debug=settings.debug, lifespan=lifespan)
app.include_router(router)

# Só o painel (HTML/PWA) e o /health são públicos; o resto da API exige o token quando JARVIS_API_TOKEN está definido.
# (O WebSocket confere o token na própria rota: este middleware não vê conexões WebSocket.)
PUBLIC_PATHS = {"/", "/ui", "/tablet", "/painel", "/health", "/manifest.webmanifest", "/tablet.webmanifest", "/sw.js",
                "/auth/pair", "/auth/token"}  # as duas últimas se protegem sozinhas (código de uso único / segredo do aparelho)


@app.middleware("http")
async def require_token(request: Request, call_next):
    path = request.url.path
    if token_required() and request.method != "OPTIONS" and path not in PUBLIC_PATHS and not path.startswith("/pwa/"):
        if not token_valid(extract_token(request.headers)):
            return JSONResponse({"detail": "Token ausente ou inválido"}, status_code=401, headers={"WWW-Authenticate": "Bearer"})
    return await call_next(request)

# CORS por ÚLTIMO = camada mais externa: assim até a resposta 401 do token leva os cabeçalhos CORS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_extra_origins,
    allow_origin_regex=full_origin_regex(),  # localhost, rede privada e tailnet configurada; nunca "*"
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "Authorization", "X-Jarvis-Token"],
    expose_headers=["X-Transcript", "X-Response"],  # /voice/chat devolve os textos nesses cabeçalhos
)


STATIC = Path(__file__).parent / "static"
INDEX_HTML = STATIC / "index.html"
PWA_ICONS = {"icon-192.png", "icon-512.png", "icon-maskable-512.png", "apple-touch-icon.png"}


@app.get("/", include_in_schema=False)
@app.get("/ui", include_in_schema=False)
async def ui() -> FileResponse:
    """Painel web (um único HTML, sem dependências externas) para tablet/celular na rede local."""
    return FileResponse(INDEX_HTML, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"})


@app.get("/painel", include_in_schema=False)
async def painel_ui() -> FileResponse:
    """Painel de delegações: ao vivo + histórico (a página é pública; os dados exigem o token)."""
    return FileResponse(STATIC / "painel.html", media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"})


@app.get("/tablet", include_in_schema=False)
async def tablet_ui() -> FileResponse:
    """Interface do tablet fixo na mesa: rede neural animada em tela cheia, voz por toque."""
    return FileResponse(STATIC / "tablet.html", media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"})


@app.get("/tablet.webmanifest", include_in_schema=False)
async def tablet_manifest() -> FileResponse:
    return FileResponse(STATIC / "pwa" / "tablet.webmanifest", media_type="application/manifest+json")


@app.get("/manifest.webmanifest", include_in_schema=False)
async def manifest() -> FileResponse:
    return FileResponse(STATIC / "pwa" / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js", include_in_schema=False)
async def service_worker() -> FileResponse:
    """Na raiz para que o escopo do service worker cubra o painel inteiro; sem cache para atualizar logo."""
    return FileResponse(STATIC / "pwa" / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/pwa/auth.js", include_in_schema=False)
async def pwa_auth_js() -> FileResponse:
    """Script de acesso por aparelho (pareamento e renovação do token), carregado por todas as páginas. Público: é só código."""
    return FileResponse(STATIC / "pwa" / "auth.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/pwa/passkey.js", include_in_schema=False)
async def pwa_passkey_js() -> FileResponse:
    """Digital (WebAuthn) no navegador. Público: é só código; as rotas /passkey/* exigem aparelho pareado."""
    return FileResponse(STATIC / "pwa" / "passkey.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/pwa/{name}", include_in_schema=False)
async def pwa_icon(name: str) -> FileResponse:
    if name not in PWA_ICONS:  # lista fixa: nada de caminho vindo do cliente
        raise HTTPException(status_code=404)
    return FileResponse(STATIC / "pwa" / name, media_type="image/png")


if __name__ == "__main__":
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=settings.debug)
