---
tags: [jarvis, memoria, visao-de-futuro]
atualizado: 2026-10-29
---
# Palácio de Memória do Vitor Raphael

Parte do plano [[Jarvis-do-Filme]] (pilar "super memória"); app em [[Novo-App-Jarvis]]. Hoje o Jarvis tem histórico por sessão e resumo; este é um **cérebro externo pessoal**.

## 1. A ideia (palavras do usuário, 2026-10-29)
Memória para o **humano**, não só para a IA: tudo guardado de forma organizada, como uma **árvore ramificada**. O usuário não precisa saber onde cada coisa está: basta dizer o que quer acessar. Ponto central = **Vitor Raphael**; ao redor, **camadas** como as de elétrons (a camada 1 é a mais próxima e importante). Uma palavra da camada 1 leva a uma busca ou leitura específica.
- Camada 1: **Vida Pessoal, Faculdade, Agenda, Projetos**.
- Projetos, camada 2: Projeto Jarvis, Turing, Inglês, API 3.0, Gestor Comercial, Gestor Comercial Python.
- Exemplo profundo: Agenda → tarefas → tarefas e tempo de entrega → tarefas desta semana → entregas por dia da semana → tarefas de segunda em pendência.
- Meta: conversando com o Jarvis, acessar e controlar todo o "cérebro" e nunca mais depender de lembrar de algo.

## 2. Proposta de desenho (rascunho para debater)
- **Formato:** pastas e arquivos Markdown (legíveis, editáveis à mão, versionáveis, compatíveis com o Obsidian que o projeto já usa), com um `_no.md` por nó contendo resumo curto e lista de filhos.
- **Busca em dois modos:** (1) *navegação* de cima para baixo (o cérebro lê só o resumo e os nomes dos filhos de cada nó e escolhe o ramo, ~poucos hops pequenos); (2) *atalho* por busca de texto (SQLite FTS5, que já vem no Python) para pular direto ao nó.
- **Árvore para conceitos, consulta para tempo:** profundidade de 6 níveis por datas é frágil (segunda-feira vira passado). Agenda e tarefas por dia devem ser **visões calculadas** (filtro por data/estado), não pastas; a árvore guarda o conceito e o filtro cria a lista.
- **Links entre nós:** o mesmo fato pode pertencer a dois lugares (tarefa que é da Faculdade e de um Projeto); usar links/etiquetas, ou seja, um grafo leve sobre a árvore.
- **Escrita:** o Jarvis decide onde arquivar, pergunta quando houver dúvida e faz uma "arrumação" periódica.
- **Privacidade:** cada ramo com nível (ex.: Vida Pessoal só local); o `dataguard` barra nós sensíveis de irem à nuvem.
- **Visualização:** tela no app com as camadas em forma de órbitas (a metáfora do usuário), em web (D3/Canvas); o grafo do Obsidian já serve no PC.
- **Motor em C?** Não agora: ver conversa de 2026-10-29. A economia de tokens vem de resumos por nó e recuperação em camadas, não da linguagem.

## 3. Perguntas em aberto
1. Fonte da Agenda: Google Calendar do usuário (conector) e/ou arquivos locais?
2. Quem decide o que é "importante" para registrar: o Jarvis sozinho, ou pergunta antes?
3. Importar o que já existe (`docs/`, "Sobre Mim", memória de pedidos) para a árvore?
4. Quais ramos são 100% locais?
