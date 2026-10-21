# Decodificação especulativa, banda da RAM e candidatos a modelo (2026-10-21)

## RAM
- Sem sudo não deu para ler o SPD (dmidecode). Medição direta (C + OpenMP, leitura): 1 thread 11,7 GB/s; 2 → 23,4; **4 → 43,2 GB/s**; 8 → 40; 16 → 30,5.
- DDR4-3200 dual-channel = 51,2 GB/s teóricos; 43 GB/s = 84% (típico do máximo prático). Canal único não passaria de ~22-25 GB/s. **Conclusão: dual-channel e perto do limite do 5700G (3200).** Confirmação exata: `sudo dmidecode -t memory | grep -E "Speed|Locator|Size"`.
- Ganho possível: só subir clock/FCLK na BIOS (DDR4-3600 com FCLK 1800 ≈ +12%), dependente do kit; risco de instabilidade. Não feito.

## Decodificação especulativa — medido (qwen2.5:7b Q4_K_M, iGPU, 120 tokens, `scripts/bench_spec.py`)
| variante | texto livre | copia contexto | JSON |
|---|---|---|---|
| base | 9,2 tok/s | 9,3 | 9,4 |
| ngram-simple (em uso) | 9,9 (1,08x) | 27,6 (2,98x) | 11,9 (1,27x) |
| draft qwen2.5:0.5b, n-max 4 (GPU ou CPU, igual) | 10,9 (1,19x) | 21,6 (2,32x) | 17,1 (1,83x) |
| draft n-max 8 | 6,4 (0,70x) | 20,9 | 13,4 |
- Rascunho por modelo pequeno (+397 MB) ganha em texto livre (1,2x) e JSON (1,8x), mas perde do n-gram quando copia texto. n-max 8 piora o texto livre.
- Ganho em chat comum é pequeno (~1,2x) porque a aceitação é baixa (71 de 185 tokens). Fontes externas concordam: chat ~0,9-1,2x, código/matemática 1,5-2x, 7B em GPU rápida pode até regredir.
- MTP/EAGLE (cabeça de rascunho dentro do modelo): só existem GGUFs para Qwen3.6 27B/35B, grandes demais para 7,1 GB de GTT.

## Candidatos a modelo
- Qwen3.6-35B-A3B (17-22 GB), Qwen3-30B-A3B (~18 GB), gpt-oss-20b (14 GB): MoE com ~3B ativos, mas **não cabem** em 14,3 GB de RAM com o sistema rodando.
- Cabem: Granite 4.2 8B (5,3 GB, denso, bom em ferramentas), Qwen3.5-9B (denso), Gemma 4 E2B/E4B (relatado 22 tok/s no 5700G). Todos densos: velocidade parecida com a atual ou menor, ganho só em qualidade.
- Para MoE de verdade seriam necessários ~32 GB de RAM.
- Não medi nenhum desses ainda (TREINO é dono de trocas de modelo).

## Teste de modelos (21/10/2026, refeito corretamente)
O 1º teste estava inválido: mandava os 36 schemas (~6.800 tokens no Granite) com ctx 4096, e o Ollama cortava o prompt em silêncio (qwen2.5 deu 4/12 à toa; as 4 linhas desse teste em `docs/feedback/bench-modelos.jsonl` anteriores a este bloco são inválidas). `scripts/bench_modelos.py` agora monta o pedido como o Agent (`select_tools` + FEW_SHOT, ctx 8192, `think=false`).

| Modelo | Tamanho | Geração | Acertos (12 casos) | Observação |
|---|---|---|---|---|
| qwen2.5:7b (atual) | 4,7 GB | 9,9-10,4 tok/s | 11/12 | errou "eu abri o gmail ontem" (chamou abrir_site) |
| granite4.2:8b | 5,3 GB | 8,2 tok/s | **12/12** | mais lento; prefill 60 tok/s |
| qwen3.5:9b | 6,6 GB | 8,0 tok/s | 11/12 | errou "não abre o spotify"; prefill 33 tok/s |
| **gemma4:e4b** | 6,6 GB | **14-19 tok/s** | **12/12** | chamadas simples em 1,6-2,2 s |

- Gemma 4 E4B: ~1,5-1,9x mais rápido que o atual e sem erro de ferramenta. Em português respondeu bem e com mais cuidado na ordem do dia (estudar → mercado → dentista, o atual pôs o dentista primeiro sem raciocinar), mas escreve LaTeX na conta e termina com "Isso está bom para você?" (contraria o estilo curto; corrige-se no prompt).
- Ressalvas: só 12 casos (amostra pequena), tempos incluem carga do modelo e respostas de texto longo, qualidade em conversa medida em 3 perguntas. Falta: testar o Agent inteiro (histórico, perfil, voz ao vivo), n-gram/rascunho com o Gemma (arquitetura diferente), e consumo real de memória.
- Nenhuma troca feita: produção segue em qwen2.5:7b (recarregado, keep_alive 24h). Trocar o modelo principal é decisão da sessão TREINO/usuário.

## Teste do Agent completo (21/10/2026) — `scripts/bench_agent.py`
10 mensagens na mesma sessão (histórico, quadro de tarefas, funil de ferramentas, taint), ferramentas **simuladas**, sem roteador (tudo passa pelo LLM), só `settings.ollama_model` trocado dentro do processo; produção intocada e recarregada no fim.

| | qwen2.5:7b (atual) | gemma4:e4b | gemma4:e4b + prompt curto |
|---|---|---|---|
| Ferramenta certa | 10/10 | 10/10 | 10/10 |
| Tempo por mensagem (mediana / média) | 23,5 s / 22,7 s | **13,4 s / 14,5 s** | 13,2 s / 13,6 s |
| Tamanho médio da resposta | 125 caracteres | 160 | 113 |
| GTT usada (iGPU) | 4,98 GB | **7,17 GB (no limite de 7,17)** | 7,16 GB |
| RAM disponível | 4,9 GB | **2,5 GB** | 2,4 GB |

- **Ganho:** ~1,75x menos tempo por mensagem no Agent real. Memória de trabalho melhor: "cadê a resposta?" listou o pedido e o registro do sistema; o atual só disse "A RAM está azul".
- **Prompt curto resolve** LaTeX e pergunta final no Gemma (o atual também usa LaTeX e termina com "Qualquer outra coisa...?").
- **Defeito do Gemma:** em "não abre o spotify" tentou chamar `open_application` (que não estava na lista, só ferramentas de leitura): o guarda bloqueou, mas ele respondeu "Não consegui abrir o Spotify. Houve um erro...", resposta enganosa; o atual respondeu "Tudo bem, não vou fazer isso." Isso exige regra/reforço no prompt de negação antes de adotar.
- **Custo:** ocupa todo o limite da iGPU (7,17 GB) e deixa só ~2,4 GB de RAM livre (contra 4,9 GB). Com Whisper, navegador e Claude Code abertos é apertado; sem folga para contexto 16K nem modelo rascunho.
- `think=false` é obrigatório para o Gemma 4 (hoje o `brain.py` só faz isso para `qwen3*`): sem isso ele "pensa" e demora.
- Não medido: voz ao vivo, decodificação especulativa com o Gemma, estabilidade em conversa longa (>20 turnos), uso de swap, desempenho com o app aberto no notebook.
- Decisão: nada trocado. Se for adotar: (1) `think=false` para `gemma4*` no brain, (2) regra de prompt curto, (3) reforço do caso de negação, (4) medir memória com tudo aberto. Trocar o modelo principal é da sessão TREINO / decisão do usuário.

## Quatro mudanças para adotar o Gemma 4 — branch `feat/gemma4-candidato` (NÃO mesclada, produção intocada)
1. `brain.py`/`assistant.py`: `no_think(model)` manda `think:false` para `qwen3*`, `gemma4*`, `granite*` (conversa, resumo e `_payload`); `qwen2.5` não recebe o campo (recusaria).
2. `config.py`: o prompt padrão pede texto simples, sem LaTeX/tabela/emoji e sem pergunta final. Valeu para o Gemma; o **qwen2.5 ainda escreve LaTeX** (ignora a regra).
3. `agent.py`: pedido NEGADO em que o modelo tenta uma ferramenta de ação → resposta fixa `NEGATED_REPLY` ("Tudo bem, não vou fazer isso."), sem nova chamada ao LLM (corrige o "Não consegui abrir o Spotify... erro" do Gemma e economiza uma rodada).
4. Medição com o sistema aberto (Firefox, Claude Code e o serviço do Jarvis rodando).

Testes: suíte inteira 798 passou (11 novos em `tests/test_gemma_ajustes.py`). Agent completo (`scripts/bench_agent.py`, 10 mensagens, ferramentas simuladas):

| | qwen2.5:7b (atual, com as mudanças) | gemma4:e4b |
|---|---|---|
| Ferramenta certa | 10/10 | 10/10 |
| Tempo mediano / médio por mensagem | 23,8 s / 23,4 s | **13,3 s / 13,9 s** |
| "não abre o spotify" | "Tudo bem, não vou fazer isso." | "Tudo bem, não vou fazer isso." (corrigido) |
| LaTeX na conta | sim | **não** |
| Pergunta no fim | não | não |
| GTT (iGPU) | 4,9 GB | 7,16 GB (limite 7,17) |
| RAM disponível | 6,3 GB | 3,7 GB |
| Swap usada / pressão de memória (PSI some avg10) | 1,96 GB / 0,00 | 1,96 GB (não mudou) / 0,06 |

- Sem regressão no modelo atual; Gemma ~1,8x mais rápido, sem erro de ferramenta nem resposta enganosa.
- Memória: com o sistema aberto sobram 3,7 GB (a medição anterior, 2,4 GB, foi com mais coisas abertas); a swap não cresceu e a pressão ficou ~0. Sem folga para contexto 16K + rascunho.
- Falta para adotar (decisão da sessão TREINO/usuário): trocar `JARVIS_OLLAMA_MODEL`, testar voz ao vivo e conversa longa (>20 turnos), e ver o comportamento do `Whisper` junto.

## Outros candidatos avaliados e decisão (21/10/2026)
Pesquisa na biblioteca do Ollama + medição (`bench_modelos.py` com funil de ferramentas e `bench_agent.py`):
| Modelo | Tamanho | Ferramentas (12 casos) | Agent (10 msgs) | Veredito |
|---|---|---|---|---|
| **gemma4:e4b** | 6,6 GB | 12/12 | 10/10, mediana 13,3 s | **escolhido** (melhor equilíbrio) |
| gemma4:e2b | 4,6 GB | 11/12 | 10/10, mediana 6,8 s, GTT 5,1 GB | 2x mais rápido e 2 GB mais leve, mas raciocínio mais fraco ("preciso saber a ordem exata..."). **Plano B** se faltar memória |
| qwen3.5:4b | 3,3 GB | 11/12 | não rodado | tempos altos (15,8 s) |
| lfm2.5:8b (MoE 8B/1B ativo) | 5,2 GB | 10/12 | 10/10, mediana 14,5 s | **descartado**: escreve `<think>` em inglês na resposta mesmo com `think:false` e inventa nome de ferramenta (`open_site`) |
| granite4.2:8b | 5,3 GB | 12/12 | — | mais lento (8,2 tok/s) |
| qwen3.5:9b | 6,6 GB | 11/12 | — | mais lento (8 tok/s) |
| bonsai-2 (pesos ternários, 9B = 3,2 GB) | 3,2 GB | — | — | **não testado**: exige Ollama mais novo que o 0.35.1; vale testar após atualizar o Ollama (promete metade do tamanho de um Q4) |
Não cabem: gpt-oss-20b, Qwen3.5-35B-A3B, Gemma 4 26B-A4B, LFM2.5-24B (14-22 GB). `gemma4:12b-it-qat` (7,2 GB) estoura o limite de 7,17 GB da iGPU com o contexto.

## Troca feita (21/10/2026)
`.env`: `JARVIS_OLLAMA_MODEL=gemma4:e4b` (backup do `.env` anterior em `data/env.antes-gemma4`, fora do git). Branch `feat/gemma4-candidato` mesclada (`7a877a4`); 799 testes ok. Jarvis reiniciado por `scripts/reiniciar_jarvis.sh` (Sexta Feira continuou ativa); modelo pré-carregado (24 h, ctx 8192).
Conferido duas vezes: testes, `.env`/config efetiva, `ollama ps` (só o gemma4), `/health`, log sem erro, memória (RAM disponível 3,3 GB, swap 1,5 GB, PSI ~0, GTT no limite de 7,17 GB), e 5 pedidos reais pelo `/chat` (conversa, leitura, negação, explicação, "cadê a resposta?") com respostas corretas. Os pedidos de teste ficaram na sessão `default` do histórico.
Reverter: `cp data/env.antes-gemma4 .env && scripts/reiniciar_jarvis.sh` (o qwen2.5:7b continua instalado).
Pendente: voz ao vivo e conversa longa (>20 turnos) com o Gemma; atualizar o Ollama para testar o bonsai-2.
