"""Camada de honestidade do agente (2026-10-22): o que o Jarvis DIZ sobre uma ação tem de bater com o que o código EXECUTOU.

Tudo aqui é determinístico e testável sem modelo. O laço (`agent.py`) usa estas funções para: herdar o assunto do pedido anterior
("tente de novo"), recusar narração de ação sem ferramenta, não deixar falha virar "pronto", barrar ferramenta que contradiz o
pedido (Claude x Gemini, "eu reiniciei" x reiniciar), mostrar um recibo do que rodou e responder a "você mentiu" com a auditoria.
"""
import re

from app.core.security import audit
from app.services.text import normalize

# "tente de novo", "ok, faça isso", "repita", "confirmo": sem assunto próprio, valem o que o usuário pediu antes
_FOLLOW_UP = re.compile(
    r"^(?:(?:ok|okay|certo|sim|isso|entao|ent[aã]o|beleza|vai|va|vamos|pode)\b[ ,.!]*)*"
    r"(?:tent\w*|repit\w*|repet\w*|fa[cz]\w*|faca|continu\w*|prossig\w*|segu\w*|de novo|novamente|outra vez|isso mesmo|vai la|manda ver|executa\w*|confirmo)\b")
_FOLLOW_UP_CHARS = 40   # frase curtíssima sem assunto também é continuação ("faça isso então")


def is_follow_up(message: str) -> bool:
    n = normalize(message).strip()
    return bool(n) and (bool(_FOLLOW_UP.match(n)) or len(n) <= _FOLLOW_UP_CHARS and n.split()[0] in {"ok", "tente", "tenta", "repita", "faca", "faz", "de", "novamente", "entao", "isso"})


# Verbos que indicam um PEDIDO (além dos de `agent.looks_like_action_request`): usado para decidir se um "não posso" merece nova tentativa
REQUEST_VERB = re.compile(
    r"\b(cons\w+|arrum\w*|repar\w*|verific\w*|confer\w*|veja|ver|mostr\w*|diga|cheq\w*|teste\w*|tent\w*|fa[cz]\w*|faca|busc\w*|procur\w*|"
    r"envi\w*|mand\w*|pec\w*|digit\w*|escrev\w*|abr\w*|fech\w*|inici\w*|rode|execut\w*|ativ\w*|deslig\w*|lig\w*|minimiz\w*|apag\w*)\b")


# "Não posso/não tenho a capacidade/ferramenta": se o modelo diz isso, mas há ferramentas, ele talvez só não olhou direito
_INABILITY = re.compile(
    r"\bn[aã]o\s+(?:posso|consigo|tenho\s+(?:a\s+)?(?:capacidade|ferramenta|fun[cç][aã]o|como|acesso)|sou capaz|h[aá] como)\b", re.I)


def claims_inability(text: str) -> bool:
    return bool(_INABILITY.search(text))


# Narração de ação que o código não confirmou: além dos verbos de `agent._CLAIM`, o que o Gemma escreveu em 21/10
_NARRATION = re.compile(
    r"\b(executando|iniciando|conclu[ií]d[oa]s?|executei|iniciei|enviei|reiniciei|minimizei|fechei|digitei|consertei|corrigi|"
    r"foi\s+(?:iniciad|executad|enviad|reiniciad|minimizad|fechad|aberto|aberta|digitad|consertad|conclu[ií]d)\w*|"
    r"foram\s+(?:iniciad|executad|enviad|minimizad|fechad|abert)\w*|"
    r"j[aá]\s+(?:iniciei|executei|enviei|abri|fiz))\b", re.I)


def narrates_action(text: str) -> bool:
    return bool(_NARRATION.search(text))


_ADMITS_FAILURE = re.compile(r"\b(n[aã]o consegui|falh\w*|erro|n[aã]o foi poss[ií]vel|n[aã]o foi|n[aã]o deu|pendente|confirm\w*|digital|cancel\w*|bloquead\w*)\b", re.I)
_SUCCESS = re.compile(
    r"\b(pronto|feito|conclu[ií]d\w*|sucesso|com sucesso|abri|abrimos|abrindo|foi\s+\w+d[oa]|foram\s+\w+d[oa]s|est[aá]\s+\w+d[oa]|ficou|executei|"
    r"iniciei|enviei|minimizei|fechei|reiniciei|ativei|desativei|apaguei|mudei|digitei|consertei)\b", re.I)


def success_over_failure(answer: str, results: list[dict]) -> bool:
    """A resposta do modelo soa a sucesso, mas toda ferramenta de efeito do turno falhou (e ele não admite)?"""
    real = [r for r in results if not r.get("needs_confirmation")]
    return bool(real) and not any(r.get("ok") for r in real) and bool(_SUCCESS.search(answer)) and not _ADMITS_FAILURE.search(answer)


def failure_text(calls: list[tuple[str, dict]]) -> str:
    """Resposta feita pelo CÓDIGO a partir do que as ferramentas devolveram (nunca pelo modelo)."""
    bad = [(n, r) for n, r in calls if not r.get("ok") and not r.get("needs_confirmation")]
    if not bad:
        return "Não consegui executar essa ação."
    name, res = bad[-1]
    return f"Não consegui: {name} falhou ({str(res.get('error') or 'sem detalhe')[:200]}). Nada foi concluído."


def receipt(calls: list[tuple[str, dict]], tiers: dict[str, str]) -> str:
    """Recibo do que RODOU de verdade neste pedido (só ferramentas de efeito; consulta não entra)."""
    bits = []
    for name, res in calls:
        if tiers.get(name) == "read":
            continue
        if res.get("needs_confirmation"):
            bits.append(f"{name} (aguardando confirmação)")
        else:
            bits.append(f"{name} {'ok' if res.get('ok') else 'FALHOU'}")
    return "↳ Executado: " + "; ".join(bits) if bits else ""


# --- conflito entre o pedido e a ferramenta escolhida -------------------------------------------------------------------------------
_PAST_POWER = re.compile(r"\b(reiniciei|reiniciou|reiniciado|desliguei|desligou|desligado|suspendi|suspendeu|hibernei)\b")
_POWER_NOW = re.compile(r"\b(reinici\w*|deslig\w*|suspend\w*|hiberne\w*|reboot|shutdown)\b")


def intent_conflict(tool: str, message: str) -> str | None:
    """Motivo (texto para o usuário) se a ferramenta contradiz o que ele escreveu; None = segue."""
    n = normalize(message)
    if tool == "abrir_gemini_no_terminal" and re.search(r"\bclaude\b", n) and not re.search(r"\b(gemini|antigravity|agy)\b", n):
        return "Você pediu o Claude, mas esta ferramenta abre o Gemini. Não abri nada; o Jarvis ainda não consegue iniciar o Claude sozinho."
    if tool == "energia":
        rest = _PAST_POWER.sub(" ", n)
        if _PAST_POWER.search(n) and not _POWER_NOW.search(rest):
            return "Você disse que já reiniciou/desligou; não reiniciei nada. Se quiser que eu faça isso agora, peça direto."
    return None


# --- "você mentiu", "você errou": responde com o registro de auditoria, não com a memória do modelo ---------------------------------
_COMPLAINT = re.compile(
    r"\b(voce|vc|tu)\b.*\b(errou|mentiu|mentindo|mente|enganou|inventou|nao fez|n[aã]o executou)\b|"
    r"\b(para|pare|chega) de (mentir|inventar|enrolar)\b|\bmentira\b|\bvoce errou\b")


def is_complaint(message: str) -> bool:
    return bool(_COMPLAINT.search(normalize(message)))


def audit_answer(session_id: str, n: int = 6) -> str:
    rows = [e for e in audit.tail(400) if e.get("session") == session_id and e.get("tool") and e.get("status") is None
            and e.get("tool") not in {"parar", "aprovar_pela_tela", "negar_pela_tela"}][-n:]
    head = "Você tem razão em cobrar. Respondo só pelo registro de auditoria, não pela minha memória."
    if not rows:
        return f"{head} Nesta conversa eu não executei nenhuma ferramenta: o que eu tenha dito como feito, não foi."
    lines = []
    for e in rows:
        state = "aguardando confirmação" if e.get("needs_confirmation") else ("ok" if e.get("ok") else f"FALHOU ({str(e.get('error') or '')[:80]})")
        lines.append(f"- {str(e.get('ts', ''))[11:16]} {e['tool']}: {state}")
    return f"{head} O que realmente rodou nesta conversa, do mais antigo ao mais novo:\n" + "\n".join(lines) + "\nO que não está nessa lista, não foi feito."
