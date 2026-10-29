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

## 8. Reformulação total (decidida em 2026-10-29)
O usuário pediu renovar todo o Projeto Jarvis, começando pela hierarquia/delegação de tarefas e pelo app. O Jarvis passa a ser a "pessoa" e o maestro; Visão, Claude, Gemini e o modelo local são mãos e cérebros dele. Detalhes: [[Novo-App-Jarvis]] (app minimalista, ícone vivo, voz por padrão) e [[Palacio-de-Memoria]] (memória em árvore). Testes de bancada do Gemini: seção 9; desenho do modo conversa: seção 10.

## 8b. Próximos passos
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
Se B falhar na latência, o Gemini fica só no modo "pensar" (texto) e a voz segue local. 
### Resultado (executado em 2026-10-28, `gemini-3.8-flash-low`, esforço low; ~167 mil tokens gastos)
| Teste | Resultado |
|---|---|
| A. partida fria | 3,4 a 4,4 s até a 1ª palavra (uma vez 9,9 s); ~7,6 mil tokens por pedido |
| B. sessão contínua | 1ª palavra **1,8 a 3,0 s** (média ~2,6 s) nas falas 2 a 4; persona e humor excelentes ("Devidamente registrado, senhor Tony"); **memória da sessão OK** (lembrou o nome). Um pico de **44,7 s** na fala 5 (resposta confusa), não explicado |
| C. ferramentas em JSON | **8/8 certas**, JSON sempre válido (inclusive "nenhuma ferramenta" e escolha de dispositivo); 1ª palavra 1,6 a 2,7 s |
**Custo (o ponto crítico):** o `usage` é cumulativo e a fala *n* custa ~7 mil tokens fixos do `agy` + ~0,9 mil por fala anterior (sem cache: `cache_read=0`). Falas 1 a 5 custaram 7,7 / 8,6 / 9,5 / 10,4 / 11,3 mil. Uma conversa de ~40 falas passaria de **~1 milhão de tokens**; em 18/10 ~1,7 milhão esgotou a janela de 5 h.
**Leitura:** qualidade e escolha de ferramenta aprovadas; latência no limite (2 a 3 s, acima da meta de ~2 s para voz fluida); custo alto para conversa longa.
**Caminhos para viabilizar (a testar):** (1) o roteador sem IA (camada 0) responde o que for comando, sem gastar cota; (2) reiniciar a sessão do `agy` a cada N falas levando só um resumo (corta o crescimento de ~0,9 mil por fala); (3) voz pronta enquanto o Gemini pensa ("um momento, senhor") para mascarar 2 a 3 s; (4) investigar o pico de 44 s (repetir e ver se é intermitência) e se há forma de reduzir o prompt fixo de ~7 mil tokens; (5) comparar `gemini-4-argon-low` e esforço `medium`; (6) sessões curtas de conversa por demanda, não sempre ligadas.

### Teste D — sessão com reinício (2026-10-29, mesmo modelo; ~91 mil tokens)
8 falas, resumo feito pelo próprio Gemini a cada 3 falas, processo reiniciado e resumo levado na 1ª fala da sessão nova.
| Medida | Resultado |
|---|---|
| Memória após reinício | **OK**: "O senhor atende por Tony e toma seu café estritamente sem açúcar" (fato dado antes do 1º reinício, lembrado depois do 2º resumo) |
| Custo | 8 falas + 2 resumos = ~91 mil tokens, **igual** a 8 falas sem reinício (~87 mil). Em 8 falas o reinício não compensa |
| Primeira fala após reinício | **5,3 e 6,4 s** (partida fria) |
| Pergunta "resuma como você se comportou" | De novo anormal: **resposta vazia em 8,5 s** (antes: 44,7 s e texto confuso). Logo o pico **não é intermitência: é esse tipo de pergunta** (sobre o próprio comportamento do agente), a evitar ou tratar no Jarvis |
**Conta do custo** (medida: fala *n* da sessão ≈ 6,8 mil + 0,9 mil × *n*): sem reinício, 40 falas ≈ **1,0 milhão** (~25 mil por fala); reiniciando a cada ~5 falas (inclui o turno de resumo) ≈ **12 mil por fala**, ~**0,48 milhão** em 40 falas. O piso é o prompt fixo de ~7 mil tokens do `agy`, pago em toda fala; reinício só ajuda em conversa longa.
**Conclusões:** (1) reinício com resumo funciona e preserva memória, mas só vale a partir de ~15 a 20 falas seguidas; (2) o reinício custa ~5 a 6 s de partida fria, então a sessão seguinte deve ser **aquecida em segundo plano** logo após o resumo, antes de o usuário falar; (3) o gasto real do modo conversa fica entre ~9 e 12 mil tokens por fala, então só vale mandar ao Gemini o que o roteador e o local não resolvem.

## 10. Desenho proposto para o modo conversa (rascunho para decidir)
1. Roteador sem IA e local atendem comandos e respostas triviais (custo zero de cota).
2. O que exige conversa/raciocínio vai à sessão do Gemini (`agy` em stream-json, flash-low), com a persona do filme e o catálogo de ferramentas em JSON (8/8 no teste); o Jarvis valida e executa com aprovação, `dataguard` e a honestidade de hoje.
3. Sessão com reinício a cada ~5 falas, resumo levado adiante e próxima sessão aquecida em segundo plano; `/stop` e limite de cota viram aviso e reserva local.
4. Voz: frase de preenchimento enquanto espera; fala frase a frase pelos `text_delta`.
5. Lista de perguntas problemáticas (meta sobre o agente) tratada no Jarvis.
**Situação:** testes A a D concluídos; decisão do usuário sobre este desenho pendente.
