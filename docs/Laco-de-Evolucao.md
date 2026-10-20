# Laço diário de evolução (aprendizado contínuo)

Relacionados: [[Estudo-IA-e-Plano-de-Evolucao]], [[Skills-do-Claude]], [[Fase-A-Velocidade]]. Regras completas: `evolucao/README.md`.
- **Estrutura**: `evolucao/` (README, `prompt-diario.md`, `backlog.md`, `conhecimento/`, `tarefas-gemini/`, `metricas/`), relatórios em `docs/evolucao/`, scripts em `scripts/evolucao_diaria.sh` e `scripts/evolucao/`.
- **Quem**: Claude Haiku orquestra (barato, teto de US$ 2/dia por padrão), Gemini 4 Argon com esforço MÁXIMO pesquisa (`HandoffService.research`, 1 por dia, com filtro de dados e cota), scripts medem, o usuário decide.
- **Segurança**: roda numa cópia (`git worktree`) em ramo `evolucao/AAAA-MM-DD`; ferramentas do Claude restritas (`--permission-mode dontAsk` + lista de permitidas); sem push/merge/sudo/rede; não toca `.env`, `data/`, `CLAUDE.md`, segurança nem o Ollama vivo.
- **Estado**: criado e testado em `--dry-run`. **NÃO está agendado**: ligar é decisão do usuário (comandos no fim de `scripts/evolucao_diaria.sh`).
