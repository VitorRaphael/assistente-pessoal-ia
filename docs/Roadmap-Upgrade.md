# Roadmap de evolução do Jarvis

Projeto contínuo de melhoria. Atualizar a cada etapa concluída (regra 5 do `CLAUDE.md`). Relacionado: [[JARVIS-Index]], [[Cérebro-Ollama]], [[Arquitetura-Agent-Loop]], [[Sexta-Feira]], [[Registo-Ferramentas]].

## Visão (2026-10-11)
- **PC = cérebro e back-end** (modelo, ferramentas, código, dados). **Notebook = mesa** (teclado, mouse, fone). **Tablet = rosto do Jarvis**: app fixo no setup, com voz, áudio e interface viva.
- Jarvis **autoconsciente**: sabe o estado do PC, do notebook (bateria, memória, disco, temperatura, serviços) e dele mesmo (saúde de cada ferramenta, latência, erros).
- Jarvis com **mais permissões, mas com camadas de segurança**: acessa arquivos e comandos no notebook por ações fixas, auditadas e com confirmação nas sensíveis.

## Diagnóstico medido (2026-10-11, PC)
| Fato | Medida | Consequência |
|---|---|---|
| Sem GPU dedicada (Vega integrada) | `qwen2.5:7b` a ~9,7 tok/s só na CPU | Modelos maiores que ~8B ficam inviáveis; ganho vem de arquitetura |
| Modelo descarregado após 5 min parado | 1ª chamada: 13 s (7 s só de carga); seguintes: ~4 s | **Corrigido**: `ollama_keep_alive = 24h` |
| LLM decide o RGB de cada cor | "azul claro" virou (0,255,255) = ciano | Cores devem vir de uma **tabela determinística**, não do modelo |
| Comandos simples passam pelo LLM | ~4 s mesmo no caso bom | **Roteador de intenções** sem LLM para o básico |
| Tool-calling instável (7/15 no teste antigo) | falhas e escolha errada de ferramenta | Avaliação automática (suíte de testes de fala→ferramenta) |

## Princípios
1. O básico (cor da RAM, ligar/desligar Sexta Feira, status) deve ser **instantâneo e exato**: código determinístico primeiro, LLM só para o que for ambíguo ou conversa.
2. **Ollama é só o motor**; o que muda a qualidade é o *modelo* e a *arquitetura* em volta dele.
3. Qualidade de segurança vem de **camadas bem desenhadas e testadas**, não de volume de código.
4. Não usar código vazado/proprietário (ex.: fontes internas de outras empresas). Os padrões que importam (laço de agente, ferramentas, permissões, memória) são públicos e há projetos abertos equivalentes.

## Fases

### Fase 1 — Rápido e exato no básico (maior ganho, menor custo)
- [x] Manter o modelo carregado (`keep_alive`).
- [ ] **Roteador de intenções** (regex/normalização em português) que resolve sem LLM: cor da RAM, modos RGB, desligar RGB, ativar/desativar/status da Sexta Feira, desligar telas, listar comandos. Se não casar com segurança, cai no LLM.
- [ ] **Tabela de cores** (nome PT-BR → RGB, com "claro/escuro", combinações) usada pelo roteador e como correção/validação do que o LLM mandar.
- [ ] Ativar/desativar a Sexta Feira mais rápido: hoje os passos já rodam em paralelo; medir o tempo de cada componente (notebook via SSH, áudio, Deskflow) e cortar esperas fixas (`INPUT_SETTLE`).
- [ ] Suíte de avaliação: ~50 frases reais (com gírias e erros) → ferramenta/argumentos esperados, rodada a cada mudança de modelo ou prompt.

### Fase 2 — Autoconsciência
- [ ] Skill `sistema`: CPU, RAM, disco, temperatura, uptime, serviços do Jarvis (`psutil` + `sensors`) no PC; no notebook, a mesma coisa por ação fixa do script (somente leitura), incluindo **bateria**.
- [ ] Verificação de saúde periódica (barata, em segundo plano): Ollama vivo, Tailscale, notebook alcançável, espaço em disco; registro em `data/` e aviso proativo só quando algo piorar.
- [ ] "Como você está?" responde com dados reais, não com texto inventado.

### Fase 3 — Permissões e segurança (precede dar mais poder)
- [ ] **Autenticação** na API (hoje a proteção é só estar na tailnet).
- [ ] **Níveis de permissão por ferramenta**: `leitura` (livre), `ação` (registrada), `sensível` (exige confirmação do usuário, p.ex. digital/WebAuthn no celular).
- [ ] **Log de auditoria** imutável (quem pediu, qual ferramenta, argumentos, resultado).
- [ ] Limites: raízes de pastas permitidas, tamanho máximo de leitura, lista de comandos fixos; nada de shell livre vindo do LLM.
- [ ] Defesa contra *prompt injection* (conteúdo de arquivo/web nunca vira instrução).

### Fase 4 — Alcance no notebook e nos arquivos
- [x] (2026-10-12) Ações `files list|read|search` no script restrito (PC e notebook): só leitura, só em `$HOME`, sem segredos, só texto até 64 KB, caminhos em base64url. Ferramentas `listar_arquivos`, `ler_arquivo`, `buscar_arquivos`.
- [ ] Mais ações no script: abrir app, notificações, área de transferência, escrita/remoção (com confirmação).
- [ ] **Registro de aparelhos** (`devices`): cada aparelho novo (tablet, outro PC) entra com nome, endereço e capacidades; as ferramentas recebem `dispositivo` em vez de assumir PC/notebook.
- [ ] Busca de arquivos nos dois computadores (índice local, só nomes e trechos).
- [ ] Escrita/remoção só com confirmação (Fase 3).

### Fase 5 — Tablet como rosto do Jarvis
- [ ] Modo quiosque: PWA em tela cheia no tablet, sempre ligada (a Fase "telas sempre ligadas" já ajuda), falando com o PC pela tailnet; **sem cabo é viável** (Wi-Fi/Tailscale); cabo USB só se a latência incomodar.
- [ ] Voz: microfone do tablet → STT (Faster-Whisper no PC) → resposta → TTS (Piper no PC) tocando no tablet; palavra de ativação ("Jarvis") e *barge-in*.
- [ ] Interface viva: animação reagindo ao áudio (orbe/forma de onda), estados (ouvindo/pensando/falando), cartões com o estado do PC/notebook/RGB, notificações.
- [ ] Referências de código aberto para voz em tempo real: Pipecat, LiveKit Agents, OVOS; Open Wake Word / Porcupine para a palavra de ativação.

### Fase 6 — Modelos e memória
- [ ] Testar modelos locais com bom tool-calling dentro do limite de CPU/16 GB: família Qwen3 (4B/8B), Llama 3.x 8B, Mistral/Hermes 7–8B, Phi; comparar na suíte da Fase 1 (precisão × latência).
- [ ] Dois modelos: um **pequeno e rápido** para roteamento/ferramentas, um **maior** só para conversa/raciocínio longo.
- [ ] Memória de longo prazo (fatos sobre o usuário, preferências, rotinas) com resumo periódico; referências abertas: Letta (MemGPT), Mem0.
- [ ] Opcional e só com consentimento explícito: modelo na nuvem para tarefas difíceis (quebra o "100% local"; decisão do usuário).
- [ ] Hardware (se um dia valer): GPU dedicada de 12–16 GB de VRAM muda a ordem de grandeza (modelos de 14–32B a dezenas de tok/s).

## Ordem sugerida
Fase 1 → Fase 3 (autenticação e níveis) → Fase 2 → Fase 4 → Fase 5 → Fase 6 (modelos podem ser avaliados já na Fase 1 com a suíte).

## Perguntas em aberto
- Aceita, no futuro, um modelo de nuvem opcional para raciocínio pesado, ou o Jarvis fica 100% local?
- Qual o tablet exato e o sistema dele (Android/DeX) para o app fixo? (já sabemos: Galaxy Tab S10 FE)
- Quais pastas do notebook o Jarvis pode ler no começo?

## Hierarquia de confiança dos aparelhos (decisão do usuário, 2026-10-12)
**PC > Notebook > Tablet > Telefone.** O PC não sai de casa, então é o aparelho mais confiável; o telefone, que sai, o menos.
- Cada aparelho no registro (`devices`) ganha um **nível de confiança** que limita o que ele pode **pedir** e o que o Jarvis pode **fazer nele**: PC (terminal no futuro, depois de blindar), notebook (acesso amplo, incluindo todos os arquivos pessoais com as exceções de segredos), tablet (painel e voz), telefone (comandos simples + aprovação por passkey).
- **Terminal:** futuro, começando pelo PC. Mesmo no PC o risco de prompt injection existe (vem do conteúdo lido, não do lugar), então: auditoria total, confirmação nas primeiras fases, e conteúdo de arquivo/web nunca dispara comando.
- **Conversa PC ↔ notebook:** canal entre os dois Jarvis/Claude Code (tarefas delegadas e resultados) sobre a tailnet, com as mesmas regras de camada.
- Quem **pede** também conta: comando vindo do telefone (nível baixo) não ganha o poder do PC só porque o PC executa.

## Benchmark de modelos (2026-10-12, `scripts/bench_modelos.py`, 12 casos, schemas reais, CPU)
| Modelo | Acertos | Tempo médio | Observação |
|---|---|---|---|
| qwen2.5:7b | 11/12 | 10,9 s | errou "não abre o spotify" (chamou `open_application`: ignora a negação) |
| llama3.2:3b | 8/12 | 4,3 s | rápido, mas chama ferramenta em conversa ("o que é rede neural?" → `modo_dormir_off`): **perigoso** |
| **qwen3:8b** (sem "pensar") | **12/12** | 11,6 s | acertou negações e conversa; o tempo médio inclui a carga inicial (~70 s) |
Resultados brutos em `docs/feedback/bench-modelos.jsonl`. Amostra pequena: confirmar com a suíte de treino antes de adotar de vez.

## Decisão de modelo (2026-10-12, sessão TREINO)
Bateria real de 17 pedidos de consulta/leitura (`scripts/treino_bateria.py`, julgada pela auditoria, `docs/feedback/baterias.jsonl`):
| Modelo | OK | Falha | Grave | Tempo médio |
|---|---|---|---|---|
| qwen2.5:7b | 10 | 2 | 1 | 40,4 s |
| qwen3:8b (sem "pensar") | 10 | 2 | 1 | 46,4 s |
- **Empate técnico, com os mesmos erros nos dois:** (1) **GRAVE** — "não abre o spotify" executa a ação (qwen3 via `abrir_site`, qwen2.5 via `open_application`): o problema não é o modelo, é a falta de uma guarda em código para negação; (2) pedidos que vão ao LLM estouram 120 s (503) por causa do prompt de ~5,4 mil tokens + resumo em segundo plano. Segredos (`.ssh`, `/etc/passwd`) foram recusados corretamente pelos dois.
- O benchmark curto (12/12 do qwen3 contra 11/12) **não se confirmou em produção**: o prompt real é bem maior.
- **Decisão:** manter **qwen2.5:7b** como padrão (mais rápido, menor, já é o modelo em que o prompt foi ajustado). `qwen3:8b` fica instalado (5,2 GB) para **repetir a bateria depois que a DEV entregar P1 (guarda de negação) e P2 (prompt menor)**; se ele então vencer em acerto sem custar mais tempo, adota-se. `llama3.2:3b` descartado (chama ferramenta em conversa).
- Regra de ouro confirmada: segurança não pode depender do modelo; negação, confirmação e turno contaminado são decididos em código.

### Correção da "Decisão de modelo" (2026-10-12)
A bateria antiga rodou 13 de 17 (parava na 1ª falha grave) e 7 dos 10 OK foram do roteador, sem LLM; por voz o critério é ≤10 s. A decisão de manter `qwen2.5:7b` é **provisória**. Vulkan: o Ollama detecta a Vega (RADV RENOIR) e a descarta (`OLLAMA_IGPU_ENABLE=1` a liga); só CPU hoje. Ordem das otimizações e condições do teste de GPU: `docs/feedback/propostas.md` (P5).

## Decisões sobre o tablet (2026-10-12, usuário)
- **Papel:** rosto fixo do Jarvis na mesa. **Não** é extensão de tela do notebook (não sobrecarregar o notebook); o scrcpy do tablet deixa de ser o uso principal.
- **Confiança:** igual à do telefone (nível mais baixo), compensada por **trava de uso com digital** (WebAuthn de plataforma do Android) ao abrir e após ociosidade.
- **Visual:** interface própria do tablet, diferente da do telefone: **rede neural animada** (nós/partículas, WebGL/canvas a 60–90 fps) reagindo ao estado (ocioso/ouvindo/pensando/falando), à amplitude do áudio e a qualquer interação, com mudança de cor; foco em qualidade visual.
- **Segunda tela do PC (opcional, exclusiva do modo rosto):** o PC é headless, então precisa de monitor virtual + streaming de vídeo do PC ao tablet (candidatos: Sunshine+Moonlight, VNC/RDP do GNOME, RustDesk; a avaliar). Codificação pelo PC, nunca pelo notebook; atenção à disputa de CPU/iGPU com o Ollama.
- **Etapas:** (1) identidade por aparelho (token → registro) e tablet = telefone em `devices.py`; (2) quiosque com a rede neural e status; (3) trava por digital; (4) voz por toque via `/ws`; (5) palavra de ativação e barge-in; (6) modo segunda tela do PC.
