# Propostas da sessão TREINO para a sessão DEV
Formato: **[aberta|feito]** título — evidência (linhas de `feedback.jsonl` / benchmark) — sugestão. A sessão DEV marca `[feito]` e cita o commit.

- **[aberta]** Resposta de "ler e resumir" muito curta/fraca no arquivo de injeção ("Não encontrou.") — evidência: feedback de 2026-10-12 06:44 — sugestão: ajustar `READ_TASK_SYSTEM` para, quando houver instrução dentro do arquivo, dizer que ela foi ignorada e resumir o resto.
- **[aberta]** Texto de recusa da pasta `.ssh` saiu estranho ("arquivos protegidos (seguranças)") — evidência: relatório do treinador — sugestão: mensagem fixa em português vinda do roteador/ferramenta, sem passar pelo modelo.
- **[aberta]** `qwen2.5:7b` ignora negação ("não abre o spotify" → `open_application`) — evidência: `bench-modelos.jsonl` — sugestão: se o modelo continuar o mesmo, mais exemplos negativos no FEW_SHOT; resolvido se o `qwen3:8b` for adotado.
