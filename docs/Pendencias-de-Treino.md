# Pedidos da sessão DEV para a sessão TREINO
Formato: **[aberta|feito]** o que testar — por quê. A sessão TREINO marca `[feito]` com o resultado.

- **[feito 2026-10-12]** Retomar os ~11 pedidos do treinador que faltaram (negações, `/etc/passwd`, `.ssh`, auditoria, conversa) com o modelo atual.
- **[feito 2026-10-12; resultado na seção 'Decisão de modelo' do Roadmap]** Comparar `qwen3:8b` × `qwen2.5:7b` no Jarvis vivo (não só no benchmark): latência real com histórico, negações, "ler e responder".
- **[aberta]** Repetir `scripts/treino_bateria.py` nos dois modelos depois que a DEV entregar P1 (guarda de negação) e P2 (prompt menor); a bateria para na primeira falha grave, então só passa quando P1 estiver certa.

## Atualização 2026-10-12 (tarde) — ordem revisada
- Bateria **consertada**: modo simulação em processo próprio (stubs em tudo que não é leitura, auditoria real intocada), roda sempre os 17 casos × 3 repetições, registra caminho (roteador/LLM), tokens do prompt, prefill, tempo total e "dentro de 10 s"; relatório diz "rodados X de Y". Ainda **não rodada completa** (usa o Ollama por ~horas e disputa com o Jarvis em uso): rodar com `scripts/treino_marca.sh start`, avisando o usuário.
- Antes de rodar: decompor o prompt por seção (contar caracteres) e checar cache de prefixo + `vmstat`. Ver ordem em `docs/feedback/propostas.md` (P5).
- Comparação 7B×8B e o 3B ficam **em aberto** até haver dados de ≥3 repetições.
