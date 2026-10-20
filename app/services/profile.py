"""Perfil do usuário: o que o Jarvis sabe sobre quem manda nele (gostos, rotina, jeito de falar).

Os arquivos ficam em `Sobre Mim/*.md` (escritos pelo usuário; NÃO vão ao git, ver .gitignore; os modelos em `Sobre Mim/modelo/` vão). Só as linhas
preenchidas (`- Chave: valor`) entram no prompt do modelo LOCAL, dentro de um teto de caracteres; nada disso sai do PC.
`anotacoes.md` é o único arquivo que o Jarvis escreve (ferramenta `anotar_sobre_mim`, a pedido do usuário).
"""
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.core.config import settings

PROFILE_MAX_CHARS = 2600   # ≈ 850 tokens: cabe na janela de 8k do modelo local sem espremer o histórico
NOTES_FILE = "anotacoes.md"
NOTE_MAX = 300
_SECRET = re.compile(r"\b(senha|password|token|cpf|cart[aã]o|chave privada|segredo)\b", re.I)
_WEEKDAYS = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo")
TZ = ZoneInfo("America/Sao_Paulo")


class ProfileError(Exception):
    pass


# Categoria -> arquivo. A primeira que casar vence (identidade antes de gostos, etc.); sem pista vai para as anotações.
_CATEGORIES: tuple[tuple[str, str, re.Pattern], ...] = tuple((f, label, re.compile(rx, re.I)) for f, label, rx in (
    ("01-identidade.md", "Identidade", r"\b(meu nome|me chamo|me chama\w*|tenho \d+ anos|anos de idade|moro|nasci|sou (de|formad|estudante|desenvolvedor)|minha (idade|cidade|profiss[aã]o))\b"),
    ("04-comunicacao-e-humor.md", "Comunicação e humor", r"\b(humor|piada|ironia|sarcasmo|tom de|me (chame|trate)|me irrita|resposta\w* (curta|longa|direta)|fala\w* (direto|formal)|prefiro que (voc[eê]|responda|fale))\b"),
    ("03-rotina-e-trabalho.md", "Rotina e trabalho", r"\b(acordo|durmo|rotina|trabalh\w+|projeto\w*|estudo|estudar|faculdade|curso|hor[aá]rio|foco|reuni[aã]o|programo|c[oó]digo)\b"),
    ("02-gostos.md", "Gostos", r"\b(gosto|amo|adoro|favorit\w+|curto|ou[cç]o|assisto|m[uú]sicas?|banda|cantor\w*|comida|cor|filme|s[eé]rie|jogo\w*|canal|influenc\w+|youtuber|time|hobby)\b"),
    ("05-opinioes-e-valores.md", "Opiniões e valores", r"\b(acho|penso|opini[aã]o|acredito|valorizo|detesto|odeio|nunca|jamais|importante|defendo)\b"),
))
_HEADERS = {"01-identidade.md": "# Identidade", "02-gostos.md": "# Gostos", "03-rotina-e-trabalho.md": "# Rotina e trabalho",
            "04-comunicacao-e-humor.md": "# Comunicação e humor", "05-opinioes-e-valores.md": "# Opiniões e valores", NOTES_FILE: "# Outras anotações"}
SOBRE_MIM = re.compile(r"^\s*sobre\s+mim\s*[:,.\-–—]*\s*(.+)$", re.I | re.S)


def classify(text: str) -> tuple[str, str]:
    """(arquivo, rótulo) da categoria do fato; sem pista, 'Outras anotações'."""
    for fname, label, rx in _CATEGORIES:
        if rx.search(text):
            return fname, label
    return NOTES_FILE, "Outras anotações"


def _dir() -> Path:
    return Path(settings.profile_dir)


def _filled(line: str) -> bool:
    """Linha de dado preenchida: `- Chave: valor` com valor, ou texto livre; comentários e modelos vazios ficam de fora."""
    s = line.strip()
    if not s or s.startswith(("<!--", "#", "//")):
        return False
    if s.startswith("-") and ":" in s:
        return bool(s.split(":", 1)[1].strip())
    return True


class Profile:
    def __init__(self) -> None:
        self._cache: tuple[tuple, str] | None = None

    def _files(self) -> list[Path]:
        d = _dir()
        return sorted(p for p in d.glob("*.md") if p.name.lower() != "readme.md") if d.is_dir() else []

    def text(self) -> str:
        """Perfil compacto para o prompt ('' se nada foi preenchido). Reler só quando um arquivo mudar."""
        files = self._files()
        stamp = tuple((p.name, p.stat().st_mtime_ns) for p in files)
        if self._cache and self._cache[0] == stamp:
            return self._cache[1]
        parts: list[str] = []
        for p in files:
            lines = [ln.rstrip() for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if _filled(ln)]
            if lines:
                title = p.stem.split("-", 1)[-1].replace("-", " ").capitalize() if p.stem[:2].isdigit() else p.stem.capitalize()
                parts.append(f"[{title}]\n" + "\n".join(lines))
        out = "\n".join(parts)
        if len(out) > PROFILE_MAX_CHARS:   # anotações novas ficam no fim: corta o começo das mais antigas só se estourar
            out = out[:PROFILE_MAX_CHARS].rsplit("\n", 1)[0]
        self._cache = (stamp, out)
        return out

    def add_note(self, text: str) -> str:
        return self.remember(text)[0]

    def remember(self, text: str) -> tuple[str, str]:
        """Organiza o fato na categoria certa da pasta e devolve (fato, rótulo da categoria)."""
        note = " ".join(str(text).split())
        if not note:
            raise ProfileError("Nada para anotar.")
        if len(note) > NOTE_MAX:
            raise ProfileError(f"A anotação passa de {NOTE_MAX} caracteres; resuma.")
        if _SECRET.search(note):
            raise ProfileError("Não guardo senhas, tokens, CPF nem cartões no perfil.")
        d = _dir()
        d.mkdir(parents=True, exist_ok=True)
        fname, label = classify(note)
        path = d / fname
        if not path.exists():
            path.write_text(_HEADERS[fname] + "\n", encoding="utf-8")
        with path.open("a", encoding="utf-8") as f:
            f.write(f"- {datetime.now(TZ):%Y-%m-%d}: {note}\n")
        return note, label


def now_text(now: datetime | None = None) -> str:
    n = (now or datetime.now(TZ)).astimezone(TZ)
    return f"{_WEEKDAYS[n.weekday()]}, {n:%d/%m/%Y}, {n:%H:%M} (horário de Brasília)"


def today_text(now: datetime | None = None) -> str:
    """Só o dia (sem a hora): vai no prompt sem invalidar o cache de prefixo do modelo a cada minuto."""
    n = (now or datetime.now(TZ)).astimezone(TZ)
    return f"{_WEEKDAYS[n.weekday()]}, {n:%d/%m/%Y}"


profile = Profile()
