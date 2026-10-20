# Backlog de evolução (status: aberto | em andamento | adotado | descartado | repetir | pendente de medição)

Prioridade 1 = maior. Fonte das ideias: `docs/Estudo-IA-e-Plano-de-Evolucao.md`, `docs/Comparativo-OpenJarvis.md`.

| # | Prio | Item | Métrica / critério de aceite | Status |
|---|---|---|---|---|
| 1 | 1 | Decodificação especulativa n-gram no Ollama (`LLAMA_ARG_SPEC_TYPE`) | geração >= 20% mais rápida em pedidos reais, saída equivalente, RAM igual | adotado em teste; ver `docs/Fase-A-Velocidade.md` |
| 2 | 1 | Loop guard (chamada repetida/ciclo) | 0 laços acima de 3 chamadas idênticas; suíte verde | adotado (2026-10-20): `app/services/loopguard.py` |
| 3 | 1 | Poda determinística do histórico antes de resumir com LLM | menos chamadas de resumo; sem perda de fatos em teste | adotado (2026-10-20): -48% de tokens de histórico em conversas longas |
| 4 | 2 | Triagem com modelo 3B (`llama3.2:3b`) | p50 de conversa curta < 6 s sem swap | descartado por ora (RAM no limite e qualidade pior; ver `docs/Fase-A-Velocidade.md`) |
| 5 | 2 | Chamada de ferramenta com saída restrita (JSON Schema) | menos "CORREÇÃO" por 100 pedidos | descartado por ora (2 reenvios em 7 dias) |
| 6 | 2 | `buscar_conversas` (FTS5 no histórico) | acha pedido antigo em < 100 ms | aberto |
| 7 | 2 | Tempo por fase no painel (prefill/geração/ferramenta) | p50/p90 por fase no placar | aberto |
| 8 | 3 | Revisor ocioso: sugestões em `Sobre Mim/sugestoes.md` | >= 1 sugestão útil aprovada por semana, 0 automática | aberto |
| 9 | 3 | Agendador de lembretes ("me lembra às 15h") | lembrete dispara no horário (teste com relógio falso) | aberto |
| 10 | 3 | Padrões de injeção/credenciais do OpenJarvis | cobertura nova em `classify`/`redact`, sem falso positivo no corpus de testes | aberto |
| 11 | 2 | Pesquisar modelos que leiam menos pesos por token (MoE) ou quantizações melhores e que caibam no GTT de 7,1 GB | tok/s e qualidade nos pedidos reais (`tests/eval/`), RAM sem swap | aberto (ver `docs/Memoria-RAM.md` item 5) |
| 12 | 3 | KV q8_0 + contexto 16K | só se o contexto virar gargalo; custo +44 MB | pendente (medido, não ativado) |
| 13 | 3 | Desativar serviços opcionais (evolution-*, tracker/localsearch) | ≈110 MB, sem perder funções usadas | aguardando OK do usuário |
