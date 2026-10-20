# Memória RAM: diagnóstico, cache KV e caminhos para um modelo melhor (2026-10-20)

Relacionados: [[Fase-A-Velocidade]], [[Estudo-IA-e-Plano-de-Evolucao]], [[Cérebro-Ollama]].

## 1. Hardware (medido)
AMD Ryzen 7 5700G (8 núcleos/16 threads, Vega 8 integrada), **14,3 GB de RAM**, DDR4 de dois canais (teto teórico de banda ≈ 51 GB/s com DDR4-3200; o módulo exato não foi lido, exige `sudo dmidecode`). iGPU: 1 GB de VRAM reservada + **GTT máximo de 7.168 MB** (memória do sistema que a GPU pode usar; padrão = metade da RAM, `ttm.pages_limit`).

## 2. Para onde vai a memória (ao vivo, 2026-10-20)
| Quem | Uso | Observação |
|---|---|---|
| **Modelo qwen2.5:7b na iGPU (GTT)** | ≈ 4,8 GB | Não aparece no RSS de nenhum processo (é memória do kernel alocada à GPU); é a maior fatia e é necessária |
| Firefox (várias abas "Isolated Web Content") | ≈ 1,4 GB (parte já no zram) | Uso seu; é o maior consumidor evitável |
| Claude Code (esta sessão) | ≈ 0,5 GB (+0,1 GB no zram) | Cada sessão aberta (DEV e TREINO) custa isso |
| Jarvis (uvicorn) | **567 MB**, quase tudo o **Whisper `small`** (≈ 490 MB) | Ver item 4: agora descarrega quando ocioso |
| GNOME completo (shell, gsd-*, portais, ibus, gjs, gvfs, evolution, ptyxis) | ≈ 0,9 GB | Parte é necessária (portal RemoteDesktop do teclado virtual, captura de tela do tablet) |
| Serviços de fundo opcionais (evolution-*, localsearch/tracker, cups, snapd, ModemManager, avahi) | ≈ 0,2 GB | Itens de baixo retorno |
| zram | 2,4 GB de dados em ≈ 0,9 GB de RAM (compressão ~3x) | Já bem aproveitado; swap em disco (4 GB) quase sem uso |
**Pressão real**: `/proc/pressure/memory` com média de 5 min ≈ 0,16% (praticamente nenhuma). Hoje a RAM **não está faltando**; ela passa a limitar só se quisermos um modelo maior.

## 3. Cache KV quantizado: medido (`scripts/bench_kv.py`, `data/bench_kv.json`)
| Configuração | Tamanho do modelo+KV (Ollama) | Leitura | Geração | Respostas iguais ao f16 (4 testes, temp. 0) |
|---|---|---|---|---|
| f16, ctx 8192 (atual) | 4.882 MB | 86,7 tok/s | 10,28 | 4/4 |
| **q8_0**, ctx 8192 | 4.672 MB (**-210 MB**) | 85,3 | 9,89 | 3/4 (a 4ª só ficou mais longa) |
| **q4_0**, ctx 8192 | 4.560 MB (-322 MB) | 81,7 | 10,07 | **0/4: texto corrompido** (sequências sem sentido, chinês no meio) |
| q8_0, **ctx 16384** | 4.926 MB (**+44 MB** vs. atual) | 86,7 | 10,15 | 3/4 |
Conclusões: **q4_0 está descartado** (Qwen2.5 não tolera). **q8_0** economiza só 210 MB e custa ~4% de geração com pequena variação de texto: **não ligado**. O valor real do q8_0 é outro: **dobra o contexto (16K) quase de graça** (+44 MB), útil se um dia o histórico/ferramentas precisarem. Para usar: `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`, `num_ctx` 16384 em `config.py`. Fica pronto, não ativado.
Nota de método: rodei os testes unitários durante o primeiro caso (f16); ele deu 86,7 tok/s de leitura, coerente com a medição anterior (82,8), então o ruído foi pequeno.

## 4. Mudança aplicada: Whisper descarrega quando ocioso
`stt_idle_unload_min = 30`: depois de 30 min sem transcrever, o modelo sai da memória (**-≈490 MB**) e volta sozinho ao ligar a conversa ao vivo (recarrega enquanto você começa a falar). Se a primeira fala após muito tempo parado ficar lenta, ponha `0` (nunca descarrega) ou um valor maior. Testes em `tests/test_voice_stream.py`.

## 5. O achado mais importante: o gargalo é a LARGURA DE BANDA, não a quantidade de RAM
Cada token gerado lê todos os pesos ativos da memória. 4,7 GB × 10 tok/s ≈ **47 GB/s**, praticamente o teto do DDR4 de dois canais. Por isso:
- Mais RAM livre **não acelera** o modelo atual. Só deixa caber um modelo MAIOR (que ficaria mais lento).
- Para ficar mais **rápido** sem perder inteligência: modelos que leem menos pesos por token (**MoE**, "mistura de especialistas", com poucos parâmetros ativos) ou quantização menor (com perda de qualidade). Para ficar mais **inteligente**: modelo maior, pagando em velocidade.
- Limite prático para um modelo inteiro na iGPU: **GTT de 7,1 GB**. Cabem modelos até ~8-9 B em Q4 (o `qwen3:8b` já instalado tem 5,2 GB). 14 B em Q4 (≈ 9 GB) passa do GTT: teria que rodar parte na CPU (mais lento).
- Subir o GTT exige parâmetro de boot (`ttm.pages_limit=…` no GRUB) e `sudo`: só faz sentido se formos para um modelo > 7 GB e se houver RAM livre (item 6).
Candidatos de modelo/quantização NÃO foram pesquisados nem medidos nesta rodada; ficam no backlog do laço de evolução (pesquisa pelo Gemini + A/B no estilo `bench_*.py`). A sessão TREINO é quem troca o modelo (regra de coordenação).

## 6. Quanto cada alavanca libera (ordem de retorno/risco)
| Alavanca | Ganho de RAM | Risco | Quem faz |
|---|---|---|---|
| Whisper descarregado (feito) | ≈ 490 MB quando ocioso | baixo (1ª fala após 30 min pode demorar +2-3 s) | feito |
| Fechar abas pesadas / usar menos Firefox no servidor | até ≈ 1,4 GB | nenhum | você |
| Uma só sessão do Claude Code aberta quando não precisar das duas | ≈ 0,5 GB | nenhum | você |
| Desativar serviços opcionais do GNOME (evolution-*, localsearch/tracker) | ≈ 110 MB (usuário, sem `sudo`, reversível com `systemctl --user unmask`) | baixo: perde alarmes do Calendário do GNOME e a busca do sistema | **aguardando seu OK** |
| Desativar cups/snapd/ModemManager/avahi (sistema) | ≈ 70 MB | baixo-médio | exige `sudo`; aguardando seu OK |
| KV q8_0 | 210 MB | médio (variação de texto) | não ligado |
| Distribuição mais leve (item 7) | ≈ 0,6-0,7 GB | **alto** | decisão sua |

## 7. Trocar a distribuição por uma mais leve? Análise honesta
- O que se ganha: o GNOME completo ocupa ≈ 0,9 GB; um gerenciador leve (Sway/i3) com o mínimo ocuparia ≈ 0,25 GB: **≈ 0,6-0,7 GB (≈ 4,5% da RAM)**. Não muda a banda de memória, então **não deixa o modelo atual mais rápido**.
- O que se arrisca: o Jarvis depende do **portal RemoteDesktop do GNOME** (teclado/mouse virtual no Wayland), da **captura de tela por portal** (Supervisão e tablet), do **Sunshine**, do **Deskflow**, do OpenRGB, do login automático e do Tailscale. Em Sway o portal `wlr` não oferece o RemoteDesktop com entrada de teclado, então `input_portal.py` e as ações de janela deixariam de funcionar. Seria refazer parte do sistema para ganhar menos de 1 GB.
- Alternativas melhores com o mesmo objetivo: (1) trocar só a **interface** para algo enxuto que mantenha os portais (ex.: um GNOME mais enxuto desativando extensões/serviços, ou o próprio GNOME com menos serviços); (2) mover o **navegador e o Claude Code** para o notebook/mesa, deixando o PC só como servidor de IA (hierarquia que já temos: PC = data center); (3) mais RAM física (mesmo tipo/velocidade): +16 GB abriria espaço real para um modelo maior ou dois modelos e não exige reinstalar nada. Memória é o upgrade de maior retorno para "investir num modelo melhor".
- Recomendação: **não reinstalar agora**. Fazer (2) e o desligamento dos serviços opcionais; medir de novo; e só reconsiderar a distribuição se o objetivo passar a ser um modelo > 9 GB.

## 8. Próximos passos sugeridos
1. Seu OK para os serviços opcionais de usuário (≈110 MB) e, se quiser, os de sistema (comandos com `sudo` para você rodar).
2. Pesquisa de modelos candidatos (MoE/quantizações) que caibam no GTT, via laço de evolução + A/B (item do backlog).
3. Decidir sobre mais RAM física ou mover navegador/Claude Code para o notebook.
