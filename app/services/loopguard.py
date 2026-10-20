"""Freio contra laços de ferramentas (ideia do loop_guard do OpenJarvis): o modelo local pequeno às vezes repete a MESMA chamada ou alterna
entre duas (A-B-A-B). Cada rodada custa ~10-30 s no CPU; barrar cedo poupa o usuário de esperar o teto de rodadas."""
import json
from collections import deque

WINDOW = 6
MAX_IDENTICAL = 3     # a 3ª chamada idêntica no mesmo pedido é barrada (duas são legítimas: "pula duas músicas")
FORCE_ANSWER_AFTER = 2  # depois de tantos bloqueios, o modelo perde as ferramentas e precisa responder em texto

BLOCKED_MSG = ("Chamada repetida bloqueada: você já chamou {name} com estes mesmos argumentos neste pedido e o resultado já está acima. "
               "Não repita; responda ao usuário com o que você já tem.")


def _key(name: str, args) -> str:
    try:
        raw = json.dumps(args, sort_keys=True, ensure_ascii=False, default=str) if not isinstance(args, str) else args
    except (TypeError, ValueError):
        raw = str(args)
    return f"{name}\0{raw}"


class LoopGuard:
    """Um por pedido."""

    def __init__(self) -> None:
        self._recent: deque[str] = deque(maxlen=WINDOW)
        self._count: dict[str, int] = {}
        self.blocks = 0

    def check(self, name: str, args) -> str | None:
        """None = pode executar; senão, a mensagem de bloqueio para devolver ao modelo (a chamada NÃO executa)."""
        k = _key(name, args)
        self._count[k] = self._count.get(k, 0) + 1
        self._recent.append(k)
        r = list(self._recent)
        ping_pong = len(r) >= 4 and r[-1] == r[-3] and r[-2] == r[-4] and r[-1] != r[-2]
        if self._count[k] >= MAX_IDENTICAL or ping_pong:
            self.blocks += 1
            return BLOCKED_MSG.format(name=name)
        return None

    @property
    def must_answer(self) -> bool:
        return self.blocks >= FORCE_ANSWER_AFTER
