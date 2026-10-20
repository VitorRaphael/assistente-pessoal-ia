# Análise das skills oficiais da Anthropic (2026-10-20)

Relacionados: [[Skills-do-Claude]], [[Estudo-IA-e-Plano-de-Evolucao]].
Fonte lida (clone raso, só leitura): `github.com/anthropics/skills`: 19 skills + `spec/` (aponta para agentskills.io) + `template/`. Licença: Apache 2.0 na maioria; **`docx`, `pdf`, `pptx`, `xlsx` são proprietárias** (não copiar; já existem no seu Claude pelo plugin `anthropic-skills`).

| Skill oficial | Serve a nós? | Decisão |
|---|---|---|
| `skill-creator` | **Sim, o método**: descrição é o gatilho principal, o Claude tende a NÃO ativar skills (descrever com contextos e palavras do usuário), `SKILL.md` < 500 linhas com `references/` sob demanda, explicar o porquê em vez de "MUST", escrever 2-3 prompts de teste e comparar com/sem a skill | **Adotado**: descrições das nossas 8 skills reforçadas; já instalada globalmente, não duplicar |
| `webapp-testing` | **Sim, a ideia** (reconhecer antes de agir, esperar a rede, ler console). Usa Playwright, que não está instalado | **Adaptado** como `.claude/skills/testar-app-web` com Chrome headless mudo e modo `?demo` |
| `mcp-builder` | Só se adotarmos cliente MCP (backlog) | Guardado para depois |
| `claude-api` | Útil ao falar com Claude via API (cache de prompt, modelos) | Já instalada globalmente |
| `discernment-nudge` | Boa ideia de produto (2-3 perguntas para o usuário checar fatos/premissas em respostas que ele vai usar); para o Jarvis por VOZ seria ruído | Não adotada agora; possível no painel de pesquisa/Gemini |
| `frontend-design`, `doc-coauthoring`, `skill-creator` | Já instaladas | Nada a fazer |
| `internal-comms`, `brand-guidelines`, `theme-factory`, `canvas-design`, `algorithmic-art`, `slack-gif-creator`, `web-artifacts-builder`, `academy-guide` | Fora do escopo do Jarvis | Ignoradas |
| `docx`, `pdf`, `pptx`, `xlsx` | Proprietárias | Não copiar; usar as instaladas |

Padrão de estrutura que passamos a seguir: `nome/SKILL.md` (+ `references/`, `scripts/`, `assets/` quando a skill crescer), frontmatter só com `name` e `description` (o padrão aberto agentskills.io).
Não registrei o marketplace `anthropics/skills` (`/plugin marketplace add`): instalaria plugins que já temos.
