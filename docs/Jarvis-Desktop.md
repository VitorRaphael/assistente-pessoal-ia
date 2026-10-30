---
tags: [jarvis, desktop, bancada, estudo, alethe]
atualizado: 2026-10-30
---

# Jarvis Desktop — a bancada (rascunho de visão)

Só estudo e planejamento, **sem código**. Ligada a [[Jarvis-Mobile-e-Desktop]], [[Orquestracao-de-IA]], [[Novo-App-Jarvis]] e [[Palacio-de-Memoria]].

## 1. Decisões do usuário (2026-10-30)
- O desktop é uma interface **totalmente diferente** do mobile: fundo **preto**; o ícone fica pequeno, no canto superior esquerdo, com o nome "Jarvis" ao lado (como o do Claude durante o uso).
- **Eliminar a "sessão remota"** (Visão): aproximar o máximo possível de um modelo estruturado **sobre o uso do terminal**, inspirado no Alethe.
- O PVD é a **última etapa** (prova de que a ferramenta funciona); antes disso, tarefas-teste de pesquisa, edição e visualização de um arquivo, para ver as IAs trabalhando juntas num mesmo arquivo (que imita um projeto).
- Forma: um app de mesa de trabalho com vários terminais de IAs diferentes. **O celular não precisa aproveitar nada** (revoga o "mobile comanda" para esta ferramenta): o foco é trazer melhorias explícitas no desktop.
- **Raias (ideia do usuário):** tela em 4 partições, cada uma com **objetivo e skills próprios** (ex.: Gemini, Claude, Gemini, Claude), podendo abrir mais terminais dentro de cada raia. Motivo: ao conversar numa única sessão, parar para corrigir um erro faz o usuário perder o rumo e o foco. A orquestração de uma "tarefa" entre as IAs é o passo seguinte (a conferir em CodeAgentSwarm e Orca, ainda não lidos).
- O usuário ainda não sabe exatamente o que quer: o objetivo é elaborar juntos uma ferramenta de trabalho diária, útil e inovadora.

## 2. Estudo do Alethe (somente leitura)
- Repositório `Kc1t/alethe-agents`, commit `17acb09` (2026-10-26), v1.7.0. Clone raso no scratchpad; nada instalado nem executado.
- **Licença: AGPL-3.0.** Copiar código obrigaria o Jarvis a ser AGPL. **Só extraímos ideias e reescrevemos do zero.**
- Pilha deles: Tauri 2 + Rust + React + `xterm.js` + `portable-pty`; estado em JSON local; ~170 mil linhas. Nós: Python/FastAPI + navegador.
- Lido: `README.md`, `docs/OVERVIEW.md`, `docs/ORCHESTRATOR_ROADMAP.md` (início), cabeçalhos de `orchestrator_core.rs`, `handoff.rs`, `agent_events.rs`, `ai_memory.rs`, `remote/http.rs`. Não li o resto (separar do que só sei pelo site).

### Ideias que importam
| Ideia do Alethe | Onde está | Por que importa para nós |
|---|---|---|
| Terminais **reais (PTY)** persistentes, com scrollback em disco; fechar a janela não mata o trabalho | `pty.rs`, `docs/OVERVIEW.md` | Acaba com a sessão remota: o agente roda no terminal de verdade, e as permissões são respondidas ali |
| Modelo Grupo → Projeto → Terminal → abas (Claude, Codex, shell no mesmo painel) | `docs/OVERVIEW.md` | Organização do dia a dia |
| **Orquestrador por ferramentas MCP**: o planejador chama `delegate`, `check`, `steer`, `send`, `answer`, `cancel`, `release`, `diff`, `status`; fila com limite de simultâneos; estados queued/running/done/failed/cancelled/interrupted/blocked | `orchestrator_core.rs` | É exatamente a "camada que decide e acompanha" que faltava no Jarvis |
| Retomar sessão por id depois de queda | `claude_sessions.rs`, `codex_sessions.rs` | Continuidade |
| **Handoff**: levar a conversa de um agente para outro | `handoff.rs` | Trocar de IA quando a cota acaba |
| Hooks do Claude (`SubagentStart/Stop`) enviam eventos para um ouvinte local com token | `agent_events.rs` | Estado ao vivo dos agentes sem adivinhar pela tela |
| Consumo e cota por provedor; tese do roteiro: gerenciar IAs de **fornecedores diferentes para nunca ficar sem uso** | `ORCHESTRATOR_ROADMAP.md`, `*_usage.rs` | Casa com o `Gemini-Limites` do Jarvis |
| Worktree por tarefa, diff no cartão, aplicar de volta à branch | `worktrees.rs`, `git_control.rs` | Isolamento e revisão |
| Memória de longo prazo ligada a todos os agentes via MCP | `ai_memory.rs` | Casa com o Palácio de Memória |
| Controle remoto na rede local com pareamento | `remote/` | O Jarvis já tem isso (Tailscale + aparelho pareado + push) |
| Achado do roteiro deles: o Claude em modo `stream-json` **não tem canal de aprovação** (nega sozinho) | `ORCHESTRATOR_ROADMAP.md` fase 1 | Mais um motivo para usar terminal real |

## 2b. Estudo aprofundado do Alethe: o orquestrador (2026-10-30)
Lido: `orchestrator_core.rs` (definição das ferramentas, linhas ~3160-3400), cabeçalho de `orchestrator_rules.rs`, `worktrees.rs`, `session_watcher.rs`, `supervisor.rs`, `resource_manager.rs`, `agent_cost.rs`. Não li as ~5 mil linhas de lógica da fila; o que segue vem das descrições das ferramentas.

**Achado principal:** o Alethe tem dois mundos separados. (1) Painéis de terminal real, manuais. (2) Um quadro de orquestração com *workers sem terminal* (processos em modo headless: Claude por `stream-json`, Codex por `app-server`). O planejador é um agente que chama o orquestrador por ferramentas MCP. Os terminais *não* conversam entre si; a ligação é feita pelo orquestrador.

| Ferramenta deles | Semântica que vale reaproveitar |
|---|---|
| `delegate` | Lote de tarefas autocontidas; `isolate` = worktree por worker; `readOnly` para revisão; `kind` (research/code/review/command/docs) e `effortClass` para roteamento; `role` configurado pelo usuário; `timeoutSeconds` (900) e o worker parado **entrega o que já escreveu**; revisão independente por *outro modelo* |
| `check` | Bloqueia até 45 s e **devolve de novo** o que não foi confirmado (`ack`): nada se perde se a resposta falhar |
| `steer` x `send` | steer corrige a rodada em curso; send enfileira trabalho novo na mesma conversa |
| `answer` | Worker `blocked` (esperando decisão humana) segura a vaga até aceitar/recusar/abortar |
| `release` | "Contabilize cada worker: ou manda mais trabalho ou libera" |
| `diff`, `status`, `cancel` | Revisão, estado sem bloquear, interrupção |
| `rules` | Conjuntos de regras: **Geral sempre vale + o da área** (Backend/Frontend). É a nossa *carta de missão* |
| `open_shell`/`shell_output` | Processos longos (servidor, build) vigiados no quadro |

Limites reconhecidos por eles: Claude como worker roda **sem canal de aprovação** (bypass); cota é medida por fornecedor e não se compara entre fornecedores; mensagem do resumo: "ninguém faz gestão de uso entre fornecedores".

**Implicação para o Jarvis (TUI):** em vez de workers headless, usar **terminais reais em `tmux`**: `send-keys` faz o papel de `send/steer`, `capture-pane` o de `shell_output/check`, e a aprovação é respondida no próprio terminal. A TUI do Jarvis seria o quadro (estado, cota, cartas de missão, desvio) por cima. A conferir: `Claude Squad` (Go, tmux + TUI) é a referência direta dessa forma.

## 2c. Claude Squad, Orca, Maestri e a lista de orquestradores (2026-10-30)
**Claude Squad** (`smtg-ai/claude-squad`, commit `ce1ffb4`, **AGPL-3.0**, Go, ~9,4 mil linhas) — **código lido**: `session/tmux/tmux.go`, `session/instance.go`, `ui/preview.go`, `daemon/daemon.go`, README.
- Cada sessão = `tmux new-session -d -s <nome> -c <pasta> <programa>`, histórico de 10 mil linhas, mouse ligado; uma **worktree git** por sessão; pausar (remove a worktree e guarda a branch) e retomar; commit+push; abas de pré-visualização e diff; "perfis" (nome → comando) para Claude, Codex, Gemini, Aider.
- **Detecção de estado sem IA:** a cada ciclo captura o painel (`capture-pane`) e compara um *hash*: mudou = rodando, igual = pronto. Pedido de permissão = **texto fixo** por programa (Claude: "No, and tell Claude what to do differently"; Gemini: "Yes, allow once"; Aider: "(Y)es/(N)o/(D)on't ask again"). Frágil: depende da versão do CLI (o FAQ deles manda atualizar o programa).
- Enviar prompt = `send-keys`. O modo "auto-yes" aperta Enter sozinho nos pedidos: **não adotamos** (contraria a nossa segurança).
- **Não tem** objetivo/papel por sessão, nem comunicação entre sessões, nem memória: são sessões isoladas. Aqui está o nosso espaço.

**Orca** (`stablyai/orca`, MIT) — **só o site lido, código não**: worktree por tarefa; "mande um prompt para 5 agentes, compare, junte o melhor"; comentários inline no diff devolvidos ao agente; uso (5 h / semana) por conta; status "aguardando permissão"; CLI para o agente controlar o ambiente. Frase de usuário citada no site (não verificada): "revisores só leem, escritores têm worktrees; um dono integra e testa".

**Maestri** (macOS, **fechado**, grátis/Pro US$ 18; só o site lido): terminais ligados por linhas e agentes **escrevendo no terminal um do outro (PTY)**; **papéis reutilizáveis** com instruções; **notas escritas pelos agentes** (log/decisões do projeto); "Ombro", uma IA *local* que observa os agentes, resume ao terminar e sugere o próximo passo — é o nosso vigia local.

**Lista `awesome-agent-orchestrators`** (só descrições lidas, nenhum projeto aberto). Seção "TUI/CLI" tem dezenas de ferramentas com tmux. Padrões que valem estudar depois:
| Projeto | Ideia |
|---|---|
| **Cyclops** | Caixa de correio durável entre agentes no tmux, entrega em fila por destinatário, e **não injeta texto se o humano está digitando** |
| **Concord MCP / swarm-protocol** | Reivindicar trabalho, **detectar colisão de edição**, passar a posse, evidência de revisão |
| **ReevesAgents** | MCP opcional para um agente criar, ler, guiar e parar os outros em janelas tmux |
| **tmux-ide / OpenRig** | Layout de equipe em arquivo YAML versionado (= nossa carta das raias) |
| **Sno Station** | Passa a tarefa a outro agente quando o limite de uso acaba; revisão cruzada entre fornecedores |
| **aGiTrack** | Commit por rodada com prompt, modelo e custo na mensagem (linha do tempo grátis) |
| **agent-manager** | Prompt cai no painel sem anexar; revisão de diff no terminal com comentário de linha devolvido ao agente |

### Síntese para a TUI do Jarvis (proposta)
1. **Base:** sessão `tmux` com 4 raias, definidas em um arquivo YAML (`raias.yml`: nome, programa, carta de missão, worktree).
2. **Vigia sem IA** (hash do painel + textos de permissão), com o `gemma` local só para resumir ("terminou: fez X, falta Y"), como o Ombro.
3. **Comunicação** por caixa de correio em arquivos + `send-keys` **protegido** (nunca escrever se o humano está digitando — lição do Cyclops).
4. **Arquivo vivo:** dono por trecho e aviso de colisão (Concord).
5. **Passar o bastão** com resumo; cota por IA na barra.
6. **Diferencial frente a todos:** raias com objetivo e skills fixos, e a raia **Desvios**.
Riscos: textos de permissão mudam com a versão; `send-keys` mal sincronizado corrompe o que o humano digita; 4 IAs gastam cota.

## 2d. Segunda rodada: repositórios lidos (2026-10-30)
Clones rasos no scratchpad, nada instalado. `tmux 3.6` já instalado pelo usuário. Todos **MIT/Apache** (ideias e até trechos com aviso são permitidos; mesmo assim reescrevemos pequeno).
| Repositório (commit) | Lido | O que ensina |
|---|---|---|
| **Cyclops** `cyclops-team/cyclops` (`a84d44b`, MIT, Rust) | README, `STATUS.md`, manifestos `claude.toml` e `agy.toml` | Caixa de correio **durável** (grava e dá `fsync` antes de tocar no terminal); remetente = quem conectou no socket, nunca um campo da mensagem; o painel recebe **uma linha** ("resumo + comando para retirar") e o corpo fica na caixa; fila FIFO por destinatário; **não escreve se há rascunho humano, modal, pedido de permissão, cota esgotada ou painel morto**; cada resultado é registrado, inclusive "não verificado"; nunca refaz por tempo. Detecção de estado por **manifesto por CLI** com 3 fontes: *hooks* (autoridade do ciclo de vida) > *título do painel* (só prova "trabalhando") > *tela* (única que confirma "ocioso", permissão, cota). Medido: o título do Claude marca "ocioso" durante o turno inteiro (1203 oscilações em 6 h), por isso título nunca afirma ocioso sozinho |
| **Concord MCP** `Get-Concord-AI/concord-mcp` (`56cefcf`, MIT, TS) | README | Agentes **reivindicam** arquivos; sobreposição é avisada *antes* de editar; trocam mensagens; passam posse; entregam evidência a um revisor independente. Exemplo no README: Claude e Codex resolvem a disputa por `page.tsx` conversando |
| **tmux-ide** `wavyrai/tmux-ide` (`a1a3546`, MIT) | README, `ide.yml` | Layout da equipe em **YAML versionado** (painéis, comando, tamanho, foco, `master_pane`, `worktree_root`, `stall_timeout`); **o tmux continua dono dos processos: fechar a interface não para nenhum agente** |
| **hcom** `aannoo/hcom` (`de33e31`, MIT) | README | Prefixo `hcom claude` / `hcom codex` liga agentes de terminais diferentes; lista `agy` entre os suportados |
| **ClawTeam** `HKUDS/ClawTeam` (`0119833`, MIT, **Python**, 28 mil linhas) | README | Equipe de agentes com caixas de entrada por **arquivo** ou P2P, modelos de equipe |
| **Rove** `Sma1lboy/rove` (`27ca395`, MIT) | README | Cada tarefa = worktree + branch; sessões sobrevivem a desconexão; **Inbox** de trabalhos terminados; cartões de Kanban que o próprio agente move; API para agentes despacharem tarefas |
Não abertos: MulmoTerminal, OpenRig e agent-manager (clonados, sem leitura).

**Fatos que mudam o desenho (do manifesto do Cyclops, medidos por eles em Mac; a confirmar aqui):**
- **Claude Code** aceita `--settings <arquivo>` por painel com *hooks* (`UserPromptSubmit`, `Stop`, `PermissionRequest`, `Notification`...), sem tocar no `~/.claude`. Estado pode vir do próprio agente, sem raspar a tela.
- **Antigravity (`agy`)** tem hooks em `.agents/hooks.json` (`PreInvocation`, `Stop`), mas o Cyclops o chama de "o membro fraco da frota": não confirma o recebimento da mensagem. Nosso "Gemini" é o `agy`.
- **Gemini CLI** está como `unverified` no Cyclops e o binário `gemini` nem existe neste PC.

## 4. Estrutura proposta v0 (para discutir)
**Princípios**
1. **O tmux é dono dos processos.** A bancada pode fechar ou cair sem matar nenhuma IA (tmux-ide, Claude Squad).
2. **Estado em camadas:** hooks do agente > título do painel > tela. Título nunca afirma "ocioso" sozinho (Cyclops).
3. **Correio durável**, corpo em arquivo, painel recebe uma linha; **nunca escreve por cima do que o humano está digitando** ou de um pedido de permissão.
4. **Posse de arquivo:** quem edita reivindica o trecho; colisão é avisada antes (Concord).
5. **Nada de auto-aprovar** pedidos de permissão (decisão de segurança do Jarvis).
6. **Tudo registrado** num diário append-only (também vira a linha do tempo e a medida de melhoria).

**Peças (Python, no padrão do Jarvis)**
```
bancada/
  raias.yml            # 4 raias: nome, programa (claude|agy), missão, pasta/worktree
  missoes/*.md         # cartas de missão (objetivo, skills, limites, pronto quando)
  src/bancada/
    tmuxctl.py         # criar sessão/painéis, capture-pane, send-keys (um só lugar)
    estado.py          # manifestos por CLI: hooks > título > tela
    correio.py         # caixa de correio append-only + fila + porteiro (guarda de digitação)
    posse.py           # reivindicar/soltar trechos, aviso de colisão
    cota.py            # reaproveita a contagem do Gemini-Limites
    vigia.py           # resumo local opcional (gemma) quando uma raia termina
    diario.py          # eventos append-only (jsonl)
    tui.py             # painel de controle (Textual): raias, estado, cota, desvio
  data/bancada/        # diário, correio, estado
```
**Raias iniciais (teste):** Pesquisa (`agy`) · Edição (`claude`) · Desvios (`claude`/`agy`) · Revisão (a IA diferente da que edita; somente leitura).
**Fatia 0 (descartável, antes de qualquer código do app):** abrir as 4 raias em tmux, conferir se hooks do Claude e a tela do `agy` realmente revelam trabalhando/pronto/permissão.

## 3. Perguntas em aberto
1. Forma do app: **página no navegador** (terminais reais via `xterm.js` + PTY no FastAPI, serve também ao celular) ou **TUI no terminal**? Proposta: página.
2. Tarefa-teste inicial e arquivo-alvo.
3. Quais ideias da seção 2 entram na primeira fatia.

## Fontes
- https://alethe-agents.kc1t.com · https://github.com/Kc1t/alethe-agents (AGPL-3.0)
