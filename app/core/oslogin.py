"""Senha do Linux como desbloqueio do app no computador (o PC não tem leitor de digital).

Confere a senha pelo mesmo mecanismo do login (`unix_chkpwd`, o helper do PAM; um usuário comum só consegue conferir a PRÓPRIA senha, então
não há sudo). A senha nunca é gravada, registrada em log nem na auditoria; erro de tentativa só diz "incorreta". Limite de tentativas por
aparelho: 5 erros seguidos travam o aparelho por 60 s, e cada nova rodada de erros dobra o tempo (até 15 min).
"""
import getpass
import subprocess
import time
from pathlib import Path

HELPERS = ("/usr/sbin/unix_chkpwd", "/sbin/unix_chkpwd")
MAX_FAILS = 5
BASE_LOCK = 60.0
MAX_LOCK = 900.0
MOBILE_MARKS = ("android", "iphone", "ipad", "mobile")


class PasswordError(Exception):
    pass


def helper() -> str | None:
    return next((h for h in HELPERS if Path(h).exists()), None)


def is_desktop_agent(user_agent: str | None) -> bool:
    """Só navegador de computador usa a senha; celular e tablet seguem com a digital deles."""
    ua = (user_agent or "").lower()
    return bool(ua) and not any(m in ua for m in MOBILE_MARKS)


class PasswordGate:
    def __init__(self, clock=time.monotonic) -> None:
        self._clock = clock
        self._state: dict[str, dict] = {}   # aparelho -> {fails, rounds, until}

    def available(self) -> bool:
        return helper() is not None

    @staticmethod
    def _check(password: str) -> bool:
        exe = helper()
        if exe is None or not password or len(password) > 256 or "\x00" in password:
            return False
        try:
            done = subprocess.run([exe, getpass.getuser(), "nullok"], input=password.encode() + b"\x00", capture_output=True, timeout=8)
        except (OSError, subprocess.SubprocessError):
            return False
        return done.returncode == 0

    def verify(self, device: str, password: str) -> None:
        """Levanta PasswordError se errada ou se o aparelho está travado por excesso de tentativas."""
        now = self._clock()
        st = self._state.setdefault(device, {"fails": 0, "rounds": 0, "until": 0.0})
        if now < st["until"]:
            raise PasswordError(f"Muitas tentativas. Aguarde {int(st['until'] - now) + 1} s.")
        if self._check(password):
            self._state.pop(device, None)
            return
        st["fails"] += 1
        if st["fails"] >= MAX_FAILS:
            st["until"] = now + min(BASE_LOCK * (2 ** st["rounds"]), MAX_LOCK)
            st["rounds"] += 1
            st["fails"] = 0
            raise PasswordError("Senha incorreta. Aparelho travado por alguns instantes.")
        raise PasswordError("Senha incorreta.")


password_gate = PasswordGate()
