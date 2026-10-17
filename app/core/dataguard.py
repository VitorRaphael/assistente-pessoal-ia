"""Guarda de saída: decide em código o que pode sair do PC para uma IA na nuvem (Gemini, Claude).

Política atual = nível A (decisão do usuário, 2026-10-17): só conteúdo público e código do PRÓPRIO projeto.
Nada de .env, chaves, dados pessoais ou arquivos fora do projeto. Na dúvida, bloqueia (e escala ao usuário).
O LLM nunca decide isto: são regras determinísticas, testáveis.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Pastas/arquivos do projeto que nunca saem, mesmo sendo "do projeto".
_DENY_PARTS = {".git", ".ssh", "data", "venv", "venv.old", "logs", ".pytest_cache", "__pycache__", ".obsidian"}
_DENY_NAMES = re.compile(r"^(\.env.*|.*\.pem|.*\.key|id_rsa.*|.*\.p12|.*\.jsonl|.*\.db|.*\.sqlite3?)$", re.I)
_DENY_EXCEPT = {".env.example"}  # só o exemplo (sem valores reais) pode sair

# Padrões que indicam segredo ou dado pessoal no TEXTO. (nome, regex, severidade)
_PATTERNS: list[tuple[str, re.Pattern, str]] = [
    ("chave privada", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "secret"),
    ("token/chave de API", re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AIza[0-9A-Za-z_-]{30,}|xox[baprs]-[A-Za-z0-9-]{10,})\b"), "secret"),
    ("segredo atribuído", re.compile(r"(?i)\b(token|api[_-]?key|secret|password|passwd|senha|pin|bearer)\b\s*[=:]\s*['\"]?[^\s'\"&]{4,}"), "secret"),
    ("credencial Bearer", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}"), "secret"),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}\b"), "secret"),
    ("CPF", re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"), "sensitive"),
    ("cartão", re.compile(r"\b(?:\d[ -]?){13,16}\b"), "sensitive"),
    ("e-mail", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"), "personal"),
    ("telefone", re.compile(r"(?<!\d)(?:\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}[-\s]?\d{4}(?!\d)"), "personal"),
    ("IP da tailnet", re.compile(r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b"), "personal"),
    ("pasta pessoal", re.compile(r"/home/[A-Za-z0-9._-]+/(?!Projeto Jarvis)[^\s]*"), "personal"),
]
_RANK = {"public": 0, "personal": 1, "sensitive": 2, "secret": 3}


@dataclass
class Decision:
    allowed: bool
    level: str = "public"            # public | personal | sensitive | secret
    reasons: list[str] = field(default_factory=list)
    text: str = ""                   # texto já com os achados mascarados (só para exibir; não é permissão para enviar)


def classify(text: str) -> tuple[str, list[str]]:
    """Nível mais alto encontrado e o nome dos achados."""
    level, found = "public", []
    for name, rx, sev in _PATTERNS:
        if rx.search(text):
            found.append(name)
            if _RANK[sev] > _RANK[level]:
                level = sev
    return level, found


def mask(text: str) -> str:
    for name, rx, _ in _PATTERNS:
        text = rx.sub(f"[{name} removido]", text)
    return text


def path_allowed(path: str | Path, root: Path = PROJECT_ROOT) -> tuple[bool, str]:
    """Nível A: o arquivo tem de estar DENTRO do projeto e fora das pastas/nomes proibidos."""
    try:
        p = Path(path).expanduser().resolve()
        rel = p.relative_to(root.resolve())
    except (ValueError, OSError):
        return False, "fora da pasta do projeto"
    if p.name in _DENY_EXCEPT:
        return True, ""
    if any(part in _DENY_PARTS for part in rel.parts):
        return False, f"pasta proibida ({rel.parts[0]})"
    if _DENY_NAMES.match(p.name):
        return False, f"arquivo proibido ({p.name})"
    return True, ""


def check_outbound(text: str, source_path: str | Path | None = None, root: Path = PROJECT_ROOT) -> Decision:
    """Pode este conteúdo ir para a nuvem (nível A)? Qualquer achado além de `public` bloqueia: sem mascarar-e-enviar
    automático (isso seria um nível B, ainda não aprovado)."""
    reasons: list[str] = []
    if source_path is not None:
        ok, why = path_allowed(source_path, root)
        if not ok:
            reasons.append(why)
    level, found = classify(text)
    reasons += [f"contém {f}" for f in found]
    return Decision(allowed=not reasons, level=level,
                    reasons=reasons, text=mask(text))
