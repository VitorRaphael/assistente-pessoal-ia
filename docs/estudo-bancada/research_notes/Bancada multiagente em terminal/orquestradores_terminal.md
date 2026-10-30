# Orquestradores de agentes de IA em terminal (tmux/PTY): catálogo, padrões e lições

Pesquisa feita em 2026-10-30. Fontes principais: READMEs e docs lidos pela API do GitHub (`gh api repos/.../readme`), metadados da API (estrelas, licença, linguagem, datas `created_at`/`pushed_at`, todos de 2026-10-30), issues abertas e fechadas, e a lista [awesome-agent-orchestrators](https://github.com/andyrewlee/awesome-agent-orchestrators). Onde algo vem de site de marketing ou de terceiros, está marcado. Não li código-fonte linha a linha. As afirmações de arquitetura vêm de README/docs/issues escritas pelos próprios autores.

Legenda de licença (pelo que importa para o Jarvis): **AGPL/GPL** = só ideias, nada de código. **MIT/Apache-2.0** = dá para reaproveitar código com atribuição (Apache exige preservar o NOTICE).

## Q1. Quais projetos existem (2025–2026) para trabalho multiagente em paralelo no terminal? Licença, linguagem, atividade, arquitetura, papéis, comunicação, detecção de estado, diferencial

### Takeaway
O ecossistema explodiu em 2026: a seção "Terminal (TUI/CLI)" da awesome list sozinha tem cerca de 27 ferramentas, e há dezenas de "swarms" e "primitivas". Só um projeto do grupo pedido é AGPL (Claude Squad) e um é GPL-3.0 (Vigil). Todos os outros são MIT ou Apache-2.0. O mais parecido com a "bancada" em Python é o **AWS CLI Agent Orchestrator (CAO)**: Python, Apache-2.0, tmux, perfis Markdown+YAML com `role`/`skills`, inbox em SQLite e detecção de estado por provedor.

### Cited Findings

#### Visão geral da lista curada
- A awesome list separa "Parallel Coding Agents — Terminal (TUI/CLI)", "Desktop & Web", "Multi-Agent Swarms", "Autonomous Loop/Task Runners", "Agent Infrastructure & Primitives" e "Resting". Ela cobre ferramentas "open source and source available" — [awesome-agent-orchestrators](https://github.com/andyrewlee/awesome-agent-orchestrators)
- A mesma lista põe **swarm-protocol** ("last commit 2026-03") e **vibe-kanban** ("last commit 2026-04") em "Resting" — [awesome-agent-orchestrators](https://github.com/andyrewlee/awesome-agent-orchestrators). Para o vibe-kanban isso é contradito pela API, que dá `pushed_at` 2026-10-29, e o README diz "Vibe Kanban is sunsetting" — [vibe-kanban](https://github.com/BloopAI/vibe-kanban)

#### Ficha por projeto (metadados = API GitHub em 2026-10-30)

**Claude Squad** — [smtg-ai/claude-squad](https://github.com/smtg-ai/claude-squad)
- **AGPL-3.0**, Go (89.8%), 8,7k★, 624 forks, criado em 2025-03-09, v1.0.20 em 2026-08-20 — [repo](https://github.com/smtg-ai/claude-squad)
- Funcionamento descrito no README: "(1) tmux to create isolated terminal sessions for each agent, (2) git worktrees ... each session works on its own branch, (3) a simple TUI". Roda Claude Code, Codex, Gemini, Aider, OpenCode e Amp. Tem uma flag `-y/--autoyes` "[experimental]" que aceita prompts automaticamente — [README](https://github.com/smtg-ai/claude-squad)
- Papéis: nenhum. Só "profiles" `{name, program}` em `~/.claude-squad/config.json` (adicionados em 2026-03, PR #264) — [README](https://github.com/smtg-ai/claude-squad)
- Estado: um "status monitor" faz `tmux capture-pane`. Um tick de metadados a cada 500 ms calcula o diff git de cada instância. O PR #279 passou a calcular o diff completo só da instância selecionada (as outras usam `git diff --numstat`), porque N diffs completos ficavam na memória sem uso — [PR #279](https://github.com/smtg-ai/claude-squad/pull/279)
- Não há comunicação entre agentes. O diferencial é rodar cada agente em background (detached) com worktree próprio, mais pause/checkout/resume e revisão do diff antes de aplicar — [README](https://github.com/smtg-ai/claude-squad)

**AWS CLI Agent Orchestrator (CAO)** — [awslabs/cli-agent-orchestrator](https://github.com/awslabs/cli-agent-orchestrator)
- **Apache-2.0**, Python (88.6%) com um pouco de Rust/TS, 1,5k★, 306 forks, 102 contribuidores, criado em 2025-07-29, v2.5.3 em 2026-10-08. Pede Python ≥3.11, tmux ≥3.3 e uv — [README](https://github.com/awslabs/cli-agent-orchestrator)
- Arquitetura: um `cao-server` local abre as CLIs dos provedores em sessões tmux isoladas e dá ao supervisor ferramentas para coordenar os workers. "The agents remain full CLI processes with their native authentication". Tem Web UI em `localhost:9889`, MCP de operações, flows (agendados) e workflows (pipelines) — [README](https://github.com/awslabs/cli-agent-orchestrator)
- Provedores: Kiro (padrão), Claude Code, Codex, **Antigravity CLI**, Hermes, Kimi, MiniMax, Copilot CLI, OpenCode, OMP, Cursor e Grok Build. Gemini CLI não aparece na lista — [README](https://github.com/awslabs/cli-agent-orchestrator)
- Papéis: "Agent profiles are Markdown files with YAML frontmatter ... the Markdown body becomes the agent's system prompt". Campos: `name`, `description`, `role` (por ex. `supervisor`, `developer`, `reviewer`, `workflow_scout`), `provider`, `allowedTools`, `delegateTools` (o teto do que o agente pode delegar via `assign`/`handoff`), `skills` (nomes exatos ou padrões fnmatch), `prompt` e `provider_init_timeout` — [docs/agent-profile.md](https://github.com/awslabs/cli-agent-orchestrator/blob/main/docs/agent-profile.md)
- Comunicação: `clients/database.py` guarda sessões, terminais e inbox em SQLite. A saída e o status passam por `fifo_reader.py`, `status_monitor.py`, `event_bus.py` e `inbox_service.py`. A inbox mistura entrega imediata com entrega adiada — [CODEBASE.md](https://github.com/awslabs/cli-agent-orchestrator/blob/main/CODEBASE.md). As issues mostram que a inbox só entrega quando o terminal está IDLE/completed — [issue #43](https://github.com/awslabs/cli-agent-orchestrator/issues/43), [issue #405](https://github.com/awslabs/cli-agent-orchestrator/issues/405)
- Estado: cada provedor tem regex sobre o buffer (`IDLE_PROMPT_PATTERN`, `permission_prompt_pattern`) e devolve IDLE/PROCESSING/WAITING_USER_ANSWER/COMPLETED — [issue #43](https://github.com/awslabs/cli-agent-orchestrator/issues/43), [issue #68](https://github.com/awslabs/cli-agent-orchestrator/issues/68)

**Cyclops** — [cyclops-team/cyclops](https://github.com/cyclops-team/cyclops)
- **MIT**, Rust, 14★, criado em 2026-08-01, v1.1.0. Existe ainda uma implementação legada em shell/Python, só leitura, na tag `v1-final` — [STATUS.md](https://github.com/cyclops-team/cyclops/blob/main/STATUS.md)
- Arquitetura: o daemon `cyclopsd` "watches tmux panes without polling", combina sinais de manifest e de hooks para formar o estado e grava journals NDJSON append-only — [STATUS.md](https://github.com/cyclops-team/cyclops/blob/main/STATUS.md)
- Comunicação: mailbox durável mais uma "doorbell" de uma linha no pane. "A send is durably accepted, fsynced, before any terminal write begins." O remetente é quem conectou no socket. O corpo fica no mailbox e o pane recebe só um resumo com o comando de claim. A entrega é FIFO por destinatário. A doorbell não é enviada se houver "a human draft positively observed" ou um bloqueio nomeado (modal, permissão, quota, pane morto, copy-mode) — [README](https://github.com/cyclops-team/cyclops). Um detalhe: "Ambiguous or absent composer evidence does not hold it". O cola é lido de volta uma vez, o Enter é pressionado uma vez e "Nothing is retried on a timer" — [STATUS.md](https://github.com/cyclops-team/cyclops/blob/main/STATUS.md). A awesome list chama isso de "fail-closed", mas os docs do próprio projeto mostram que na dúvida a doorbell é enviada.
- Estado: 52 manifests de detecção. Só 5 foram medidos contra a CLI real (Claude Code, Codex, Antigravity, Cursor Agent, Kimi). Os outros 47 levam `version_tested = "unverified"` — [README](https://github.com/cyclops-team/cyclops)
- Medidas publicadas: `tmux send-keys` cru tem p50 de 2,61 ms e "proves nothing (no record, no sender, no ordering, no claim, no receipt)". `cyclops msg.send` tem p50 de 3,06 ms com fsync — [README](https://github.com/cyclops-team/cyclops)

**tmux-ide** — [wavyrai/tmux-ide](https://github.com/wavyrai/tmux-ide)
- **MIT**, TypeScript, 559★, criado em 2026-03-11, push em 2026-10-30 — [repo](https://github.com/wavyrai/tmux-ide)
- Camadas: o tmux é dono de "Processes, PTYs, sessions, windows, panes and persistence". O daemon cuida de descoberta, estado e streams. O app cuida da UI. "If the app or daemon stops, your sessions are still ordinary tmux." — [README](https://github.com/wavyrai/tmux-ide)
- Estado de cada pane (working/blocked/done/idle) vem de hooks do Claude Code, de um auto-relato de uma linha (`tmux set-option -p @agent_state "working:$(date +%s)"`) ou, se faltar os dois, da leitura da tela — [README](https://github.com/wavyrai/tmux-ide)
- Coordenação por script: `tmux-ide send %2 "..."`, `tmux-ide wait agent-status api --status done` e `team --json`. O README diz: "tmux-ide shows and connects the agents; it does not orchestrate them" — [README](https://github.com/wavyrai/tmux-ide)
- Layout versionado no repo: o README atual usa `.tmux-ide/workspace.yml` com templates — [README](https://github.com/wavyrai/tmux-ide). A awesome list fala em `ide.yml` "including preset agent-team layouts" — [awesome list](https://github.com/andyrewlee/awesome-agent-orchestrators). Provavelmente o nome do arquivo mudou.

**hcom** — [aannoo/hcom](https://github.com/aannoo/hcom)
- **MIT**, Rust, 616★, criado em 2025-07-21, push em 2026-10-21 — [repo](https://github.com/aannoo/hcom)
- Comunicação via hooks: "Hooks record activity to a local SQLite database and deliver messages from it: agent → hooks → db → hooks → other agent". "Messages arrive mid-turn (after tool calls) or wake idle agents immediately." — [README](https://github.com/aannoo/hcom)
- Os agentes rodam em terminal real ("Every agent runs in a real terminal you can see, scroll, and interrupt"), em kitty, wezterm, tmux, zellij, cmux ou herdr. O modo `--headless` é opcional. Há `--tag` para endereçar um grupo (`@tag`) e `--hcom-system-prompt` — [README](https://github.com/aannoo/hcom)
- Exemplo de reação a evento: `hcom events --idle luna --wait 600 && hcom send -b @nova -- "luna is done, review it"` — [README](https://github.com/aannoo/hcom)

**Rove** — [Sma1lboy/rove](https://github.com/Sma1lboy/rove)
- **MIT**, TypeScript, 181★, criado em 2026-05-09 — [repo](https://github.com/Sma1lboy/rove)
- Não usa tmux: um daemon é dono de tarefas, worktrees, issues e status de PR, e um "PTY Host" é dono das CLIs e "outlives the TUI". Tudo conversa por sockets unix — [README](https://github.com/Sma1lboy/rove)
- Cada tarefa tem worktree e branch próprios, com abas (Claude Code, Codex, shell) que compartilham os arquivos da tarefa. O README dá o exemplo "a refactor, a bug fix, and a review move at the same time". Uma tarefa criada de dentro de outra sessão "remembers which task and tab dispatched it, so workers report results back". Tem Kanban local, retomada após rate limit e "cross-engine handoff" — [README](https://github.com/Sma1lboy/rove)

**ClawTeam** — [HKUDS/ClawTeam](https://github.com/HKUDS/ClawTeam)
- **MIT**, Python, 5,5k★, criado em 2026-03-17. O último push foi em 2026-05-09, então está parado há uns 6 meses — [repo](https://github.com/HKUDS/ClawTeam)
- O agente líder chama `clawteam spawn`. Cada worker recebe "its own git worktree, tmux window, and identity". Os workers usam comandos de inbox e tarefas, `clawteam inbox send my-team leader "..."`, "auto-injected into their prompt". O backend tmux "auto-confirms" os prompts de confiança do Claude Code e do Codex em worktrees novos — [README](https://github.com/HKUDS/ClawTeam)
- Requisitos para uma CLI entrar: estar no PATH, rodar num diretório/worktree, aceitar a tarefa inicial (argumento ou input interativo) e "stay alive in tmux" — [README](https://github.com/HKUDS/ClawTeam)

**OpenRig** — [mvschwarz/openrig](https://github.com/mvschwarz/openrig)
- **Apache-2.0**, TypeScript/Node 22–24, 8,4k★ pela API, criado em 2026-04-01, v0.7.5 — [repo](https://github.com/mvschwarz/openrig)
- "Define your agent team in YAML, boot it with one command. Claude Code and Codex in the same rig". Há um agente líder (operator) e "seats" no tmux. `rig setup` mexe no `~/.tmux.conf` e pode instalar o Herdr. Existe um modo "non-interruptive" que pula os prompts de permissão — [README](https://github.com/mvschwarz/openrig)
- Um mantenedor resumiu numa issue: "the terminal is effectively the API: wake-ups, handoffs and reminders only arrive because something types them" — [issue #728](https://github.com/mvschwarz/openrig/issues/728)

**multi-agent-shogun** — [yohey-w/multi-agent-shogun](https://github.com/yohey-w/multi-agent-shogun)
- **MIT**, Shell, 1,4k★, criado em 2026-01-25, push em 2026-08-06 — [repo](https://github.com/yohey-w/multi-agent-shogun)
- Hierarquia: Shogun recebe as ordens, Karo distribui, 7 Ashigaru executam e 1 Gunshi (estrategista: "analysis, evaluation, and design") completa o time — [README](https://github.com/yohey-w/multi-agent-shogun)
- Comunicação por arquivos YAML: `inbox_write.sh` escreve "with flock (no race)" e `inbox_watcher.sh` usa `inotifywait` ("not poll"). O tmux `send-keys` só leva um "short nudge". "Message content is never sent through tmux". Texto e Enter vão em envios separados "for Codex CLI compatibility" — [README](https://github.com/yohey-w/multi-agent-shogun)
- Papéis com fronteiras de escrita no frontmatter: o Shogun lê `queue/reports/*` mas não escreve, o Karo só mexe em arquivos de coordenação e os Ashigaru só no próprio par tarefa/relatório. Os Ashigaru propõem "skill candidates", e o humano decide o que vira skill permanente — [README](https://github.com/yohey-w/multi-agent-shogun)
- Suporta Claude Code, Codex, Copilot, Kimi, OpenCode e **Antigravity** (`agy --dangerously-skip-permissions`). O `type: gemini` legado é tratado como Antigravity — [README](https://github.com/yohey-w/multi-agent-shogun)

**dmux** — [standardagents/dmux](https://github.com/standardagents/dmux)
- **MIT**, Node 18+ (o GitHub classifica a linguagem como HTML), 1,8k★, criado em 2025-08-20, push em 2026-08-16. Cada tarefa ganha um pane tmux com worktree e branch próprios. Dá para mandar o mesmo prompt para vários agentes de uma vez ("multi-select launches"). Merge e PR saem do menu do pane. Suporta Claude Code, Codex, OpenCode, Gemini CLI, Qwen, Amp, pi, Cursor, Copilot e Crush — [README](https://github.com/standardagents/dmux)

**amux** — [andyrewlee/amux](https://github.com/andyrewlee/amux)
- **MIT**, Go, 164★, criado em 2025-12-31. O autor é o mesmo da awesome list. Pede tmux ≥3.2, uma sessão tmux por agente, e trata workspaces como worktrees. Tem `ARCHITECTURE.md` e `internal/app/MESSAGE_FLOW.md` documentando o fluxo de PTY e as fronteiras de mensagem. A atenção é detectada pelo **BEL** ("agents like Claude Code ring it on notification/permission events"). Os git hooks do repositório ficam desligados por padrão — [README](https://github.com/andyrewlee/amux)

**agent-deck** — [asheshgoplani/agent-deck](https://github.com/asheshgoplani/agent-deck)
- **MIT**, Go, 1,2k★, criado em 2025-12-03, push em 2026-10-30. Mostra o estado running/waiting/done. Tem grupos, fork, worktrees, painel de custo, gerenciadores de MCP e de skills, e um "conductor" controlado pelo celular — [README](https://github.com/asheshgoplani/agent-deck)
- Envio de mensagens: usa a fila nativa do Claude/OpenCode quando existe e, nos outros casos, "waits for the current turn to finish". Para o OpenCode 2 usa a API de sessão. "Unconfirmed delivery is reported without retrying or falling back to terminal keys" — [README](https://github.com/asheshgoplani/agent-deck)

**agent-session-manager** — [izll/agent-session-manager](https://github.com/izll/agent-session-manager)
- **MIT**, Go/Bubble Tea, 15★. Funciona sobre tmux. Os estados são Busy (laranja), Waiting (ciano, "waiting for user permission/input"), Idle (cinza) e Stopped (vermelho). Um `filters.json` ajusta, por agente, o filtro da linha de status. Há notas por sessão para registrar "handoff notes when switching". Suporta Claude, Gemini, Aider, Codex, Amazon Q e OpenCode — [README](https://github.com/izll/agent-session-manager)

**ReevesAgents** — [mertkayacs/reevesagents](https://github.com/mertkayacs/reevesagents)
- **Apache-2.0**, TypeScript, 108★, criado em 2026-05-04. Usa janelas tmux. O spawn recebe `provider[:nickname[:model]]`, por exemplo `reevesagents spawn claude-code:lead codex:tests hermes:research`. Comandos: `peek`, `send` ("Paste text into an agent without submitting"), `key` e `interrupt`. Tem um servidor MCP opcional, "Agent Control", com `spawn/read/send_text/send_key/interrupt/kill/stop`. O texto passa por redação de padrões de token antes de ir para os arquivos de estado — [README](https://github.com/mertkayacs/reevesagents)

**thurbox** — [Thurbeen/thurbox](https://github.com/Thurbeen/thurbox)
- **MIT**, Rust, 115★, criado em 2026-02-12. Cada agente tem uma sessão persistente num multiplexador (`tmux -L thurbox attach`). Tem sessões remotas por SSH/WSL, árvores lead/worker por fork, worktrees em vários repos, busca global pelo texto da tela, UI em Lua (`ui/plugins/*.lua`, `ui/layout.lua`) e uma receita de monorepo com "operators, developers, reviewers". Suporta Claude Code, Codex, Antigravity, opencode e aider — [README](https://github.com/Thurbeen/thurbox)

**tuios** — [Gaurav-Gosain/tuios](https://github.com/Gaurav-Gosain/tuios)
- **MIT**, Go (Bubble Tea v2), 6,2k★, criado em 2025-09-06. É um gerenciador de janelas próprio, não tmux: tiling BSP, 9 workspaces e daemon. `tuios integration install` liga 19 harnesses para reportar estado, e o tuios "detects 24 agent CLIs by their process and screen". Define um protocolo, **OSC 7501** (Program Status Protocol), para qualquer programa reportar o que está fazendo. Tem uma Inbox única e hooks — [README](https://github.com/Gaurav-Gosain/tuios)

**Vigil** — [butterlatte-zhang/vigil](https://github.com/butterlatte-zhang/vigil)
- **GPL-3.0** (copyleft, mesmo cuidado do AGPL), Swift, só macOS, 28★, criado em 2026-07-18. A árvore tem root/subManager/worker, configurada em `roles.json`. "Orchestration primitives are exposed to the agent as MCP tools, and that tool surface is scoped by identity: a root manager gets spawn/send/kill, a sub-manager also gets report, and a leaf worker gets report only". Princípios declarados: "Zero input takeover" ("never answers a single keystroke on your behalf") e "an undeliverable message errors instead of pretending it was sent" — [README](https://github.com/butterlatte-zhang/vigil)

**Runner** — [yicheng47/runner](https://github.com/yicheng47/runner)
- **MIT**, Rust, 420★, criado em 2026-04-21. App desktop para macOS/Windows. No Linux é beta desde a 0.18.2, testado só numa VM Ubuntu 26.04 ARM64. Compõe "reusable crews" a partir de papéis salvos, e cada "mission" dá a cada slot um terminal PTY real (grade alacritty_terminal) mais um "shared mission feed", com um líder. Dá para parar, retomar ou reiniciar um slot sem afetar os outros. O serviço `runnerd` mantém as sessões vivas. CLI: `runner mission start --crew ... --goal-file brief.md` — [README](https://github.com/yicheng47/runner)

**MulmoTerminal** — [receptron/mulmoterminal](https://github.com/receptron/mulmoterminal)
- **MIT**, TypeScript, 255★, criado em 2026-06-14. É uma grade no navegador em que cada célula é um PTY real, com persistência via tmux e um worktree por célula ("one-session-per-worktree limit applies to agents only"). Cores: azul trabalhando, verde pronto, âmbar "needs you". Para o Claude Code, o estado vem dos hooks da própria CLI. Toca um som quando um pane fora da tela fica âmbar e manda push para o celular — [README](https://github.com/receptron/mulmoterminal)
- Tese do autor: "Running agents in parallel was never the hard part — tmux does that fine. What gets lost is which of them is waiting for you." — [README](https://github.com/receptron/mulmoterminal)

**Concord MCP** — [Get-Concord-AI/concord-mcp](https://github.com/Get-Concord-AI/concord-mcp)
- **MIT**, TypeScript, 783★, criado em 2026-07-14. É um servidor MCP local-first para mensagens entre harnesses, detecção de edições sobrepostas antes que aconteçam, decisões compartilhadas e handoff "with evidence". `concord setup` registra o MCP no Claude, Cursor, Gemini, Grok e Codex e escreve instruções em `CLAUDE.md`/`AGENTS.md`. Para o Antigravity escreve `.agents/hooks.json` e rules. O demo mostra Claude Code e Codex resolvendo um claim sobreposto e passando o resultado para um revisor independente — [README](https://github.com/Get-Concord-AI/concord-mcp)

**swarm-protocol** — [phuryn/swarm-protocol](https://github.com/phuryn/swarm-protocol)
- **MIT**, TypeScript, 56★, criado em 2026-03-13, último push em 2026-03-15 (status "Alpha"). É MCP headless, sem UI, com 19 ferramentas. Primitivas: Intent (`draft → open → claimed → done`), Claim (lista de arquivos tocados, heartbeat a cada 10–15 min, claims velhos sinalizados), Signal (uma conclusão desbloqueia as dependentes) e Context Package — [README](https://github.com/phuryn/swarm-protocol)

**Sno Station** — [sno-ai/sno-station](https://github.com/sno-ai/sno-station)
- **Apache-2.0**, TypeScript, 1,1k★, criado em 2026-09-19. Memória criptografada e mailbox compartilhados. `sno reach call` passa a tarefa para outro fornecedor quando acaba a cota ("At 2% of its quota the working agent writes a handover brief"). Revisão cruzada: "The reviewer is always a different agent". Um "REM" noturno propõe mudanças nas skills, e o humano aceita ou não — [README](https://github.com/sno-ai/sno-station)
- O tom é de marketing: tem uma tabela "What people said this week". O README também pede vincular uma conta sno.ai, e "an unlinked computer gets one tenth of the free allowance", o que pesa contra o "local-first" anunciado — [README](https://github.com/sno-ai/sno-station)

**ruflo (ex-claude-flow)** — [ruvnet/ruflo](https://github.com/ruvnet/ruflo)
- **MIT**, TypeScript, 80k★ pela API, criado em 2025-06-02. É um "meta-harness" sobre Claude Code/Codex que anuncia "100+ specialized agents, coordinated swarms, self-learning memory, federated comms". Tem TUI opcional (`npx ruflo tui`) — [README](https://github.com/ruvnet/ruflo)
- O próprio README avisa que o diagrama "is a conceptual flow, not a live execution trace" e que as animações usam "sample data ... Neither is evidence of completed swarm work or memory recall" — [README](https://github.com/ruvnet/ruflo). Trato como marketing.

**Conductor (Melty Labs)** — [conductor.build](https://www.conductor.build/)
- O site atual diz "Run a team of coding agents in the cloud ... runs the first-party Claude Code, Codex, Cursor, and OpenCode agents under the hood" — [conductor.build](https://www.conductor.build/). Um artigo de terceiros o descreve como "native Mac app from Melty Labs", gratuito com assinatura própria e worktree por workspace, e diz que a recomendação é de "3–5 parallel workspaces" — [codepick.dev](https://codepick.dev/en/guides/conductor-build-intro/) (fonte secundária)

**Crystal → Nimbalyst** — [stravu/crystal](https://github.com/stravu/crystal)
- **MIT**, TypeScript, 3,1k★, último push em 2026-02-26. A descrição diz "(Crystal is now Nimbalyst) Run multiple Codex and Claude Code AI sessions in parallel git worktrees" — [repo](https://github.com/stravu/crystal). O sucessor [nimbalyst/nimbalyst](https://github.com/nimbalyst/nimbalyst) é MIT, tem 2,0k★ e push em 2026-10-27 (API).

**vibe-kanban** — [BloopAI/vibe-kanban](https://github.com/BloopAI/vibe-kanban)
- **Apache-2.0**, Rust, 28,5k★. Issues num kanban viram "workspaces", cada um com branch, terminal e dev server. O diff aceita comentários inline que voltam para o agente. Suporta mais de 10 agentes e abre PRs. O README avisa "Vibe Kanban is sunsetting" — [README](https://github.com/BloopAI/vibe-kanban)

**Extras relevantes, fora da lista pedida**
- **herdr** ([herdrdev/herdr](https://github.com/herdrdev/herdr)): **Apache-2.0**, Rust, 46,9k★ pela API, criado em 2026-03-27. Um servidor em background é dono dos terminais. Os panes são marcados working/blocked/idle, e os agentes abrem panes e mandam prompts uns aos outros "over a CLI and socket API". Depois de reiniciar a máquina, o layout volta, mas "the original processes do not survive" — [README](https://github.com/herdrdev/herdr), [awesome list](https://github.com/andyrewlee/awesome-agent-orchestrators)
- **agent-manager** ([YoanWai/agent-manager](https://github.com/YoanWai/agent-manager)): **Apache-2.0**, Go, 627★. TUI sobre tmux em que o "prompt lands in the pane without attaching". O diff aceita comentários por linha, que voltam ao agente como "one review prompt". As regras de status vêm embutidas no binário para 12 CLIs, inclusive Gemini CLI e Antigravity — [README](https://github.com/YoanWai/agent-manager)
- **pappardelle** ([chardigio/pappardelle](https://github.com/chardigio/pappardelle)): **MIT**, 17★. Layout tmux fixo de 3 panes: à esquerda a lista de tickets, no centro o Claude Code e à direita um "companion command" (gitui). Tem uma skill `/sous-chef` que coordena o workspace — [README](https://github.com/chardigio/pappardelle)
- Outros vistos só na awesome list: Crewly ("teams of role-based coding agents ... Claude Code, Codex, Gemini CLI, OpenCode"), shire ("inter-agent mailboxes and a shared drive"), herduck (uma "Work view" com "goal, blocker, and next step"), agent-of-empires (TUI com espelho web para o celular) e Calyx/termany (estados working/blocked/idle) — [awesome-agent-orchestrators](https://github.com/andyrewlee/awesome-agent-orchestrators)

### Inferences
- Para uma bancada em **Python com tmux**, o CAO (Apache-2.0) é a referência de código mais próxima e pode ser reaproveitado com atribuição: perfis `.md` com frontmatter, `role`, `skills`, inbox em SQLite e detecção de estado por provedor. O ClawTeam (MIT, Python) mostra o modelo "inbox via comandos de CLI injetados no prompt". O Claude Squad (AGPL) e o Vigil (GPL-3.0) servem só como ideia.
- Os números de estrelas do herdr (46,9k em 7 meses), do ruflo (80k) e do OpenRig (8,4k) parecem altos para a idade e a atividade desses projetos. Popularidade não deve pesar na escolha de qual padrão seguir.
- O Antigravity (`agy`) já aparece como provedor de primeira classe no CAO, no shogun, no Cyclops, no thurbox, no agent-manager e no MulmoTerminal. Pelo shogun, que trata `type: gemini` como Antigravity, ele está tomando o lugar do Gemini CLI em parte dessas ferramentas.

### Gaps
- Não li os threads "Show HN" no Hacker News, por falta de orçamento de chamadas. A percepção da comunidade fora do GitHub não está coberta.
- Não achei repositório público do **Conductor**, e ele não está na awesome list, que cobre só open-source/source-available. A licença ficou sem confirmação, mas tudo indica que é proprietário.
- Não li o anúncio de "sunsetting" do vibe-kanban (data e motivo) nem o novo arquivo de layout do tmux-ide (`ide.yml` ou `workspace.yml`) nos docs do site.
- Os mecanismos internos de Rove, Runner e tuios vêm só dos READMEs. Não li o código.

## Q2. Quais padrões se repetem e quais diferenciam?

### Takeaway
Worktree por tarefa, tmux como substrato e estados working/waiting/idle/done já são básicos que todo projeto tem. O que separa os projetos maduros é **como entregam texto ao agente sem corromper o terminal** (mailbox durável com doorbell, entrega no fim do turno via hook, fila nativa da CLI) e **como detectam o estado** (primeiro hooks e auto-relato, regex de tela só como reserva). Hierarquia líder/worker com ferramentas limitadas por papel é o padrão que domina entre os "swarms".

### Cited Findings
- **Um worktree git por tarefa/agente**: Claude Squad ([README](https://github.com/smtg-ai/claude-squad)), dmux ([README](https://github.com/standardagents/dmux)), amux ([README](https://github.com/andyrewlee/amux)), Rove ([README](https://github.com/Sma1lboy/rove)), ClawTeam ([README](https://github.com/HKUDS/ClawTeam)), MulmoTerminal ([README](https://github.com/receptron/mulmoterminal)), thurbox ([README](https://github.com/Thurbeen/thurbox)), Crystal ([repo](https://github.com/stravu/crystal)) e vibe-kanban ([README](https://github.com/BloopAI/vibe-kanban)). O Vigil é exceção declarada: "nodes can share a project with explicit file ownership or use git worktree; Vigil never imposes a hidden sandbox" — [README](https://github.com/butterlatte-zhang/vigil)
- **tmux como substrato e fonte da verdade**: CAO, Claude Squad, dmux, amux, ClawTeam, shogun, OpenRig, ReevesAgents, tmux-ide, MulmoTerminal, Cyclops e agent-manager (READMEs acima). O tmux-ide justifica: "tmux has years of coverage for terminal modes, resizes, disconnects and SSH. tmux-ide builds on it instead of replacing it" — [README](https://github.com/wavyrai/tmux-ide). Quem trocou o tmux por um host de PTY próprio: Rove (PTY Host), herdr, tuios e Runner (`runnerd`) — [Rove](https://github.com/Sma1lboy/rove), [herdr](https://github.com/herdrdev/herdr), [tuios](https://github.com/Gaurav-Gosain/tuios), [Runner](https://github.com/yicheng47/runner)
- **Arquivos de papel/perfil**: CAO usa Markdown com frontmatter, e o corpo vira o system prompt, com `role`, `allowedTools`, `delegateTools` e `skills` ([agent-profile.md](https://github.com/awslabs/cli-agent-orchestrator/blob/main/docs/agent-profile.md)). Vigil usa `roles.json` por root/subManager/worker ([README](https://github.com/butterlatte-zhang/vigil)). Runner usa "saved roles" compostos em "crews" ([README](https://github.com/yicheng47/runner)). O shogun gera o frontmatter de cada agente com fronteiras de escrita ([README](https://github.com/yohey-w/multi-agent-shogun)). O ReevesAgents dá apelidos no spawn (`claude-code:lead codex:tests hermes:research`) ([README](https://github.com/mertkayacs/reevesagents))
- **Time definido em YAML/arquivo versionado**: OpenRig ("Define your agent team in YAML") ([README](https://github.com/mvschwarz/openrig)), tmux-ide (`.tmux-ide/workspace.yml`) ([README](https://github.com/wavyrai/tmux-ide)), shogun (`config/projects.yaml`, `projects/<id>.yaml`) ([README](https://github.com/yohey-w/multi-agent-shogun)) e thurbox (`ui/layout.lua`, arquivos em `~/.config/thurbox/`) ([README](https://github.com/Thurbeen/thurbox))
- **Mailbox/inbox**: Cyclops (durável, fsync, FIFO) ([STATUS.md](https://github.com/cyclops-team/cyclops/blob/main/STATUS.md)), CAO (SQLite) ([CODEBASE.md](https://github.com/awslabs/cli-agent-orchestrator/blob/main/CODEBASE.md)), hcom (SQLite via hooks) ([README](https://github.com/aannoo/hcom)), shogun (YAML + flock + inotify) ([README](https://github.com/yohey-w/multi-agent-shogun)), ClawTeam ("file-based or P2P inboxes") ([awesome list](https://github.com/andyrewlee/awesome-agent-orchestrators)) e Sno Station ([README](https://github.com/sno-ai/sno-station))
- **Coordenação como servidor MCP**: Concord ([README](https://github.com/Get-Concord-AI/concord-mcp)), swarm-protocol ([README](https://github.com/phuryn/swarm-protocol)), "Agent Control" do ReevesAgents ([README](https://github.com/mertkayacs/reevesagents)) e Vigil, com MCP limitado por identidade ([README](https://github.com/butterlatte-zhang/vigil))
- **Hierarquia líder/worker**: supervisor do CAO, líder do ClawTeam, lead do OpenRig, Shogun→Karo→Ashigaru, árvore do Vigil, crew com lead do Runner e árvores lead/worker do thurbox (READMEs acima). O Rove resolve sem coordenador externo: uma tarefa despachada "remembers which task and tab dispatched it" — [README](https://github.com/Sma1lboy/rove)
- **Detecção de estado em 3 camadas** (convergência):
  - Hooks da CLI: tmux-ide ("Claude Code lifecycle hooks ... report working, blocked, done and idle exactly"), MulmoTerminal, hcom e o Stop hook do shogun — [tmux-ide](https://github.com/wavyrai/tmux-ide), [MulmoTerminal](https://github.com/receptron/mulmoterminal), [hcom](https://github.com/aannoo/hcom), [shogun](https://github.com/yohey-w/multi-agent-shogun)
  - Auto-relato: a opção de pane `@agent_state` do tmux-ide e o OSC 7501 do tuios — [tmux-ide](https://github.com/wavyrai/tmux-ide), [tuios](https://github.com/Gaurav-Gosain/tuios)
  - Leitura de tela por regex/manifest como reserva: provedores do CAO, manifests do Cyclops e regras embutidas no binário do agent-manager — [CAO #43](https://github.com/awslabs/cli-agent-orchestrator/issues/43), [Cyclops](https://github.com/cyclops-team/cyclops), [agent-manager](https://github.com/YoanWai/agent-manager)
  - Sinal barato extra: o BEL que o Claude Code toca em notificação/permissão (amux) — [amux](https://github.com/andyrewlee/amux)
- **"Needs you" como produto central**: MulmoTerminal (âmbar), tuios (Inbox), agent-session-manager (Waiting) e o filtro "Needs attention" do tmux-ide (READMEs acima)
- **Portões de revisão**: revisor sempre de outro fornecedor (Sno Station) ([README](https://github.com/sno-ai/sno-station)), handoff "to an independent reviewer" (Concord) ([README](https://github.com/Get-Concord-AI/concord-mcp)), `role: reviewer` (CAO) ([agent-profile.md](https://github.com/awslabs/cli-agent-orchestrator/blob/main/docs/agent-profile.md)), comentários por linha no diff que voltam como um prompt (agent-manager, vibe-kanban, Rove) ([agent-manager](https://github.com/YoanWai/agent-manager), [vibe-kanban](https://github.com/BloopAI/vibe-kanban), [Rove](https://github.com/Sma1lboy/rove)) e "review changes before applying" (Claude Squad) ([README](https://github.com/smtg-ai/claude-squad))
- **Kanban**: vibe-kanban, Rove, openkanban e octomux — [awesome list](https://github.com/andyrewlee/awesome-agent-orchestrators)
- **Skills instaladas nos agentes para eles operarem a ferramenta** (padrão novo de 2026): ClawTeam (`skills/clawteam/`), OpenRig (`/rigs`), Rove, Runner, Cyclops, thurbox e pappardelle (READMEs acima)
- **Diferenciais raros**:
  - Mailbox fsync com doorbell e proteção do rascunho humano (Cyclops) — [STATUS.md](https://github.com/cyclops-team/cyclops/blob/main/STATUS.md)
  - Superfície de ferramentas MCP limitada por papel (Vigil, e `allowedTools`/`delegateTools` no CAO) — [Vigil](https://github.com/butterlatte-zhang/vigil), [CAO](https://github.com/awslabs/cli-agent-orchestrator/blob/main/docs/agent-profile.md)
  - Escada de escalonamento de nudges que termina em `/clear` (shogun) — [README](https://github.com/yohey-w/multi-agent-shogun)
  - Handoff quando acaba a cota (Sno Station, Rove) — [Sno](https://github.com/sno-ai/sno-station), [Rove](https://github.com/Sma1lboy/rove)
  - Claims de arquivos com heartbeat (swarm-protocol, Concord) — [swarm-protocol](https://github.com/phuryn/swarm-protocol), [Concord](https://github.com/Get-Concord-AI/concord-mcp)
  - Fila nativa da CLI em vez de digitar no terminal (agent-deck) — [README](https://github.com/asheshgoplani/agent-deck)

### Inferences
- Para a bancada de 4 lanes, worktree por lane é opcional: Pesquisa e Revisão não editam código. Faz sentido aplicar o modelo do Vigil (arquivos com dono explícito) e dar worktree só às lanes que editam (Edição e Desvios).
- A convergência sugere fazer a detecção de estado em camadas: hooks do Claude Code (e equivalentes no Codex, Gemini e `agy`, quando houver), depois uma opção de pane `@lane_state` para auto-relato, e só por último regex de tela, de preferência com manifests versionados por CLI e versão (modelo do Cyclops, com `version_tested`).
- Entregar a mensagem como um "aviso curto" e deixar o corpo num arquivo (shogun, Cyclops) é o padrão mais robusto entre os que usam tmux. Ele combina com a filosofia local-first e auditada do Jarvis.

### Gaps
- Não há comparação quantitativa independente (benchmark) entre os padrões de entrega ou de detecção. O único número publicado é a latência do Cyclops, medida pelo próprio autor.
- Não verifiquei se Codex, Gemini CLI e Antigravity têm hooks de ciclo de vida equivalentes aos do Claude Code. As issues sugerem que o Codex tem "notify", mas com lacunas ([agent-deck #2900](https://github.com/asheshgoplani/agent-deck/issues/2900)).

## Q3. O que os próprios autores dizem que falhou ou foi difícil?

### Takeaway
As falhas se concentram em quatro pontos, todos documentados em issues de 2026:
1. **Corrida no send-keys/paste**: texto enviado antes da CLI estar pronta, ou Enter perdido e a mensagem parada no compositor, com "ok" falso.
2. **Detecção de estado que quebra** com mudanças de layout ou versão da CLI e com resto de tela no scrollback.
3. **Entrega que atropela o humano ou um diálogo**: o Enter de uma mensagem respondeu um AskUserQuestion, outra submeteu um rascunho do operador.
4. **Custo e contexto**: um heartbeat custou 221M tokens num dia, e houve perda de contexto em compactação e resume.

### Cited Findings
**Corridas de entrega (send-keys/paste/Enter)**
- dmux: com shell de init pesada (antigen, mise, starship...), o `send-keys` dispara antes da shell estar pronta e o comando aparece como texto cru — [dmux #84](https://github.com/standardagents/dmux/issues/84) (aberta, 2026-04-24)
- Claude Squad: `SendPrompt()` é chamado logo depois de `instance.Start()` "with no wait for CLI readiness", e o prompt se perde (Codex) — [claude-squad #266](https://github.com/smtg-ai/claude-squad/issues/266) (aberta, 2026-03-17)
- OpenRig: `rig send` imprime "Sent" e até "Verified: yes", mas o texto fica como rascunho. É "a race between the TUI consuming the pasted bytes and the daemon sending C-m 200 ms later". Acontece com mais frequência em mensagens grandes (caminho `paste-buffer`) e com a máquina carregada — [openrig #14](https://github.com/mvschwarz/openrig/issues/14)
- agent-deck: na v1.15.0 (2026-08) houve uma regressão em que a mensagem fica "stranded in Claude Code composer (Enter not submitted)". O Enter "is consumed as a paste newline" e vários envios se juntam no compositor — [agent-deck #2077](https://github.com/asheshgoplani/agent-deck/issues/2077). Problemas parecidos: `--no-wait` em sessão recém-aberta ([#616](https://github.com/asheshgoplani/agent-deck/issues/616)) e um prazo de 3 s que dá falso negativo ([#1818](https://github.com/asheshgoplani/agent-deck/issues/1818))
- agent-manager: no Gemini CLI 0.63.0, mensagem multilinha vira "[Pasted Text: 9 lines]" e nunca é submetida, mas o manager marca como entregue — [agent-manager #808](https://github.com/YoanWai/agent-manager/issues/808). Os prompts rápidos "lag after Enter and mix with the next prompt" — [#932](https://github.com/YoanWai/agent-manager/issues/932). A correção proposta é "Deliver focus-mode input through one ordered writer" — [#287](https://github.com/YoanWai/agent-manager/issues/287)
- CAO: cada mensagem da inbox era entregue duas vezes. `send_input()` digitava no tmux, o log mudava, o watchdog `on_modified` disparava e a mensagem ainda estava PENDING — [CAO #164](https://github.com/awslabs/cli-agent-orchestrator/issues/164)
- Solução do shogun: "text and Enter sent separately for Codex CLI compatibility" e "Message content is never sent through tmux ... This eliminates character corruption and transmission hangs" — [README](https://github.com/yohey-w/multi-agent-shogun)

**Entrega que atropela humano ou diálogo**
- CAO: com o Claude Code mostrando um AskUserQuestion ou a aprovação de um plano, o status vinha como `idle`/`completed`. A inbox entregava e "the trailing Enter submits the currently-focused dialog option": "A worker's callback can literally answer a human's decision dialog" (observado em 2026-07-09) — [CAO #405](https://github.com/awslabs/cli-agent-orchestrator/issues/405)
- OpenRig: em 2026-09-25, "an automated delivery pressed Enter in the operator-facing coordinator pane while an input line was being composed". As classificações "unknown" e "busy" seguem com a entrega, e o texto é colado antes do Enter "without an atomic draft recheck" — [openrig #48](https://github.com/mvschwarz/openrig/issues/48)
- hcom: com o menu `/rate-limit-options` do Claude Code aberto, a instância continua `listening` e as mensagens ficam sem leitura (o herdr marca o mesmo pane como `blocked`) — [hcom #176](https://github.com/aannoo/hcom/issues/176)
- Princípio do Vigil, que responde a isso: "Zero input takeover ... never answers a single keystroke on your behalf" — [README](https://github.com/butterlatte-zhang/vigil)
- O shogun justifica que o dashboard é do Karo e não do Shogun porque, se o Shogun o atualizasse, "it could interrupt the Lord's input" — [README](https://github.com/yohey-w/multi-agent-shogun)

**Detecção de estado frágil (regex/tela) e quebra com atualização da CLI**
- CAO: o regex exato do prompt do Kiro não previa o caractere `λ` do indicador LSP, o status ficava PROCESSING e a inbox nunca entregava — [CAO #43](https://github.com/awslabs/cli-agent-orchestrator/issues/43). Códigos ANSI fixos em `IDLE_PROMPT_PATTERN_LOG` também impediam a entrega — [CAO #64](https://github.com/awslabs/cli-agent-orchestrator/issues/64)
- CAO: um `[y/n/t]:` antigo no scrollback causava falso `WAITING_USER_ANSWER`, porque o `\s*` do regex atravessa `\n`. O bug foi introduzido por um PR anterior (#61) — [CAO #68](https://github.com/awslabs/cli-agent-orchestrator/issues/68)
- CAO: o StatusMonitor fica cerca de 2,3 s atrás do pane real, de forma consistente, e a causa não foi achada — [CAO #815](https://github.com/awslabs/cli-agent-orchestrator/issues/815). Um veredito pode valer para a "input generation" errada — [CAO #949](https://github.com/awslabs/cli-agent-orchestrator/issues/949)
- CAO: o OpenCode 2.2.3 deixou de aceitar a flag `--agent` e o provedor quebrou (aberta em 2026-10-30) — [CAO #1172](https://github.com/awslabs/cli-agent-orchestrator/issues/1172)
- OpenRig: no Claude Code 2.1.303, o prompt `❯` ficou em 4º lugar a partir do fim (por causa da borda, do aviso de plugin e do rodapé de modo), mas o classificador só olhava `lastNonBlank.slice(-3)`. Resultado: estado "unknown" e `rig compact` recusado — [openrig #1641](https://github.com/mvschwarz/openrig/issues/1641)
- agent-deck: alguns fins de turno do Codex não geram transição `running -> waiting`, e "the fleet idled for about 5 hours" — [agent-deck #2900](https://github.com/asheshgoplani/agent-deck/issues/2900)
- Cyclops admite que 47 de 52 manifests são "unverified" contra a CLI real — [README](https://github.com/cyclops-team/cyclops)
- FAQ do Claude Squad: o erro "timed out waiting for tmux session" se resolve atualizando o programa (por ex. `claude`) — [README](https://github.com/smtg-ai/claude-squad)

**Persistência e recuperação**
- Claude Squad: quando o servidor tmux morre (reboot), as instâncias continuam marcadas "Running". `tmux attach-session` numa sessão inexistente "forks successfully and then exits 1", então o PTY não acusa erro. A correção foi estacionar a instância como Paused e não recriar o worktree, para não perder trabalho não commitado — [PR #322](https://github.com/smtg-ai/claude-squad/pull/322)
- herdr: depois de reiniciar, o layout volta, mas "the original processes do not survive" — [README](https://github.com/herdrdev/herdr)
- CAO: o resultado de um worker pode chegar truncado ou vazio, e depois o terminal é destruído. "the supervisor's only recourse is to re-delegate the entire task" — [CAO #728](https://github.com/awslabs/cli-agent-orchestrator/issues/728)

**Contexto e custo**
- agent-deck: o heartbeat do conductor, a cada 15 min, reaproveitava uma única sessão longa. Num dia foram 249 requisições e **220.952.916 tokens de cache read** (mediana de cerca de 885k por requisição) para gerar uns 310 tokens de status por tick — [agent-deck #2348](https://github.com/asheshgoplani/agent-deck/issues/2348)
- OpenRig: mensagens chegam durante a compactação guiada do Claude, e o seat "acts on it with only its compaction summary". A proposta é segurar as entregas até o fim do restore — [openrig #2291](https://github.com/mvschwarz/openrig/issues/2291). Seats Claude não têm detecção de limite de uso — [openrig #99](https://github.com/mvschwarz/openrig/issues/99)
- Claude Squad: "Checkout → Resume is losing chat history and context" — [claude-squad #103](https://github.com/smtg-ai/claude-squad/issues/103) (2025-06)
- shogun: o protocolo `/clear` corta custo, porque as camadas 1–3 de contexto ficam em arquivo. A recuperação custa "~6,800 tokens" — [README](https://github.com/yohey-w/multi-agent-shogun)
- CAO tem uma issue aberta "Cost-efficient CAO sessions: measure first, then run lean agents" — [CAO #801](https://github.com/awslabs/cli-agent-orchestrator/issues/801)

**Rumo que os autores apontam: sair do "terminal como API"**
- OpenRig propõe carregar um *mod* do Claude Code (2.1.288+) em cada seat. `$.prompt.read()` lê o rascunho, e `$.prompt.submit()` "queues a turn that starts once the seat is idle; it is never typed into the box or a dialog" — [openrig #728](https://github.com/mvschwarz/openrig/issues/728)
- O shogun explica por que os nudges não somem: "Claude Code's Stop hook only fires at turn end. An idle agent (sitting at the prompt) has no turn ending, so there's no hook to trigger inbox checks" — [README](https://github.com/yohey-w/multi-agent-shogun)
- O agent-deck usa a fila nativa ou a API de sessão (OpenCode 2), e "unconfirmed delivery is reported without retrying or falling back to terminal keys" — [README](https://github.com/asheshgoplani/agent-deck)

### Inferences
- A bancada precisa de um **único escritor ordenado por lane** e deve verificar o estado antes de cada envio. Nunca colar e dar Enter "às cegas". Também deve recusar a entrega quando o estado for `unknown`, ao contrário do OpenRig (#48). E não pode registrar "entregue" sem uma confirmação de verdade (hook, ou a tela mudando de estado).
- A ordem de preferência para entregar mensagem ao Claude Code: (1) mod ou hook nativo (fila do próprio CLI), (2) arquivo de inbox com aviso curto quando a lane está idle, (3) `send-keys` só para avisos de uma linha, com texto e Enter separados. Se houver diálogo aberto (AskUserQuestion, permissão, menu de rate limit), nada é entregue.
- Para não repetir o caso dos 221M tokens: lanes de monitoramento ou heartbeat não devem reaproveitar uma conversa longa do LLM. O monitor de estado da bancada deve ser código Python determinístico, sem LLM.
- Os regex de tela devem ficar em manifests por CLI e versão, com testes de "fixture de tela", e o sistema deve alertar quando a versão da CLI mudar. Os casos #43, #68, #1172 e #1641 mostram que atualizar a CLI quebra a detecção sem aviso nenhum.

### Gaps
- Não achei relato quantitativo de "runaway cost" de várias lanes rodando ao mesmo tempo, fora o caso do heartbeat no agent-deck.
- Não li changelogs completos. As falhas acima vêm das buscas de issues por palavra-chave e podem ter outras, não indexadas por esses termos.
- Ficou sem verificar se os *mods* do Claude Code (citados em [openrig #728](https://github.com/mvschwarz/openrig/issues/728)) já saíram do "early access". Isso vem só da issue.

## Q4. Algum projeto dá a cada pane uma missão fixa + skills e uma lane dedicada a "desvios" (interrupções), para proteger o foco?

### Takeaway
Papéis fixos com skills existem: perfis do CAO com `role` e `skills`, crews do Runner, Gunshi do shogun, apelidos do ReevesAgents e a receita operators/developers/reviewers do thurbox. Mas **não encontrei nenhum projeto com uma lane fixa e dedicada a absorver desvios ou interrupções (bugs, side quests) para proteger o foco das outras**. Os projetos protegem o foco de outros jeitos: fila até o fim do turno, proteção do rascunho, uma tarefa ou worktree separado por bug. Uma lane de desvio permanente seria um diferencial do Jarvis.

### Cited Findings
- **Missão e skills por perfil**: o CAO tem `role` (supervisor/developer/reviewer/workflow_scout), `skills` (limita o catálogo anunciado) e corpo Markdown como system prompt. Isso é missão fixa por agente, mas instanciada sob demanda por `assign`/`handoff`, não como pane permanente — [agent-profile.md](https://github.com/awslabs/cli-agent-orchestrator/blob/main/docs/agent-profile.md)
- **Slots fixos numa missão**: o Runner compõe "saved roles into a crew", e cada slot tem terminal próprio e um feed compartilhado. Dá para "Stop, resume or restart one slot without touching the rest" — [README](https://github.com/yicheng47/runner)
- **Papel especializado fixo**: o shogun tem 1 Gunshi (estrategista) ao lado de 7 Ashigaru, com fronteiras de escrita por papel — [README](https://github.com/yohey-w/multi-agent-shogun)
- **Papéis por apelido**: no ReevesAgents, `spawn claude-code:lead codex:tests hermes:research` — [README](https://github.com/mertkayacs/reevesagents). O thurbox tem a receita de monorepo "operators, developers, reviewers, from one script" — [README](https://github.com/Thurbeen/thurbox)
- **Layout fixo de panes**: o pappardelle usa 3 panes fixos (tickets, Claude Code, companion), mas só um deles é agente — [README](https://github.com/chardigio/pappardelle)
- **Bug fix como tarefa paralela, não como lane**: o Rove separa "a refactor, a bug fix, and a review" em tarefas com worktree próprio, criadas na hora — [README](https://github.com/Sma1lboy/rove)
- **Mecanismos de proteção de foco que existem**:
  - Fila de mensagem para depois do turno, "a busy Claude session queues it, no interrupt" (agent-deck) — [README](https://github.com/asheshgoplani/agent-deck)
  - Supressão de nudges enquanto o agente está ocupado: ASW Phase 2, "Busy → suppressed, Idle → nudge" (shogun) — [README](https://github.com/yohey-w/multi-agent-shogun)
  - Doorbell retida quando há rascunho humano (Cyclops) — [STATUS.md](https://github.com/cyclops-team/cyclops/blob/main/STATUS.md)
  - Discussão de "steer a working agent instead of waiting until it is idle" (agent-manager) — [agent-manager #739](https://github.com/YoanWai/agent-manager/issues/739)
- Busquei repositórios no GitHub com "side quest agent tmux", "detour agent", "interrupt lane agents", "agent lanes tmux", "tmux agents roles research review" e "focus agent interruptions coding". Nada relevante voltou, só 2 repos de 0★ sem relação ("detour_agent", "copilot-detour-agent"). Nos 28 READMEs baixados, nenhum usa "detour" ou "side quest" como conceito de lane. O único "interruption" aparece no shogun, falando de nudges — busca `gh search repos` em 2026-10-30; [README shogun](https://github.com/yohey-w/multi-agent-shogun)

### Inferences
- A "lane de Desvios" não tem precedente direto. A combinação mais próxima seria: perfil fixo no estilo CAO (`role` + `skills` + system prompt), slot persistente no estilo Runner, worktree próprio para bugs no estilo Rove e regra de roteamento "toda interrupção vai para a lane Desvios, nunca para a lane Edição", que nenhum projeto implementa.
- Com o desenho em 4 lanes, a lane de Revisão pode usar o padrão "revisor de outro fornecedor" (Sno Station) e handoff "with evidence" (Concord). Por exemplo, a Edição no Claude e a Revisão no Codex ou `agy`, o que evita o "habit of agreeing".
- A proteção de foco da lane Edição deve juntar: nada de nudge enquanto ela está ocupada (shogun ASW 2), fila para o fim do turno (agent-deck), retenção quando há rascunho humano (Cyclops) e nenhuma resposta automática a diálogos (Vigil, e a lição do CAO #405).

### Gaps
- Não dá para afirmar com certeza que nenhuma ferramenta tem algo parecido. Cobri a awesome list, 28 READMEs e buscas por palavra-chave, mas não ferramentas fechadas (Conductor, Cursor e outras) nem os docs completos nos sites dos projetos.
- O Crewly ("role-based coding agents") e o herduck ("goal, blocker, and next step" por trabalho) só foram vistos pela descrição da awesome list. Os READMEs não foram lidos e podem ter algo próximo de uma lane fixa.
