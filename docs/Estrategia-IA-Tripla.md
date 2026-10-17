---
tags: [jarvis, estrategia, debate]
atualizado: 2026-10-16
---

# Estratégia das 3 IAs — Jarvis local + Claude + Gemini Pro

Documento vivo de debate (aberto em 2026-10-16). Nada aqui está decidido; registrar conclusões ao longo das conversas. Relacionados: [[Roadmap-Upgrade]], [[Cérebro-Ollama]], [[Pendencias-do-Usuario]].

## Eixo 1 — O que a IA local pode entregar
**Hoje (fatos dos docs):** o roteador (regex + ferramenta, sem LLM) responde em <1,1 s: RAM/cores, status, modo sono, sites, arquivos, Sexta Feira, tablet/celular. Já o caminho com LLM (qwen2.5:7b / qwen3:8b, CPU Ryzen 7 5700G, 16 GB) levou 75–120 s em quase todos os casos medidos, com 2 timeouts e 1 erro grave em 6.
**Hipóteses a medir (não são fatos):** prefill do prompt grande; swap por falta de RAM; ausência de cache de prefixo; iGPU (Vulkan) descartada pelo Ollama.
**A estudar:**
- [ ] Prompt por seção (persona, regras, memória, histórico, ferramentas): tokens de cada uma.
- [ ] `vmstat 1` durante uma chamada; swap/zram atuais.
- [ ] Cache de prefixo: prompt com parte fixa primeiro, variável no fim.
- [ ] iGPU: teste A/B com prompt fixo (avisar antes; derruba a Sexta Feira).
- [ ] Mapa do que o local faz bem × mal: comandos, classificação de intenção, resumo, conversa, código, raciocínio.

## Eixo 2 — Hierarquia de tarefas entre as 3 IAs
Esboço inicial para debater (sem decisão):
| IA | Papel candidato |
|---|---|
| Jarvis local | Comandos, ambiente (casa/PC/notebook), privacidade, tarefas curtas e frequentes, classificar intenção |
| Claude | Desenvolvimento, arquitetura, revisão, análise longa, código |
| Gemini Pro | A definir: pesquisa, contexto longo, multimodal (imagem/vídeo), Workspace |

**Perguntas abertas:**
- Quem decide a quem encaminhar? (Proposta: o roteador, em código; nunca o LLM sozinho.)
- Que dados podem sair do PC? Nuvem opcional só para perguntas sem ação?
- Como o Gemini entra tecnicamente (app, API, CLI) dentro da assinatura Pro?
- Regra firme: o Claude nunca delega ações pelo Jarvis; ordens só do usuário. Vale também para o Gemini.
- Como evitar que uma IA atropele a outra (padrão das sessões DEV/TREINO em [[Coordenacao-Sessoes]])?

## Registro do debate
- 2026-10-16: tema aberto pelo usuário (dois eixos acima). Explicados prefill, swap/zram, cache de prefixo e iGPU; próximo passo sugerido: medir (só leitura).
- 2026-10-16: usuário diz que o Claude é muito superior ao Gemini, mas usá-lo para tudo gasta tokens com bobagem e obriga a economizar (modelos mais fracos) justo nas tarefas grandes. **Problema central = orçamento de tokens do Claude.** Princípio proposto: reservar o Claude para o que só ele faz bem; Jarvis local e Gemini absorvem o trabalho barato/volumoso.
- 2026-10-17: pesquisa inicial sobre Gemini. **Confirmado (fontes oficiais):** Gemini 4 Argon anunciado 30/09/2026, aberto a devs/empresas em 13/10/2026; entrada texto/imagem/vídeo/áudio/PDF; contexto 1.048.576 tokens; saída 65.536 (até 1M com long decode); thinking low/medium/high; US$2/10 por milhão de tokens (API); DeepSWE 77,9%. **Não confirmado:** disponibilidade e cotas na assinatura AI Pro, reset, acesso por CLI. Nomes: 3.1 Pro e 3.8 Flash existem; Flash-Lite aparece como 3.1 (o usuário citou 3.6; 3.6 é Flash). Dados de cota achados eram de 2.5 Pro/março 2026, obsoletos. Prompts de pesquisa em [[Prompts-Pesquisa-Gemini]].
- 2026-10-17 (tarde): usuário colou a resposta do Gemini aos prompts P1–P4 (sem fontes). **Contradição verificada:** o Gemini disse que o AI Pro NÃO inclui CLI/API; fontes do Google dizem que Pro/Ultra dão Gemini CLI e Code Assist com limites maiores (Pro: até 1.500 req/dia no anúncio) e cota do Antigravity que renova a cada 5 h. Relatos em fórum: login OAuth no CLI com teto de 200 req/24 h móveis (versão 0.38.x+) e queixas de queda de cota. **Conclusão provisória:** o Gemini é usável por CLI com o login da assinatura, mas a cota exata é instável e precisa ser medida na prática. Ainda sem fonte: cotas por nível de raciocínio, preço do 3.8 Flash/3.1 Pro, comportamentos "loops do 3.1 Pro".
- 2026-10-17: **Ideia do usuário:** painel visual da delegação entre Jarvis, Gemini e Claude (quem recebeu a tarefa, para onde foi, quanto custou em cota/tempo), e usar esses dados para construir um roteamento/modelo mais eficiente. Debate aberto; pesquisar apps existentes antes de construir.
- 2026-10-17 **Decisões do usuário:** painel funcional (ao vivo + histórico); o usuário delega e o **Jarvis recebe primeiro** (guarda dados sensíveis, autoriza ou escala ao usuário); hierarquia **Jarvis (1) > Claude (2) > Gemini (3, trabalho braçal)**; automação do repasse de tarefas/dados não confidenciais, sem o usuário como carteiro. **Riscos a desenhar:** (a) filtro de saída em código (classificar/redigir antes de enviar a nuvem); (b) regra mantida: Claude/Gemini não ordenam ações pelo Jarvis; (c) verificar termos de uso da automação das CLIs por assinatura; (d) cota do Gemini instável, usar poucas chamadas grandes.
- 2026-10-17: **Decisão:** começar pelo nível **A** de envio à nuvem (só conteúdo público e código do próprio projeto, sem `.env`/segredos). O usuário quer um app mobile melhor que o do tablet, com pedido de permissão bem explicado. **Pedidos para o app:** (1) botão de parar comando; (2) transmitir/capturar o que se faz no PC e notebook, tablet como supervisor e celular como redator de comandos; (3) janelas de conversa (múltiplas conversas); (4) enviar fotos/vídeos ao Jarvis; (5) **modo estudo** (perguntas para aprender, apoiado em Gemini/NotebookLM) além do modo principal de execução.
- 2026-10-17: **Removido do escopo** o envio de fotos e vídeos pelo Jarvis (pedido 4). Motivo: o modelo local não entende imagem e a alternativa na nuvem esbarra na regra do nível A. Pode ser reaberto no futuro. Ordem revista: permissão+parar → registro/painel → janelas de conversa → print do PC/notebook no tablet → modo estudo.
