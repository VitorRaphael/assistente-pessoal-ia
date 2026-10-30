"""Diário append-only da bancada (`.bancada/diario.jsonl`): linha do tempo e base do placar."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path


def anexar(caminho: Path, registro: dict) -> None:
    """Uma linha JSON por evento, gravada e sincronizada antes de seguir (sobrevive a queda)."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    linha = json.dumps(registro, ensure_ascii=False) + "\n"
    with open(caminho, "a", encoding="utf-8") as f:
        f.write(linha)
        f.flush()
        os.fsync(f.fileno())


def ler_jsonl(caminho: Path) -> list[dict]:
    try:
        linhas = caminho.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    saida = []
    for linha in linhas:
        try:
            saida.append(json.loads(linha))
        except json.JSONDecodeError:
            continue   # linha cortada por queda: o resto vale
    return saida


class Diario:
    def __init__(self, pasta_dados: Path, relogio=time.time) -> None:
        self.caminho = pasta_dados / "diario.jsonl"
        self._relogio = relogio

    def registrar(self, tipo: str, **campos) -> dict:
        registro = {"ts": round(self._relogio(), 3), "tipo": tipo, **campos}
        anexar(self.caminho, registro)
        return registro

    def ultimos(self, n: int = 30) -> list[dict]:
        return ler_jsonl(self.caminho)[-n:]

    def todos(self) -> list[dict]:
        return ler_jsonl(self.caminho)


def placar(eventos: list[dict], agora: float | None = None) -> dict[str, dict]:
    """Por raia: tempo trabalhando, vezes que precisou de você, mensagens recebidas/enviadas e desvios."""
    agora = time.time() if agora is None else agora
    tabela: dict[str, dict] = {}
    inicio_trabalho: dict[str, float] = {}

    def linha(raia: str) -> dict:
        return tabela.setdefault(raia, {"trabalhando_s": 0.0, "precisou": 0, "recebidas": 0, "enviadas": 0, "desvios": 0, "terminou": 0})

    for e in eventos:
        tipo, raia = e.get("tipo"), e.get("raia", "")
        if tipo == "estado" and raia:
            if raia in inicio_trabalho:
                linha(raia)["trabalhando_s"] += e["ts"] - inicio_trabalho.pop(raia)
            if e.get("para") == "trabalhando":
                inicio_trabalho[raia] = e["ts"]
            if e.get("precisa"):
                linha(raia)["precisou"] += 1
            if e.get("de") == "trabalhando" and e.get("para") == "pronto":
                linha(raia)["terminou"] += 1
        elif tipo == "entregue":
            linha(e.get("para", "?"))["recebidas"] += 1
            if e.get("de") not in ("", "voce", None):
                linha(e["de"])["enviadas"] += 1
        elif tipo == "desvio":
            linha(e.get("para", "?"))["desvios"] += 1
    for raia, ts in inicio_trabalho.items():
        linha(raia)["trabalhando_s"] += agora - ts
    return tabela
