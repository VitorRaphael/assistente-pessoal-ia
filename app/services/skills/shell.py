"""Comandos pelo telefone aos terminais do PC e do notebook (docs/Plano-Comandos-pelo-Telefone.md).

NÃO é ferramenta do agente: só a rota `/terminal/run` chama isto, depois da digital do usuário. O LLM nunca fornece nem lê comandos.
- `classify` separa o que NUNCA roda (`blocked`), o que pede a digital DE NOVO mesmo com a conversa destravada (`stepup`) e o normal.
- PC: `bash -c` sem TTY, ambiente sem variáveis JARVIS_*, pasta ~/Jarvis, tempo e saída limitados, grupo de processos morto no fim.
- Notebook: ação fixa `exec` do script restrito com SELO assinado por este PC (HMAC, vale 60 s, uso único): a chave SSH do Jarvis sozinha
  não executa nada lá.
- A saída vai só ao celular (streaming), nunca ao LLM; a auditoria guarda o comando (mascarado) e o código de saída.
"""
import asyncio
import base64
import hashlib
import hmac
import os
import re
import secrets
import signal
import time
from collections.abc import AsyncIterator
from pathlib import Path

from app.core.config import settings
from app.core.security import audit
from app.services.skills.base import SkillError

COMMAND_MAX = 2000
SEAL_TTL = 60

# NUNCA roda (mesmo com digital): destrói o sistema ou baixa-e-executa sem ver.
_HOME = r"(?:/|~/?|\$HOME/?|\$\{HOME\}/?|/\*|~/\*)"
BLOCKED = [
    (rf"\brm\s+(?:-\S+\s+)*(?:-\w*[rR]\w*|--recursive)\s+(?:-\S+\s+)*{_HOME}(\s|$)", "apagar a raiz ou a pasta pessoal inteira"),
    (r"\bmkfs(\.\w+)?\b", "formatar disco"),
    (r"\bdd\b[^|;&]*\bof=/dev/", "gravar direto em disco"),
    (r">\s*/dev/(sd|nvme|mmcblk|vd)\w*", "gravar direto em disco"),
    (r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:", "fork bomb"),
    (r"\b(curl|wget)\b[^|;&]*\|\s*(sudo\s+)?(ba|z|da)?sh\b", "baixar e executar sem ler (curl | sh)"),
    (r"\b(curl|wget)\b[^|;&]*\|\s*(sudo\s+)?(python3?|perl|ruby|node|php)\b", "baixar e executar sem ler"),
    (r"\b(ba|z|da)?sh\s+<\(\s*(curl|wget)\b|\bsource\s+<\(\s*(curl|wget)\b", "baixar e executar sem ler"),
    (r"\b(shred|wipefs)\b", "destruir dados"),
]
# Pede a digital de novo (step-up): mexe em privilégio, apaga em lote, desliga, toca em chaves/segredos, ou está ofuscado.
# Heurística por texto: o comando é testado como veio E sem aspas/barras (pega s''udo, r\m, 'rm'); o que não dá para analisar sobe de nível.
STEPUP = [
    (r"\bsudo\b|\bsu\b\s|\bdoas\b|\bpkexec\b", "usa privilégio de administrador"),
    (r"\brm\s+(-\w*\s+)*(-\w*r|--recursive)", "apaga pastas inteiras (rm -r)"),
    (r"\b(shutdown|reboot|poweroff|halt)\b|\bsystemctl\s+(\S+\s+)*(poweroff|reboot|halt|suspend)\b", "desliga ou reinicia a máquina"),
    (r"\bsystemctl\s+(\S+\s+)*(stop|disable|mask|kill)\b|\bkillall\b|\bpkill\b|\bkill\b", "para serviços ou processos"),
    (r"\b(chmod|chown)\s+(\S+\s+)*(-\w*R|--recursive)", "muda permissões em lote"),
    (r"\bdd\b|\btruncate\b|\bfind\b.*\s-(delete|exec)\b", "grava ou apaga em lote"),
    (r"\.ssh|\.gnupg|\.env\b|authorized_keys|id_(rsa|ed25519)|\bdata\b|auth_key|exec[-_]secret|local_token|passkeys|sexta-feira",
     "toca em chaves ou segredos"),
    (r"[~/]\.\S*[?*\[]", "caminho oculto com curinga (pode alcançar chaves)"),
    (r"\bgit\s+(push\s+.*(--force|-f\b)|reset\s+--hard|clean\s+-\w*[fd])", "reescreve ou apaga histórico/arquivos do git"),
    (r"\b(apt|apt-get|dpkg|snap|flatpak|pip3?)\s+(\S+\s+)*(install|remove|purge|uninstall)\b", "instala ou remove software"),
    (r"\bcrontab\b|\bcron\b|\bat\s+\S|/etc/", "agenda tarefas ou mexe em /etc"),
    (r"\b(nc|ncat|socat)\b.*\s-\w*e\b|/dev/tcp/", "abre conexão remota"),
]
# Texto que o analisador não consegue ler com segurança: comando montado em tempo de execução. Testado só no texto ORIGINAL.
OBFUSCATED = [
    (r"\$\(|`|<\(|\beval\b|\bbase64\b|\bxxd\b", "comando montado em tempo de execução"),
    (r"\b(?:ba|z|da)?sh\s+-\w*c\b|\b(?:python3?|perl|ruby|node|php)\s+-\w*[ce]\b", "código embutido em outro interpretador"),
    (r"\w(?:''|\"\")\w|[A-Za-z]\\[A-Za-z]", "palavra partida por aspas ou barra"),
    (r"(?:^|[;&|(]\s*)\$\{?\w+\}?(\s|$)", "executa o conteúdo de uma variável"),
]


def classify(command: str) -> dict:
    """{'level': 'blocked'|'stepup'|'normal', 'reason': str}. Heurística de segurança por texto: ajuda a evitar erro e abuso casual,
    não substitui a digital nem o limite de usuário do sistema."""
    plain = re.sub(r"[\\'\"]", "", command)  # "s''udo", "r\\m", "'rm'" viram "sudo", "rm", "rm"
    texts = (command, plain)
    for pattern, why in BLOCKED:
        if any(re.search(pattern, t) for t in texts):
            return {"level": "blocked", "reason": why}
    for pattern, why in STEPUP:
        if any(re.search(pattern, t) for t in texts):
            return {"level": "stepup", "reason": why}
    for pattern, why in OBFUSCATED:
        if re.search(pattern, command):
            return {"level": "stepup", "reason": why}
    return {"level": "normal", "reason": ""}


def clean_command(command: str) -> str:
    c = str(command or "").strip()
    if not c or len(c) > COMMAND_MAX or "\x00" in c:
        raise SkillError(f"Comando inválido (vazio ou maior que {COMMAND_MAX} caracteres).")
    return c


def _b64(data: str) -> str:
    return base64.urlsafe_b64encode(data.encode()).decode().rstrip("=")


def exec_secret() -> bytes:
    path = Path(settings.shell_exec_secret_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    return path.read_text().strip().encode()


def seal(command: str, now: float | None = None, nonce: str | None = None) -> tuple[str, str, str, str]:
    """(validade, nonce, selo, comando em base64url): o selo cobre validade+nonce+comando; o notebook confere antes de executar."""
    exp = str(int((time.time() if now is None else now) + SEAL_TTL))
    nonce = nonce or secrets.token_hex(8)
    b = _b64(command)
    mac = hmac.new(exec_secret(), f"{exp}.{nonce}.{b}".encode(), hashlib.sha256).hexdigest()
    return exp, nonce, mac, b


def child_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("JARVIS_") and "TOKEN" not in k and "SECRET" not in k}
    env["TERM"] = "dumb"
    return env


class ShellService:
    def __init__(self) -> None:
        self._procs: dict[int, asyncio.subprocess.Process] = {}
        self._recent: list[float] = []

    def _check_rate(self) -> None:
        now = time.monotonic()
        self._recent = [t for t in self._recent if now - t < 60]
        if len(self._recent) >= 30 or len(self._procs) >= 3:
            raise SkillError("Muitos comandos ao mesmo tempo ou por minuto. Espere um pouco.")
        self._recent.append(now)

    async def _argv(self, target: str, command: str) -> tuple[list[str], str | None]:
        if target == "pc":
            cwd = Path(settings.terminal_workdir).expanduser()
            cwd.mkdir(parents=True, exist_ok=True)
            return ["bash", "--noprofile", "--norc", "-c", command], str(cwd)
        if target == "notebook":
            from app.services.skills.sexta_feira import sexta_feira
            exp, nonce, mac, b = seal(command)
            return sexta_feira._ssh_argv(f"exec run {exp} {nonce} {mac} {b}"), None
        raise SkillError("Aparelho inválido: use pc ou notebook.")

    async def run(self, target: str, command: str, session: str = "*", device: str = "?") -> AsyncIterator[str]:
        """Gera a saída (texto) aos poucos; o último pedaço é '[saiu com código N]'. Quem chama já conferiu a digital."""
        if not settings.terminal_enabled:
            raise SkillError("As ferramentas de terminal estão desligadas (JARVIS_TERMINAL_ENABLED=false).")
        command = clean_command(command)
        verdict = classify(command)
        if verdict["level"] == "blocked":
            audit.record(tool="terminal_run", status="blocked", target=target, command=command, reason=verdict["reason"], session=session, device=device)
            raise SkillError(f"Comando barrado: {verdict['reason']}.")
        self._check_rate()
        argv, cwd = await self._argv(target, command)
        proc = await asyncio.create_subprocess_exec(
            *argv, cwd=cwd, env=child_env() if target == "pc" else None, stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, start_new_session=True)
        self._procs[proc.pid] = proc
        audit.record(tool="terminal_run", status="started", target=target, command=command, level=verdict["level"], session=session, device=device)
        yield f"$ {command}\n"  # eco do comando: também faz os cabeçalhos HTTP saírem sem esperar a primeira linha de saída
        limit, sent, deadline = settings.shell_output_max_bytes, 0, time.monotonic() + settings.shell_timeout_seconds
        code: int | None = None
        cut = False   # interrompido por nós (tempo/saída): mata já, em vez de esperar 5 s a mais
        try:
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    yield "\n[tempo esgotado: comando interrompido]\n"
                    cut = True
                    break
                try:
                    chunk = await asyncio.wait_for(proc.stdout.read(4096), timeout=min(left, 5))
                except asyncio.TimeoutError:
                    continue
                if not chunk:
                    break
                sent += len(chunk)
                if sent > limit:
                    yield "\n[saída grande demais: comando interrompido]\n"
                    cut = True
                    break
                yield chunk.decode(errors="replace")
            code = await self._finish(proc, kill=cut)
            yield f"\n[saiu com código {code}]\n"
        finally:
            await self._finish(proc, kill=True)
            self._procs.pop(proc.pid, None)
            audit.record(tool="terminal_run", status="finished", target=target, exit=code, session=session, device=device)

    @staticmethod
    async def _finish(proc: asyncio.subprocess.Process, kill: bool = False) -> int | None:
        if proc.returncode is None and kill:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
        try:
            return await asyncio.wait_for(proc.wait(), timeout=3 if kill else 5)
        except asyncio.TimeoutError:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
            return None

    def stop_all(self) -> int:
        """Botão Parar: mata todos os comandos em andamento (grupo de processos)."""
        n = 0
        for proc in list(self._procs.values()):
            if proc.returncode is None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                    n += 1
                except OSError:
                    pass
        return n


shell = ShellService()
