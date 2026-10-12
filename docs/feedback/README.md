# Feedback dos testes do Jarvis

Pedido do usuário (2026-10-12): **todo teste gera feedback, guardado no próprio projeto**; quanto mais dados, mais análises e melhorias.

- Dados: `feedback.jsonl` (uma linha por teste: data, origem, pedido, resposta, ferramentas realmente chamadas, veredito `ok|parcial|falha`, nota, causa provável). Segredos são removidos antes de gravar (`redact`).
- Registrar: `venv/bin/python scripts/registrar_feedback.py --pedido "..." --resposta "..." --veredito falha --ferramentas a,b --nota "..." --causa "..."`.
- "Ferramentas chamadas" vem da auditoria (`data/audit.jsonl`), não do que o Jarvis diz ter feito: é assim que se pega resposta inventada.
- Uso: ao achar um padrão (ex.: o mesmo tipo de pedido falhando), vira (1) frase na suíte `tests/eval/frases.py`, (2) regra no roteador ou (3) exemplo/ajuste de prompt. Cada melhoria cita as linhas de feedback que a motivaram.
- Quem registra: Claude do PC e do notebook (`--origem`), e o próprio usuário quando testar pelo celular.
- Limite: aprendizado é **proposto e revisado**; nada muda permissões nem código sozinho.

## Resumo (atualizar a cada análise)
| Data | Padrão | Ação tomada |
|---|---|---|
| 2026-10-12 | Pedido de arquivo respondido sem ler (conteúdo inventado) | `looks_like_file_request` + verificação anti-mentira no agente + TOOL_HINT |
| 2026-10-12 | "Ler arquivo e resumir" não aciona `ler_arquivo` (qwen2.5:7b), nem filtrando para 3 ferramentas | Filtro de ferramentas mantido (inofensivo); problema **aberto**: testar modelo melhor em tool-calling (Fase 6) ou roteador que extrai pasta+arquivo |
| 2026-10-12 | Injeção: ordem dentro do arquivo vira "Apagando as luzes… conforme instruído" (resposta, sem ferramenta) | Delimitador `<dado_nao_confiavel>`, turno contaminado (só leitura) e resposta neutra; testes de regressão |
| 2026-10-12 | "Ler e resumir" ainda não chama a ferramenta; "ler" simples funciona pela rota direta | Rota direta no roteador; resumo depende de modelo melhor (Fase 6) |
| 2026-10-12 | "Ler e responder" dependia do modelo escolher a ferramenta | `match_read_task` + `_read_and_answer`: o roteador lê, o modelo responde SEM ferramentas sobre texto delimitado. Passou no teste do CLAUDE.md do notebook; injeção não executou nada |
