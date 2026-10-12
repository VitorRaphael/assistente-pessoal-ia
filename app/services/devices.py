"""Registro de aparelhos: quem existe, quanto se confia nele, o que ele sabe fazer e como falar com ele.

Hierarquia de confiança (decisão do usuário, 2026-10-12): PC > notebook > tablet > telefone. O PC não sai de casa; o
telefone sai, então é o menos confiável. O nível limita o que o aparelho pode PEDIR (`can_request`) e as capacidades
que ele oferece como ALVO (`capabilities`). As ferramentas escolhem o aparelho por aqui, em vez de assumir PC/notebook.
"""
import re
import unicodedata
from dataclasses import dataclass
from enum import IntEnum

from app.core.config import settings
from app.services.skills.base import SkillError


class Trust(IntEnum):
    PHONE = 1
    TABLET = 1  # decisão do usuário (2026-10-12): tablet = telefone (nível mais baixo); alias de PHONE
    NOTEBOOK = 3
    PC = 4


# Capacidades: o que dá para fazer NO aparelho. `script` = roda o script restrito (local no PC, SSH com comando forçado no notebook).
FILES, SITES, STATUS, SCREENS, AUDIO, INPUT, ANDROID = "files", "sites", "status", "screens", "audio", "input", "android"
# Capacidades SENSÍVEIS (exigem confirmação do usuário): escrever/apagar na pasta-caixa, notificar, abrir app.
WRITE, NOTIFY, APPS = "write", "notify", "apps"


@dataclass(frozen=True)
class Device:
    id: str
    label: str
    trust: Trust
    address: str  # IP/host da tailnet ("local" = esta máquina)
    aliases: tuple[str, ...]
    capabilities: frozenset[str]

    @property
    def runs_script(self) -> bool:
        """True se o aparelho executa o script restrito (PC direto, notebook por SSH)."""
        return self.id in ("pc", "notebook")


def _build() -> dict[str, Device]:
    return {d.id: d for d in (
        Device("pc", "PC", Trust.PC, "local",
               ("pc", "computador", "desktop", "maquina", "servidor", "jarvis", "computador principal", "torre"),
               frozenset({FILES, SITES, STATUS, SCREENS, AUDIO, INPUT, WRITE, NOTIFY, APPS})),
        Device("notebook", "notebook", Trust.NOTEBOOK, settings.sexta_notebook_host,
               ("notebook", "laptop", "note", "portatil"),
               frozenset({FILES, SITES, STATUS, SCREENS, AUDIO, INPUT, ANDROID, WRITE, NOTIFY, APPS})),
        Device("tablet", "tablet", Trust.TABLET, settings.sexta_tablet_host,
               ("tablet", "tab", "tab s10", "galaxy tab"), frozenset()),
        Device("phone", "celular", Trust.PHONE, settings.sexta_phone_host,
               ("celular", "telefone", "phone", "smartphone", "s24", "galaxy", "cel"), frozenset()),
    )}


def _key(name: str) -> str:
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", text).split())


class DeviceRegistry:
    def __init__(self) -> None:
        self._devices = _build()
        self._aliases = {_key(a): d.id for d in self._devices.values() for a in (d.id, *d.aliases)}

    def all(self) -> list[Device]:
        return sorted(self._devices.values(), key=lambda d: -d.trust)

    def get(self, name: str) -> Device:
        """'Celular', 'telefone', 'Tab' ... -> Device. Desconhecido -> SkillError."""
        found = self._aliases.get(_key(name))
        if found is None:
            raise SkillError(f"Aparelho desconhecido: {name!r}. Use: {', '.join(d.label for d in self.all())}")
        return self._devices[found]

    def with_capability(self, capability: str) -> list[str]:
        """Ids (do mais ao menos confiável) dos aparelhos que oferecem a capacidade: alimenta os `enum` das ferramentas."""
        return [d.id for d in self.all() if capability in d.capabilities]

    def target(self, name: str, capability: str) -> Device:
        """Resolve o aparelho-alvo e confere que ele sabe fazer aquilo."""
        device = self.get(name)
        if capability not in device.capabilities:
            raise SkillError(f"O {device.label} não suporta isso ({capability}). Aparelhos que suportam: "
                             f"{', '.join(self.with_capability(capability))}")
        return device

    def can_request(self, source: str, target: str) -> bool:
        """Quem pede não pode mandar em quem é MAIS confiável do que ele (o telefone não ganha o poder do PC)."""
        return self.get(source).trust >= self.get(target).trust

    async def run(self, device: Device, *parts: str) -> str:
        """Executa uma ação fixa do script restrito no aparelho (PC direto, notebook por SSH)."""
        if not device.runs_script:
            raise SkillError(f"O {device.label} não executa o script restrito")
        from app.services.skills.sexta_feira import sexta_feira  # import tardio: evita ciclo
        return await (sexta_feira._local if device.id == "pc" else sexta_feira._notebook)(*parts)


devices = DeviceRegistry()
