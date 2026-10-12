# Pedidos da sessão DEV para a sessão TREINO
Formato: **[aberta|feito]** o que testar — por quê. A sessão TREINO marca `[feito]` com o resultado.

- **[feito 2026-10-12]** Retomar os ~11 pedidos do treinador que faltaram (negações, `/etc/passwd`, `.ssh`, auditoria, conversa) com o modelo atual.
- **[feito 2026-10-12; resultado na seção 'Decisão de modelo' do Roadmap]** Comparar `qwen3:8b` × `qwen2.5:7b` no Jarvis vivo (não só no benchmark): latência real com histórico, negações, "ler e responder".
- **[aberta]** Repetir `scripts/treino_bateria.py` nos dois modelos depois que a DEV entregar P1 (guarda de negação) e P2 (prompt menor); a bateria para na primeira falha grave, então só passa quando P1 estiver certa.
