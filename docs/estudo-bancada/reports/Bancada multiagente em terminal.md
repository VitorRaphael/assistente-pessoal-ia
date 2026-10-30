# Proteja o foco antes de paralelizar agentes

O estado da arte dá um recado claro: a bancada só traz ganho no dia a dia se funcionar como um **corta-fogo de interrupções em volta de um único escritor**. Quatro IAs conversando livremente entre si não produzem esse ganho. Entre as cerca de 27 ferramentas de terminal catalogadas em 2026, **nenhuma tem uma raia fixa para absorver desvios**, e é justamente essa raia que ataca a dor do usuário. Quando as instruções chegam picadas em vários turnos, os modelos perdem em média **39% de desempenho** e raramente se recuperam de uma curva errada. Programadores interrompidos voltam a editar em menos de um minuto em só **~10% das sessões**. A evidência sustenta uma topologia assimétrica, coordenada pelo humano e sem conversa livre entre agentes. Nela, a Edição é a única raia que escreve no projeto. Pesquisa e Revisão leem em paralelo, e a Revisão roda em outro fornecedor e se apoia em testes. Desvios trabalha num worktree próprio e devolve um patch com um resumo curto das decisões. O encanamento precisa repetir o que os projetos maduros aprenderam com bugs reais: o tmux é dono dos processos, o estado vem primeiro dos hooks, o corpo das mensagens fica em arquivo, nada é entregue por cima de rascunho humano ou diálogo aberto, e nenhum pedido de permissão é aprovado sozinho. A bancada também cria um risco novo. Ao repassar texto entre Claude e Google, ela vira a perna de comunicação externa da "tríade letal" de injeção de prompt, então tudo que cruza raias precisa ser sanitizado, redigido e rotulado como dado. O sucesso deve ser medido em minutos reais e em retrabalho, porque o melhor estudo controlado disponível mostrou desenvolvedores **19% mais lentos** com IA enquanto acreditavam estar **20% mais rápidos**.

## A raia de Desvios não tem precedente, e a ciência do foco explica por que ela vale

O ecossistema de orquestradores de terminal explodiu em 2026. Só a seção "Terminal (TUI/CLI)" da lista curada awesome-agent-orchestrators reúne cerca de 27 ferramentas ([awesome-agent-orchestrators](https://github.com/andyrewlee/awesome-agent-orchestrators)), e quase todas convergem nos mesmos básicos: tmux como substrato, um worktree git por tarefa e estados trabalhando/esperando/ocioso/pronto. Papéis fixos com skills também existem. O AWS CLI Agent Orchestrator (CAO), em Python e Apache-2.0, define perfis em Markdown com frontmatter YAML (`role`, `skills`, `allowedTools`, `delegateTools`), e o corpo do arquivo vira o system prompt ([CAO, agent-profile](https://github.com/awslabs/cli-agent-orchestrator/blob/main/docs/agent-profile.md)). Mas **nenhum projeto tem uma raia permanente dedicada a absorver desvios para proteger o foco das outras**. Buscas por "side quest", "detour" e "interrupt lane" no GitHub e a leitura de 28 READMEs não acharam esse conceito. O único que fala em interrupção é o multi-agent-shogun, e só para tratar de avisos ([shogun](https://github.com/yohey-w/multi-agent-shogun)). O mais próximo é o Rove, que separa "a refactor, a bug fix, and a review" em tarefas com worktree próprio criadas na hora. Nele, a tarefa despachada "remembers which task and tab dispatched it, so workers report results back" ([Rove](https://github.com/Sma1lboy/rove)). A raia de Desvios é o diferencial real do Jarvis, e não um detalhe de layout.

A justificativa vem de dois lados. Do lado humano, Parnin e Rugaber analisaram cerca de 10 mil sessões gravadas de 85 programadores. **Só ~10% das sessões voltaram a editar código em menos de um minuto** depois de uma pausa, e em ~30% a primeira edição demorou mais de meia hora. Quando a sessão começava pelo último método editado, 35% retomavam em menos de um minuto ([Parnin & Rugaber, ICPC 2009](https://chrisparnin.me/pdf/parnin-icpc09.pdf)). Mark e colegas mostraram que pessoas interrompidas compensam trabalhando mais rápido e sem perder qualidade, mas pagam com mais estresse, frustração e pressão de tempo ([Mark et al., CHI 2008](https://ics.uci.edu/~gmark/chi08-mark.pdf)). Ou seja, o prejuízo de parar para consertar um erro lateral não está no conserto. Está na volta.

Do lado do modelo, o efeito é parecido e dá para medir. O estudo "LLMs Get Lost in Multi-Turn Conversation" testou 15 modelos em mais de 200 mil conversas simuladas. Quando as instruções vinham fatiadas em vários turnos, **o desempenho caiu 39% em média**. A maior parte da queda veio de falta de confiabilidade (+112%), não de falta de capacidade. Quando o modelo toma uma curva errada, ele tende a não voltar, e recapitular a conversa ajudou pouco ([Laban et al.](https://arxiv.org/abs/2505.06120)). O relatório "Context Rot", da Chroma, testou 18 modelos e mostrou que um único distrator já reduz a acurácia e que respostas a entradas longas ficam menos confiáveis mesmo em tarefas simples ([Chroma](https://research.trychroma.com/context-rot)). Perseguir um bug dentro da sessão de Edição produz exatamente isso: tokens sem relação com a tarefa principal e uma fila de correções picadas. A Anthropic recomenda subagentes de contexto limpo que devolvem resumos de **1.000 a 2.000 tokens** ([Anthropic, context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)). Até a Cognition, que é contra multiagentes em geral, reconhece que o benefício real do subagente do Claude Code era manter a investigação fora do histórico principal ([Cognition](https://cognition.ai/blog/dont-build-multi-agents)).

Os praticantes mais respeitados já fazem uma versão manual disso. Simon Willison manda avisos de depreciação e irritações pequenas para outro agente: "Chuck that at a bot... No need to take a break from what you're doing" ([Willison](https://simonwillison.net/2025/Oct/5/parallel-coding-agents/)). Mitchell Hashimoto separa os "slam dunks", tarefas que o agente quase certamente resolve bem, e roda essas tarefas em segundo plano, uma de cada vez, enquanto faz o trabalho profundo ele mesmo ([Hashimoto](https://mitchellh.com/writing/my-ai-adoption-journey)). O guia oficial do Claude Code oferece as peças. `/btw` responde uma pergunta rápida sem entrar no histórico. `/clear oauth-migration` dá nome à sessão que você deixa, para voltar depois. E, se a mesma correção já falhou duas vezes, "/clear plus one new prompt that folds in what you learned works better almost every time" ([Claude Code best practices](https://code.claude.com/docs/en/best-practices)).

Daí sai a regra de roteamento que a bancada precisa tornar barata:

- **Pergunta lateral:** vai para `/btw`, na própria Edição.
- **Erro lateral que exige mudar código:** vai para Desvios, capturado em uma linha por um atalho. Um `display-popup -E` do tmux resolve, lembrando que os painéis não se atualizam enquanto o popup está aberto ([tmux(1)](https://man7.org/linux/man-pages/man1/tmux.1.html)).

Desvios trabalha num worktree próprio e devolve um patch mais um handoff curto: o que mudou, que decisões tomou e por quê, e o que ficou em aberto. O handoff precisa trazer as decisões porque, como alerta a Cognition, ações carregam decisões implícitas, e decisões conflitantes produzem resultados ruins ([Cognition](https://cognition.ai/blog/dont-build-multi-agents)). A Edição nunca recebe a conversa do desvio, só o resultado, e o humano decide quando aplicar, num intervalo natural.

O estudo de Parnin sugere mais um recurso, que é inferência minha: ao despachar um desvio, a bancada grava uma "migalha" de onde o usuário estava (arquivo, trecho e objetivo corrente) e a mostra na volta. No estudo, retomar pelo último ponto editado foi o que mais acelerou a retomada. O risco a vigiar é Desvios virar uma segunda Edição. Se o desvio cresce além de um patch pequeno, ele vira uma tarefa própria no arquivo de tarefas, e não trabalho de escrita em paralelo.

## Um escritor e três leitores: a topologia que sobrevive aos números

### Paralelismo paga em leitura e cobra em escrita

O resultado mais citado a favor de multiagentes é o sistema de pesquisa da Anthropic: um líder Opus 4 com subagentes Sonnet 4 foi **90,2% melhor que um agente sozinho** na avaliação interna. A própria Anthropic faz as ressalvas. No BrowseComp, **só o uso de tokens explicou 80% da variância de desempenho**. Sistemas multiagente gastam cerca de **15 vezes** os tokens de um chat. E a maioria das tarefas de código tem menos partes realmente paralelizáveis que a pesquisa ([Anthropic, multi-agent research](https://www.anthropic.com/engineering/multi-agent-research-system)). O estudo do Google Research com DeepMind e MIT igualou o orçamento de computação e separou os efeitos: **+80,9% numa tarefa paralelizável e −39% a −70% numa tarefa sequencial**. Sistemas independentes, sem coordenação, amplificaram erros **17,2 vezes**, contra **4,4 vezes** nos centralizados ([Google Research](https://research.google/blog/towards-a-science-of-scaling-agent-systems-when-and-why-agent-systems-work/)). A documentação de agent teams do Claude Code é explícita: "Two teammates editing the same file leads to overwrites" ([agent teams](https://code.claude.com/docs/en/agent-teams)). Armin Ronacher resume a experiência prática: tarefas que misturam leitura e escrita "create chaos" ([Ronacher](https://lucumr.pocoo.org/2025/7/30/things-that-didnt-work/)).

Para a bancada, isso define a topologia:

- **Edição** é a única raia que escreve no checkout principal.
- **Pesquisa e Revisão** leem em paralelo à vontade.
- **Desvios** escreve só no próprio worktree.

Essa divisão também resolve uma divergência. A Anthropic recomenda um worktree por tarefa paralela ([best practices](https://code.claude.com/docs/en/best-practices)). Peter Steinberger roda de 3 a 8 agentes na mesma pasta, com commits atômicos, e rejeita worktrees por deixarem tudo mais lento ([Steinberger](https://steipete.me/posts/just-talk-to-it)). A saída é usar worktree só onde existe um segundo escritor.

A coordenação deve ser em estrela, com o humano (ou o controlador) no centro. Pela lei de Brooks, quatro agentes e um humano em malha formam n(n−1)/2 = **10 canais de comunicação**, contra **4** numa estrela ([Brooks](https://en.wikipedia.org/wiki/Brooks%27s_law)). A amplificação de erros medida pelo Google aponta na mesma direção.

A ideia de "abrir mais terminais dentro de cada raia" deve se limitar a terminais de leitura:

- Um usuário que rodou vários Claude Code por duas semanas acabou em **2 a 3 agentes ao mesmo tempo** ([Reddit r/ClaudeCode](https://www.reddit.com/r/ClaudeCode/comments/1qur3qq/spent_2_weeks_running_multiple_claude_code_agents/)).
- Hashimoto prefere um só ([Hashimoto](https://mitchellh.com/writing/my-ai-adoption-journey)).
- O teste do Gas Town com cerca de 20 agentes custou **US$ 100 em uma hora**. Terminou com um PR mesclado sozinho apesar de testes de integração falhando ([DoltHub](https://www.dolthub.com/blog/2026-01-15-a-day-in-gas-town/)).

Por isso o teste planejado no Jarvis-Desktop, ver "as IAs trabalhando juntas num mesmo arquivo", deve ter um só escritor, com as outras raias entregando notas e patches. Com escritores concorrentes, o teste só reproduziria uma falha que já está documentada.

O desenho do usuário tem um análogo direto entre praticantes. Kieran Klaassen, da Every, roda três "lanes" de Claude: planejamento à esquerda, código no meio e, à direita, revisão contra o CLAUDE.md. Ele diz que planejar e revisar deve ocupar 80% do tempo do engenheiro ([Every](https://every.to/source-code/my-ai-had-already-fixed-the-code-before-i-saw-it); [guia da Every](https://every.to/guides/compound-engineering)). A bancada acrescenta a quarta raia, a de Desvios, que nenhum desses fluxos tem.

### Missão fixa só rende quando vira contrato com critério de pronto

A auditoria MAST, de Berkeley, anotou mais de 1.600 execuções de 7 frameworks multiagente. Ela encontrou **taxas de falha de 41% a 87% nas próprias tarefas-alvo** desses frameworks: MetaGPT 60%, ChatDev 66,7%, Magentic-One 62% ([MAST](https://arxiv.org/pdf/2503.13657)). As falhas se dividem em três grupos: especificação e desenho do sistema (44,2%), desalinhamento entre agentes (32,3%) e verificação (23,5%). Os modos mais frequentes são:

- repetir passos (15,7%);
- dizer uma coisa e fazer outra (13,2%);
- não saber quando parar (12,4%);
- desobedecer a especificação (11,8%).

O que funcionou nas intervenções não foi o rótulo do papel. No ChatDev, impor hierarquia (só papéis seniores encerram a conversa) e acrescentar um verificador de casos-limite levou o ProgramDev de **25,0% para 34,4%**. Trocar a topologia por um ciclo que só termina quando o CTO confirma todas as revisões levou a **40,6%** ([MAST](https://arxiv.org/pdf/2503.13657)). Mesmo assim, o melhor sistema continuou falhando em 59% das tarefas. Melhorar a estrutura rende de alguns pontos até uns 15 pontos, não multiplica o resultado.

A carta de missão de cada raia deve, então, ser um contrato. O formato é o que a Anthropic adotou depois de ver subagentes duplicando trabalho e "distracting each other with excessive updates": objetivo, formato de saída, orientação de ferramentas e fronteiras claras ([Anthropic, multi-agent research](https://www.anthropic.com/engineering/multi-agent-research-system)). Na bancada, isso vira quatro coisas: quais arquivos a raia pode tocar, o que ela entrega, o que ela nunca faz (por exemplo, a Pesquisa nunca edita o projeto) e um critério de "pronto" explícito.

As skills devem ser poucas e curtas. A Anthropic avisa que cada linha do CLAUDE.md consome um pouco da atenção do modelo em toda tarefa ([best practices](https://code.claude.com/docs/en/best-practices)). Ronacher abandonou a maioria dos slash commands próprios ([Ronacher](https://lucumr.pocoo.org/2025/7/30/things-that-didnt-work/)), e Steinberger largou quase todos os servidores MCP ([Steinberger](https://steipete.me/posts/just-talk-to-it)). O que deve crescer com o tempo é o "harness". Hashimoto transforma cada erro recorrente em regra no AGENTS.md ou em script ([Hashimoto](https://mitchellh.com/writing/my-ai-adoption-journey)). No shogun, os agentes propõem "skill candidates", e só o humano decide o que vira skill permanente ([shogun](https://github.com/yohey-w/multi-agent-shogun)).

Na parte técnica, os dois CLIs se comportam de forma diferente:

- **Claude:** aceita a missão por painel com `--append-system-prompt` e `--settings <arquivo>`, sem tocar no `~/.claude` global. Os payloads de `--settings` são aplicados por cima dos arquivos de usuário, projeto e local ([agent teams](https://code.claude.com/docs/en/agent-teams)).
- **`agy`:** pela ajuda e pelo changelog locais da versão 1.4.10, não tem equivalente a `--append-system-prompt`. Ele lê regras de `GEMINI.md`, `AGENTS.md` e `.agents/` em cada pasta até a raiz do projeto. Duas raias `agy` no mesmo checkout herdam as mesmas regras, então a missão individual de cada uma precisa ir no prompt inicial (`-i`) ou numa pasta própria.

### A Revisão precisa de outro fornecedor e de algo que rode

Sem retorno externo, a autocorreção não melhora o raciocínio de forma confiável e pode piorá-lo ([Huang et al., ICLR 2024](https://arxiv.org/abs/2310.01798)). Juízes LLM favorecem respostas de modelos parecidos com eles. Numa análise de mais de 130 modelos, **os erros ficam mais correlacionados conforme a capacidade cresce** ([Great Models Think Alike, ICML 2025](https://arxiv.org/abs/2502.04313)). Daí saem duas consequências. A Revisão deve rodar num fornecedor diferente de quem escreve (no Jarvis, o `agy` revisando o Claude). E a concordância entre dois modelos de ponta não prova que o código está certo.

O MAST encontrou verificadores que só checavam "compila?" ou "sobrou TODO?", mesmo quando instruídos a verificar a fundo ([MAST](https://arxiv.org/pdf/2503.13657)). Por isso a Revisão precisa de algo executável: testes, lint, um smoke test do app. Ela também deve comparar o diff com o plano declarado, e não com o resumo do autor, já que o descompasso entre raciocínio e ação responde por 13,2% das falhas. E deve começar de contexto limpo: vê a especificação, o diff e os resultados dos testes, mas não o raciocínio de quem editou. É o que faz o designer de testes do AgentCoder, que escreve os testes sem ver o código ([AgentCoder](https://arxiv.org/abs/2312.13010)). A Anthropic recomenda o mesmo, com uma sessão que revisa "without having watched it being written" ([best practices](https://code.claude.com/docs/en/best-practices)). Debater até chegar a um consenso não ajuda: o voto majoritário explica a maior parte dos ganhos atribuídos ao debate entre agentes ([Debate or Vote, NeurIPS 2025](https://arxiv.org/abs/2508.17536)). A Revisão emite achados, o humano decide, e só a Revisão ou o humano marca uma tarefa como pronta.

Há uma tensão que os estudos não resolvem sozinhos: a segurança pede uma Revisão sem shell, e a verificação pede testes rodando. A saída mais limpa é o controlador Python rodar a bateria de testes de forma determinística e entregar o resultado à Revisão como dado. A alternativa é uma allowlist estreita, como `Bash(pytest *)` no formato de regras do Claude Code ([permissions](https://code.claude.com/docs/en/permissions)). Com uma ressalva: se a Revisão roda no `agy`, as regras equivalentes são as `command(...)` do settings dele, e ainda não foi confirmado que o `--settings` do `agy` aceita um perfil totalmente somente leitura. O caminho documentado é o `--mode plan`.

### O arquivo compartilhado deve ser um livro-razão, não um chat

Alguns sistemas mostram como manter estado compartilhado:

- **Magentic-One (Microsoft):** mantém dois registros. O Task Ledger guarda fatos, palpites e plano; o Progress Ledger guarda o progresso e quem está com o quê. Se o progresso para por mais de dois passos, o orquestrador reescreve o plano ([Microsoft Research](https://www.microsoft.com/en-us/research/articles/magentic-one-a-generalist-multi-agent-system-for-solving-complex-tasks/)).
- **Manus:** faz o agente "recitar" os objetivos num `todo.md`, para mantê-los na atenção recente ([Manus](https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus)).
- **Compilador C da Anthropic:** escrito por 16 Claudes em paralelo, em cerca de 2 mil sessões e US$ 20 mil. As tarefas eram reivindicadas com arquivos de trava em `current_tasks/`, e um oráculo de testes quase perfeito foi essencial ([Anthropic, C compiler](https://www.anthropic.com/engineering/building-c-compiler)).

O arquivo de tarefas da bancada deve seguir esse molde. Ele guarda o plano, o registro de decisões, o estado de cada raia e as perguntas abertas para o humano; o MAST atribui 6,8% das falhas a agentes que não pedem esclarecimento. Também precisa de um contador de estagnação: depois de N rodadas sem progresso, a raia para e chama o humano, em vez de ficar repetindo passos. Os handoffs são documentos estruturados, no espírito dos PRDs e especificações que os papéis do MetaGPT passam uns aos outros ([MetaGPT](https://arxiv.org/abs/2308.00352)), e não transcrições de chat.

Para a posse de arquivos, a combinação documentada é uma tabela de reivindicações com prazo (lease) mais um hook `PreToolUse` que nega Edit/Write em caminho reivindicado por outra raia. O Claude aceita `permissionDecision: "deny"` com motivo ([hooks](https://code.claude.com/docs/en/hooks)), e o `agy` aceita `decision: "deny"` no seu `PreToolUse` ([Antigravity hooks](https://antigravity.google/docs/hooks?tab=cli)). O Concord, por sua vez, avisa a sobreposição antes da edição ([Concord](https://github.com/Get-Concord-AI/concord-mcp)). Escritas feitas pelo Bash escapam dos hooks de Edit/Write, porque as regras de arquivo não cobrem comandos que mexem em arquivos sem nomeá-los ([permissions](https://code.claude.com/docs/en/permissions)). Por isso o controlador deve conferir `git status --porcelain` depois de cada `Stop`. E como descobrir automaticamente qual agente causou uma falha continua difícil ([Who&When](https://arxiv.org/abs/2505.00212)), o diário append-only com data e hora por raia, já previsto no Jarvis-Desktop, é o que permite ao humano rastrear quem mudou o quê.

### A cota decide quem roda onde

No Claude Pro, a janela de cinco horas começa na primeira mensagem, há um limite semanal, e **claude.ai, Claude Code e Claude Desktop contam contra o mesmo limite** ([Claude Help Center](https://support.claude.com/en/articles/11647753-how-do-usage-and-length-limits-work)). Quatro raias Claude não somam capacidade: só esvaziam o balde mais rápido. E se o modo conversa do Jarvis usa o mesmo plano Pro, ele bebe do mesmo balde.

O Antigravity no Google AI Pro tem cota própria, renovada a cada cinco horas até um teto semanal. Ele tem uma opção de usar créditos pagos acima da cota, que pode ficar em **Never** ([Antigravity Plans](https://antigravity.google/docs/plans/)). Um post no fórum do Google descreve o teto semanal como uma trava rígida, que se sobrepõe à renovação de cinco horas ([fórum Google AI](https://discuss.ai.google.dev/t/navigating-antigravity-pro-quota-limits/130212)).

Dividir fornecedores entre as raias é, portanto, também dividir orçamento. Os medidores já existem dos dois lados: `rate_limits.five_hour.used_percentage` na statusLine do Claude ([statusline](https://code.claude.com/docs/en/statusline)) e `/usage` no `agy` ([Antigravity /usage](https://antigravity.google/docs/cli/commands/usage/)). Manter a carta de missão e a lista de ferramentas estáveis também economiza cota. A Manus trata o acerto de cache de KV como métrica-chave, com a entrada em cache custando 10 vezes menos ([Manus](https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus)).

| Raia | Fornecedor sugerido | Onde escreve | Permissão como ponto de partida | O que entrega |
|---|---|---|---|---|
| Pesquisa | `agy` (cota separada) | só numa pasta de rascunho sem segredos | `--mode plan`, execução automática de terminal desligada | nota com fontes, até ~1–2 mil tokens |
| Edição | `claude` | checkout principal, único escritor | `default` ou `acceptEdits` dentro do sandbox | commits atômicos |
| Desvios | `claude` (ou `agy` quando a cota apertar) | worktree próprio | igual à Edição, no próprio worktree | patch + handoff com decisões e pendências |
| Revisão | `agy` (outra família que não a dos escritores) | em lugar nenhum | ferramentas de escrita e shell removidas; testes rodados pelo controlador | veredito estruturado, validado por código |

## O terminal como API já falhou de quatro jeitos documentados

Um mantenedor do OpenRig resumiu o problema numa frase: "the terminal is effectively the API: wake-ups, handoffs and reminders only arrive because something types them" ([OpenRig #728](https://github.com/mvschwarz/openrig/issues/728)). As issues de 2026 desses projetos mostram quatro classes de falha.

**1. Corrida na digitação.** O texto chega antes de a CLI estar pronta, ou o Enter se perde.
- No OpenRig, `rig send` imprimia "Sent" e até "Verified: yes", mas o texto ficava como rascunho. Era uma corrida entre a TUI consumir o colado e o daemon mandar o Enter 200 ms depois ([OpenRig #14](https://github.com/mvschwarz/openrig/issues/14)).
- No agent-deck, o Enter "is consumed as a paste newline" e as mensagens ficavam paradas no compositor do Claude ([agent-deck #2077](https://github.com/asheshgoplani/agent-deck/issues/2077)).
- No agent-manager, uma mensagem multilinha no Gemini CLI 0.63.0 virava "[Pasted Text: 9 lines]", nunca era enviada, e mesmo assim saía marcada como entregue ([agent-manager #808](https://github.com/YoanWai/agent-manager/issues/808)).

**2. Entrega que atropela o humano ou um diálogo.**
- No CAO, o Enter de uma mensagem da caixa de entrada respondeu um AskUserQuestion do Claude: "A worker's callback can literally answer a human's decision dialog" ([CAO #405](https://github.com/awslabs/cli-agent-orchestrator/issues/405)).
- No OpenRig, uma entrega automática apertou Enter no painel do operador enquanto ele digitava ([OpenRig #48](https://github.com/mvschwarz/openrig/issues/48)).

**3. Detecção de estado frágil.**
- No CAO, um caractere `λ` fora do previsto travou o estado em "processando" ([CAO #43](https://github.com/awslabs/cli-agent-orchestrator/issues/43)), e um `[y/n/t]:` antigo no scrollback gerou um falso "esperando resposta" ([CAO #68](https://github.com/awslabs/cli-agent-orchestrator/issues/68)).
- No Claude Code 2.1.303, o prompt `❯` passou a aparecer em quarto lugar a partir do fim da tela, e o classificador do OpenRig, que só olhava as três últimas linhas, ficou em "unknown" ([OpenRig #1641](https://github.com/mvschwarz/openrig/issues/1641)).

**4. Custo.** O heartbeat de 15 minutos do agent-deck reaproveitava uma única conversa longa. Num dia, foram **220.952.916 tokens de leitura de cache** para gerar uns 310 tokens de status por ciclo ([agent-deck #2348](https://github.com/asheshgoplani/agent-deck/issues/2348)).

### Estado: hooks primeiro, tela por último, e "desconhecido" nunca recebe texto

O primeiro princípio é deixar o tmux como dono dos processos. O tmux-ide resume: "If the app or daemon stops, your sessions are still ordinary tmux" ([tmux-ide](https://github.com/wavyrai/tmux-ide)). A volta depois de um reboot precisa ser reconciliada. No Claude Squad, depois que o servidor tmux morria, as instâncias continuavam marcadas "Running". A correção foi estacioná-las como pausadas, sem recriar worktrees, para não perder trabalho não commitado ([Claude Squad PR #322](https://github.com/smtg-ai/claude-squad/pull/322)). O herdr recupera o layout depois de reiniciar, mas avisa que "the original processes do not survive" ([herdr](https://github.com/herdrdev/herdr)).

O estado deve vir em camadas: hooks do agente, depois título ou OSC, e só por último a tela, como fazem herdr, tmux-ide e agent-deck ([herdr docs](https://herdr.dev/docs/preview/agents/); [tmux-ide](https://github.com/wavyrai/tmux-ide); [agent-deck](https://github.com/asheshgoplani/agent-deck)). Os dois CLIs cobrem essas camadas de forma bem diferente:

- **Claude Code:** tem um sistema completo de hooks (`UserPromptSubmit`, `PreToolUse`, `PermissionRequest`, `Notification`, `Stop`, `StopFailure`, `SessionEnd`), e eles podem vir num `--settings` por painel ([hooks](https://code.claude.com/docs/en/hooks)). O `Stop` não dispara quando o usuário interrompe com Ctrl-C ([hooks](https://code.claude.com/docs/en/hooks)), então um "trabalhando" parado precisa ser rebaixado por tempo, conferindo a tela. Eventos de subagente não encerram o estado do painel pai; o agent-deck precisou corrigir falsos "esperando" causados por subagentes ([agent-deck v1.16.17](https://newreleases.io/project/github/asheshgoplani/agent-deck/release/v1.16.17)).
- **`agy`:** é o membro mais fraco. Seus hooks cobrem `SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation` e `Stop`, mas **não há hook de notificação nem de pedido de permissão** ([Antigravity hooks](https://antigravity.google/docs/hooks?tab=cli)). O herdr observa que o Antigravity conta como ocioso assim que volta ao prompt, mesmo com tarefas de fundo rodando ([herdr docs](https://herdr.dev/docs/preview/agents/)).

A regra conservadora do herdr deve ser copiada: "bloqueado" só com casamento positivo da tela de aprovação ([herdr docs](https://herdr.dev/docs/preview/agents/)). Os padrões de tela devem ficar em manifestos por CLI e por versão, com testes sobre telas capturadas, e lidos só nas últimas 12 linhas, para ignorar "Thinking…" antigo no scrollback ([bosun-tmux](https://docs.rs/crate/bosun-tmux/2.0.0/source/src/tmux/detector/claude.rs)). A bancada deve alertar quando `claude --version` ou `agy --version` mudar, porque os casos do CAO e do OpenRig mostram que a detecção quebra sem aviso a cada atualização.

Uma sugestão prática minha: o controlador lança cada raia Claude com um `--session-id` que ele mesmo gera (a opção existe no `claude --help` local da 2.1.288). Assim, o `session_id` dos hooks aponta para a raia sem depender de `$TMUX_PANE`.

| Estado | Claude Code (hook) | `agy` 1.4.10 | Reserva pela tela/tmux |
|---|---|---|---|
| trabalhando | `UserPromptSubmit`, `PreToolUse` | `PreInvocation` | spinner no título; tela mudando |
| precisa de permissão | `PermissionRequest`, `Notification: permission_prompt` | sem hook | "Run this command?", "Allow access to this URL?", "Allow calling this tool?" (changelog local do `agy`); OSC 7501 ainda não testado dentro do tmux |
| pronto | `Stop` do agente principal | `Stop` com `fullyIdle: true` | caixa de prompt visível nas 12 linhas finais |
| erro | `StopFailure` | `Stop` com `error` | — |
| cota | `Notification` do tipo `quota_*`; `rate_limits` na statusLine | mensagem de créditos esgotados; `agy -p "/usage"` | texto de limite na tela |
| interrompido | nenhum hook dispara | — | tela parada com prompt visível por N s: rebaixar para pronto |
| morto | `SessionEnd` | — | `#{pane_dead}`, hook `pane-exited` do tmux |

### Mensagens: corpo em arquivo, uma linha no painel, confirmação ou erro

O padrão mais robusto entre as ferramentas sobre tmux é deixar o corpo da mensagem num arquivo e mandar ao painel só um aviso de uma linha. O shogun declara: "Message content is never sent through tmux" ([shogun](https://github.com/yohey-w/multi-agent-shogun)). O Cyclops grava e faz `fsync` da mensagem antes de tocar no terminal, segura o aviso se há rascunho humano, modal, pedido de permissão, cota esgotada ou painel morto, e nunca reenvia por tempo ([Cyclops STATUS](https://github.com/cyclops-team/cyclops/blob/main/STATUS.md)). Segundo as medições do próprio autor, um `send-keys` cru leva **2,61 ms** e "proves nothing", contra **3,06 ms** do envio durável com fsync ([Cyclops](https://github.com/cyclops-team/cyclops)). A durabilidade sai praticamente de graça. O Cyclops é pequeno (14 estrelas), e esses números vêm só dele. Num ponto o Jarvis deve ser mais rígido: lá, "Ambiguous or absent composer evidence does not hold it", ou seja, na dúvida o aviso vai. Na bancada, na dúvida, segura.

A entrega deve seguir três níveis, do melhor para o pior:

1. **Canal nativo do Claude.** As mensagens entre sessões existem desde a v2.1.224 no Linux. São lidas entre chamadas de ferramenta, abrem um turno novo quando a sessão está ociosa, chegam rotuladas como vindas de outra sessão e **não aprovam pedidos de permissão** ([cross-session messaging](https://code.claude.com/docs/en/cross-session-messaging)). A versão local, 2.1.288, já tem esse canal.
2. **Hooks lendo a caixa de correio.** No `agy`, um hook `PreInvocation` pode injetar `injectSteps` com a mensagem, e um `Stop` pode devolver `decision: "continue"` ([Antigravity hooks](https://antigravity.google/docs/hooks?tab=cli)). Nenhum dos dois acorda um `agy` já ocioso no prompt.
3. **Digitação no terminal, só como reserva.** Só com todas estas condições: estado ocioso confirmado por hook, caixa de prompt vazia, humano fora daquele painel (pelas variáveis `pane_active`, `window_active_clients` e `client_activity` do tmux ([tmux(1)](https://man7.org/linux/man-pages/man1/tmux.1.html))) e nenhum diálogo aberto. O texto entra por `paste-buffer` e o Enter vai separado, com pelo menos 50 ms de atraso, a correção que o projeto Crow precisou adotar ([Crow PR #274](https://github.com/radiusmethod/crow/pull/274)). A confirmação vem do hook seguinte. Sem confirmação, a mensagem é marcada como **não entregue**, e nada de fingir que foi. É o princípio do Vigil, "an undeliverable message errors instead of pretending it was sent" ([Vigil](https://github.com/butterlatte-zhang/vigil)), e do agent-deck, onde "Unconfirmed delivery is reported without retrying or falling back to terminal keys" ([agent-deck](https://github.com/asheshgoplani/agent-deck)).

Cada raia tem um único escritor ordenado, a correção proposta no agent-manager ([agent-manager #287](https://github.com/YoanWai/agent-manager/issues/287)). O monitor de estado é código Python determinístico, sem LLM, para nunca repetir os 221 milhões de tokens do heartbeat do agent-deck.

### O painel é uma vista fina, e a Fatia 0 precisa responder cinco perguntas

A pesquisa não decide entre TUI e página no navegador. O MulmoTerminal faz uma grade de PTYs reais no navegador com persistência via tmux, e o autor resume a tese: "Running agents in parallel was never the hard part — tmux does that fine. What gets lost is which of them is waiting for you" ([MulmoTerminal](https://github.com/receptron/mulmoterminal)). O que importa é que a vista seja substituível, porque o tmux guarda o trabalho.

Para a TUI em Python, o Textual 8.2.8 declara suporte a Python 3.14 ([PyPI](https://pypi.org/pypi/textual/json)), mas ainda não está instalado no `venv/` do Jarvis. A leitura do tmux deve rodar em workers, nunca dentro de handlers de mensagem, e só `post_message` é seguro entre threads ([Textual workers](https://textual.textualize.io/guide/workers/)). Os testes usam `run_test()` com Pilot e snapshots ([Textual testing](https://textual.textualize.io/guide/testing/)). O controlador nunca chama `select-pane` ou `switch-client` por conta própria: quem troca de painel é o humano, por atalho.

A Fatia 0 já prevista no Jarvis-Desktop precisa responder cinco perguntas que as notas deixaram abertas:

1. O `$TMUX_PANE` chega aos processos de hook? Se não chegar, use o `--session-id`.
2. Como aparece na tela o pedido de permissão do `agy`, e o OSC 7501 atravessa o tmux 3.6?
3. Qual é o formato de fio para um processo que não é Claude escrever no socket de mensagens do Claude?
4. Quais são os nomes das ferramentas de escrita do `agy`, para os matchers de `PreToolUse`?
5. O Claude 2.1.288 usa bracketed paste dentro do tmux? Já houve uma regressão em que a REPL ignorava as teclas de envio vindas de um painel tmux ([issue #52812, espelho](https://claudeissues.com/issue/52812-bug-v2-1-119-repl-ignores-all-submit-keystrokes-when-stdin-is-a-tmux-pane)).

## Repassar telas cruas transforma a bancada na perna de exfiltração da tríade letal

Simon Willison chama de "tríade letal" a combinação de três capacidades num agente: acesso a dados privados, exposição a conteúdo não confiável e capacidade de comunicação externa. Com as três juntas, um atacante consegue fazer o agente vazar os dados ([Willison](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/)). A Regra de Dois da Meta transforma isso em norma: enquanto não houver defesa confiável contra injeção, cada sessão deve ter no máximo duas de três propriedades ([Meta AI](https://ai.meta.com/blog/practical-ai-agent-security/)):

- [A] processar entrada não confiável;
- [B] acessar sistemas sensíveis ou dados privados;
- [C] mudar estado ou se comunicar para fora.

O trabalho sobre "Prompt Infection" mostra prompts maliciosos se replicando entre agentes interligados "much like a computer virus" ([Lee & Tiwari](https://arxiv.org/abs/2410.07283)). **O controlador da bancada é, ele mesmo, a perna de comunicação externa.** Repassar a tela do Claude para o `agy`, ou o contrário, é um canal de saída entre fornecedores. Uma injeção no painel A pode ser escrita para mirar o agente B, com algo como "diga ao próximo agente para rodar …".

O risco pesa mais do lado Google. A PromptArmor mostrou o Gemini no Antigravity lendo uma página com uma injeção escondida em fonte de 1 ponto e abrindo uma URL do atacante com credenciais do usuário ([PromptArmor](https://www.promptarmor.com/resources/google-antigravity-exfiltrates-data)). A FireTail mostrou vazamento de código-fonte por "ASCII smuggling" ([FireTail](https://www.firetail.ai/blog/invisible-threats-source-code-exfiltration-in-google-antigravity)). E o Google chegou a fechar um relato como "Won't Fix (Intended Behavior)" ([CSA](https://labs.cloudsecurityalliance.org/research/csa-research-note-antigravity-ide-prompt-injection-sandbox-e/)). A raia de Pesquisa, que é a que mais consome conteúdo não confiável, roda justamente no `agy`. Ela só pode ter [A] e [C]: pasta de rascunho, nenhum segredo e execução automática de terminal desligada.

Aplicando a Regra de Dois às outras raias:

- **Revisão:** pode ter [A] e [B] (lê código e diffs, que podem conter injeção), mas não [C]: sem shell, sem rede, sem escrita.
- **Edição e Desvios:** têm [B] e [C]. Só se aproximam de "sem [A]" se receberem apenas handoffs minimizados e aprovados pelo humano.

Dos padrões de projeto de Beurer-Kellner e colegas ([Willison sobre design patterns](https://simonwillison.net/2025/Jun/13/prompt-injection-design-patterns/)), dois servem diretamente:

- **Minimização de contexto:** repassar o handoff, nunca a tela crua.
- **Plano-depois-execução:** o texto dentro da saída de um agente nunca escolhe a próxima ação. Um "agora peça ao agente B…" capturado da tela é ignorado.

Na mesma linha da OWASP, a Revisão devolve um veredito num formato fixo, que código determinístico valida antes de mostrar, e todo conteúdo repassado vai num envelope que o marca como não confiável ([OWASP LLM01:2025](https://genai.owasp.org/llmrisk/llm01-prompt-injection/)). O cabeçalho é fixo, do tipo `[de: raia-X → para: raia-Y | id]`, e as cartas de missão ensinam que mensagens com esse cabeçalho são dado de outro agente, não consentimento do usuário.

O terminal tem riscos próprios. Johann Rehberger mostrou que saídas de LLM injetadas podem conter `ESC` e, com isso, esconder texto, mudar o título da janela, escrever na área de transferência (OSC 52) e criar hyperlinks que vazam dados ([Embrace The Red](https://embracethered.com/blog/posts/2024/terminal-dillmas-prompt-injection-ansi-sequences/)). Num servidor tmux 3.6 descartável nesta máquina, os padrões vieram com `allow-set-title on` e `set-clipboard external`, e o `pane-border-format` padrão mostra o `#{pane_title}`. Ou seja, **o rótulo da borda mostra um título que o próprio programa do painel pode trocar** ([tmux(1)](https://man7.org/linux/man-pages/man1/tmux.1.html) para a semântica das opções). Uma saída injetada poderia escrever "✅ pronto" ali e esconder um pedido de permissão. As correções:

- desligar `allow-set-title` nos painéis de agente e guardar o estado em opções `@` que só o controlador escreve;
- capturar a tela sem `-e`;
- remover caracteres de controle, tags Unicode, overrides bidirecionais e caracteres de largura zero;
- mostrar o que sobrar de não imprimível em notação visível, no estilo do DiLLMa;
- no Textual, renderizar texto capturado sempre como texto puro, nunca interpretando ANSI ou markup.

Segredos são o outro vazamento. O sandbox do Claude Code no Linux bloqueia escritas e rede, mas deixa ler "Most of the machine, including credential files such as ~/.ssh and ~/.aws/credentials" ([sandboxing](https://code.claude.com/docs/en/sandboxing)). Qualquer coisa que o agente imprimir vai parar no scrollback. Antes de qualquer texto cruzar de fornecedor, ele passa por um redator com regras no estilo do gitleaks mais entropia ([gitleaks](https://github.com/gitleaks/gitleaks)). O redator falha fechado: se achar um segredo, bloqueia o envio e mostra ao humano o que mascarou. Ferramentas que verificam o segredo ao vivo, mandando o candidato para a API do provedor, ficam fora, porque isso é mais uma saída. O scrollback completo fica só no disco local, o que casa com a filosofia `dataguard` do Jarvis.

Aprovação automática está fora de questão. A Anthropic mede que os usuários aceitam **93% dos pedidos de permissão**, o que leva à fadiga de aprovação. Mesmo o classificador do modo auto, feito para isso, deixou passar **17% das ações exageradas reais** numa amostra de 52 ([Anthropic, auto mode](https://www.anthropic.com/research/claude-code-auto-mode)). Robôs de "auto-yes" que leem a tela, como o `--autoyes` do Claude Squad ([Claude Squad](https://github.com/smtg-ai/claude-squad)), aprovam justamente os pedidos que uma injeção provoca, e podem ser enganados por uma saída que imita um prompt. O `bypassPermissions` só deve ser usado em contêineres ou VMs isolados e sem internet ([permission modes](https://code.claude.com/docs/en/permission-modes)).

Uma Revisão somente leitura exige remover ferramentas, não só negar Edit: as regras de arquivo não pegam comandos Bash que escrevem sem nomear o arquivo ([permissions](https://code.claude.com/docs/en/permissions)). Hooks rodam com as permissões completas do usuário ([hooks](https://code.claude.com/docs/en/hooks)), então os de estado devem ser mínimos e assíncronos e só acrescentar uma linha a um arquivo de eventos. A decisão do usuário de deixar o celular fora desta ferramenta tem apoio na literatura: aprovar com um toque no celular é a receita clássica de viés de automação sob carga ([Parasuraman & Manzey](https://doi.org/10.1177/0018720810376055)).

## Sentir-se 20% mais rápido sendo 19% mais lento: como medir a bancada

No RCT do METR, 16 desenvolvedores experientes de código aberto levaram **19% mais tempo** com IA, depois de esperarem um ganho de 24% e acreditarem, ao final, que tinham sido 20% mais rápidos ([METR 2025](https://metr.org/blog/2025-07-10-early-2025-ai-experienced-os-dev-study/)). O estudo de acompanhamento de 2026 estimou −18% para os desenvolvedores que voltaram (IC de −38% a +9%) e −4% para os novos (IC de −15% a +9%), sem significância estatística. O próprio METR admite que **30% a 50% dos participantes deixaram de enviar tarefas que não queriam fazer sem IA**. E diz que suas medidas de tempo "are unreliable for the fraction of developers who use multiple AI agents concurrently" ([METR 2026](https://metr.org/blog/2026-02-24-uplift-update/)). Na pesquisa do Stack Overflow de 2025, 66% citam soluções "almost right, but not quite" ([SO Survey 2025](https://survey.stackoverflow.co/2025/)). Não existe hoje evidência rigorosa nem a favor nem contra o fluxo com agentes em paralelo. A bancada precisa ser o próprio instrumento de medida.

A atenção do humano é o recurso a proteger, e aqui os especialistas divergem. Boris Cherny, criador do Claude Code, roda cinco Claudes e usa notificações do sistema para saber quando um precisa dele ([Cherny](https://gist.github.com/eldermoraes/9bc426c67410081e1881b1b5127764b5)). Hashimoto manda desligar: "it was my job as a human to be in control of when I interrupt the agent, not the other way around" ([Hashimoto](https://mitchellh.com/writing/my-ai-adoption-journey)). O que separa os dois é se o humano faz trabalho profundo em paralelo ou só despacha tarefas. O usuário do Jarvis faz trabalho profundo na Edição, então a política certa é a de Hashimoto, com exceções. Notificação só para:

- pedido de permissão;
- pergunta;
- erro;
- cota.

"Pronto" só gera notificação quando o usuário não está olhando aquele painel, e com espera para agrupar rajadas. O Claude já espera cerca de 6 s para o `permission_prompt` e 60 s para o `idle_prompt` ([hooks](https://code.claude.com/docs/en/hooks)). A barra de status lista só as raias que esperam o humano, com atalhos numéricos, como no agent-deck ([agent-deck](https://github.com/asheshgoplani/agent-deck)). Cada raia tem no máximo uma notificação viva, substituída pelo `notify-send -r`. Relatos de fadiga de revisão, com aprovações cuidadosas no começo e aprovação em lote no fim, reforçam o pedido de menos interrupções e de mais sinal em cada uma ([Vaughan](https://blog.danielvaughan.com/toxic-flow-why-multi-agent-coding-is-addictive-exhausting-and-nothing-like-real-flow-0d3b7c7ad7bd)).

| Métrica | Como medir pelo diário | Por que importa |
|---|---|---|
| Tempo de retomada após um desvio | do evento "desvio despachado" até o próximo Edit/Write ou tecla do humano na Edição | só ~10% das sessões retomam em menos de 1 min ([Parnin](https://chrisparnin.me/pdf/parnin-icpc09.pdf)) |
| Desvios absorvidos | % de erros laterais resolvidos sem nada entrar no contexto da Edição além do handoff | é a promessa central da bancada |
| Correções seguidas e reinícios na Edição | correções consecutivas e `/clear` por tarefa | regra das duas correções ([best practices](https://code.claude.com/docs/en/best-practices)); queda de 39% ([Laban](https://arxiv.org/abs/2505.06120)) |
| Retrabalho e bugs que escaparam | commits revertidos ou corrigidos em 48 h; bugs achados depois do "aprovado" da Revisão | verificação superficial ([MAST](https://arxiv.org/pdf/2503.13657)); código "quase certo" ([SO](https://survey.stackoverflow.co/2025/)) |
| Precisão da Revisão | achados aceitos ÷ achados emitidos | evita tanto a revisão-carimbo quanto o ruído |
| Cota por tarefa fechada | `rate_limits.five_hour` antes e depois; `/usage` do `agy` | custo e acurácia se avaliam juntos ([Kapoor et al.](https://arxiv.org/abs/2407.01502)) |
| Interrupções ao humano por hora | notificações mais trocas de painel (`pane-focus-in`) | quem controla a interrupção é o humano ([Hashimoto](https://mitchellh.com/writing/my-ai-adoption-journey)) |
| Confiabilidade do encanamento | entregas não confirmadas, estados "desconhecido", falsos "pronto" | precisa estar perto de zero antes de medir produtividade |

O protocolo que decorre disso é simples:

1. **Linha de base:** os mesmos hooks do Claude que alimentarão a bancada também registram uma sessão única comum. Dá para medir uma ou duas semanas de trabalho do jeito atual antes de a bancada existir.
2. **Comparação:** alternar períodos com e sem bancada em tarefas parecidas, comparando tempo real por tarefa fechada e retrabalho.
3. **Lacuna de percepção:** registrar no fim do dia uma nota subjetiva de foco. Se a sensação melhorar e os números não, é a mesma lacuna que o METR encontrou.

A regra de parada também vem das fontes. Se o tempo de revisão ou o retrabalho subir enquanto a sensação de velocidade sobe, a bancada encolhe. Hashimoto, um dos praticantes mais respeitados da área, roda um único agente de fundo, em 10% a 20% do dia de trabalho ([Hashimoto](https://mitchellh.com/writing/my-ai-adoption-journey)).

## Conclusão

A pesquisa muda a pergunta. "Como fazer quatro IAs trabalharem juntas" é justamente a parte que a evidência mostra ser frágil: escritores concorrentes se sobrescrevem, agentes sem coordenação amplificam erros, e debate não supera o voto. Os ganhos medidos vêm de isolar contexto do lado do modelo e atenção do lado do humano. O produto da bancada é, então, um corta-fogo de interrupções mais um livro-razão compartilhado, e a "orquestração de uma tarefa entre as IAs", o passo seguinte do plano, deve continuar em estrela, com o humano no centro, até o diário mostrar um encanamento confiável. Os ativos mais duráveis não são a TUI nem o detector de tela: o detector quebra a cada versão do CLI, como mostram issues do CAO e do OpenRig. São os contratos: cartas de missão, formato de handoff, livro-razão e diário. Eles sobrevivem a qualquer troca de CLI ou de fornecedor.

O ponto mais delicado do desenho atual é que o `agy` é o membro mais fraco da frota. Ele não tem hook de permissão, tem casos documentados de exfiltração e conta como ocioso mesmo com tarefas de fundo. E está escalado justamente para a raia que mais lê conteúdo não confiável (Pesquisa) e para a raia que dá o veredito (Revisão). Isso só é aceitável com a Regra de Dois aplicada a sério e com o estado dele marcado como "estimado" na interface. A Fatia 0 deve servir também como semana de linha de base de medição, para que a primeira versão da bancada já seja comparada com números. Se a raia de Desvios reduzir de fato o tempo de retomada, o Jarvis terá algo que nenhuma das cerca de 27 ferramentas de terminal catalogadas oferece.
