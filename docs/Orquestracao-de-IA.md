---
tags: [jarvis, orquestracao, estudo, pvd]
atualizado: 2026-10-30
---

# Orquestração de IA — estudo (Parte 1)

Origem: nota "Estudo I.A" do usuário (2026-10-30). Só estudo e planejamento, **sem código**. Ligada a [[Jarvis-do-Filme]], [[Estrategia-IA-Tripla]], [[Plano-App-e-Tri-IA]] e [[Gemini-Limites]].

## 1. O problema e o objetivo
- Estudos dispersos atrapalham o avanço de cada projeto. Dois projetos: **Jarvis** e **Sistema PVD**.
- Ideia: maximizar o Jarvis como uma **rede de IAs com um único objetivo: desenvolver e concluir o PVD** (planta e projeto do PVD já estruturados; o Jarvis é a "funcionária").
- Dois eixos de expansão: **hierarquia de IAs com objetividade** e **controle/visualização do trabalho estilo "The Sims"**.

## 2. Ferramentas estudadas (fonte: páginas oficiais, lidas em 2026-10-30)
| Ferramenta | O que é | Licença / custo | Linux | Ideia útil para o Jarvis |
|---|---|---|---|---|
| **Orca** (onorca.dev) | "ADE" de agentes: vários agentes em paralelo, cada um em sua **worktree git**; 27 agentes (Claude Code, Codex, Gemini, Copilot, OpenCode...); diffs, navegador, CLI para o agente controlar o ambiente; apps iOS/Android | MIT, gratuito | sim | Orquestrar **IAs de provedores diferentes** e isolar o trabalho em worktrees |
| **Claude Squad** (smtg-ai) | Gerencia vários agentes (Claude Code, Codex, Aider) em workspaces isolados, com tmux + `gh` | AGPL-3.0 (cuidado se for copiar código) | sim | Separação do trabalho de cada agente e revisão antes de aceitar |
| **Alethe** (alethe-agents.kc1t.com) | Painel desktop local-first: vários agentes e terminais (PTY reais), layouts, retoma sessões, estado ao vivo | open source, sem conta | sim (AppImage, v1.2) | Painel "ver os agentes na tela". Os recursos de consumo de tokens e QR de controle remoto citados na nota **não apareceram na página**; conferir no app |
| **awesome-agent-orchestrators** (andyrewlee) | Lista curada em 4 grupos: executores paralelos (vibe-kanban, amux, tutti...), enxames multiagente (claude-flow, gastown, kodo...), assistentes pessoais, laços autônomos | — | — | Catálogo para buscar padrões. A lista avisa que muitos projetos são instáveis |
| **Maestri** (themaestri.app) | Só macOS; não lido a fundo | — | **não** | Só como inspiração de conceitos |

Nota: o link da nota estava como `andryewlee/.../pulls`; o repositório real é `andyrewlee/awesome-agent-orchestrators`.

## 3. Codex e Antigravity
- **Codex (OpenAI):** o CLI é software gratuito e não existe assinatura separada; o uso vem do plano do ChatGPT. Free e Go têm acesso limitado; Plus (US$ 20/mês) dá algo como 45–225 mensagens locais por janela de 5 h (os blogs divergem, **conferir na página oficial** `developers.openai.com/codex/pricing` antes de decidir). Também funciona por chave de API, pago por token. **Não é gratuito para uso sério.**
- **Antigravity (Gemini):** já em uso pelo Jarvis (`agy`, modelo `gemini-3.8-flash-low`), com cota medida e controlada em [[Gemini-Limites]].

## 4. O que é orquestração (conceito de trabalho)
Cinco peças: **planejador** (decide), **executores** (IAs diferentes, cada uma no que faz melhor), **estado compartilhado** (arquivo de tarefa, não texto repassado), **verificador** (confere o resultado) e **orçamento** (tokens/cota). O diferencial do Orca que interessa: o Claude só chama sub-agentes dele; um orquestrador externo chama qualquer IA.

O Jarvis **já tem** boa parte disso: `/delegations` (painel), `insights` (roteamento aprendido, consultivo), handoff ao Gemini, cota, `honesty.py` (verificação do que foi dito contra o que foi feito) e a Visão (Claude remoto). Falta a camada que **decide e acompanha**: registro de executores, tarefa estruturada e verificador.

## 5. Perguntas do usuário e respostas
1. **A IA local ainda vale?** Sim, como **porteira**, não cérebro: classificar intenção, `dataguard`, offline, custo zero. É o desenho atual. Manter o `gemma4:e4b`; trocar por um menor só se faltar RAM.
2. **Cadeia "entende → escreve prompt → executa"?** Boa direção, mas o passo do meio (só reescrever prompt) perde informação e gasta tokens (piso de ~12 mil por fala no Gemini, [[Jarvis-do-Filme]] seção 10). Dividir **por função**: planejador (tarefa estruturada: objetivo, contexto, critério de pronto, executor) → executor → verificador.
3. **Interface estilo "The Sims":** evolução da tela de Delegações; fazer **por último**, depois que a orquestração funcionar.
4. **Para ajudar o PVD:** precisa de **fonte única** (planta, requisitos) e um backlog de tarefas; sem isso os agentes ficam sem rumo.

## 6. Próximos passos (propostos, não feitos)
1. **Experimento A/B** (skill `experimentos-e-placar`): ~10 tarefas reais do PVD, envio direto contra a cadeia planejador→executor→verificador; medir qualidade, tokens e tempo. **Bloqueio:** o usuário precisa dizer onde está o material do PVD.
2. Definir o formato da **tarefa estruturada** e o **registro de executores** (Claude, Gemini, Codex, local) com custo e cota.
3. Testar uma ferramenta pronta (Orca, MIT) como alternativa a construir tudo; decidir entre usar e embutir ideias.
4. Painel visual (Sims) sobre `/delegations`.

## Fontes
- https://onorca.dev · https://smtg-ai.github.io/claude-squad/ · https://alethe-agents.kc1t.com
- https://github.com/andyrewlee/awesome-agent-orchestrators
- Preço do Codex: https://developers.openai.com/codex/pricing (e blogs que o resumem, valores a conferir)
