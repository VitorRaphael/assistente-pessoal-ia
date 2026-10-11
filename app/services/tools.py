"""Ferramentas que o LLM pode invocar (function calling) e o registro que as executa."""
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.services.lighting import LightingError, lighting
from app.services.skills.base import SkillError
from app.services.skills.media import ACTIONS, media, spotify_search_url
from app.services.skills.sexta_feira import sexta_feira
from app.services.skills.system import APPS, system

log = logging.getLogger(__name__)

Handler = Callable[..., Awaitable[dict]]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict  # JSON Schema dos argumentos
    handler: Handler

    def schema(self) -> dict:
        """Formato esperado pelo campo `tools` do Ollama."""
        return {
            "type": "function",
            "function": {"name": self.name, "description": self.description, "parameters": self.parameters},
        }


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def names(self) -> set[str]:
        return set(self._tools)

    def schemas(self) -> list[dict]:
        return [t.schema() for t in self._tools.values()]

    async def execute(self, name: str, arguments: dict | str | None) -> dict:
        """Executa a ferramenta. Nunca levanta: o erro volta como resultado para o LLM explicar ao usuário."""
        tool = self._tools.get(name)
        if tool is None:
            return {"ok": False, "error": f"Ferramenta desconhecida: {name}"}
        try:
            if isinstance(arguments, str):  # alguns modelos mandam os argumentos como texto JSON
                arguments = json.loads(arguments or "{}")
            return await tool.handler(**(arguments or {}))
        except (LightingError, SkillError) as exc:
            return {"ok": False, "error": str(exc)}
        except (TypeError, ValueError) as exc:  # argumentos faltando, tipo errado ou fora da faixa
            return {"ok": False, "error": f"Argumentos inválidos: {exc}"}
        except Exception as exc:  # uma ferramenta com bug não pode derrubar o laço
            log.exception("falha inesperada na ferramenta %s", name)
            return {"ok": False, "error": f"Erro interno: {exc!r}"}


# --- Iluminação da RAM -------------------------------------------------------------------------

def _channel(name: str, value) -> int:
    n = int(value)
    if not 0 <= n <= 255:
        raise ValueError(f"{name} deve estar entre 0 e 255 (recebido {n})")
    return n


async def _set_ram_color(r, g, b) -> dict:
    rgb = (_channel("r", r), _channel("g", g), _channel("b", b))
    modules = await lighting.set_color(*rgb)
    return {"ok": True, "color": {"r": rgb[0], "g": rgb[1], "b": rgb[2]}, "modules": modules}


async def _set_ram_mode(mode) -> dict:
    modules = await lighting.set_mode(str(mode))
    return {"ok": True, "mode": str(mode), "modules": modules}


async def _turn_off_ram() -> dict:
    return {"ok": True, "modules": await lighting.off()}


async def _get_ram_status() -> dict:
    return {"ok": True, **await lighting.status()}


# --- Sistema operacional -----------------------------------------------------------------------

async def _open_application(name) -> dict:
    return {"ok": True, "opened": await system.open_application(str(name))}


async def _open_url(url) -> dict:
    return {"ok": True, "opened": await system.open_url(str(url))}


# --- Mídia ------------------------------------------------------------------------------------

async def _media_control(action) -> dict:
    return {"ok": True, **await media.control(str(action))}


async def _media_now_playing() -> dict:
    return {"ok": True, **await media.now_playing()}


async def _search_music(query) -> dict:
    return {"ok": True, "opened": await system.open_url(spotify_search_url(str(query)))}


# --- Protocolo Sexta Feira -----------------------------------------------------------------------

async def _sexta_feira_on() -> dict:
    result = await sexta_feira.activate()
    return {"ok": result["active"], **result}


async def _sexta_feira_off() -> dict:
    return {"ok": True, **await sexta_feira.deactivate()}


async def _sexta_feira_configure(order) -> dict:
    return {"ok": True, **await sexta_feira.configure(order)}


async def _sexta_feira_status() -> dict:
    return {"ok": True, **sexta_feira.status()}


async def _turn_off_screens() -> dict:
    result = await sexta_feira.screens_off()
    return {"ok": any(r["ok"] for r in result["components"].values()), **result}


def build_default_registry() -> ToolRegistry:
    registry = ToolRegistry()

    async def _list_commands() -> dict:
        """Catálogo vivo: sai do próprio registro, então nunca fica desatualizado em relação às ferramentas reais."""
        return {"ok": True, "commands": [{"name": t.name, "description": t.description} for t in registry._tools.values()]}

    registry.register(Tool(
        name="set_ram_color",
        description=(
            "Define uma cor fixa nas luzes RGB da memória RAM. Converta o nome da cor pedida "
            "(ex.: vermelho, azul-claro, rosa) para valores RGB de 0 a 255."
        ),
        parameters={
            "type": "object",
            "properties": {
                "r": {"type": "integer", "minimum": 0, "maximum": 255, "description": "Vermelho"},
                "g": {"type": "integer", "minimum": 0, "maximum": 255, "description": "Verde"},
                "b": {"type": "integer", "minimum": 0, "maximum": 255, "description": "Azul"},
            },
            "required": ["r", "g", "b"],
        },
        handler=_set_ram_color,
    ))
    registry.register(Tool(
        name="set_ram_mode",
        description=(
            "Troca o efeito de iluminação da RAM (ex.: Breathing, Rainbow, Direct). "
            "Se não souber os modos disponíveis, consulte antes com get_ram_status."
        ),
        parameters={
            "type": "object",
            "properties": {"mode": {"type": "string", "description": "Nome do modo, como em get_ram_status"}},
            "required": ["mode"],
        },
        handler=_set_ram_mode,
    ))
    registry.register(Tool(
        name="turn_off_ram_lights",
        description="Desliga todos os LEDs da memória RAM.",
        parameters={"type": "object", "properties": {}},
        handler=_turn_off_ram,
    ))
    registry.register(Tool(
        name="get_ram_status",
        description="Lista os módulos de RAM detectados, o número de LEDs e os modos de iluminação disponíveis.",
        parameters={"type": "object", "properties": {}},
        handler=_get_ram_status,
    ))
    registry.register(Tool(
        name="open_application",
        description=(
            "Abre um aplicativo no computador do usuário. Só funciona com os apps permitidos: "
            + ", ".join(sorted(APPS)) + ". Para abrir sites, use open_url."
        ),
        parameters={
            "type": "object",
            "properties": {"name": {"type": "string", "description": "Nome do app, ex.: calculadora, arquivos"}},
            "required": ["name"],
        },
        handler=_open_application,
    ))
    registry.register(Tool(
        name="open_url",
        description=(
            "Abre um site no navegador do computador do usuário. Sites conhecidos: Gemini = "
            "https://gemini.google.com, Claude = https://claude.ai/new, Google = https://www.google.com, "
            "YouTube = https://www.youtube.com, Gmail = https://mail.google.com."
        ),
        parameters={
            "type": "object",
            "properties": {"url": {"type": "string", "description": "Endereço completo http(s)://..."}},
            "required": ["url"],
        },
        handler=_open_url,
    ))
    registry.register(Tool(
        name="media_control",
        description=(
            "Controla o player de música/vídeo que já está aberto no computador (Spotify, navegador, VLC...): "
            "play, pause, toggle (alterna), next (próxima), previous (anterior), stop."
        ),
        parameters={
            "type": "object",
            "properties": {"action": {"type": "string", "enum": list(ACTIONS), "description": "Ação de reprodução"}},
            "required": ["action"],
        },
        handler=_media_control,
    ))
    registry.register(Tool(
        name="media_now_playing",
        description="Diz qual música/faixa está tocando agora (título, artista, álbum, player e se está tocando ou pausado).",
        parameters={"type": "object", "properties": {}},
        handler=_media_now_playing,
    ))
    registry.register(Tool(
        name="search_music",
        description=(
            "Abre a busca do Spotify no navegador para uma música, artista ou playlist. NÃO dá play sozinho: o "
            "usuário clica na faixa. Depois que algo estiver tocando, use media_control."
        ),
        parameters={
            "type": "object",
            "properties": {"query": {"type": "string", "description": "O que procurar, ex.: 'Legião Urbana'"}},
            "required": ["query"],
        },
        handler=_search_music,
    ))
    registry.register(Tool(
        name="sexta_feira_on",
        description=(
            "Ativa o protocolo Sexta Feira (também mantém as telas do PC e do notebook ligadas): junta os aparelhos do usuário (PC, notebook, tablet, celular) numa mesa só. "
            "A mesa é o notebook: o áudio do PC toca no fone do notebook, o teclado e o mouse do notebook controlam o PC e o tablet/celular abrem em janelas no notebook. "
            "Use para 'ativar/ligar/iniciar a Sexta Feira' (ou o protocolo Sexta Feira)."
        ),
        parameters={"type": "object", "properties": {}},
        handler=_sexta_feira_on,
    ))
    registry.register(Tool(
        name="sexta_feira_off",
        description="Desativa o protocolo Sexta Feira e devolve cada aparelho ao normal (áudio, teclado e mouse). Use para 'desativar/desligar/encerrar a Sexta Feira'.",
        parameters={"type": "object", "properties": {}},
        handler=_sexta_feira_off,
    ))
    registry.register(Tool(
        name="sexta_feira_configure",
        description=(
            "Define a posição dos aparelhos na mesa, da ESQUERDA para a DIREITA (o mouse atravessa a borda da tela nessa ordem). "
            "Só funciona com a Sexta Feira ativa. Se o usuário pedir 'configurar Sexta Feira' sem dizer a ordem, NÃO chame esta "
            "ferramenta: pergunte a ordem. Aparelhos: pc, notebook, tablet, celular. O PC deve estar na lista."
        ),
        parameters={
            "type": "object",
            "properties": {"order": {
                "type": "array", "items": {"type": "string"},
                "description": "Aparelhos da esquerda para a direita, ex.: [\"notebook\", \"pc\", \"tablet\"]",
            }},
            "required": ["order"],
        },
        handler=_sexta_feira_configure,
    ))
    registry.register(Tool(
        name="sexta_feira_status",
        description="Diz se a Sexta Feira está ativa, a ordem atual dos aparelhos e o que está em execução.",
        parameters={"type": "object", "properties": {}},
        handler=_sexta_feira_status,
    ))
    registry.register(Tool(
        name="desligar_telas",
        description=(
            "Apaga agora as telas do PC e do notebook. Com a Sexta Feira ativa as telas NÃO apagam sozinhas; este é o jeito "
            "de apagá-las (além de desativar a Sexta Feira). Use para 'desligar as telas/monitores'."
        ),
        parameters={"type": "object", "properties": {}},
        handler=_turn_off_screens,
    ))
    registry.register(Tool(
        name="listar_comandos",
        description="Lista todos os comandos (ferramentas) que o Jarvis sabe executar e o que cada um faz. Use para 'o que você sabe fazer', 'quais comandos existem', 'ajuda'.",
        parameters={"type": "object", "properties": {}},
        handler=_list_commands,
    ))
    return registry
