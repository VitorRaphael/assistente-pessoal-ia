#!/usr/bin/env python3
"""Placar das últimas 24 h (e 7 dias) a partir de data/delegations.jsonl e data/audit.jsonl, em JSON. Somente leitura.
Uso: coletar_metricas.py [saida.json]   (sem argumento imprime)"""
import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
from app.services.delegation import delegations  # noqa: E402


def audit_summary(hours: float = 24.0) -> dict:
    import time
    path = ROOT / "data" / "audit.jsonl"
    cut = time.time() - hours * 3600
    tools, pend, fail = Counter(), 0, 0
    if path.exists():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines()[-20000:]:
            try:
                r = json.loads(line)
                ts = time.mktime(time.strptime(r["ts"][:19], "%Y-%m-%dT%H:%M:%S"))
            except (ValueError, KeyError):
                continue
            if ts < cut or not r.get("tool") or r.get("auto_aprovado"):
                continue
            tools[r["tool"]] += 1
            pend += bool(r.get("needs_confirmation"))
            fail += r.get("ok") is False and not r.get("needs_confirmation")
    return {"chamadas_por_ferramenta": dict(tools.most_common(15)), "pedidos_de_confirmacao": pend, "falhas_de_ferramenta": fail}


def main() -> int:
    data = {"ultimas_24h": delegations.stats(24), "ultimos_7_dias": delegations.insights(24 * 7), "auditoria_24h": audit_summary(24)}
    text = json.dumps(data, ensure_ascii=False, indent=1)
    if len(sys.argv) > 1:
        Path(sys.argv[1]).parent.mkdir(parents=True, exist_ok=True)
        Path(sys.argv[1]).write_text(text, encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
