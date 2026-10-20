# Laço diário de evolução (aprendizado contínuo)

Relacionados: [[Estudo-IA-e-Plano-de-Evolucao]], [[Skills-do-Claude]], [[Fase-A-Velocidade]]. Regras completas: `evolucao/README.md`.
- **Estrutura**: `evolucao/` (README, `prompt-diario.md`, `backlog.md`, `conhecimento/`, `tarefas-gemini/`, `metricas/`), relatórios em `docs/evolucao/`, scripts em `scripts/evolucao_diaria.sh` e `scripts/evolucao/`.
- **Quem**: Claude Haiku orquestra (barato, teto de US$ 2/dia por padrão), Gemini 4 Argon com esforço MÁXIMO pesquisa (`HandoffService.research`, 1 por dia, com filtro de dados e cota), scripts medem, o usuário decide.
- **Segurança**: roda numa cópia (`git worktree`) em ramo `evolucao/AAAA-MM-DD`; ferramentas do Claude restritas (`--permission-mode dontAsk` + lista de permitidas); sem push/merge/sudo/rede; não toca `.env`, `data/`, `CLAUDE.md`, segurança nem o Ollama vivo.
- **Estado**: criado e testado em `--dry-run`. **NÃO está agendado**: ligar é decisão do usuário (comandos no fim de `scripts/evolucao_diaria.sh`).

## Validação pendente (importante)
Teste feito: permissões em `dontAsk` funcionam (comando fora da lista é negado). Achado: a ferramenta `Write` **sem caminho** escreve fora do diretório de trabalho; por isso o script usa regras com caminho (`Write(//…/**)`), cuja eficácia NÃO foi comprovada (o teste foi bloqueado pelo classificador de segurança). Mitigação: checagem de integridade do repositório principal e do `.env` no fim, e trava `EVOLUCAO_VALIDADO=1`. A 1ª execução real deve ser supervisionada pelo usuário.
