# Skills do Claude para o Projeto Jarvis (`.claude/skills/`)

Relacionados: [[Estudo-IA-e-Plano-de-Evolucao]], [[JARVIS-Index]].
Cada pasta tem um `SKILL.md` (nome + descrição de quando usar + método). O Claude Code ativa a skill sozinho quando a tarefa casa com a descrição; também dá para pedir pelo nome.
| Skill | Para quê |
|---|---|
| `desempenho-hardware` | medir/acelerar CPU, RAM, iGPU, inferência local; protocolo A/B e números-base |
| `codigo-limpo` | escrever e revisar código com simplicidade e testes |
| `python-fastapi-jarvis` | convenções reais do backend; receita de ferramenta nova |
| `ia-generativa-local` | prompts, ferramentas, contexto, cascata, memória, avaliação com modelos pequenos |
| `seguranca-de-agentes` | texto de fora = dado, ordens só do usuário, filtros em código, aprendizado só sugere |
| `experimentos-e-placar` | hipótese, medição, critério de aceite, registro; placar de desempenho |
| `estudo-de-codigo-aberto` | estudar repositórios/livros em somente leitura e virar proposta testável |
| `testar-app-web` | validar o app web em Chrome headless mudo, modo ?demo, console e CSP (adaptada da webapp-testing da Anthropic) |
| `marketing-e-copy` | posicionamento, página de venda, funil e métricas dos projetos do usuário |
Para criar outra: nova pasta com `SKILL.md` (frontmatter `name` e `description`), conteúdo curto, procedural e com números reais; atualizar esta tabela.
Veja também [[Skills-Anthropic-Analise]].
