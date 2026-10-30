import asyncio
from contextlib import aclosing
from urllib.parse import quote

from fastapi import APIRouter, File, HTTPException, Query, Request, Response, UploadFile, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from app.core.config import origin_allowed, settings
from app.core.dataguard import check_outbound
from app.core.security import audit
from app.core.oslogin import PasswordError, is_desktop_agent, password_gate
from app.core.passkey import PasskeyError, current_device, passkeys, unlock_action, unlocks
from app.core.security import extract_token, token_valid
from app.services.delegation import delegations
from app.core.deviceauth import AuthLocked, device_auth
from app.services.jobs import jobs
from app.services.live import LiveSpeaker, greeting, is_hello
from app.services.push import push
from app.services.visao import visao
from app.services.skills.files import files
from app.services.skills.handoff import handoff
from app.services.skills.launcher import launcher
from app.services.skills.shell import classify, clean_command, shell
from app.services.skills.base import SkillError
from fastapi.responses import JSONResponse, StreamingResponse
from app.services.screen import SOURCES as SCREEN_SOURCES, screen
from app.services.agent import AgentError, AgentStopped, AgentUnavailableError, agent
from app.services.skills.presence import presence
from app.services.assistant import DEFAULT_SESSION
from app.services.history import MODES, SESSION_ID, history
from app.services.lighting import LightingError, State, lighting
from app.services.stt import STTError, stt
from app.services.tts import TTSError, tts

from app.services.skills.workspace import workspace  # noqa: E402

router = APIRouter()

STOPPED_TEXT = "Interrompido."


class ChatRequest(BaseModel):
    message: str
    session_id: str = DEFAULT_SESSION


class ChatResponse(BaseModel):
    response: str


@router.get("/presence")
async def presence_state():
    """O tablet consulta isto: `away` = "saindo de casa" ativo (ele fica preto e solta a tela ligada)."""
    return presence.status()


@router.get("/permissions")
async def permissions_state(refresh: bool = False):
    """Autorizações únicas do portal (teclado virtual e captura de tela) no PC e no notebook; `missing` lista o que falta clicar na tela."""
    from app.services.permissions import permissions
    res = await permissions.check() if refresh or not permissions.last else permissions.last
    return {**res, "message": permissions.describe(res["missing"]) if res["missing"] else "Todas as autorizações estão guardadas."}


@router.post("/stop")
async def stop():
    """Botão "parar": interrompe tudo o que o Jarvis está fazendo agora e descarta pedidos de confirmação pendentes."""
    screen.disable("botao parar")
    out = agent.stop_all()
    out["janelas_gemini_fechadas"] = launcher.close_gemini()
    out["comandos_interrompidos"] = shell.stop_all()
    return out


class PairRequest(BaseModel):
    code: str = Field(min_length=8, max_length=80)


class RefreshRequest(BaseModel):
    device_id: str = Field(min_length=4, max_length=40)
    secret: str = Field(min_length=8, max_length=120)


@router.post("/auth/pair")
async def auth_pair(req: PairRequest):
    """O aparelho troca o código de uso único (do QR) pela sua credencial. Público de propósito: o código é o segredo."""
    try:
        out = device_auth.pair(req.code)
    except AuthLocked as exc:
        raise HTTPException(429, str(exc)) from exc
    if out is None:
        raise HTTPException(401, "Código inválido ou vencido.")
    return out


@router.post("/auth/token")
async def auth_token(req: RefreshRequest):
    """Renovação automática: segredo do aparelho -> token novo (vence na próxima 04:00) + segredo novo."""
    try:
        out = device_auth.refresh(req.device_id, req.secret)
    except AuthLocked as exc:
        raise HTTPException(429, str(exc)) from exc
    if out is None:
        raise HTTPException(401, "Aparelho não reconhecido: pareie de novo.")
    return out


@router.get("/auth/devices")
async def auth_devices():
    return {"devices": device_auth.devices()}


@router.post("/auth/devices/{device_id}/revoke")
async def auth_revoke(device_id: str, request: Request):
    caller = device_auth.verify_token(extract_token(request.headers))
    if caller is not None and caller != device_id:  # aparelho pareado só revoga a si mesmo; os demais, só o PC (segredo local)
        raise HTTPException(403, "Só o PC revoga outros aparelhos (scripts/parear.sh --revogar).")
    if not device_auth.revoke(device_id):
        raise HTTPException(404, "Aparelho desconhecido.")
    passkeys.revoke_device(device_id)
    return {"revoked": device_id}


# --- digital (passkey) por conversa: docs/Plano-Comandos-pelo-Telefone.md ---------------------------------------------------

def _device_of(request: Request) -> str:
    """Aparelho PAREADO que fez a chamada (o segredo local do PC não tem digital, então não destrava nada)."""
    device = device_auth.verify_token(extract_token(request.headers))
    if not device:
        raise HTTPException(403, "Só um aparelho pareado pode usar a digital.")
    return device


class PasskeyRegisterBegin(BaseModel):
    code: str | None = Field(default=None, min_length=8, max_length=80)   # sem código = o aparelho pareado cadastra a própria digital (1ª vez)
    platform: bool = True   # False: PC sem leitor de digital próprio (aceita outro dispositivo/chave)


class PasskeyRegisterFinish(BaseModel):
    code: str | None = Field(default=None, min_length=8, max_length=80)
    session: str | None = Field(default=None, min_length=1, max_length=80)   # a conversa a destravar (o cadastro já provou a presença)
    credential: dict


class PasskeySession(BaseModel):
    session: str = Field(min_length=1, max_length=80)


class PasskeyUnlockFinish(PasskeySession):
    ticket: str = Field(min_length=8, max_length=80)
    credential: dict


@router.post("/passkey/register/begin")
async def passkey_register_begin(req: PasskeyRegisterBegin, request: Request):
    device = _device_of(request)
    name = next((d["name"] for d in device_auth.devices() if d["id"] == device), "aparelho")
    try:
        return passkeys.begin_registration(req.code, device, req.platform, name)
    except PasskeyError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/passkey/register/finish")
async def passkey_register_finish(req: PasskeyRegisterFinish, request: Request):
    device = _device_of(request)
    try:
        out = passkeys.finish_registration(req.code, device, req.credential)
    except PasskeyError as exc:
        raise HTTPException(400, str(exc)) from exc
    if req.session:
        unlocks.unlock(req.session, device)   # cadastrou agora, com a digital/senha do telefone: já está destravado (sem pedir de novo)
    return {**out, "unlocked": bool(req.session)}


@router.get("/passkey/status")
async def passkey_status(request: Request, session: str = ""):
    device = _device_of(request)
    return {"registered": passkeys.has_credential(device), "unlocked": bool(session) and unlocks.is_unlocked(session, device, touch=False),
            "password": _password_mode(request)}   # computador: desbloqueia com a senha do Linux (não há leitor de digital)


def _password_mode(request: Request) -> bool:
    return settings.desktop_password_unlock and password_gate.available() and is_desktop_agent(request.headers.get("user-agent"))


class PasswordUnlock(PasskeySession):
    password: str = Field(min_length=1, max_length=256)


@router.post("/passkey/unlock/password")
async def passkey_unlock_password(req: PasswordUnlock, request: Request):
    """Computador: a senha do Linux (a mesma do login) destrava a conversa deste aparelho. A senha não é registrada em lugar nenhum."""
    device = _device_of(request)
    if not _password_mode(request):
        raise HTTPException(403, "Este aparelho desbloqueia com a digital.")
    try:
        await asyncio.to_thread(password_gate.verify, device, req.password)
    except PasswordError as exc:
        audit.record(tool="desbloqueio_senha", ok=False, device=device, session=req.session)
        raise HTTPException(403, str(exc)) from exc
    audit.record(tool="desbloqueio_senha", ok=True, device=device, session=req.session)
    unlocks.unlock(req.session, device)
    return {"unlocked": True}


@router.post("/passkey/unlock/begin")
async def passkey_unlock_begin(req: PasskeySession, request: Request):
    try:
        return passkeys.begin_assertion(_device_of(request), unlock_action(req.session))
    except PasskeyError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/passkey/unlock/finish")
async def passkey_unlock_finish(req: PasskeyUnlockFinish, request: Request):
    device = _device_of(request)
    try:
        passkeys.verify_assertion(req.ticket, device, unlock_action(req.session), req.credential)
    except PasskeyError as exc:
        raise HTTPException(403, str(exc)) from exc
    unlocks.unlock(req.session, device)
    return {"unlocked": True}


@router.post("/passkey/attach")
async def passkey_attach(req: PasskeySession, request: Request):
    """Conversa nova ou aberta num aparelho que já está destravado: herda o desbloqueio, sem pedir a digital de novo."""
    return {"unlocked": unlocks.attach(req.session, _device_of(request))}


@router.post("/passkey/lock-device")
async def passkey_lock_device(request: Request):
    """O app saiu da tela (ou fechou): trava tudo deste aparelho. Ao reabrir, a digital é pedida de novo."""
    return {"locked": unlocks.lock_device(_device_of(request))}


@router.post("/passkey/lock")
async def passkey_lock(req: PasskeySession, request: Request):
    _device_of(request)
    return {"locked": unlocks.lock(req.session)}


class PushSub(BaseModel):
    endpoint: str = Field(max_length=1000)
    keys: dict


@router.get("/push/key")
async def push_key(request: Request):
    _device_of(request)
    return {"key": push.public_key(), "enabled": settings.push_enabled}


@router.post("/push/subscribe")
async def push_subscribe(req: PushSub, request: Request):
    device = _device_of(request)
    try:
        push.subscribe(device, req.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"subscribed": True}


@router.post("/push/unsubscribe")
async def push_unsubscribe(request: Request):
    return {"unsubscribed": push.unsubscribe(_device_of(request))}


@router.post("/push/test")
async def push_test(request: Request):
    device = _device_of(request)
    n = await push.send("test", "Jarvis", "Aviso de teste: funcionou.", only=device)
    return {"sent": n}


class TerminalRun(PasskeySession):
    target: str = Field(pattern="^(pc|notebook)$")
    command: str = Field(min_length=1, max_length=2100)
    ticket: str | None = Field(default=None, max_length=80)   # legado: clientes antigos ainda mandam; ignorado
    credential: dict | None = None


@router.post("/terminal/run")
async def terminal_run(req: TerminalRun, request: Request):
    """Executa um comando do USUÁRIO no PC ou no notebook e devolve a saída aos poucos (texto). Só com a conversa destravada pela
    digital ao abrir o app (decisão do usuário, 2026-10-30: sem segunda digital para comandos de risco; os barrados seguem barrados). A saída NUNCA vai ao LLM."""
    device = _device_of(request)
    try:
        command = clean_command(req.command)
    except SkillError as exc:
        raise HTTPException(400, str(exc)) from exc
    verdict = classify(command)
    if verdict["level"] == "blocked":
        raise HTTPException(400, f"Comando barrado: {verdict['reason']}.")
    if not unlocks.is_unlocked(req.session, device):
        return JSONResponse({"needs": "unlock", "detail": "Libere esta conversa com a digital."}, status_code=403)
    stream = shell.run(req.target, command, req.session, device)
    try:
        first = await stream.__anext__()  # erros de início (desligado, limite) viram HTTP em vez de quebrar o fluxo
    except SkillError as exc:
        raise HTTPException(400, str(exc)) from exc

    async def body():
        yield first
        async for chunk in stream:
            yield chunk
    return StreamingResponse(body(), media_type="text/plain; charset=utf-8", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


class TerminalGemini(PasskeySession):
    prompt: str = Field(min_length=1, max_length=1600)


@router.post("/terminal/gemini")
async def terminal_gemini(req: TerminalGemini, request: Request):
    """Prompt do USUÁRIO ao Gemini pela tela Terminal: exige a conversa destravada pela digital; passa pelo filtro de saída e pela
    cota; a resposta é texto só para o celular (não volta ao LLM local)."""
    device = _device_of(request)
    if not unlocks.is_unlocked(req.session, device):
        return JSONResponse({"needs": "unlock", "detail": "Libere esta conversa com a digital."}, status_code=403)
    try:
        return await handoff.ask(req.prompt, req.session)
    except SkillError as exc:
        raise HTTPException(400, str(exc)) from exc


class ScreenOn(BaseModel):
    minutes: float | None = Field(default=None, ge=0.5, le=120)


@router.get("/workspace")
async def workspace_status():
    """Perfil atual da área de trabalho (tablet/vr) e daemons. Trocar de perfil só pela ferramenta `workspace_modo` (com confirmação e digital)."""
    return workspace.status()


@router.get("/screens")
async def screens_status():
    return screen.status()


async def _notify_quiet(device: str, text: str) -> None:
    try:
        await files.notify(device, text)
    except Exception:  # aviso é cortesia: a Supervisão não pode falhar por causa dele (notebook dormindo, sem notify-send...)
        pass


@router.post("/screens/on")
async def screens_on(request: Request, body: ScreenOn | None = None):
    was_on = screen.status()["ligado"]
    out = screen.enable(body.minutes if body else None)
    # A Supervisão mostra as telas ao vivo: avisa NAS máquinas, para ninguém ser observado sem saber. Só quando ela LIGA de fato
    # (renovar o tempo de uma sessão já ligada não repete o aviso) e nunca em teste (`screen_notify`).
    if settings.screen_notify and not was_on:
        who = next((d["name"] for d in device_auth.devices() if d["id"] == device_auth.verify_token(extract_token(request.headers))), "o PC")
        for dev in ("pc", "notebook"):
            asyncio.create_task(_notify_quiet(dev, f"Supervisão da tela ligada por {who}"))
    return out


@router.post("/screens/off")
async def screens_off():
    return screen.disable()


@router.get("/screens/{device}.jpg")
async def screens_frame(device: str, after: int | None = None):
    """Último quadro da tela (pc ou notebook), sempre um quadro NOVO em relação a `after`. 409 = modo desligado; 202 = ainda sem imagem;
    204 = a tela não mudou desde `after` (o servidor já esperou ~8 s; o cliente mantém a imagem e pergunta de novo)."""
    if device not in SCREEN_SOURCES:
        raise HTTPException(status_code=404, detail="Aparelho desconhecido (use pc ou notebook).")
    if not screen.status()["ligado"]:
        raise HTTPException(status_code=409, detail="A supervisão está desligada.")
    frame = await screen.fresh(after, device)
    headers = {"Cache-Control": "no-store", "X-Expira-Em": str(screen.status()["expira_em"]), "X-Frame-Seq": str(screen.seq_of(device)),
               "Access-Control-Expose-Headers": "X-Expira-Em, X-Frame-Seq"}
    if frame is None:
        return Response(status_code=202, headers=headers)
    if after is not None and screen.seq_of(device) == after:  # nada novo: 204 (tela parada) ou 202 (erro -> o app mostra o motivo)
        return Response(status_code=202 if screen.status()[device]["estado"] == "erro" else 204, headers=headers)
    return Response(content=frame, media_type="image/jpeg", headers=headers)


@router.get("/approvals")
async def approvals():
    push.touch()  # o app aberto consulta isto a cada 2 s: é como o servidor sabe que ele está aberto (sem aviso de push)
    return {"approvals": agent.approvals()}


@router.post("/approvals/{session_id}/approve")
async def approve(session_id: str, request: Request):
    # só o aparelho que destravou a conversa com a digital aprova ações que exigem digital (o PC/segredo local não tem digital)
    done = await agent.approve(session_id, device_auth.verify_token(extract_token(request.headers)))
    if done is None:
        raise HTTPException(status_code=404, detail="Não há pedido pendente (ele pode ter expirado ou já foi decidido).")
    if done["result"].get("needs_unlock"):  # o app pede a digital e repete; o pedido segue pendente
        return JSONResponse({"needs": "unlock", "detail": done["result"]["error"]}, status_code=403)
    return {"tool": done["tool"], "ok": bool(done["result"].get("ok")), "result": done["result"]}


@router.post("/approvals/{session_id}/deny")
async def deny(session_id: str):
    if not agent.deny(session_id):
        raise HTTPException(status_code=404, detail="Não há pedido pendente.")
    return {"denied": True}


@router.get("/delegations")
def delegations_list(limit: int = 50, executor: str | None = None):
    """Painel: tarefas em andamento (ao vivo) e histórico recente, mais recentes primeiro."""
    return {"active": delegations.active(), "items": delegations.tail(max(1, min(limit, 500)), executor)}


@router.get("/delegations/stats")
def delegations_stats(hours: float = 24.0):
    return {**delegations.stats(max(0.1, min(hours, 24 * 30))), "quota": {"gemini": delegations.quota("gemini")}}


@router.get("/delegations/insights")
def delegations_insights(hours: float = 24.0 * 7):
    """Roteamento aprendido (consultivo): tempo/resultado por tipo de tarefa e sugestões; nada muda sozinho."""
    return delegations.insights(max(1.0, min(hours, 24 * 90)))


class GeminiBlock(BaseModel):
    until: str | None = Field(default=None, pattern=r"^([01]?\d|2[0-3]):[0-5]\d$")   # "19:54": o Jarvis não envia nada ao Gemini até esta hora
    clear: bool = False
    note: str = Field(default="informado pelo usuário", max_length=80)


@router.post("/delegations/gemini/block")
def gemini_block(req: GeminiBlock):
    """O usuário avisa que o limite do Gemini acabou (e quando volta), ou libera de novo. O Jarvis também se bloqueia sozinho ao ver o limite no agy."""
    if req.clear or not req.until:
        delegations.unblock()
        return {"bloqueado_ate": None}
    from app.services.skills.handoff import limit_reset
    until = limit_reset(req.until)
    delegations.block(until, req.note)
    return {"bloqueado_ate": until}


class OutboundCheck(BaseModel):
    text: str = ""
    path: str | None = None


@router.post("/outbound/check")
async def outbound_check(req: OutboundCheck):
    """Simula o filtro de saída (nível A) SEM enviar nada: diz se o conteúdo poderia ir para a nuvem e por quê."""
    d = check_outbound(req.text, req.path)
    return {"allowed": d.allowed, "level": d.level, "reasons": d.reasons, "masked": d.text}


@router.get("/health")
async def health():
    return {"status": "ok", "name": settings.app_name, "version": settings.version}


async def _ask(message: str, session_id: str) -> str:
    """Pergunta ao agente (LLM + ferramentas) traduzindo as falhas para HTTP.

    503: LLM fora do ar. 502: o LLM respondeu, mas o laço não chegou a uma resposta utilizável.
    Falhas das ferramentas de hardware não chegam aqui: voltam ao LLM, que explica o problema ao usuário.
    """
    try:
        return await agent.run(message, session_id)
    except AgentStopped:
        return STOPPED_TEXT
    except AgentUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AgentError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest, request: Request):
    current_device.set(device_auth.verify_token(extract_token(request.headers)))   # aparelho que pediu (desbloqueio por aparelho)
    async with lighting.activity(State.THINKING):
        return ChatResponse(response=await _ask(req.message, req.session_id))


class NewConversation(BaseModel):
    mode: str = "principal"
    title: str = ""


class RenameConversation(BaseModel):
    title: str = Field(min_length=1, max_length=120)


def _valid_session(session_id: str) -> str:
    if not SESSION_ID.match(session_id):
        raise HTTPException(status_code=422, detail="Identificador de conversa inválido")
    return session_id


@router.get("/conversations")
async def conversations_list(all: bool = False):
    """Janelas de conversa (as do painel/celular; `?all=true` inclui voz, CLI e outras origens), mais recente primeiro."""
    return {"modes": list(MODES), "conversations": history.list_conversations("" if all else "web-")}


@router.post("/conversations")
async def conversations_create(req: NewConversation):
    if req.mode not in MODES:
        raise HTTPException(status_code=422, detail=f"Modo inválido. Use: {', '.join(MODES)}")
    return history.create_conversation(req.mode, req.title)


@router.post("/conversations/{session_id}/rename")
async def conversations_rename(session_id: str, req: RenameConversation):
    if not history.rename_conversation(_valid_session(session_id), req.title):
        raise HTTPException(status_code=404, detail="Conversa não encontrada")
    return history.get_conversation(session_id)


@router.delete("/conversations/{session_id}")
async def conversations_delete(session_id: str):
    if not history.delete_conversation(_valid_session(session_id)):
        raise HTTPException(status_code=404, detail="Conversa não encontrada")
    return {"deleted": True}


@router.get("/chat/{session_id}/history")
async def get_history(session_id: str):
    return {"session_id": session_id, "messages": history.recent(session_id, limit=1000)}


@router.delete("/chat/{session_id}/history")
async def clear_history(session_id: str):
    return {"session_id": session_id, "deleted": history.clear(session_id)}


class ColorRequest(BaseModel):
    r: int = Field(ge=0, le=255)
    g: int = Field(ge=0, le=255)
    b: int = Field(ge=0, le=255)


class ModeRequest(BaseModel):
    mode: str


async def _lighting(call, *args):
    try:
        return await call(*args)
    except LightingError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/lighting/state")
async def lighting_state():
    return {"state": lighting.state.value, "states": [s.value for s in State]}


@router.post("/lighting/state/{state}")
async def set_lighting_state(state: State):
    if state is State.IDLE:  # pedido explícito de repouso: descarta a cor/modo escolhido pelo usuário
        lighting.clear_custom()
    return {"state": state.value, "applied": await lighting.set_state(state)}


@router.get("/lighting/ram")
async def ram_status():
    return await _lighting(lighting.status)


@router.post("/lighting/ram/color")
async def ram_color(req: ColorRequest):
    return {"devices": await _lighting(lighting.set_color, req.r, req.g, req.b)}


@router.post("/lighting/ram/mode")
async def ram_mode(req: ModeRequest):
    return {"devices": await _lighting(lighting.set_mode, req.mode)}


@router.post("/lighting/ram/off")
async def ram_off():
    return {"devices": await _lighting(lighting.off)}


class SpeakRequest(BaseModel):
    text: str


async def _voice(call, *args):
    try:
        return await call(*args)
    except (STTError, TTSError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/voice/transcribe")
async def voice_transcribe(audio: UploadFile = File(...)):
    async with lighting.activity(State.LISTENING):
        return {"text": await _voice(stt.transcribe, await audio.read())}


@router.post("/voice/speak")
async def voice_speak(req: SpeakRequest):
    async with lighting.activity(State.SPEAKING):
        return Response(await _voice(tts.synthesize, req.text), media_type="audio/wav")


@router.post("/voice/chat")
async def voice_chat(audio: UploadFile = File(...), session_id: str = DEFAULT_SESSION):
    """Áudio -> Whisper -> Ollama -> Piper. Devolve WAV; textos nos headers (URL-encoded)."""
    async with lighting.activity(State.LISTENING):
        text = await _voice(stt.transcribe, await audio.read())
        if not text:
            raise HTTPException(status_code=422, detail="Nenhuma fala detectada no áudio")
    async with lighting.activity(State.THINKING):
        answer = await _ask(text, session_id)
    async with lighting.activity(State.SPEAKING):
        wav = await _voice(tts.synthesize, answer)
    return Response(
        wav,
        media_type="audio/wav",
        headers={"X-Transcript": quote(text), "X-Response": quote(answer)},
    )


async def _answer_job(job, text: str, session_id: str, voice: bool = False) -> None:
    """Trabalho de fundo: roda o agente e publica `token` por pedaço e `done` no fim (ou `error`/`stopped`)."""
    try:
        parts = []
        async with lighting.activity(State.THINKING):
            try:
                async with aclosing(agent.stream(text, session_id, **({"voice": True} if voice else {}))) as pieces:
                    async for piece in pieces:  # só a resposta final; a fase de ferramentas é silenciosa
                        parts.append(piece)
                        await job.publish({"type": "token", "message": piece})
            except AgentStopped:  # dentro do bloco de iluminação: parar não pisca vermelho
                await job.publish({"type": "stopped", "message": STOPPED_TEXT})
                return
        await job.publish({"type": "done", "message": "".join(parts).strip()})
    except AgentError as exc:
        await job.publish({"type": "error", "message": str(exc)})


async def _ws_answer(ws: WebSocket, text: str, session_id: str, speaker: LiveSpeaker | None = None) -> None:
    """Inicia a resposta em segundo plano e a repassa a esta conexão. Se a conexão cair, a resposta continua.
    Com `speaker` (conversa ao vivo), cada frase pronta também vira áudio, enviado como quadro binário."""
    job = jobs.start(session_id, text, lambda j: _answer_job(j, text, session_id, voice=speaker is not None))
    if job is None:
        if speaker:
            speaker.cancel()
        await ws.send_json({"type": "error", "message": "Ainda estou respondendo ao pedido anterior desta conversa."})
        return
    async for ev in job.follow():
        await ws.send_json(ev)
        if speaker:
            speaker.feed(ev)
    if speaker:
        await speaker.wait()   # o pedido só termina quando a última frase foi falada (ou interrompida)


async def _ws_resume(ws: WebSocket, session_id: str) -> None:
    """O app voltou depois de cair no meio de um pedido: reenvia a resposta (em andamento ou já pronta) desde o começo."""
    job = jobs.get(session_id)
    if job is None:
        await ws.send_json({"type": "resume", "found": False})
        return
    await ws.send_json({"type": "resume", "found": True, "question": job.question})
    async for ev in job.follow():
        await ws.send_json(ev)


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket, session_id: str = DEFAULT_SESSION, resume: int = 0):
    """Quadro de texto = pergunta; quadro binário = áudio (WAV) a transcrever antes de perguntar.

    Resposta: `ready`; (só para áudio) `transcript` ou `error` com `code: "no_speech"`/`"stt"`;
    depois vários `token` e `done` (ou `error`).
    """
    if not origin_allowed(ws.headers.get("origin")):  # CORS não vale para WebSocket: sem isso, qualquer site abre o /ws
        await ws.close(code=1008)
        return
    # O navegador não manda cabeçalhos no WebSocket; o token viaja no subprotocolo ("jarvis", "tk.<token>"), fora da URL
    # (a URL vai para os logs de acesso). 4401 = não autenticado: o painel pede o token.
    protocols = [p.strip() for p in ws.headers.get("sec-websocket-protocol", "").split(",") if p.strip()]
    token = next((p[3:] for p in protocols if p.startswith("tk.")), None) or ws.headers.get("x-jarvis-token")
    await ws.accept(subprotocol="jarvis" if "jarvis" in protocols else None)
    if not token_valid(token):  # aceita e fecha: fechar antes do accept vira 403 e o navegador nunca vê o código 4401
        await ws.close(code=4401)
        return
    current_device.set(device_auth.verify_token(token))  # as ferramentas desta conexão conferem o desbloqueio DESTE aparelho
    await ws.send_json({"type": "ready", "message": f"{settings.app_name} online"})
    live = {"on": False, "speaker": None}   # conversa ao vivo: a resposta também vem em áudio, frase por frase
    turn: asyncio.Task | None = None

    async def run_turn(audio: bytes | None, typed: str) -> None:
        try:
            text = typed
            if audio is not None:
                try:
                    async with lighting.activity(State.LISTENING):
                        text = await stt.transcribe(audio)
                except STTError as exc:
                    await ws.send_json({"type": "error", "code": "stt", "message": str(exc)})
                    return
                if not text:
                    await ws.send_json({"type": "error", "code": "no_speech", "message": "Nenhuma fala detectada no áudio"})
                    return
                await ws.send_json({"type": "transcript", "message": text})
            live["speaker"] = LiveSpeaker(ws, tts.synthesize) if live["on"] else None
            if is_hello(text):   # "Olá Jarvis": saudação fixa do período e do dia, sem acionar o modelo
                hello = greeting()
                await ws.send_json({"type": "token", "message": hello})
                await ws.send_json({"type": "done", "message": hello})
                if live["speaker"]:
                    live["speaker"].feed({"type": "done", "message": hello})
                    await live["speaker"].wait()
            else:
                await _ws_answer(ws, text, session_id, live["speaker"])
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            live["speaker"] = None

    try:
        if resume:
            await _ws_resume(ws, session_id)
        while True:
            frame = await ws.receive()   # o laço nunca fica preso numa resposta: a interrupção por voz chega a qualquer momento
            if frame["type"] == "websocket.disconnect":
                break
            text = frame.get("text")
            if text is not None and text.startswith("\x01"):   # quadro de controle (o app não digita \x01)
                cmd = text[1:].strip()
                if cmd in ("live:on", "live:off"):
                    live["on"] = cmd == "live:on"
                    if live["on"]:
                        stt.prewarm_async()   # o Whisper pode ter sido descarregado por inatividade: recarrega enquanto o usuário começa a falar
                elif cmd == "barge":   # o usuário falou por cima: cala a voz e interrompe SÓ a resposta desta conversa
                    if live["speaker"]:
                        live["speaker"].cancel()
                    jobs.cancel(session_id)
                continue
            if turn is not None and not turn.done():
                await asyncio.wait({turn}, timeout=1.0)   # a interrupção acabou de encerrar o pedido anterior? dá um instante
            if turn is not None and not turn.done():
                await ws.send_json({"type": "error", "message": "Ainda estou respondendo ao pedido anterior desta conversa."})
                continue
            turn = asyncio.create_task(run_turn(frame.get("bytes"), text or ""))
    except (WebSocketDisconnect, RuntimeError):  # cliente saiu (a resposta em andamento continua em segundo plano)
        pass
    finally:
        if turn is not None and not turn.done():
            turn.cancel()
        if live["speaker"]:
            live["speaker"].cancel()


# --- Visão: sessão remota do Claude Code (docs/Visao.md). O Jarvis só leva as mensagens (pombo-correio em código) ---------------------
def _visao_gate(session: str, request: Request) -> None:
    """Aparelho pareado + conversa destravada pela digital (uma vez, ao abrir o app). Depois disso, cada permissão do Claude é um botão."""
    device = _device_of(request)
    if not unlocks.is_unlocked(session, device):
        raise HTTPException(403, "Libere esta conversa com a digital.")


_VID = Field(default="1", pattern=r"^[a-z0-9]{1,8}$")


class VisaoStart(PasskeySession):
    vid: str = _VID
    target: str = Field(default="pc", pattern=r"^(pc|notebook)$")


class VisaoMsg(PasskeySession):
    vid: str = _VID
    text: str = Field(min_length=1, max_length=4000)


class VisaoApprove(PasskeySession):
    vid: str = _VID
    rid: str = Field(min_length=1, max_length=120)
    allow: bool


class VisaoStop(PasskeySession):
    vid: str = _VID


@router.post("/visao/start")
async def visao_start(req: VisaoStart, request: Request):
    _visao_gate(req.session, request)
    return await visao.start(req.vid, req.target)


@router.post("/visao/send")
async def visao_send(req: VisaoMsg, request: Request):
    _visao_gate(req.session, request)
    return await visao.send(req.vid, req.text)


@router.post("/visao/approve")
async def visao_approve(req: VisaoApprove, request: Request):
    _visao_gate(req.session, request)
    return await visao.approve(req.vid, req.rid, req.allow)


@router.post("/visao/stop")
async def visao_stop(req: VisaoStop, request: Request):
    _device_of(request)   # parar nunca exige digital
    return await visao.stop(req.vid)


@router.get("/visao/list")
async def visao_list(session: str, request: Request):
    _visao_gate(session, request)
    return {"windows": visao.listing(), "max": settings.visao_max_sessions}


@router.get("/visao/events")
async def visao_events(session: str, request: Request, after: int = 0, wait: float = 20, vid: str = Query("1", pattern=r"^[a-z0-9]{1,8}$")):
    _visao_gate(session, request)
    return await visao.wait(vid, max(0, after), min(max(wait, 0), 25))
