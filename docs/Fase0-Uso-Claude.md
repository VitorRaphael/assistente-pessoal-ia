# Fase 0 — onde os tokens do Claude Code são gastos (medição inicial, 2026-10-12)

Fonte: transcritos locais `~/.claude/projects/*/*.jsonl` (campo `message.usage`). Cobre **só o Claude Code deste projeto**; faltam outros projetos e o uso do claude.ai (ver painel da conta).

**Cuidado de leitura:** os transcritos repetem a mesma mensagem em vários registros. Somar tudo dobra o total. Valores abaixo estão **deduplicados por id de mensagem**.

| Métrica | Bruto (errado) | Deduplicado |
|---|---|---|
| Registros / mensagens únicas | 1866 | 918 |
| Tokens de saída | 2,10 M | **0,88 M** |
| Cache lido | 224 M | **109 M** |
| Cache criado | 4,17 M | 1,93 M |

Período: 2026-10-04 a 2026-10-12 (5 dias com atividade). Sessão mais pesada: a atual (ed0c3c66).
Saída por tipo de bloco final: `Bash` 661 mil (~75%), texto 138 mil, `Write` 36 mil, `Edit` 20 mil, `Read` 12 mil. Ou seja: o grosso da saída são **comandos Bash escritos por mim** (scripts/heredocs em linha), não respostas ao usuário. Ressalva: a saída contada pode incluir raciocínio, e eu classifiquei pelo último bloco da mensagem.

**Volume não é custo.** Cache lido costuma ser bem mais barato que entrada nova, e não sei como o plano o contabiliza contra o limite: confirmar na página de suporte do plano. Sem o painel de uso da conta antes/depois da mudança de hábito, não dá para dizer se funcionou.

Hábitos a testar (grátis): sessões curtas por tarefa e `/clear` ao mudar de assunto; scripts longos em arquivo em vez de heredoc em linha; resultados grandes nunca colados no contexto; exploração pesada em subagente; registrar a cada semana dias, sessões/dia e uma tarefa de referência para comparar.
