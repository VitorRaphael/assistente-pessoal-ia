---
tags: [jarvis, gemini, pesquisa]
atualizado: 2026-10-17
---
# Prompts para o Gemini pesquisar (colar no Gemini com Deep Research / Pro)
Objetivo: preencher as lacunas de [[Estrategia-IA-Tripla]]. Pedir sempre fontes oficiais (blog.google, ai.google.dev, support.google.com) com data; separar "fato citado" de "estimativa".

## P1 — Cotas da assinatura Google AI Pro (hoje)
Pesquise somente fontes oficiais do Google atualizadas em outubro de 2026. Para o plano Google AI Pro, liste em tabela: quais modelos (Gemini 4 Argon, 3.1 Pro, 3.8 Flash, Flash-Lite) estão disponíveis no app Gemini, no Gemini CLI, no Antigravity e no AI Studio; o limite diário/por janela de cada um em prompts ou tokens, por nível de raciocínio (baixo/médio/alto) se houver; quando e como a cota reinicia (horário e fuso, janela móvel ou diária); o que acontece ao estourar (bloqueio ou queda para modelo menor). Marque o que não encontrar como "não documentado".

## P2 — Acesso programático dentro da assinatura
A assinatura Google AI Pro inclui chamadas de API ou uso do Gemini CLI com o login da conta? Quais modelos e quais limites? A API do AI Studio é cobrada à parte? Compare Gemini CLI com login Google × API key. Cite documentação oficial.

## P3 — Gemini 4 Argon por nível de raciocínio
Para o Gemini 4 Argon em thinking low, medium e high: diferença de latência, de tokens de raciocínio gastos (média por tarefa), de qualidade em benchmarks (DeepSWE, Vals, AutomationBench, etc.), e o que a documentação recomenda para cada nível. Inclua preço de tokens de raciocínio. Repita para 3.1 Pro, 3.8 Flash e Flash-Lite.

## P4 — Mapa de uso ideal
Com base nas respostas, proponha qual modelo/nível usar para: resumir documento longo, pesquisa web com fontes, explorar repositório grande, extrair dados de PDF, revisar código, tarefas multimodais. Diga o custo em cota de cada uma.
