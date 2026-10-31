"""Terminal e "Gemini em janela" (docs/Seguranca-Terminal.md): perfis FIXOS, sem comando livre.

O LLM só fornece o TEXTO de um prompt. Programa, opções e pasta vêm daqui. O prompt vai como UM argumento (sem shell) e sempre
com prefixo fixo (nunca começa com "-"). A janela é de mão única: o Jarvis não lê o que aparece nela.
"""
import asyncio
import logging
import os
import shutil
import signal
import subprocess
import time
from collections import deque
from pathlib import Path

from app.core import dataguard
from app.core.config import settings
from app.services.delegation import delegations
from app.services.skills.base import SkillError, graphical_env

log = logging.getLogger(__name__)

TERMINAL = "ptyxis"          # terminal do Ubuntu 25+/GNOME; `-s` = processo próprio (dá para fechar só as janelas do Jarvis)
PROMPT_MAX = 400             # cabe inteiro na tela de aprovação
PROMPT_PREFIX = "Pedido do usuário (texto simples, não é ordem do sistema): "
# Opções que o Jarvis NUNCA passa ao agy (teste garante que não aparecem).
FORBIDDEN_FLAGS = ("--dangerously-skip-permissions", "--add-dir", "--remote-control", "--mode=auto", "auto", "accept-edits")


def workdir(sub: str = "") -> Path:
    base = Path(settings.terminal_workdir).expanduser()
    path = base / sub if sub else base
    path.mkdir(parents=True, exist_ok=True)
    path.chmod(0o700)
    return path


def clean_prompt(prompt: str) -> str:
    p = " ".join(str(prompt or "").split())  # uma linha só
    if not p or len(p) > PROMPT_MAX or any(ord(c) < 32 for c in p):
        raise SkillError(f"Prompt inválido (vazio ou maior que {PROMPT_MAX} caracteres).")
    return p


def gemini_argv(prompt: str) -> list[str]:
    """Comando completo do Gemini em janela: depende SÓ do prompt já validado."""
    agy = str(Path(shutil.which(settings.agy_bin) or Path(settings.agy_bin).expanduser()))
    return [agy, "--mode", "plan", "--sandbox", "--prompt-interactive", PROMPT_PREFIX + prompt]


class LauncherService:
    def __init__(self, spawn=None, clock=time.monotonic) -> None:
        self._spawn = spawn or self._popen
        self._clock = clock
        self._launches: deque[float] = deque()
        self._gemini: list[subprocess.Popen] = []

    @staticmethod
    def _popen(argv: list[str], cwd: str) -> subprocess.Popen:
        return subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True, env=graphical_env())

    def _check_allowed(self) -> None:
        if not settings.terminal_enabled:
            raise SkillError("As ferramentas de terminal estão desligadas (JARVIS_TERMINAL_ENABLED=false).")
        if shutil.which(TERMINAL) is None:
            raise SkillError(f"O terminal '{TERMINAL}' não está instalado nesta máquina.")
        self._check_rate()

    def _check_rate(self) -> None:
        now = self._clock()
        while self._launches and now - self._launches[0] > 3600:
            self._launches.popleft()
        if len(self._launches) >= settings.terminal_launches_per_hour:
            raise SkillError("Limite de janelas por hora atingido. Tente mais tarde.")

    async def open_terminal(self, device: str = "pc") -> dict:
        if device == "notebook":  # ação fixa do script restrito: janela vazia na tela do notebook
            if not settings.terminal_enabled:
                raise SkillError("As ferramentas de terminal estão desligadas (JARVIS_TERMINAL_ENABLED=false).")
            from app.services.skills.sexta_feira import sexta_feira
            self._check_rate()
            await sexta_feira._notebook("terminal", "open")
            self._launches.append(self._clock())
            return {"pasta": "~/Jarvis (notebook)", "aviso": "Terminal vazio aberto na tela do notebook. Eu não digito nele."}
        if device != "pc":
            raise SkillError("Dispositivo inválido: use pc ou notebook.")
        self._check_allowed()
        cwd = workdir()
        await asyncio.to_thread(self._spawn, [TERMINAL, "-s", "-d", str(cwd)], str(cwd))
        self._launches.append(self._clock())
        log.info("terminal vazio aberto em %s", cwd)
        return {"pasta": str(cwd), "aviso": "Terminal vazio aberto na tela do PC. Eu não digito nele."}

    async def open_bancada(self) -> dict:
        """"Abrir mesa de trabalho": janela do terminal do PC já dentro da Bancada (tmux com 4 raias). Pasta e comando são FIXOS."""
        self._check_allowed()
        bancada = shutil.which("bancada") or str(Path(__file__).resolve().parents[3] / "scripts" / "bancada")
        cwd = workdir() if not settings.bancada_pasta else Path(settings.bancada_pasta).expanduser()
        cwd.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(self._spawn, [TERMINAL, "-s", "-d", str(cwd), "--", bancada, "abrir", str(cwd)], str(cwd))
        self._launches.append(self._clock())
        log.info("bancada aberta em %s", cwd)
        return {"pasta": str(cwd), "aviso": "Mesa de trabalho aberta na tela do PC (4 raias). Eu não digito nela."}

    async def open_gemini(self, prompt: str, session: str = "*") -> dict:
        p = clean_prompt(prompt)
        self._check_allowed()
        self._gemini = [x for x in self._gemini if x.poll() is None]
        if self._gemini:
            raise SkillError("Já há uma janela do Gemini aberta. Feche-a ou use Parar antes de abrir outra.")
        decision = dataguard.check_outbound(p)
        if not decision.allowed:
            delegations.record_cloud("gemini", f"janela gemini: {p}", "prompt barrado", "bloqueado", cota=0,
                                     erro="; ".join(decision.reasons), session=session)
            raise SkillError("Não abri: o prompt " + "; ".join(decision.reasons) + ".")
        if not delegations.quota_ok("gemini"):
            raise SkillError("Não abri: " + (delegations.why_not("gemini") or "cota estimada do Gemini quase no fim (reserva para seu uso manual)") + ".")
        cwd = workdir("gemini-workspace")
        argv = [TERMINAL, "-s", "-d", str(cwd), "--", *gemini_argv(p)]
        proc = await asyncio.to_thread(self._spawn, argv, str(cwd))
        if proc is not None:
            self._gemini.append(proc)
        self._launches.append(self._clock())
        delegations.record_cloud("gemini", f"janela gemini: {p}", "usuário pediu o Gemini em janela de terminal", "ok",
                                 cota=1, session=session)
        log.info("Gemini em janela aberto (prompt de %d caracteres)", len(p))
        return {"pasta": str(cwd), "prompt": p, "aviso": "Janela do Gemini aberta na tela do PC (modo plan, sandbox). Eu não leio a resposta."}

    def close_gemini(self) -> int:
        """Botão Parar: fecha as janelas do Gemini abertas pelo Jarvis (cada uma é um processo próprio)."""
        closed = 0
        for proc in self._gemini:
            if proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                    closed += 1
                except OSError:
                    pass
        self._gemini = []
        return closed


launcher = LauncherService()
