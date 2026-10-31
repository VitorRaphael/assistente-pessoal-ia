"""Roteador de intenções: resolve os pedidos básicos SEM passar pelo LLM.

Por quê: o modelo local custa ~4 s por comando e às vezes erra (a cor, a ferramenta). Os pedidos do dia a dia (cor da
RAM, Sexta Feira, abrir site, mídia, status) são frases curtas e previsíveis; aqui viram uma ferramenta + argumentos
na hora e com exatidão. Tudo que não casar com segurança devolve None e segue para o LLM, que continua sendo o fallback.

Regras de projeto:
- Conservador: na dúvida, None. Pedido composto ("abre o spotify e toca X") vai para o LLM.
- Só decide ferramenta e argumentos; quem executa (com política e auditoria) é o ToolRegistry.
- Pergunta de conversa ("o que é RGB?") nunca vira ação.
"""
import difflib
import re
from dataclasses import dataclass, field

from app.services.colors import parse_color
from app.services.text import normalize

MAX_WORDS = 14  # frases longas são conversa ou pedido composto: LLM
MAX_CHARS = 200


@dataclass(frozen=True)
class Route:
    tool: str | None = None
    arguments: dict = field(default_factory=dict)
    label: str = ""            # texto curto para a resposta (ex.: nome da cor)
    reply: str | None = None   # resposta pronta sem executar nada (ex.: pergunta de esclarecimento)


# Arquivos: caminho em letras originais (maiúsculas/espaços contam), por isso não usa o texto normalizado.
_FILE_READ = re.compile(r"^(?:l[eêi]\w*|mostr\w*|abr\w*)\s+(?:o\s+)?arquivo\s+(?P<p>.+?)"
                        r"(?:\s+(?:d?[oa]|n[oa])\s+(?P<dev>notebook|pc|computador))?\s*[.!]?$", re.I)
_FILE_LIST = re.compile(r"^(?:list\w*|mostr\w*|o que (?:tem|há|ha)|quais (?:s[aã]o )?os? arquivos)\s+(?:n?[ao]\s+)?(?:os\s+)?(?:arquivos\s+)?(?:d?[ao]\s+)?pasta\s+(?P<p>.+?)"
                        r"(?:\s+(?:d?[oa]|n[oa])\s+(?P<dev>notebook|pc|computador))?\s*[?.!]?$", re.I)
_FILE_SEARCH = re.compile(r"^(?:procur\w*|busc\w*|ach[ae]\w*|encontr\w*)\s+(?:por\s+)?(?:o\s+|um\s+)?(?:arquivo\s+)?(?:chamado\s+|com nome\s+)?"
                          r"(?P<t>[^\s\"']{1,64}|\"[^\"]{1,64}\")(?:\s+(?:n?[oa]|d[oa])\s+(?P<dev>notebook|pc|computador))?\s*[.!]?$", re.I)
# Resumir um arquivo do projeto pelo Gemini: "pede pro gemini resumir o readme.md" / "resume o readme.md com o gemini". A rota só escolhe a
# ferramenta SENSITIVE (pede "confirmo" e mostra que sai do PC); o caminho é validado pelo dataguard no handoff.
_GEMINI_FILE = r"(?:o\s+)?(?:arquivo\s+)?(?P<p>[\w./-]{1,120}\.\w{1,6})"
_GEMINI_SUMMARY = (re.compile(rf"^(?:pede|pe[cç]a|manda|mande)\s+(?:pr[oa]|para\s+o|ao)\s+gemini\s+(?:resumir|resume)\s+{_GEMINI_FILE}\s*[.!]?$", re.I),
                   re.compile(rf"^(?:resumir|resume|resuma)\s+{_GEMINI_FILE}\s+(?:com|pelo|no|usando)\s+(?:o\s+)?gemini\s*[.!]?$", re.I))
_AUDIT = r"\b(o que (voce )?(fez|executou)|ultimas acoes|auditoria|historico de acoes|acoes recentes)\b"
_TASK_SPLIT = re.compile(r"\s+(?=(?:e\s+)?(?:me\s+)?(?:diz\w*|fal\w*|cont\w*|resum\w*|explic\w*|qual\b|quais\b|quant\w*|o que\b))", re.I)
_TASK_FORBIDDEN = re.compile(r"\b(apag\w*|delet\w*|remov\w*|cri[ea]\w*|escrev\w*|mud\w*|alter\w*|edit\w*|renome\w*|mov\w*|copi\w*|"
                             r"abr\w*|lig\w*|deslig\w*|execut\w*|rod[ae]\w*|envi\w*|mand\w*|instal\w*|ativ\w*|configur\w*)\b", re.I)
_FILE_EXTRA = re.compile(r"\b(e\s+(me|depois|tamb[eé]m)|resum\w*|explic\w*|traduz\w*|compar\w*|analis\w*|corrij\w*|edit\w*|apag\w*|"
                         r"cri[ea]\w*|escrev\w*|mud\w*|renome\w*|mov\w*|copi\w*)\b", re.I)


# --- reconhecedores ------------------------------------------------------------------------------
_LIGHTS = r"\b(ram|memoria|luz|luzes|led|leds|rgb|iluminacao)\b"
_LIGHTS_STRICT = r"\b(luz|luzes|led|leds|rgb|iluminacao)\b"
_LIGHTS_OFF = r"\b(ram|luz|luzes|led|leds|rgb|iluminacao)\b"  # sem "memoria": "apaga a memória" não é a RAM
_NEGATION = r"\b(nao|nunca|nem|sem)\b"
_COLOR_VERBS = r"\b(mud\w*|troc\w*|coloc\w*|deix\w*|poe|pon\w*|acend\w*|defin\w*|ajust\w*|quero|fic\w*|bot\w*|pint\w*)\b"
_OFF_VERBS = r"\b(apag(a|ue|ar)|deslig(a|ue|ar)|desacend(a|e|er))\b"
_SEXTA = r"\b(?:sext\w*|setx\w*|sest\w*)\W+feira\b"
_SEXTA_OFF = (r"\b(desativ(a|e|ar)|deslig(a|ue|ar)|encerr(a|e|ar)|termin(a|e|ar)|finaliz(a|e|ar)|sai(r)?|"
              r"par(a|e|ar) (a |o |com )?(sext\w*|setx\w*|sest\w*|protocolo))\b")
_SEXTA_ON = r"\b(ativ(a|e|ar)|lig(a|ue|ar)|inici(a|e|ar)|comec(a|e|ar)|sobe|habilit(a|e|ar))\b"
_SEXTA_STATUS = r"\b(status|esta ativ\w*|como esta)\b"
_OPEN_VERBS = r"\b(abr(e|a|ir)|acess(a|e|ar)|entr(a|e|ar)|va para|vai pra|carreg(a|ue|ar))\b"
_COMPOUND = r"\b(toc\w*|pesquis\w*|procur\w*|busc\w*|manda\w*|escrev\w*|envi\w*|le|leia|pergunt\w*|mostr\w*|me)\b"
_QUESTION = r"^(o que (e|significa)|por que|porque|como funciona|quem (e|foi)|explic\w*|me fal\w*)\b"
_SCREEN = r"\b(tela|telas|monitor|monitores)\b"
_NOT_THE_PC = r"\b(sala|quarto|cozinha|banheiro|casa|garagem|lampada)\b"  # "apaga a luz da sala": não é a RAM
_SLEEP_TERMS = r"\b(soneca|dormir|modo sono|modo dormir|hora de dormir)\b"
_SLEEP_START = r"\b(inici(a|ar|e)|ativ(a|ar|e)|comec(a|ar|e)|entr(a|ar|e)|lig(a|ar|ue)|modo)\b"
_SLEEP_STOP = r"\b(sai(r)?|encerr(a|ar|e)|par(a|ar|e)|desativ(a|ar|e)|termin(a|ar|e)|deslig(a|ar|ue))\b"
_WAKE = r"^(acord(a|ar|e))( jarvis)?$"
_LEAVING = (r"\b(saindo da oficina|sair da oficina|vou sair da oficina|protocolo saindo da oficina|saindo de casa|estou saindo|to saindo|tou saindo|vou sair|vou sair de casa|ja (estou|to) saindo|protocolo saindo de casa)\b")
_BACK = (r"^(jarvis[, ]+)?(voltei|cheguei|ja voltei|ja cheguei|estou em casa|to em casa)( (pra|para|em|a|na)( a)? (casa|oficina))?( jarvis)?$|\bprotocolo voltei\b")
_TABLET_FIX = (r"\b(conserta\w*|arruma\w*|repara\w*|resolve\w*|reinicia\w*|religa\w*|restaura\w*|destrava\w*)\b.*\b(tablet|segunda tela|2a tela|moonlight|sunshine)\b|"
               r"\b(tablet|segunda tela|2a tela|moonlight)\b.*\b(caiu|sem imagem|nao (conecta|abre|aparece|funciona)|travou|falhou)\b")
_COMMANDS = (r"\b(o que (voce )?(sabe|consegue|pode) fazer|quais (sao )?(os )?(seus )?comandos|list\w* (os |seus )?comandos|"
             r"que comandos)\b|^(ajuda|help)$")
_SEQUENCE = r"\b(e|depois|entao|ai|tambem)\s+(depois\s+)?(abr|paus|lig|deslig|toc|ativ|desativ|apag|colo|mud|deix|pul|volt|inici)\w*"
_CONFIRM = r"^(sim )?(confirm\w*|pode (confirmar|executar|fazer)|autorizo|autorizado|pode sim)\b"
_CANCEL = r"^(nao|cancel\w*|esquece|aborta\w*|deixa pra la)$"

_SITE_ALIASES: dict[str, str] = {  # palavra (ou frase) normalizada -> atalho (gmail e youtube têm tratamento especial)
    "spotify": "spotify", "whatsapp": "whatsapp", "whats": "whatsapp", "zap": "whatsapp", "wpp": "whatsapp", "linkedin": "linkedin",
    "github": "github", "gemini": "gemini", "claude": "claude", "youtube": "youtube",
}
_FUZZY_WORDS = ["spotify", "whatsapp", "linkedin", "github", "gemini", "youtube", "gmail"]


def _plain(message: str) -> str:
    """Texto normalizado e sem pontuação de frase (vírgula, ponto...), para casar "sim, pode confirmar"."""
    return re.sub(r"\s+", " ", re.sub(r"[,.;:!?]", " ", normalize(message))).strip()


def _words(n: str) -> list[str]:
    return n.split()


def _fuzzy_site(n: str) -> str | None:
    """Tolera erro de digitação/fala ("linkeeden", "whatssap"): compara cada palavra com os nomes conhecidos."""
    for w in _words(n):
        if len(w) < 5:
            continue
        hit = difflib.get_close_matches(w, _FUZZY_WORDS, n=1, cutoff=0.74)
        if hit:
            return hit[0]
    return None


def _destination(n: str) -> str:
    if re.search(r"\bnotebook\b", n) and not re.search(r"\b(no|do|pro) pc\b", n):
        return "notebook"
    return "pc"


class IntentRouter:
    def is_confirm(self, message: str) -> bool:
        n = _plain(message)
        return len(_words(n)) <= 4 and bool(re.search(_CONFIRM, n))

    def is_cancel(self, message: str) -> bool:
        n = _plain(message)
        return len(_words(n)) <= 4 and bool(re.search(_CANCEL, n))

    def match(self, message: str) -> Route | None:
        if len(message) > MAX_CHARS:  # texto grande nunca é um comando curto (e nem passa pelas regex)
            return None
        if (route := self._files(message)) is not None or (route := self._search(message)) is not None:
            return route
        for pattern in _GEMINI_SUMMARY:
            if m := pattern.match(message.strip()):
                return Route("resumir_com_gemini", {"caminho": m.group("p")}, label=m.group("p"))
        n = normalize(message)
        if not n or len(_words(n)) > MAX_WORDS or re.search(_QUESTION, n):
            return None
        if re.search(_SEQUENCE, n):  # dois pedidos numa frase: o roteador só entende um, quem conduz é o LLM
            return None
        if "?" in message or re.search(_NEGATION, n):
            # Pergunta ou negação ("a sexta feira ativou?", "não desliga") NUNCA executa ação: só consultas.
            steps = (self._commands, self._audit, self._tablet_down, self._system, self._sexta_question, self._sleep_question)
        else:
            steps = (self._commands, self._audit, self._tablet_fix, self._presence, self._night, self._windows, self._bancada, self._sleep, self._screens, self._sexta, self._system, self._site, self._lights, self._media)
        for step in steps:
            route = step(n)
            if route:
                return route
        return None

    def match_read_task(self, message: str) -> tuple[Route, str] | None:
        """"lê o arquivo X do notebook e me diz/resume ...": o roteador LÊ (ferramenta READ) e o modelo só responde sobre o texto.

        Devolve (rota de leitura, pergunta). A pergunta não pode pedir ação (apagar, criar, abrir, executar...): nesse caso None.
        """
        text = message.strip()
        if len(text) > MAX_CHARS or re.search(_NEGATION, normalize(text)):
            return None
        parts = _TASK_SPLIT.split(text, maxsplit=1)
        if len(parts) != 2 or _TASK_FORBIDDEN.search(parts[1]):
            return None
        head, task = parts[0].strip(), parts[1].strip().rstrip("?.! ")
        route = self._files(head)
        if route is None or route.tool != "ler_arquivo" or not task:
            return None
        return route, re.sub(r"^e\s+", "", task, flags=re.I)

    def _files(self, message: str) -> Route | None:
        """"lê o arquivo X [da pasta Y] [do notebook]" e "o que tem na pasta Y do pc": leitura direta, sem passar pelo LLM.

        Pedido com algo a mais (resumir, "e me diz"...) ou com negação NÃO entra aqui: quem conduz é o LLM. O aparelho precisa ser dito.
        """
        text = message.strip()
        if "?" in text and not _FILE_LIST.match(text) or _FILE_EXTRA.search(text) or re.search(_NEGATION, normalize(text)):
            return None
        read, listing = _FILE_READ.match(text), _FILE_LIST.match(text)
        match = read or listing
        if not match:
            return None
        path, device = match.group("p").strip().strip("\"'"), (match.group("dev") or "").lower()
        if read:
            name, sep, folder = path.partition(" da pasta ")
            if sep:
                path = f"{folder.strip().rstrip('/')}/{name.strip()}"
            if not re.search(r"\.\w{1,6}$", path):
                return None  # sem extensão: pode ser pasta ou frase solta, melhor o LLM
        if not path or len(path) > 300:
            return None
        if not device:
            return Route(reply="Em qual aparelho: no PC ou no notebook?")
        device = "pc" if device in ("pc", "computador") else "notebook"
        if read:
            return Route("ler_arquivo", {"dispositivo": device, "caminho": path}, path)
        return Route("listar_arquivos", {"dispositivo": device, "caminho": path}, path)

    def _search(self, message: str) -> Route | None:
        """"procura o arquivo contexto.md no pc": busca direta por nome. O aparelho precisa ser dito."""
        text = message.strip()
        match = _FILE_SEARCH.match(text)
        if not match or re.search(_NEGATION, normalize(text)):
            return None
        term, device = match.group("t").strip('"'), (match.group("dev") or "").lower()
        if not device:
            return Route(reply="Em qual aparelho procuro: no PC ou no notebook?")
        return Route("buscar_arquivos", {"termo": term, "dispositivo": "pc" if device in ("pc", "computador") else "notebook"}, term)

    # --- passos (cada um devolve Route ou None) ---------------------------------------------------
    def _audit(self, n: str) -> Route | None:
        return Route("ver_auditoria") if re.search(_AUDIT, n) else None

    def _commands(self, n: str) -> Route | None:
        return Route("listar_comandos") if re.search(_COMMANDS, n) else None

    def _tablet_fix(self, n: str) -> Route | None:
        return Route("reparar_tablet") if re.search(_TABLET_FIX, n) else None

    def _tablet_down(self, n: str) -> Route | None:
        """Relato fixo ("tablet sem imagem") tem "sem", que o roteador trata como negação; só esta frase exata conserta."""
        return Route("reparar_tablet") if re.search(r"^(jarvis )?(o |a )?(tablet|segunda tela|moonlight) (esta )?sem (imagem|video|tela)$", n) else None

    def _presence(self, n: str) -> Route | None:
        """"saindo de casa" apaga tudo; "voltei para casa" acende tudo."""
        if re.search(_BACK, n):
            return Route("voltei_para_casa")
        if re.search(_LEAVING, n):
            return Route("saindo_de_casa")
        return None

    def _screens(self, n: str) -> Route | None:
        if re.search(_OFF_VERBS, n) and re.search(_SCREEN, n):
            return Route("desligar_telas")
        return None

    def _sexta(self, n: str) -> Route | None:
        if not re.search(_SEXTA, n) or re.search(r"\bconfigur\w*|\bordem\b|\bposic\w*", n):
            return None  # configurar exige a ordem dos aparelhos: conversa com o LLM
        if re.search(_SEXTA_OFF, n):
            return Route("sexta_feira_off")
        if re.search(_SEXTA_STATUS, n):
            return Route("sexta_feira_status")
        if re.search(_SEXTA_ON, n):
            return Route("sexta_feira_on")
        return None

    def _night(self, n: str) -> Route | None:
        """"estou indo dormir", "vou dormir", "boa noite": apaga tudo e reinicia PC e notebook (substitui o antigo modo sono por frase)."""
        if re.search(r"\b(estou indo dormir|to indo dormir|indo dormir|vou dormir|vou la dormir|bora dormir|boa noite)\b", n):
            return Route("boa_noite")
        return None

    def _bancada(self, n: str) -> Route | None:
        """"abrir mesa de trabalho" / "abre a bancada": abre a Bancada de IAs no PC (docs/Jarvis-Desktop.md)."""
        if re.search(r"\b(abr(e|a|ir)|inici(a|e|ar)|lig(a|ue|ar)|sobe)\b.*\b(mesa de trabalho|bancada)\b", n):
            return Route("abrir_mesa_de_trabalho")
        return None

    def _windows(self, n: str) -> Route | None:
        if re.search(r"\b(reinici\w*|abr\w*|inici\w*|lig\w*|bot\w*|mand\w*|entr\w*)\b.*\bwindows\b", n):
            return Route("reiniciar_no_windows")
        return None

    def _sleep(self, n: str) -> Route | None:
        """"dormir", "soneca", "iniciar modo sono", "vou dormir" ligam; "acordar", "sair do modo sono" desligam."""
        if re.search(_WAKE, n):
            return Route("modo_dormir_off")
        if not re.search(_SLEEP_TERMS, n):
            return None
        if re.search(_SLEEP_STOP, n):
            return Route("modo_dormir_off")
        if re.search(_SLEEP_START, n) or len(_words(n)) <= 3 or re.search(r"^(vou|quero|bora) ", n):
            return Route("modo_dormir_on")
        return None

    def _sleep_question(self, n: str) -> Route | None:
        return Route("modo_dormir_status") if re.search(_SLEEP_TERMS, n) and not re.search(_NEGATION, n) else None

    def _sexta_question(self, n: str) -> Route | None:
        """"A sexta feira está ativa?" é consulta de estado, nunca ativação."""
        if re.search(_SEXTA, n) and re.search(r"\b(ativ\w*|ligad\w*|rodando|funcionando|status|esta|estado)\b", n) \
                and not re.search(_NEGATION, n):
            return Route("sexta_feira_status")
        return None

    def _system(self, n: str) -> Route | None:
        if re.search(_LIGHTS_STRICT, n):
            return None
        asks = re.search(r"\b(status|estado|como (esta|estao|anda|andam)|saude|diagnostico|relatorio)\b", n)
        metric = re.search(r"\b(bateria|temperatura|esquentando|espaco em disco|uso de memoria|memoria livre|carga)\b", n)
        who = re.search(r"\b(pc|computador|notebook|laptop|maquina|sistema|voce|jarvis|tudo)\b", n)
        if not ((asks and who) or (metric and (who or "bateria" in n))):
            return None
        has_nb, has_pc = re.search(r"\b(notebook|laptop)\b", n), re.search(r"\b(pc|computador|maquina)\b", n)
        if has_nb and not has_pc:
            target = "notebook"
        elif has_pc and not has_nb:
            target = "pc"
        elif "bateria" in n and not has_pc:
            target = "notebook"  # o PC de mesa não tem bateria
        else:
            target = "todos"
        return Route("status_sistema", {"alvo": target})

    def _site(self, n: str) -> Route | None:
        if not re.search(_OPEN_VERBS, n):
            return None
        tail = re.split(_OPEN_VERBS, n, maxsplit=1)[-1]
        if re.search(_COMPOUND, tail):
            return None  # "abre o spotify e toca X": pedido composto
        dest = _destination(n)
        args = {"destino": dest} if dest != "pc" else {}
        if re.search(r"renato|cariani", n):
            return Route("abrir_site", {"site": "youtube-renato-cariani", **args}, "canal do Renato Cariani")
        if re.search(r"\b(gmail|e[ -]?mail|correio|caixa de entrada)\b", n) or _fuzzy_site(n) == "gmail":
            if re.search(r"\b(2|segunda|outra)\b", n):
                return Route("abrir_site", {"site": "gmail-2", **args}, "Gmail da conta 2")
            if re.search(r"\b(1|primeira|principal)\b", n):
                return Route("abrir_site", {"site": "gmail-1", **args}, "Gmail da conta 1")
            return Route(reply="Qual conta do Gmail: a 1 ou a 2?")
        for word, site in _SITE_ALIASES.items():
            if re.search(rf"\b{word}\b", n):
                return Route("abrir_site", {"site": site, **args}, site)
        fuzzy = _fuzzy_site(n)
        if fuzzy and fuzzy != "gmail":
            return Route("abrir_site", {"site": fuzzy, **args}, fuzzy)
        return None

    def _lights(self, n: str) -> Route | None:
        if not re.search(_LIGHTS, n) or re.search(_NOT_THE_PC, n):
            return None
        if re.search(_OFF_VERBS, n) and re.search(_LIGHTS_OFF, n) and not re.search(_SCREEN, n):
            return Route("turn_off_ram_lights")
        if re.search(r"\b(status|como (esta|estao)|qual (e )?a cor|que cor)\b", n):
            return Route("get_ram_status")
        if re.search(r"\b(arco[- ]?iris|rainbow)\b", n):
            return Route("set_ram_mode", {"mode": "Rainbow"}, "arco-íris")
        if re.search(r"\b(respirand\w*|respiracao|breathing|pulsand\w*)\b", n):
            return Route("set_ram_mode", {"mode": "Breathing"}, "respiração")
        color = parse_color(n)
        if color and (re.search(_COLOR_VERBS, n) or len(_words(n)) <= 4):
            (r, g, b), label = color
            return Route("set_ram_color", {"r": r, "g": g, "b": b}, label)
        return None

    def _media(self, n: str) -> Route | None:
        tiny = len(_words(n)) <= 2  # "próxima", "pausa", "play": só vale sozinho; em frase maior exige palavra de mídia
        has_media = re.search(r"\b(musica|faixa|som|spotify|player|cancao)\b", n)
        if re.search(_SEXTA, n) or not (tiny or has_media):
            return None
        if re.search(r"\b(que|qual) (musica|faixa|cancao)\b.*\b(toca|tocando|esta|e essa)\b|\bmusica atual\b", n):
            return Route("media_now_playing")
        # (padrão, ação, precisa de palavra de mídia?) — palavras comuns em conversa ("continua", "para") só valem com "música"
        for pattern, action, needs_media in (
            (r"\b(proxim[ao]|next)\b", "next", False),
            (r"\b(pul[ae]|avanc[ae])\b", "next", True),
            (r"\b(anterior|previous|volta (a |essa )?(musica|faixa))\b", "previous", True),
            (r"\b(paus(a|e|ar)|pause)\b", "pause", False),
            (r"\b(da play|play|despausa)\b", "play", False),
            (r"\b(continu\w*|retom\w*|toca de novo)\b", "play", True),
            (r"\b(par[ae] (a |essa )?(musica|faixa|som)|stop)\b", "stop", True),
        ):
            if re.search(pattern, n) and (has_media or (tiny and not needs_media)):
                return Route("media_control", {"action": action}, action)
        return None


# --- respostas ------------------------------------------------------------------------------------
def _failed_components(result: dict) -> list[str]:
    comps = result.get("components") or {}
    return [name for name, r in comps.items() if not r.get("ok")]


def _notebook_hint(result: dict) -> str:
    """Se o notebook (e o teclado, que depende dele) falharam por falta de rede, diz isso em vez de só listar nomes."""
    comps = result.get("components") or {}
    if any("inacessível pela rede" in str(comps.get(n, {}).get("error", "")) for n in ("notebook", "teclado")):
        return " O notebook está inacessível pela rede (provavelmente suspenso: a tampa está fechada?); o teclado depende dele. Abra a tampa ou mexa nele para acordá-lo."
    return ""


def _tablet_hint(bad: list[str]) -> str:
    return " Tablet: ligue e desligue a Depuração por Wi-Fi nele." if "tablet" in bad else ""


def render(route: Route, result: dict) -> str:
    """Resposta curta em português a partir do resultado REAL da ferramenta (nada de "pronto" sem ter feito)."""
    if route.reply is not None:
        return route.reply
    if not result.get("ok") and route.tool not in ("sexta_feira_on", "desligar_telas", "saindo_de_casa", "voltei_para_casa", "status_sistema", "reparar_tablet"):
        return f"Não consegui: {result.get('error', 'erro desconhecido')}"
    tool = route.tool
    if tool == "ler_arquivo":
        content = str(result.get("content", ""))
        shown = content[:1500] + ("\n... (cortado)" if len(content) > 1500 else "")
        return f"{route.label} ({result.get('device')}):\n{shown}"
    if tool == "listar_arquivos":
        entries = result.get("entries", [])
        return f"{route.label} ({result.get('device')}):\n" + "\n".join(entries[:40]) + ("\n..." if len(entries) > 40 else "")
    if tool == "buscar_arquivos":
        found = result.get("matches", [])
        return (f"Achei {len(found)} em {result.get('device')}:\n" + "\n".join(found[:30]) + ("\n..." if len(found) > 30 else "")
                if found else f"Não achei nada com \"{route.label}\" no {result.get('device')}.")
    if tool == "ver_auditoria":
        rows = result.get("entries", [])[-10:]
        return ("Minhas últimas ações:\n" + "\n".join(
            f"• {r.get('ts', '')[11:19]} {r.get('tool')} ({'ok' if r.get('ok') else 'falhou'})" for r in rows)) if rows else "Ainda não executei nenhuma ação."
    if tool == "set_ram_color":
        return f"RAM em {route.label}."
    if tool == "turn_off_ram_lights":
        return "Luzes da RAM apagadas."
    if tool == "set_ram_mode":
        return f"Efeito {route.label} aplicado na RAM."
    if tool == "get_ram_status":
        return "Estado das luzes: " + ", ".join(f"{d['name']} ({d.get('mode', '?')})" for d in result.get("devices", [])) \
            if result.get("devices") else "Luzes consultadas."
    if tool == "sexta_feira_on":
        bad = _failed_components(result)
        if not result.get("active"):
            errors = "; ".join(f"{n}: {result['components'][n].get('error', '?')}" for n in bad)
            return f"Não consegui ativar a Sexta Feira. {errors}"
        return "Sexta Feira ativada." if not bad else "Sexta Feira ativada, mas falhou: " + ", ".join(bad) + "."
    if tool == "sexta_feira_off":
        return "Sexta Feira desativada."
    if tool == "sexta_feira_status":
        return ("Sexta Feira ativa: " + " → ".join(result.get("order", []))) if result.get("active") else "A Sexta Feira está desativada."
    if tool == "abrir_mesa_de_trabalho":
        return "Mesa de trabalho aberta na tela do PC, com as 4 raias."
    if tool == "boa_noite":
        return "Boa noite, senhor. Telas e luzes apagadas; reiniciando o notebook e o PC para amanhecer limpo. Diga \"cheguei na oficina\" de manhã."
    if tool == "reiniciar_no_windows":
        return "Reiniciando o PC no Windows em instantes. Eu fico fora do ar até ele voltar ao Ubuntu (reiniciar pelo Windows)."
    if tool == "modo_dormir_on":
        if result.get("outside_window"):
            return ("Telas e luzes apagadas agora. O modo noite (telas apagando sozinhas se você esbarrar) só vale se for pedido "
                    f"entre {result.get('window', '20:00-05:00').replace('-', ' e ')}; peça de novo nesse horário se quiser.")
        until = (result.get("until") or "")[11:16]
        return f"Boa noite. Modo sono ativo até {until}: telas e luzes apagadas; se esbarrar no mouse, a tela apaga sozinha em 30 s."
    if tool == "modo_dormir_off":
        return "Modo sono encerrado." if result.get("was_active") else "O modo sono não estava ativo."
    if tool == "modo_dormir_status":
        return (f"Modo sono ativo até {result['until'][11:16]}." if result.get("active")
                else f"Modo sono desligado (janela noturna {result.get('window')}).")
    if tool == "reparar_tablet":
        res = result.get("resultado")
        if res == "ok":
            return "O tablet já estava com a 2ª tela funcionando. Abra o Moonlight."
        if res == "reparado":
            return f"Consertei a 2ª tela do tablet (causa: {result.get('causa')}). Abra o Moonlight de novo."
        cmd = result.get("claude")
        base = f"Não consegui consertar a 2ª tela do tablet ({result.get('causa', 'causa desconhecida')}). Diagnóstico salvo em data/diagnostico/{result.get('report', '')}."
        return base + (f"\nPara o Claude do PC investigar, cole no terminal do PC:\n{cmd}" if cmd else "")
    if tool == "saindo_de_casa":
        bad = _failed_components({"components": result.get("screens", {})})
        base = "Até logo, senhor. Telas e luzes apagadas."
        return base if not bad else f"{base} Não consegui apagar: {', '.join(bad)}.{_notebook_hint({'components': result.get('screens', {})})}{_tablet_hint(bad)}"
    if tool == "voltei_para_casa":
        bad = _failed_components({"components": result.get("screens", {})})
        base = "Bem-vindo de volta, senhor. Telas e luzes acesas."
        hint = _notebook_hint({"components": result.get("screens", {})})
        return base if not bad else f"Bem-vindo de volta, senhor. Não consegui acender: {', '.join(bad)}.{hint or ' (mexa no mouse ou teclado)'}{_tablet_hint(bad)}"
    if tool == "desligar_telas":
        bad = _failed_components(result)
        return "Telas apagadas." if not bad else f"Não consegui apagar: {', '.join(bad)}.{_notebook_hint(result)}"
    if tool == "abrir_site":
        where = " no notebook" if result.get("target") == "notebook" else ""
        return f"Abrindo {result.get('label', route.label)}{where}."
    if tool == "media_control":
        return {"play": "Retomando a música.", "pause": "Música pausada.", "next": "Próxima faixa.",
                "previous": "Faixa anterior.", "stop": "Música parada."}.get(route.label, "Feito.")
    if tool == "media_now_playing":
        return f"Tocando: {result.get('title', '?')} — {result.get('artist', '?')}" if result.get("title") else "Nada tocando agora."
    if tool == "listar_comandos":
        lines = [f"• {c['name']}: {c['description'].split('. ')[0].rstrip('.')}" for c in result.get("commands", [])]
        return "Posso fazer isto:\n" + "\n".join(lines)
    if tool == "status_sistema":
        parts = []
        for name in ("pc", "notebook"):
            if name in result:
                m = result[name]
                parts.append(m["summary"] if m.get("ok") else f"{name}: sem resposta ({m.get('error')})")
                parts += [f"⚠ {name}: {w}" for w in m.get("warnings", [])]
        health = result.get("jarvis")
        if health:
            parts += [f"⚠ Jarvis: {p}" for p in health["problems"]] or ["Jarvis: serviços e Ollama em ordem."]
        return "\n".join(parts) or "Sem dados."
    return "Feito."


router = IntentRouter()
