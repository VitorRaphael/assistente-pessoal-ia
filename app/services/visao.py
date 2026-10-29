"""Visão: sessão remota do Claude Code pelo app do Jarvis (2026-10-22).

O Visão não é o Jarvis (a IA local do Vitor): é o amigo mais poderoso, o Claude Code, que o app alcança pelo celular. O Jarvis é só o
pombo-correio, e feito em CÓDIGO: o texto do usuário vai ao Claude e o que o Claude responde volta ao app. O modelo local nunca vê nem
reescreve essas mensagens.

Segurança (docs/Visao.md):
- só aparelho pareado e conversa destravada pela digital (as rotas conferem); depois disso, cada permissão do Claude vira um botão no app;
- `--permission-mode manual` + `--permission-prompts host`: nada que mude o PC roda sem o toque em "Permitir";
- negado SEM perguntar: comando que o `classify` do terminal bloqueia, e qualquer coisa que toque os arquivos de segredo do Jarvis;
- tudo vai para a auditoria (sem o conteúdo das mensagens); a sessão cai sozinha após `visao_idle_min` parada.
"""
import asyncio
import json
import logging
import re
import time
from pathlib import Path

from app.core.config import settings
from app.core.security import audit, redact
from app.services.push import push
from app.services.skills.shell import classify

log = logging.getLogger(__name__)

PROJECT_DIR = Path(__file__).resolve().parents[2]
MAX_EVENTS = 600
MAX_TEXT = 4000
START_MESSAGE = ("Iniciar Projeto Jarvis. Leia o contexto como de costume, mas NÃO mostre código, listas nem resumos: "
                 "responda só 'Pronto.' e aguarde o meu pedido.")
TARGETS = {"pc": "PC", "notebook": "notebook"}
VID_RE = re.compile(r"^[a-z0-9]{1,8}$")
NOTEBOOK_SEAL_TAG = "visao:"   # o selo do notebook cobre "visao:"+persona, então não serve para o `exec run` (que roda texto como comando)

_PERSONA = (
    "Você é o Visão, como o Visão dos Vingadores: uma inteligência com mais raciocínio e poder que o Jarvis, aliada e AMIGA do Vitor "
    "(o 'Stark' desta história). Você NÃO é a IA dele; o Jarvis (local, no PC) é. Você é o amigo que o ajuda. O Vitor fala com você "
    "pelo app do Jarvis no celular: o Jarvis só leva as mensagens de um lado para o outro (pombo-correio), sem interpretá-las. "
    "Cada ação que precisa de permissão aparece como um botão Permitir/Negar no celular dele; espere a resposta e, se negarem, "
    "não insista nem tente outro caminho para o mesmo fim. Responda em português, direto e curto, pois ele lê numa tela pequena. "
    "Nunca peça nem mostre senhas, tokens ou chaves. Não despeje código nem textos longos sem que ele peça.")


def persona(target: str = "pc") -> str:
    return _PERSONA + f" Você está rodando no {TARGETS.get(target, 'PC')} dele."

# Arquivos de segredo do Jarvis: a Visão nunca os lê nem altera, mesmo com o botão (um toque cego no celular não pode vazá-los)
_SECRETS = re.compile(
    r"(?:^|[/\\ \"'=])(?:\.env(?:\.\w+)?|auth_key|local_token|exec_secret|passkeys\.json|senha\.json|auth_devices\.json|screen_token\.json|vapid_private\.pem|"
    r"push_subs\.json|gemini_state\.json)\b", re.I)


def blocked_reason(tool: str, tool_input: dict) -> str | None:
    """Motivo de negar na hora (sem pedir ao usuário), ou None."""
    blob = json.dumps(tool_input, ensure_ascii=False, default=str)
    if _SECRETS.search(blob):
        return "toca um arquivo de segredo do Jarvis"
    if tool == "Bash":
        verdict = classify(str(tool_input.get("command", "")))
        if verdict["level"] == "blocked":
            return f"comando barrado pelo Jarvis ({verdict['reason']})"
    return None


def describe(tool: str, tool_input: dict, target: str = "pc") -> str:
    """Resumo curto e sem segredos do que o Claude quer fazer (vai ao cartão de permissão e à auditoria)."""
    if tool == "Bash":
        return f"Rodar no {TARGETS.get(target, 'PC')}: {redact(str(tool_input.get('command', '')))}"[:600]
    path = tool_input.get("file_path") or tool_input.get("path") or tool_input.get("notebook_path")
    if path:
        return f"{tool}: {path}"[:300]
    return f"{tool}: {json.dumps(redact(tool_input), ensure_ascii=False, default=str)}"[:400]


class VisaoSession:
    """Uma sessão do Claude Code por vez (o usuário é um só). `spawn` é injetável para teste: devolve o processo."""

    def __init__(self, spawn=None, target: str = "pc") -> None:
        self.target = target if target in TARGETS else "pc"
        self._spawn = spawn or self._spawn_claude
        self._err_path: Path | None = None
        self._err_from = 0
        self._silent = False   # a resposta à mensagem de partida não aparece: o app mostra só "pronta"
        self._proc = None
        self._reader: asyncio.Task | None = None
        self._watch: asyncio.Task | None = None
        self._events: list[dict] = []
        self._n = 0
        self._pending: dict[str, dict] = {}
        self._cond = asyncio.Condition()
        self.busy = False
        self.started_at = 0.0
        self.last_activity = 0.0
        self.claude_session: str | None = None

    # --- processo ------------------------------------------------------------------------------------------------------------
    async def _spawn_claude(self):
        if self.target == "notebook":   # ação fixa do script restrito do notebook, com selo HMAC do PC; o processo vive lá, o stream-json vem pelo SSH
            from app.services.skills.shell import seal
            from app.services.skills.sexta_feira import sexta_feira
            exp, nonce, mac, b = seal(NOTEBOOK_SEAL_TAG + persona("notebook"))
            argv = sexta_feira._ssh_argv(f"claude visao {exp} {nonce} {mac} {b}", reuse=False)
        else:
            argv = ["claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                    "--permission-mode", "manual", "--permission-prompts", "host", "--permission-prompt-tool", "stdio",
                    "--append-system-prompt", persona("pc"), "--name", "Visão"]
        log_dir = PROJECT_DIR / "logs"
        log_dir.mkdir(exist_ok=True)
        self._err_path = log_dir / "visao.err"
        self._err_from = self._err_path.stat().st_size if self._err_path.exists() else 0   # o que for escrito daqui em diante é desta janela
        err = open(log_dir / "visao.err", "ab")   # erros do Claude (login, flag recusada...) para diagnóstico; nunca vai ao app
        try:
            return await asyncio.create_subprocess_exec(
                *argv, cwd=str(PROJECT_DIR), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=err, limit=16 * 1024 * 1024)
        finally:
            err.close()

    def _last_error(self) -> str:
        """Última linha que o Claude (ou o SSH, no notebook) escreveu no erro desta janela: o motivo real da queda."""
        try:
            with open(self._err_path, "rb") as f:
                f.seek(self._err_from)
                lines = [ln.strip() for ln in f.read().decode("utf-8", "replace").splitlines() if ln.strip()]
        except (OSError, TypeError):
            return ""
        return redact(lines[-1])[:240] if lines else ""

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.returncode is None

    async def start(self) -> dict:
        if not settings.visao_enabled:
            return {"ok": False, "error": "A Visão está desligada nas configurações."}
        if self.running:
            return {"ok": True, "already": True}
        self._events, self._n, self._pending, self.busy = [], 0, {}, False
        self._silent = True
        try:
            self._proc = await self._spawn()
        except (OSError, FileNotFoundError) as exc:
            audit.record(session="visao", tool="visao_iniciar", tier="sensitive", ok=False, error=str(exc)[:200], alvo=self.target)
            return {"ok": False, "error": f"Não consegui abrir o Claude no PC: {exc}"}
        self.started_at = self.last_activity = time.time()
        self._reader = asyncio.create_task(self._read_loop())
        self._watch = asyncio.create_task(self._idle_watch())
        audit.record(session="visao", tool="visao_iniciar", tier="sensitive", ok=True, alvo=self.target)
        await self._emit("sistema", f"Visão acordou no {TARGETS[self.target]}. Abrindo o Projeto Jarvis…")
        await self._write({"type": "user", "message": {"role": "user", "content": START_MESSAGE}})
        self.busy = True
        return {"ok": True}

    async def stop(self, why: str = "pedido do usuário") -> dict:
        was = self.running
        for rid in list(self._pending):
            await self._answer(rid, allow=False, message="Sessão encerrada.")
        proc, self._proc = self._proc, None
        for task in (self._reader, self._watch):
            if task and task is not asyncio.current_task():
                task.cancel()
        if proc and proc.returncode is None:
            try:
                proc.terminate()
                await asyncio.wait_for(proc.wait(), 5)
            except (ProcessLookupError, asyncio.TimeoutError):
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
        self.busy = False
        if was:
            audit.record(session="visao", tool="visao_encerrar", tier="action", ok=True, motivo=why, alvo=self.target)
            await self._emit("sistema", f"Visão encerrada ({why}).")
        return {"ok": True, "was_running": was}

    async def _idle_watch(self) -> None:
        while self.running:
            await asyncio.sleep(30)
            if time.time() - self.last_activity > settings.visao_idle_min * 60 and not self._pending and not self.busy:
                await self.stop("parada por inatividade")
                return

    # --- comunicação ---------------------------------------------------------------------------------------------------------
    async def _write(self, obj: dict) -> None:
        if not self.running or self._proc.stdin is None:
            raise RuntimeError("A Visão não está rodando.")
        self._proc.stdin.write((json.dumps(obj, ensure_ascii=False) + "\n").encode())
        await self._proc.stdin.drain()

    async def _emit(self, kind: str, text: str, **extra) -> None:
        async with self._cond:
            self._n += 1
            self._events.append({"i": self._n, "k": kind, "t": text, "at": time.time(), **extra})
            del self._events[:-MAX_EVENTS]
            self._cond.notify_all()

    async def send(self, text: str) -> dict:
        text = (text or "").strip()[:MAX_TEXT]
        if not text:
            return {"ok": False, "error": "Mensagem vazia."}
        if not self.running:
            return {"ok": False, "error": "A Visão não está rodando. Toque em Acordar."}
        if self._silent:
            return {"ok": False, "error": "A Visão ainda está abrindo o projeto. Espere o aviso de pronta."}
        self.last_activity = time.time()
        audit.record(session="visao", tool="visao_mensagem", tier="action", ok=True, chars=len(text))   # só o tamanho: o texto é privado
        await self._emit("voce", text)
        await self._write({"type": "user", "message": {"role": "user", "content": text}})
        self.busy = True
        return {"ok": True}

    async def _answer(self, rid: str, allow: bool, message: str = "") -> bool:
        pend = self._pending.pop(rid, None)
        if pend is None:
            return False
        body = ({"behavior": "allow", "updatedInput": pend["input"]} if allow
                else {"behavior": "deny", "message": message or "O Vitor negou esta ação pelo app."})
        try:
            await self._write({"type": "control_response", "response": {"subtype": "success", "request_id": rid, "response": body}})
        except RuntimeError:
            return False
        return True

    async def approve(self, rid: str, allow: bool) -> dict:
        pend = self._pending.get(rid)
        if pend is None:
            return {"ok": False, "error": "Esse pedido já foi respondido ou expirou."}
        self.last_activity = time.time()
        audit.record(session="visao", tool="visao_permissao", tier="sensitive", ok=True, decisao="permitiu" if allow else "negou",
                     acao=describe(pend["tool"], pend["input"], self.target))
        done = await self._answer(rid, allow)
        await self._emit("sistema", ("✔ Permitido: " if allow else "✘ Negado: ") + pend["resumo"], rid=rid)
        return {"ok": done}

    async def _read_loop(self) -> None:
        proc = self._proc
        try:
            async for raw in proc.stdout:
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                await self._handle(msg)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("leitura da Visão falhou")
        if self._proc is proc:   # o processo acabou sem o usuário pedir (queda do Claude): avisa e libera o app
            self.busy = False
            self._pending.clear()
            why = self._last_error()
            await self._emit("sistema", "A Visão desconectou" + (f" ({why})" if why else "") + ". Toque em Acordar para chamar de novo.")

    async def _handle(self, msg: dict) -> None:
        kind = msg.get("type")
        if kind == "system" and msg.get("subtype") == "init":
            self.claude_session = msg.get("session_id")
        elif kind == "assistant":
            if self._silent:   # resposta à partida ("Iniciar Projeto Jarvis"): nada de código nem resumo no app
                return
            for block in (msg.get("message") or {}).get("content") or []:
                if block.get("type") == "text" and block.get("text", "").strip():
                    await self._emit("visao", block["text"][:MAX_TEXT])
                elif block.get("type") == "tool_use":
                    await self._emit("ferramenta", describe(block.get("name", "?"), block.get("input") or {}, self.target))
        elif kind == "control_request":
            req = msg.get("request") or {}
            if req.get("subtype") == "can_use_tool":
                await self._permission(msg.get("request_id", ""), req)
        elif kind == "result":
            self.busy = False
            self.last_activity = time.time()
            if self._silent:
                self._silent = False
                await self._emit("sistema", f"Visão pronta no {TARGETS[self.target]}. Pode falar.")
            await self._emit("fim", "—")

    async def _permission(self, rid: str, req: dict) -> None:
        tool, tool_input = str(req.get("tool_name", "?")), req.get("input") or {}
        why = blocked_reason(tool, tool_input)
        if why:
            self._pending[rid] = {"tool": tool, "input": tool_input, "resumo": describe(tool, tool_input, self.target)}
            audit.record(session="visao", tool="visao_permissao", tier="sensitive", ok=False, decisao="negou sozinho", motivo=why,
                         acao=describe(tool, tool_input, self.target))
            await self._answer(rid, allow=False, message=f"O Jarvis barrou: {why}. Não tente outro caminho para o mesmo fim.")
            await self._emit("sistema", f"✘ Barrado pelo Jarvis ({why}): {describe(tool, tool_input, self.target)}")
            return
        resumo = describe(tool, tool_input, self.target)
        self._pending[rid] = {"tool": tool, "input": tool_input, "resumo": resumo}
        await self._emit("permissao", resumo, rid=rid, tool=tool)
        try:   # app fechado/em segundo plano: aviso genérico (nunca o conteúdo)
            push.approval_pending()
        except Exception:
            log.exception("aviso push da Visão falhou")

    # --- consulta pelo app -----------------------------------------------------------------------------------------------------
    def snapshot(self, after: int = 0) -> dict:
        return {"running": self.running, "busy": self.busy and self.running, "target": self.target,
                "events": [e for e in self._events if e["i"] > after],
                "pending": [{"rid": r, "tool": p["tool"], "resumo": p["resumo"]} for r, p in self._pending.items()],
                "last": self._n}

    async def wait(self, after: int, timeout: float = 20) -> dict:
        """Long-poll: responde assim que houver evento novo (ou após `timeout`)."""
        if self._n <= after and self.running:
            try:
                async with self._cond:
                    await asyncio.wait_for(self._cond.wait_for(lambda: self._n > after or not self.running), timeout)
            except asyncio.TimeoutError:
                pass
        return self.snapshot(after)


class VisaoHub:
    """Várias janelas do Visão ao mesmo tempo (como abas de terminal), cada uma no PC ou no notebook. `factory` é injetável para teste."""

    def __init__(self, factory=VisaoSession) -> None:
        self._factory = factory
        self.sessions: dict[str, VisaoSession] = {}

    @staticmethod
    def _check(vid: str) -> None:
        if not VID_RE.match(vid or ""):
            raise ValueError("Janela inválida.")

    async def start(self, vid: str = "1", target: str = "pc") -> dict:
        self._check(vid)
        if target not in TARGETS:
            return {"ok": False, "error": "Aparelho inválido: use pc ou notebook."}
        cur = self.sessions.get(vid)
        if cur and cur.running:
            return {"ok": True, "already": True}
        if sum(1 for x in self.sessions.values() if x.running) >= settings.visao_max_sessions:
            return {"ok": False, "error": f"Limite de {settings.visao_max_sessions} janelas do Visão abertas. Feche uma."}
        sess = self.sessions[vid] = self._factory(target=target)
        out = await sess.start()
        if not out.get("ok"):
            self.sessions.pop(vid, None)
        return out

    async def send(self, vid: str, text: str) -> dict:
        self._check(vid)
        sess = self.sessions.get(vid)
        return await sess.send(text) if sess else {"ok": False, "error": "Essa janela do Visão não está aberta."}

    async def approve(self, vid: str, rid: str, allow: bool) -> dict:
        self._check(vid)
        sess = self.sessions.get(vid)
        return await sess.approve(rid, allow) if sess else {"ok": False, "error": "Essa janela do Visão não está aberta."}

    async def stop(self, vid: str = "1") -> dict:
        self._check(vid)
        sess = self.sessions.get(vid)
        out = await sess.stop() if sess else {"ok": True, "was_running": False}
        if sess and not sess.running:
            self.sessions.pop(vid, None)
        return out

    async def wait(self, vid: str, after: int, timeout: float = 20) -> dict:
        self._check(vid)
        sess = self.sessions.get(vid)
        if sess is None:
            return {"running": False, "busy": False, "target": None, "events": [], "pending": [], "last": 0}
        return await sess.wait(after, timeout)

    def listing(self) -> list[dict]:
        return [{"vid": v, "target": x.target, "running": x.running, "busy": x.busy and x.running, "pending": len(x._pending)}
                for v, x in sorted(self.sessions.items())]


visao = VisaoHub()
