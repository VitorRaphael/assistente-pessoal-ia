"""Teclas e janelas do desktop (minimizar, trocar de aba, digitar) pelo teclado virtual do portal RemoteDesktop.

No Wayland só o portal injeta teclas, e exige UMA autorização na tela de cada máquina (depois fica guardada). O helper
scripts/input_portal.py mantém a sessão aberta num socket do usuário; aqui só montamos combinações de uma lista FIXA:
o LLM escolhe uma ação ou uma combinação de teclas, nunca um comando de shell.
"""
import asyncio
import base64
import json
import logging
import os
import socket
import subprocess
from pathlib import Path

from app.services.skills.base import SkillError, graphical_env

log = logging.getLogger(__name__)

HELPER = Path(__file__).resolve().parents[3] / "scripts" / "input_portal.py"
SOCK = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "jarvis-input.sock"
TYPE_MAX = 500

# Ação -> combinação (GNOME padrão; conferido com gsettings no PC e no notebook).
ACTIONS = {
    "minimizar": "super+h", "maximizar": "alt+F10", "fechar_janela": "alt+F4", "alternar_janela": "alt+Tab",
    "mostrar_area_de_trabalho": "super+d", "visao_geral": "super",
    "nova_aba": "ctrl+t", "fechar_aba": "ctrl+w", "proxima_aba": "ctrl+Tab", "aba_anterior": "ctrl+shift+Tab",
    "recarregar": "ctrl+r", "voltar": "alt+Left", "tela_cheia": "F11", "copiar": "ctrl+c", "colar": "ctrl+v",
    "selecionar_tudo": "ctrl+a",
    "apagar_caractere": "BackSpace", "apagar_palavra": "ctrl+BackSpace", "apagar_linha_terminal": "ctrl+u", "enter": "Return", "escape": "Escape", "foco_barra_endereco": "ctrl+l",
}
_MODS = {"ctrl", "shift", "alt", "super"}


def combo_for(action: str = "", teclas: str = "") -> str:
    if action:
        if action not in ACTIONS:
            raise SkillError(f"Ação desconhecida: {action}. Use uma de: {', '.join(sorted(ACTIONS))}.")
        return ACTIONS[action]
    parts = [p for p in (teclas or "").replace(" ", "").split("+") if p]
    if not parts or len(parts) > 4:
        raise SkillError("Informe uma ação ou uma combinação como ctrl+shift+t.")
    if any(p.lower() not in _MODS for p in parts[:-1]):
        raise SkillError("Só ctrl, shift, alt e super podem vir antes da tecla final.")
    return "+".join(parts)


def clean_text(text: str) -> str:
    t = str(text or "")
    if not t or len(t) > TYPE_MAX:
        raise SkillError(f"Texto vazio ou maior que {TYPE_MAX} caracteres.")
    return t


class DesktopService:
    def _send(self, line: str) -> str:
        c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        c.settimeout(15)
        try:
            c.connect(str(SOCK))
            c.sendall((line + "\n").encode())
            return c.makefile("rb").readline().decode().strip()
        finally:
            c.close()

    def _ensure(self) -> None:
        """Garante o helper rodando. Na 1ª vez o portal mostra uma janela de autorização NA TELA do PC (até 2 min)."""
        try:
            if self._send("PING") == "OK":
                return
        except OSError:
            pass
        proc = subprocess.Popen(["/usr/bin/python3", str(HELPER), "--daemon"], env=graphical_env(),
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True, text=True)
        line = proc.stdout.readline()   # {"ok": true} quando a sessão abriu, ou {"ok": false, "erro": ...}
        try:
            info = json.loads(line)
        except ValueError:
            info = {}
        if not info.get("ok"):
            raise SkillError(info.get("erro") or "Não consegui abrir o teclado virtual. Aprove o aviso na tela do PC e peça de novo.")

    def _do(self, line: str) -> None:
        self._ensure()
        reply = self._send(line)
        if reply != "OK":
            raise SkillError(f"O teclado virtual recusou: {reply}")

    async def key(self, device: str, action: str = "", teclas: str = "") -> dict:
        combo = combo_for(action, teclas)
        await self._run(device, "KEY", combo)
        return {"combinacao": combo, "dispositivo": device}

    async def type(self, device: str, text: str) -> dict:
        t = clean_text(text)
        await self._run(device, "TYPE", base64.urlsafe_b64encode(t.encode()).decode().rstrip("="))
        return {"caracteres": len(t), "dispositivo": device}

    async def _run(self, device: str, verb: str, arg: str) -> None:
        if device == "notebook":
            from app.services.skills.sexta_feira import sexta_feira
            await sexta_feira._notebook("keys", "key" if verb == "KEY" else "type", arg)
        elif device == "pc":
            await asyncio.to_thread(self._do, f"{verb} {arg}")
        else:
            raise SkillError("Dispositivo inválido: use pc ou notebook.")


desktop = DesktopService()
