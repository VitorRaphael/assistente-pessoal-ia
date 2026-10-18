---
tags: [jarvis, plano, app, tri-ia]
atualizado: 2026-10-18
---
# Plano — App melhor e união Jarvis + Claude + Gemini

Checklist vivo. Marcar `[x]` ao concluir (com commit) e registrar no [[Diario-de-Sessoes]]. Debate e justificativas em [[Estrategia-IA-Tripla]]; pesquisa Gemini em [[Prompts-Pesquisa-Gemini]]. Hierarquia de aparelhos em [[Roadmap-Upgrade]].

## >>> ONDE ESTAMOS (leia isto primeiro) <<<
**Nome do mini projeto:** *Plano — App melhor e união Jarvis + Claude + Gemini* (este arquivo). O debate de fundo está em [[Estrategia-IA-Tripla]]: como Jarvis (local, 1º, guarda os dados sensíveis), Claude (2º, poder central, não recebe senhas) e Gemini (3º, trabalho braçal para poupar tokens do Claude) trabalham juntos, com um painel para ver quem recebeu cada tarefa.

| Etapa | O quê | Situação |
|---|---|---|
| 1 | Permissão explicada + botão de parar | **Feita** |
| 2 | Registro de delegações + painel `/painel` + filtro de saída | **Feita** (falta só medir a cota real do Gemini) |
| 3 | Janelas de conversa | **Feita** |
| 4 | Ver PC e notebook no celular/tablet (Supervisão) | **Feita** (PC e notebook funcionando; falta só você abrir a aba Notebook no S24+) |
| 0 | Medir o Jarvis local (por que o LLM é lento) | **Medida**, incluindo a iGPU (+43% na leitura, +27% na geração; falta decidir ligar no serviço) |
| 5 | Handoffs automáticos Jarvis → Gemini / Claude | **Feita** (falta só medir a cota real do Antigravity, que gasta a assinatura: só com ordem sua) |
| 6 | Modo estudo (professor + NotebookLM) | **Feita** (falta validar no celular e decidir a pasta de material) |

**Fora do plano, resolvido no caminho (2026-10-18):** PC travando = hubs raiz USB do A520 em laço (corrigido, regra udev gravada); "saindo/voltei da oficina" falhando = notebook fora da rede (suspenso/tampa), agora com mensagem clara; áudio picotando = Wi-Fi do notebook com economia de energia (no cabo está ótimo). Detalhes no [[Diario-de-Sessoes]] e em [[Pendencias-do-Usuario]].

## Decisões firmes (2026-10-17)
- [x] Hierarquia de confiança/dados: **Jarvis (1) > Claude (2) > Gemini (3, trabalho braçal)**. O usuário delega; o Jarvis recebe primeiro, guarda os dados sensíveis, autoriza ou escala a aprovação ao usuário.
- [x] Envio à nuvem começa no **nível A**: só conteúdo público e código do próprio projeto (nada de `.env`, segredos, dados pessoais).
- [x] Claude e Gemini devolvem **texto**, nunca ordens que o Jarvis execute. Ordens vêm só do usuário.
- [x] App continua **PWA** (sem app nativo por ora).
- [x] Botão de parar é **único**: para tudo; só pede confirmação se houver ação sensível em curso.
- [x] **Fora do escopo:** envio de fotos e vídeos pelo Jarvis (reabrir só se houver modelo de visão local).
- [x] Papéis: **celular** = redigir comandos e aprovar; **tablet** = supervisionar (ver o que o PC/notebook fazem).

## Etapa 0 — Medir o Jarvis local (só leitura) — medido em 2026-10-18 (qwen2.5:7b, CPU, 8 núcleos/16 threads)
- [x] Prompt por seção: conversa pura = **57 tokens** (sem ferramentas); pedido com ferramentas = **~1.340-1.400 tokens** na 1ª rodada e ~1.400-1.700 na 2ª (só as ferramentas do assunto, `select_tools`). Antes (24 ferramentas) passava de 5 mil.
- [x] `vmstat 1` durante uma chamada: CPU ~53% usada (8 núcleos físicos cheios), **sem swap ativo** (si/so ≈ 0; zram usa 630 MB parado), sem espera de disco. RAM: 14 GB total, ~3 GB disponíveis (o Ollama pega 6 GB; Firefox + Claude Desktop pegam ~2 GB): folga pequena, mas sem pressão agora.
- [x] Velocidades: **geração 9,3 tokens/s** (limite de banda da memória DDR4: cada token lê os ~4,7 GB do modelo; não melhora com mais threads) e **leitura do prompt (prefill) ~60 tokens/s**.
- [x] Threads: padrão (8) = 9,3 tok/s; 12 threads = 8,0; 16 threads = 6,2. **Não mexer** (o padrão é o melhor).
- [x] Cache de prefixo: prompt de 1.763 tokens **29 s frio → 0,45 s** com o mesmo começo; se o começo muda, volta a 40 s. No Jarvis real: conversa 2-8 s; "abre a calculadora" 5 s (LLM, cache quente); rotas do roteador 0,7-1 s. O caso ruim (~25-30 s) é a 1ª vez depois de trocar o conjunto de ferramentas (o Ollama põe as ferramentas no começo do prompt, então mudar o conjunto invalida o cache) ou depois de outro uso do Ollama.
- [x] Teste A/B da iGPU — feito 2026-10-18 SEM derrubar nada (`scripts/bench_igpu.py`: 2ª instância do Ollama em 127.0.0.1:11500, mesmo `qwen2.5:7b`, mesmo prompt de 2.633 tokens, contexto 8192, 3 rodadas sem cache de prefixo; resultados em `data/bench_igpu.json`). **CPU: leitura do prompt 59,1 tok/s, geração 7,61 tok/s, 49,7 s no total. iGPU (Vega, Vulkan, `OLLAMA_IGPU_ENABLE=1 OLLAMA_VULKAN=1`): leitura 84,5 tok/s (+43%), geração 9,64 tok/s (+27%), 35,3 s (-29%)**; o modelo inteiro foi para a GPU (4,98 GB em memória compartilhada) e a RAM disponível ficou igual (~5,8 GB). **LIGADA no serviço em 2026-10-18** (drop-in `~/.config/systemd/user/ollama.service.d/igpu.conf`; desfazer = apagar o arquivo + `systemctl --user daemon-reload && systemctl --user restart ollama`). Teste de disputa com o vídeo do tablet (`scripts/teste_igpu_sunshine.py`, Sunshine transmitindo o tempo todo, `data/teste_igpu_sunshine.jsonl`): CPU: leitura 58,9 tok/s, geração 7,52, 49,9 s; iGPU: **82,8 / 9,68 / 35,9 s**, GPU a 97% durante o prompt, e o fluxo de vídeo ficou igual (~2.140 pacotes/s antes e durante, mínimo 2.002). **Limite da medida:** o fluxo do Sunshine é de taxa constante (24 Mbps ≈ 2.160 pacotes/s), então pacotes/s NÃO mostra quadros perdidos; a fluidez no tablet só se vê no tablet. Se o vídeo do tablet engasgar enquanto o Jarvis pensa, desfazer. Jarvis real depois de ligar: conversa 6 s, ferramenta de sistema 0,7 s, Ollama sem erros, RAM disponível ~5,9 GB
- **Conclusões:** (1) o gargalo de geração é físico (banda de memória): só um modelo menor/quantização mais forte ou respostas mais curtas ajudam; (2) o de leitura é compensado pelo cache, então **manter o começo do prompt estável** é a otimização mais barata; (3) ideia a testar depois: 2-3 conjuntos fixos de ferramentas em vez de um por frase, para o cache quase sempre acertar; (4) o roteador (sem LLM) já resolve a maior parte dos pedidos em ~1 s.

## Etapa 1 — Permissão explicada e botão de parar (núcleo de segurança)
- [x] Tela de permissão no celular: o que será feito, onde, quem pediu, o que sai do PC, Aprovar/Negar (cartões em `index.html`, consulta `/approvals` a cada 2 s; falta validar no celular real)
- [ ] Mesma tela para aprovações vindas da delegação à nuvem (`sai_do_pc` já existe no `info`; liga na Etapa 2/5)
- [x] Botão de parar: cancela a corrida do agente e ações em andamento (não desfaz o que já foi feito). `POST /stop` + botão vermelho no lugar do enviar; validado ao vivo (parou o LLM em ~4 s)
- [x] Testes + documentação + commit (521 testes)
- [ ] Pendente: aprovação só com digital/passkey (Fase 3) — hoje qualquer aparelho com o token aprova; botão de parar também no tablet

## Etapa 2 — Registro de delegações e painel
- [x] Formato do registro: quem recebeu, por quê (regra), tempo, cota, resultado (`app/services/delegation.py`, `data/delegations.jsonl`, 0600; o agente registra cada pedido)
- [x] Painel ao vivo + histórico (FastAPI): `/painel` (`painel.html`), link no painel do celular; falta ver no tablet/celular
- [x] Classificador de dados e filtro de saída em código (nível A) com testes (`app/core/dataguard.py`): bloqueia segredos, dados pessoais e arquivos fora do projeto/`.env`/`data`/`.git`; ainda NÃO está ligado a nenhum envio (não existe envio)
- [x] Contador de cota do Gemini (`delegations.quota()/quota_ok()`, janela móvel, reserva para o uso manual). O limite (200/24 h) é ESTIMATIVA de fórum: medir e ajustar em `gemini_quota_limit`

## Etapa 3 — Janelas de conversa
- [x] Lista, criar, renomear e apagar conversas (usa `session_id`; tabela `conversations`, menu "☰ Conversas" no painel do celular, histórico carregado ao abrir). Falta validar no celular real
- [x] O modo `estudo` virou o professor (Etapa 6)

## Etapa 4 — Ver o PC e o notebook no tablet
Achados (2026-10-17): o PC roda GNOME 50 em Wayland; a captura direta do GNOME (`org.gnome.Shell.Screenshot`) é **negada** a programas comuns. Caminho viável: portal ScreenCast/PipeWire (há `pipewiresrc`, `jpegenc` e `python3-gi` no sistema), que pede **uma autorização única na tela do PC**. O monitor do PC é o virtual `DP-1` 3072x1920 (o mesmo que o tablet mostra pelo Moonlight). O notebook precisa de uma ação nova `screenshot` no script restrito (o usuário copia o script) e de saber se lá é Wayland ou X11. Regras: modo "Supervisão" ligado só por pedido do usuário, desliga sozinho, imagem só na memória, nunca vai ao LLM nem à nuvem, auditado.
- [x] PC: serviço `app/services/screen.py` + capturador `scripts/screen_portal.py` (portal ScreenCast, 1 quadro por vez, permissão lembrada em `data/screen_token.json`); rotas `/screens`, `/screens/on|off`, `/screens/pc.jpg`; botão Parar também desliga; tela "Supervisão" no app (telefone e tablet). 6 testes (capturador falso).
- [x] PC: autorizado e validado no S24+ (tela cheia, proporção, fluidez ~3 quadros/s)
- [x] Notebook (código): ação `screen shot [largura]` no script restrito (capturador embutido, cópia idêntica a `scripts/screen_portal.py`, conferida por teste); serviço com fonte por aparelho; rota `/screens/notebook.jpg`; abas PC | Notebook no app; SSH reaproveitado (ControlMaster) para não refazer o handshake a cada quadro.
- [x] (feito em 2026-10-18; script atualizado, pacotes ok, captura validada por SSH e pelo Jarvis: 1280x800, ~0,5 s/quadro) Notebook (usuário): copiar `scripts/sexta-feira` para `~/.local/bin/sexta-feira` no notebook; instalar `gstreamer1.0-tools gstreamer1.0-pipewire python3-gi` se faltar; clicar em "Compartilhar" na tela do notebook na 1ª vez; validar
- [ ] (se o print não bastar) transmissão ao vivo

## Etapa 5 — Handoffs automáticos
- [x] Verificar termos de uso da automação das CLIs (feito 2026-10-18, fontes oficiais; resumo abaixo)
  - **Gemini:** o Gemini CLI **deixou de atender** assinantes Google AI Pro/Ultra em 18/06/2026; o substituto é o **Antigravity CLI**. Os termos do Gemini CLI dizem que acessar o serviço por software de terceiros (ex.: OpenClaw usando o OAuth do CLI) **viola os termos** e pode suspender a conta. Conclusão: automação com a assinatura só chamando o **binário oficial** (Antigravity CLI) de forma pessoal; nunca extrair/reutilizar o token OAuth. Alternativa limpa: **chave de API** do Gemini (faixa gratuita ou paga), fora da assinatura. A cota do Antigravity CLI no plano do usuário ainda é desconhecida.
  - **Claude:** OAuth da assinatura é "exclusivamente para uso comum do Claude Code"; os limites do Pro/Max "assumem uso comum e individual". Quem constrói produto/serviço deve usar **chave de API**; proibido rotear requisições pelas credenciais Pro/Max em nome de terceiros. Uso pessoal do binário oficial não modificado, chamado por você, é permitido; o Jarvis NÃO deve guardar nem repassar o token. Zona cinza: laço automático pesado com `claude -p` pode contar como fora de "uso comum".
  - **Decisão de projeto (a confirmar com o usuário):** handoffs só por binário oficial, sem tocar em tokens, em volume baixo e sempre iniciados por pedido do usuário; se quiser volume/automação contínua, usar chave de API.
- [x] Antigravity CLI (`agy` 1.4.2) instalado em `~/.local/bin/agy` e logado (Google OAuth, conta AI Pro) em 2026-10-18. Instalador lido antes (sem sudo, checksum SHA512). Consentimento de coleta de dados DESMARCADO; pasta `Códigos` NÃO marcada como confiável (testes só em pasta vazia do scratchpad).
  - Modo sem tela: `agy -p "<pedido>" --output-format json --effort low` devolve `{status, response, duration_seconds, usage{input,output,thinking,cache_read,total tokens}}`. Medido: "ok" = 19 s; resumo de 1 arquivo = 13 s, ~14,6 mil tokens (a maior parte é prompt fixo do agente). Lento para o Jarvis esperar, ok em segundo plano.
  - `agy models` lista Gemini 4 Argon, Gemini 3.8 Flash (barato, bom p/ trabalho braçal), e também Claude Opus/Sonnet 5.5 e GPT-OSS 120B dentro da mesma assinatura. Escolha por `--model`.
  - A saída NÃO informa cota restante, só tokens usados: o contador de cota do Jarvis precisa contar por chamada/tokens (`delegations`).
- [x] Medir a cota real do Antigravity — feito 2026-10-18 (`scripts/medir_cota_agy.py`, dados em `data/cota_agy.jsonl`): **144 chamadas mínimas seguidas (modelo `gemini-3.8-flash-low`, ~4.9 s e ~11,8 mil tokens cada, 1.7 milhões de tokens no total) em ~13 min, todas SUCCESS, sem nenhum limite**. Nem `agy models`, nem `agy -p`/`stream-json` informam a cota restante (só tokens usados). Conclusão: o limite de 200/24 h do `gemini_quota_limit` é só ESTIMATIVA de fórum e NÃO bloqueia nesta escala; o limite real é provavelmente por créditos/tokens com janela maior (não visível pela CLI). Mantido 200 como guarda conservadora do Jarvis até algum limite aparecer; se o `agy` devolver erro de limite, o `delegations` registra e aí se ajusta
- [x] Jarvis → Gemini: tarefa braçal simples (resumir arquivo), medindo cota — feito 2026-10-18: ferramenta `resumir_com_gemini(caminho)` (SENSITIVE: pede "confirmo", a tela de aprovação mostra `sai_do_pc`), serviço `app/services/skills/handoff.py`. Fluxo: caminho dentro do projeto → `dataguard` (segredo/dado pessoal/.env barram) → cota → `agy -p` (modelo `gemini-3.8-flash-low`, pasta vazia temporária, conteúdo no prompt como dado) → resumo em texto → registro no painel (`delegations.record_cloud`, inclusive bloqueios e erros). Real: README.md 6,5 s/12 mil tokens; `.env` barrado. 580 testes. O LLM só recebe a ferramenta se o usuário citar o Gemini ("resume o README com o gemini"). **Validado ao vivo pelo /chat** (pedido → confirmação com `sai_do_pc` → "confirmo" → resumo mostrado, ~7 s; o texto do Gemini só é exibido, não volta ao LLM). 581 testes. Falta validar no celular real (tela de aprovação).
- [x] Jarvis → Claude: resumos prontos — feito 2026-10-18 como **briefing em arquivo**: ferramenta `preparar_briefing_para_claude(caminhos≤5, titulo)` (SENSITIVE, `sai_do_pc`): resume cada arquivo pelo Gemini (mesmas barreiras do handoff 1) e grava `docs/briefings/AAAA-MM-DD-HHMM-titulo.md`, marcado como DADO (não ordens) para o Claude ler na sessão do usuário. **Não chama o Claude** (respeita os termos: nada de `claude -p` automático pela assinatura). Painel: Gemini (cota 1 por arquivo, saiu do PC) + Claude (cota 0, `saiu_do_pc` falso). Validado ao vivo (2 arquivos, 13 s). 583 testes. Obs.: a frase do LLM local antes da confirmação pode vir imprecisa ("arquivos sensíveis"); vale a tela de aprovação, montada em código.
- [x] Roteamento aprendido a partir dos dados do painel — feito 2026-10-18 como **consultivo** (o usuário continua delegando): `DelegationLog.insights()` + `GET /delegations/insights` + bloco "O que o histórico sugere" no `/painel`: tempo e resultado por tipo de tarefa e sugestões (pedido repetido que sempre acaba na mesma ferramenta = candidato a regra do roteador; muitos pedidos livres >10 s; cota; erros). Nada muda sozinho. Achado: o teste `test_chat_ollama_offline` (`monkeypatch.undo()`) gravava erros falsos no registro REAL; corrigido e 70 linhas falsas removidas (backup `data/delegations.jsonl.bak-pre-limpeza`)

## Etapa 6 — Modo estudo (feito em 2026-10-18)
- [x] NotebookLM tem API oficial? **Só a Enterprise** (Gemini Notebook Enterprise, preview, no Google Cloud, para organizações). **Não existe API para conta pessoal.** Decisão: o Jarvis não controla o NotebookLM; prepara a pasta e o usuário envia à mão.
- [x] Modo "professor": conversa de modo `estudo` (botão "+ Conversa de estudo (professor)" no menu Conversas do app). `Agent._study_path` manda a fala + as últimas 6 trocas ao Gemini (`HandoffService.teach`, mesmo `agy`/modelo Flash) com prompt de professor (aula curta, exemplo, 1 pergunta de checagem). **Sem roteador e sem ferramentas**: nada executa no PC. Cada fala passa pelo `dataguard` (e-mail, CPF, segredos...) e pela cota; se barrar, nada é enviado e o app avisa. O consentimento é pelo MODO (o app explica que vai à nuvem), não por mensagem. Registro no painel: executor `gemini`, cota 1. Validado ao vivo: aula de present perfect em 8,9 s; mensagem com e-mail barrada em 0,7 s.
- [x] Preparação de fontes: ferramenta `preparar_fontes_notebooklm(caminhos, titulo)` (SENSITIVE; só copia, nada sai do PC) → `docs/estudo/fontes-notebooklm/<titulo>/` + `LEIA-ME.md`. Só arquivos do projeto, já filtrados. Para material fora do projeto (ex.: Projeto-Ingles) falta decidir se o nível A pode incluir essa pasta.
- [ ] Decisão do usuário: o material de estudo vive em `Projeto-Ingles/`, fora do Jarvis. Permitir essa pasta como fonte?
- 588 testes. Falta validar no celular (botão e aviso de estudo).

## Pendências do usuário
- [ ] Rodar P1 e P2 de [[Prompts-Pesquisa-Gemini]] e medir a cota do Gemini CLI
- [ ] Conferir as configurações de privacidade/treino das contas Claude e Gemini
- [ ] Confirmar o nome do Flash-Lite (3.1 ou 3.6)
