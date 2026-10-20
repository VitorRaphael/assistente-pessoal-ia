"""Verificador das autorizações únicas do portal (Wayland): teclado virtual e captura de tela, no PC e no notebook.

Cada uma só pode ser concedida por um clique NA TELA da máquina; depois fica guardada num token. Este serviço só confere se os tokens
existem (não abre sessão nem mostra diálogo) e avisa enquanto o usuário ainda pode resolver, em vez de descobrir de longe."""
import asyncio
import logging
import os
from pathlib import Path

from app.core.config import settings

log = logging.getLogger(__name__)
INTERVAL = 6 * 3600
INPUT_TOKEN = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "sexta-feira" / "input-token.json"
LABEL = {"keys": "teclado virtual", "screen": "captura de tela"}


def _has(path: Path) -> bool:
    try:
        return path.stat().st_size > 0
    except OSError:
        return False


def local_state() -> dict[str, bool]:
    return {"keys": _has(INPUT_TOKEN), "screen": _has(Path(settings.screen_token_path))}


def parse_notebook(out: str) -> dict[str, bool] | None:
    """'keys=ok screen=falta' -> dict; None se o script do notebook é antigo (não tem `perms status`)."""
    pairs = dict(p.split("=", 1) for p in out.split() if "=" in p)
    if set(pairs) != {"keys", "screen"}:
        return None
    return {k: v == "ok" for k, v in pairs.items()}


class PermissionsCheck:
    def __init__(self) -> None:
        self.last: dict = {}
        self._warned: set[str] = set()

    async def check(self) -> dict:
        from app.services.skills.sexta_feira import sexta_feira
        result: dict = {"pc": {"reachable": True, "perms": local_state()}}
        try:
            result["notebook"] = {"reachable": True, "perms": parse_notebook(await sexta_feira._notebook("perms", "status"))}
        except Exception as exc:  # noqa: BLE001  notebook desligado ou script antigo: não vira falso alarme
            old_script = "ação não permitida" in str(exc)   # o notebook responde, mas o script dele ainda não tem `perms status`
            result["notebook"] = {"reachable": old_script, "perms": None, "error": str(exc)}
        result["missing"] = [f"{dev}:{k}" for dev in ("pc", "notebook") for k, ok in (result[dev]["perms"] or {}).items() if not ok]
        result["notebook_unverified"] = result["notebook"]["reachable"] and result["notebook"]["perms"] is None
        self.last = result
        return result

    @staticmethod
    def describe(missing: list[str]) -> str:
        names = [f"{LABEL[k]} no {'PC' if d == 'pc' else 'notebook'}" for d, k in (m.split(":") for m in missing)]
        return "Falta autorizar na tela: " + ", ".join(names) + ". Faça isso enquanto estiver perto da máquina."

    async def run_forever(self) -> None:
        from app.services.push import push
        while True:
            try:
                res = await self.check()
                new = set(res["missing"]) - self._warned
                if new:
                    self._warned |= set(res["missing"])
                    log.warning("permissões do portal: %s", self.describe(res["missing"]))
                    await push.send("perms", "Jarvis", "Falta uma autorização na tela do PC ou do notebook. Abra o app para ver.")
                self._warned &= set(res["missing"])   # resolvido: se faltar de novo, avisa de novo
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("verificador de permissões falhou")
            await asyncio.sleep(INTERVAL)


permissions = PermissionsCheck()
