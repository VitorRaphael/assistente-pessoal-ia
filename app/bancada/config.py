"""Configuração da bancada (`.bancada/bancada.toml` no projeto; sem ele, o padrão embutido)."""

from __future__ import annotations

import os
import re
import shutil
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

PADRAO = Path(__file__).parent / "padrao"
ARQUIVO = "bancada.toml"
DADOS = ".bancada"   # estado compartilhado da bancada dentro do projeto (correio, diário, tarefa, status)
_ID = re.compile(r"^[a-z][a-z0-9_-]{0,23}$")
_MODOS = {"", "default", "manual", "acceptEdits", "plan", "auto", "dontAsk"}   # bypassPermissions fica de fora de propósito


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Raia:
    id: str
    titulo: str
    programa: str
    missao: str = ""             # texto já lido do arquivo
    icone: str = "●"
    pode_editar: bool = False
    entrega_para: str = ""
    inicia_tarefa: bool = False
    papel: str = ""              # "desvios" marca a raia que recebe os desvios
    modo: str = ""               # modo de permissão do Claude (vazio = o padrão do usuário)
    argumentos: tuple[str, ...] = ()

    @property
    def cli(self) -> str:
        """Nome do programa (`claude`, `agy`, ...) sem caminho nem argumentos."""
        return Path(self.programa.split()[0]).name if self.programa.strip() else "shell"


@dataclass(frozen=True)
class Bancada:
    pasta: Path
    nome: str
    raias: tuple[Raia, ...]
    aviso_precisa: bool = False   # sem notificação automática por padrão (decisão do usuário, 2026-10-30)
    aviso_terminou: bool = False
    resumo_local: bool = False
    limite_mensagens_hora: int = 20
    origem: Path = field(default=PADRAO / ARQUIVO)

    @property
    def dados(self) -> Path:
        return self.pasta / DADOS

    @property
    def sessao(self) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", f"{self.nome}-{self.pasta.name}".lower()).strip("-")
        return f"bancada-{slug}"[:48]

    def raia(self, ref: str) -> Raia:
        """Aceita id (`edicao`), número na tela (`2`) ou título (`Edição`, sem diferença de caixa)."""
        ref = (ref or "").strip()
        if ref.isdigit() and 1 <= int(ref) <= len(self.raias):
            return self.raias[int(ref) - 1]
        for r in self.raias:
            if ref.casefold() in (r.id, r.titulo.casefold()):
                return r
        raise ConfigError(f"raia desconhecida: {ref!r} (use {', '.join(r.id for r in self.raias)} ou 1-{len(self.raias)})")

    def raia_desvios(self) -> Raia:
        for r in self.raias:
            if r.papel == "desvios":
                return r
        raise ConfigError("nenhuma raia com papel = \"desvios\" no .bancada/bancada.toml")

    def numero(self, raia: Raia) -> int:
        return self.raias.index(raia) + 1


def encontrar_pasta(inicio: Path) -> Path:
    """Sobe a partir de `inicio` até achar um projeto com bancada; senão fica no próprio `inicio`."""
    inicio = inicio.resolve()
    for p in (inicio, *inicio.parents):
        if p == Path.home() and p != inicio:
            break   # a pasta pessoal nunca é "o projeto" (um .bancada/ antigo nela engolia todas as subpastas)
        if (p / DADOS).is_dir():
            return p
    return inicio


def carregar(pasta: Path) -> Bancada:
    pasta = pasta.resolve()
    proprio = pasta / DADOS / ARQUIVO
    origem = proprio if proprio.is_file() else PADRAO / ARQUIVO
    try:
        dados = tomllib.loads(origem.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise ConfigError(f"{origem}: {e}") from e
    brutas = dados.get("raia") or []
    if not 1 <= len(brutas) <= 4:
        raise ConfigError(f"{origem}: a bancada tem de 1 a 4 raias (achei {len(brutas)})")
    raias = tuple(_raia(b, origem.parent) for b in brutas)
    ids = [r.id for r in raias]
    if len(set(ids)) != len(ids):
        raise ConfigError(f"{origem}: ids de raia repetidos")
    for r in raias:
        if r.entrega_para and r.entrega_para not in ids:
            raise ConfigError(f"{origem}: raia {r.id} entrega para {r.entrega_para!r}, que não existe")
    aviso, vigia = dados.get("aviso", {}), dados.get("vigia", {})
    return Bancada(
        pasta=pasta,
        nome=str(dados.get("nome", "Bancada")),
        raias=raias,
        aviso_precisa=bool(aviso.get("precisa_de_voce", False)),
        aviso_terminou=bool(aviso.get("terminou", False)),
        resumo_local=bool(vigia.get("resumo_local", False)),
        limite_mensagens_hora=int(vigia.get("limite_mensagens_hora", 20)),
        origem=origem,
    )


def _raia(b: dict, base: Path) -> Raia:
    rid = str(b.get("id", ""))
    if not _ID.match(rid):
        raise ConfigError(f"id de raia inválido: {rid!r} (minúsculas, números, - ou _)")
    missao = str(b.get("missao", ""))
    if missao.endswith(".md"):
        caminho = base / missao if (base / missao).is_file() else PADRAO / missao
        try:
            missao = caminho.read_text(encoding="utf-8").strip()
        except OSError as e:
            raise ConfigError(f"missão da raia {rid}: {e}") from e
    modo = str(b.get("modo", ""))
    argumentos = tuple(str(a) for a in b.get("argumentos", []))
    if modo not in _MODOS or any("dangerously" in a or "bypass" in a.lower() for a in (*argumentos, str(b.get("programa", "")))):
        raise ConfigError(f"raia {rid}: a bancada não roda IA sem permissões (modo {modo!r} / argumentos)")
    return Raia(
        id=rid,
        titulo=str(b.get("titulo", rid.title())),
        programa=str(b.get("programa", "bash")),
        missao=missao,
        icone=str(b.get("icone", "●"))[:2],
        pode_editar=bool(b.get("pode_editar", False)),
        entrega_para=str(b.get("entrega_para", "")),
        inicia_tarefa=bool(b.get("inicia_tarefa", False)),
        papel=str(b.get("papel", "")),
        modo=modo,
        argumentos=argumentos,
    )


def iniciar(pasta: Path) -> Path:
    """Copia o modelo (bancada.toml + missões) para `.bancada/` do projeto, sem sobrescrever o que já existe."""
    base = pasta / DADOS
    base.mkdir(parents=True, exist_ok=True)
    destino = base / ARQUIVO
    if not destino.exists():
        shutil.copyfile(PADRAO / ARQUIVO, destino)
    missoes = base / "missoes"
    missoes.mkdir(exist_ok=True)
    for m in (PADRAO / "missoes").glob("*.md"):
        if not (missoes / m.name).exists():
            shutil.copyfile(m, missoes / m.name)
    return destino


def _instalado(exe: str) -> bool:
    """Procura no PATH e também em ~/.local/bin (o atalho do menu não herda o PATH do terminal)."""
    extra = os.pathsep.join([str(Path.home() / ".local" / "bin"), "/usr/local/bin"])
    return shutil.which(exe) is not None or shutil.which(exe, path=extra) is not None


def sem_programas_ausentes(b: Bancada) -> tuple[Bancada, list[str]]:
    """Raia cujo programa não está instalado (ex.: `agy` no notebook) passa a usar o `claude`, com as mesmas travas de só leitura.
    Devolve também os avisos. Sem o claude também, a raia fica como está (a mesa mostra "parado")."""
    avisos, raias = [], []
    for r in b.raias:
        exe = (r.programa.split() or ["bash"])[0]
        if not _instalado(exe) and _instalado("claude") and r.cli in ("agy", "gemini"):
            avisos.append(f"'{exe}' não está instalado: a raia {r.titulo} vai usar o claude")
            r = replace(r, programa="claude", argumentos=(), modo=r.modo or "acceptEdits")
        elif not _instalado(exe):
            avisos.append(f"'{exe}' não está instalado: a raia {r.titulo} não vai abrir")
        raias.append(r)
    return replace(b, raias=tuple(raias)), avisos
