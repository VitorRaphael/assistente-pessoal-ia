import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.api.routes import router
from app.core.config import full_origin_regex, settings
from app.core.security import extract_token, token_required, token_valid

logging.getLogger("app").setLevel(logging.INFO)  # uso de tokens e cortes de contexto
if not logging.getLogger().handlers:
    logging.basicConfig(format="%(levelname)s:%(name)s:%(message)s")

async def _warm_voice() -> None:
    """Carrega o reconhecimento e a voz em segundo plano ao subir: a primeira conversa ao vivo não paga o carregamento (~1-3 s)."""
    from app.services.stt import stt
    from app.services.tts import tts
    for name, warm in (("reconhecimento de voz", stt.warm), ("voz", tts.warm)):
        try:
            await asyncio.to_thread(warm)
        except Exception as exc:  # sem o modelo/voz o app segue só com texto; o erro aparece quando a voz for usada
            logging.getLogger(__name__).warning("pré-carga de %s falhou: %s", name, exc)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Tarefas de fundo do Jarvis: o modo sono confere o relógio a cada 30 s (entra/sai do modo noite, encerra às 05:00);
    a vigia do tablet confere o adb a cada 5 min e avisa no notebook se cair."""
    from app.services.skills.sleep import sleep
    from app.services.skills.presence import tablet_watch
    from app.services.permissions import permissions
    from app.services.stt import stt
    tasks = [asyncio.create_task(stt.run_forever()), asyncio.create_task(sleep.run_forever()), asyncio.create_task(tablet_watch.run_forever()), asyncio.create_task(permissions.run_forever())]
    if settings.voice_preload:
        tasks.append(asyncio.create_task(_warm_voice()))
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
PUBLIC_PATHS = {"/", "/ui", "/novo", "/novo.webmanifest", "/tablet", "/painel", "/health", "/manifest.webmanifest", "/tablet.webmanifest", "/sw.js",
                "/auth/pair", "/auth/token"}  # as duas últimas se protegem sozinhas (código de uso único / segredo do aparelho)


@app.middleware("http")
async def require_token(request: Request, call_next):
    path = request.url.path
    if token_required() and request.method != "OPTIONS" and path not in PUBLIC_PATHS and not path.startswith("/pwa/"):
        if not token_valid(extract_token(request.headers)):
            return JSONResponse({"detail": "Token ausente ou inválido"}, status_code=401, headers={"WWW-Authenticate": "Bearer"})
    return await call_next(request)

@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Content-Security-Policy", "frame-ancestors 'none'")   # ninguém embute o app num iframe (clickjacking no "Aprovar")
    return response


app.add_middleware(GZipMiddleware, minimum_size=1024)   # HTML/JS/JSON; JPEG não é comprimido; o streaming do terminal usa flush por pedaço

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
PWA_ICONS = {"icon-192.png", "icon-512.png", "icon-maskable-512.png", "apple-touch-icon.png", "novo-192.png", "novo-512.png", "novo-maskable-512.png", "novo-apple-touch.png"}


# Páginas e arquivos do PWA: tabela única. ETag + 304 (a abertura do app não rebaixa 60 KB à toa; o gzip abaixo reduz o resto).
HTML = "text/html; charset=utf-8"
STATIC_FILES = {
    "/": ("index.html", HTML), "/ui": ("index.html", HTML), "/painel": ("painel.html", HTML), "/tablet": ("tablet.html", HTML),
    "/novo": ("novo.html", HTML), "/novo.webmanifest": ("pwa/novo.webmanifest", "application/manifest+json"),
    "/pwa/blob.js": ("pwa/blob.js", "text/javascript"), "/pwa/sphere.js": ("pwa/sphere.js", "text/javascript"), "/pwa/novo.js": ("pwa/novo.js", "text/javascript"), "/pwa/novo-kbd.js": ("pwa/novo-kbd.js", "text/javascript"), "/pwa/novo-term.js": ("pwa/novo-term.js", "text/javascript"), "/pwa/novo.css": ("pwa/novo.css", "text/css; charset=utf-8"),
    "/manifest.webmanifest": ("pwa/manifest.webmanifest", "application/manifest+json"),
    "/tablet.webmanifest": ("pwa/tablet.webmanifest", "application/manifest+json"),
    "/sw.js": ("pwa/sw.js", "text/javascript"),   # na raiz: o escopo do service worker cobre o app inteiro
    "/pwa/auth.js": ("pwa/auth.js", "text/javascript"), "/pwa/passkey.js": ("pwa/passkey.js", "text/javascript"),
    "/pwa/orb.js": ("pwa/orb.js", "text/javascript"), "/pwa/live.js": ("pwa/live.js", "text/javascript"), "/pwa/live-worklet.js": ("pwa/live-worklet.js", "text/javascript"), "/pwa/app.js": ("pwa/app.js", "text/javascript"), "/pwa/app.css": ("pwa/app.css", "text/css; charset=utf-8"),
}
# O app principal não tem script nem evento embutido: dá para uma política de conteúdo forte (só código do próprio servidor).
APP_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; media-src 'self' blob:; "
           "connect-src 'self' ws: wss:; worker-src 'self'; manifest-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def _serve(rel: str, media_type: str, request: Request, cache: str = "no-cache", csp: str | None = None):
    path = STATIC / rel
    st = path.stat()
    etag = f'"{st.st_mtime_ns:x}-{st.st_size:x}"'
    headers = {"Cache-Control": cache, "ETag": etag, **({"Content-Security-Policy": csp} if csp else {})}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return FileResponse(path, media_type=media_type, headers=headers, stat_result=st)


def _static_route(rel: str, media_type: str, csp: str | None = None):
    async def handler(request: Request):
        return _serve(rel, media_type, request, csp=csp)
    return handler


for _url, (_rel, _mime) in STATIC_FILES.items():
    app.add_api_route(_url, _static_route(_rel, _mime, APP_CSP if _rel in ("index.html", "novo.html") else None), methods=["GET"], include_in_schema=False)


@app.get("/pwa/{name}", include_in_schema=False)
async def pwa_icon(name: str, request: Request):
    if name not in PWA_ICONS:  # lista fixa: nada de caminho vindo do cliente
        raise HTTPException(status_code=404)
    return _serve(f"pwa/{name}", "image/png", request, cache="public, max-age=86400")


if __name__ == "__main__":
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=settings.debug)
