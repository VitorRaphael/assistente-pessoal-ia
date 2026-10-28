---
tags: [jarvis, visao-de-futuro, plano, idealizacao]
atualizado: 2026-10-28
---
# Jarvis do Filme — Idealização e plano de elevação

Documento vivo de **idealização**: tudo que conversarmos para transformar o Jarvis no Jarvis do filme. Aqui entram ideias, decisões e o plano; o que virar código vai para o checklist de execução (a criar) e para o [[Diario-de-Sessoes]]. Relacionados: [[Estrategia-IA-Tripla]], [[Plano-App-e-Tri-IA]], [[Gemini-Limites]], [[Visao]], [[Honestidade-do-Agente]], [[Roadmap-Upgrade]].

## 1. A visão (palavras do usuário, 2026-10-28)
Transformar o Jarvis no Jarvis do filme: **raciocínio**, **super capacidade de inteligência**, **super memória**, **super controle dos aparelhos** e **super humanização** — humorístico e amigável como no filme.

## 2. Ponto de partida honesto
- **Hardware** (Ryzen 7 5700G, 16 GB com iGPU compartilhada): limita o modelo local a ~8B (hoje `gemma4:e4b`, ~9,6 tok/s). Teto físico da inteligência *local*.
- **O que já existe:** roteador sem IA, agente com ferramentas, histórico e resumo, voz (Whisper + Piper), controle de PC/notebook/tablet/celular, Sexta Feira, digital (passkey), honestidade do agente, handoff ao Gemini, Visão (Claude Code remoto).
- **Gargalo real:** a *orquestração*. Gemini e Claude (planos Pro) entram só quando o usuário pede; cada IA começa do zero, sem memória compartilhada.

## 3. Princípio: o Jarvis como maestro em camadas
| Camada | Quem | Papel |
|---|---|---|
| 0 | Roteador sem IA | Comandos óbvios, instantâneo e grátis |
| 1 | Modelo local | Porteiro: conversa curta, escolha de ferramenta, tudo privado/sensível |
| 2 | Gemini Pro | Contexto longo, pesquisa, estudo, documentos grandes |
| 3 | Claude Pro | Código, planejamento, revisão, tarefas de várias etapas |

Cotas dos planos Pro = recurso a administrar. Privacidade: `dataguard` antes de qualquer saída para a nuvem.

## 4. Pilares do "Jarvis do filme"
Cada pilar terá: objetivo, o que existe, lacunas, ideias, riscos. Preencher conforme conversarmos.

### 4.1 Raciocínio
- Existe: agente em laço com ferramentas; modelo local sem raciocínio profundo.
- Ideias iniciais: tarefas que exigem pensar vão ao Claude/Gemini; o local planeja e verifica; revisão cruzada entre as IAs.
- A definir.

### 4.2 Super inteligência
- Ideias: delegação automática com escolha (Jarvis propõe "isso é melhor no Claude/Gemini", usuário aprova); orçamento de cota inteligente; boas respostas da nuvem viram exemplos/prompts para o local.
- A definir.

### 4.3 Super memória
- Existe: histórico por sessão com resumo; `contexto.md` como memória de projeto.
- Lacunas: memória de longo prazo sobre o usuário (gostos, rotinas, pessoas, projetos), compartilhada entre local, Claude e Gemini.
- Ideias: memória em camadas (fatos duráveis, episódios, preferências), busca local, contexto-base entregue às três IAs.
- A definir.

### 4.4 Super controle dos aparelhos
- Existe: PC, notebook, tablet, celular, luz da RAM, Sexta Feira, terminal, telas, energia, registro de aparelhos em andamento.
- Ideias: cenas ("modo trabalho", "modo cinema"), automações por contexto/horário, Claude como braço de execução em segundo plano.
- A definir.

### 4.5 Super humanização
- Existe: voz local britânica (Piper `en_GB-alan-medium`), conversa ao vivo, orb animado.
- Lacunas: personalidade consistente, humor, iniciativa, tom que muda com o momento.
- Ideias: "bíblia de personalidade" (tom, humor seco britânico, tratamento do usuário, limites), memória emocional leve, proatividade (avisar antes de ser perguntado), voz mais natural.
- A definir.

## 5. Restrições que mantemos
- O Claude **nunca delega ações pelo Jarvis**: ordens vêm só do usuário.
- `dataguard` sempre antes de enviar algo à nuvem; senhas e segredos nunca saem.
- Ações de risco: aprovação + digital. Honestidade: o que o Jarvis diz é conferido contra o que o código executou.
- Local-first segue como base; os dois planos Pro são uma exceção *controlada* e auditada.

## 6. Perguntas em aberto
1. Maior dor hoje: entender o pedido, falta de inteligência, ou falta de autonomia?
2. Nível de autonomia desejado: só sugere, ou executa sozinho dentro de limites?
3. Quais usos mais pesam nas cotas (estudo, código, pesquisa, documentos)?
4. Local-first: regra rígida ou aceita exceções controladas?
5. Prioridade entre os cinco pilares.

## 7. Registro de decisões
| Data | Decisão |
|---|---|
| 2026-10-28 | Usuário aceita mudar a regra: **local por padrão, nuvem (Gemini) como cérebro opcional e auditado**, com reserva local. Antes de implementar, teste de bancada (seção 9). |
| 2026-10-28 | Criado este documento; visão = Jarvis do filme (raciocínio, inteligência, memória, controle, humanização). |

## 8. Próximos passos
- Responder as perguntas da seção 6 e priorizar os pilares.
- Ler [[Plano-App-e-Tri-IA]], [[Gemini-Limites]] e [[Visao]] para ancorar o plano no que existe.
- Transformar o plano priorizado em checklist de execução.

## 9. Teste de bancada: Gemini como cérebro do modo conversa
Script: `scripts/bench_gemini_cerebro.py` (precisa de `--confirmo-gastar`; ~17 falas, ~120 mil tokens da cota). Grava em `data/bench_gemini.jsonl`.
**Descobertas sem gastar cota (sondagem de 2026-10-28, 2 chamadas mínimas):**
- O `agy` aceita **sessão contínua**: `agy -p= --input-format stream-json --output-format stream-json`, uma linha `{"event":"user","message":{"content":"..."}}` por fala; a saída traz `step_update` com `text_delta` (dá para medir a 1ª palavra e, no futuro, falar frase a frase) e `result` com `usage`.
- Uma fala mínima leva ~2,2 s e custa ~6,8 mil tokens (o prompt fixo do agy), menos que os ~11,8 mil do modo `--output-format json` medido antes.
**O que o teste decide:**
| Teste | Pergunta | Critério para seguir com Gemini na voz |
|---|---|---|
| A. partida fria | tempo e custo de um `agy` novo por pedido | informativo (é o que o handoff faz hoje) |
| B. sessão contínua | 1ª palavra e custo por fala numa sessão; mantém persona e memória? | 1ª palavra ≲ 2 s e custo por fala estável/decrescente |
| C. ferramentas em JSON | escolhe a ferramenta certa em 8 pedidos? | ≥ 7/8 e JSON sempre válido |
Se B falhar na latência, o Gemini fica só no modo "pensar" (texto) e a voz segue local. **Situação: script pronto, ainda NÃO executado (aguarda ordem do usuário).**
