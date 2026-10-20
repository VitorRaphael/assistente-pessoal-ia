# Estudo de IA e plano de evolução do Jarvis (2026-10-20)

Relacionados: [[Comparativo-OpenJarvis]], [[Sobre-Mim-e-Integracoes]], [[Estrategia-IA-Tripla]], [[Roadmap-Upgrade]], [[JARVIS-Index]].

## 0. Fontes e limites (honestidade)
- **Código lido de verdade** (clones rasos, só leitura, nada executado): OpenJarvis (Stanford), **Hermes Agent** (Nous Research, MIT; ~1 milhão de linhas, só estudei `agent/background_review.py`, `curator.py`, compressão de contexto e delegação), **smolagents** (Hugging Face; `agents.py`, passo de planejamento). **Letta** (ex-MemGPT): o repositório virou um esqueleto (código no `letta-code`, TypeScript); usei só o README e o que conheço do artigo.
- **Livro "Inteligência Artificial: uma abordagem moderna" (Russell & Norvig, 3ª ed.)**: não tenho o texto do livro aqui e não vou reproduzi-lo. Uso os conceitos que ele ensina, com palavras minhas, e as referências de capítulo abaixo são aproximadas (confira no seu exemplar).
- **"Fable 5.5" / modelos da Anthropic**: não existe código aberto desses modelos; só a API e a documentação. O que dá para estudar é como USAR bem um modelo grande (cache de prompt, raciocínio estendido, ferramentas), que já está no escopo do handoff Claude/Gemini. O que dá para estudar como código aberto são os *agentes* ao redor de modelos, o que fiz acima.
- Técnicas de artigos (ReAct, Reflexion, MemGPT, Voyager, FrugalGPT, decodificação especulativa) vêm do meu conhecimento prévio, não de leitura nesta sessão: tratar como pontos de partida a validar medindo.

## 1. Diagnóstico do nosso Jarvis (com o que já medimos)
Hardware: CPU (+ iGPU Vulkan), 1 vaga no `llama-server`; modelos instalados: `qwen2.5:7b` (principal), `qwen3:8b`, `llama3.2:3b`. Geração ~9,7 tok/s, leitura de prompt ~83 tok/s. Isso dita tudo: **cada token e cada rodada custam caro**, e a inteligência extra tem que vir de ESTRUTURA (menos chamadas, melhores chamadas), não de mais texto.
| Dimensão | Hoje | Lacuna |
|---|---|---|
| Velocidade | Roteador sem LLM (7 ms), cache de prefixo, resposta direta | Qualquer pedido fora das regras gasta 30-100 s com o 7B; sem modelo pequeno para triagem |
| Raciocínio | 1 laço de ferramentas; sem plano; verificação só de "mentira de ação" | Tarefa de vários passos improvisa; sem reflexão após falha |
| Memória | Histórico + resumo LLM + quadro de pedidos + "Sobre Mim" manual | Não aprende sozinho; não busca conversas antigas; resumo compete pela vaga única |
| Aprendizado | Roteamento aprendido (só consultivo), feedback manual via sessão TREINO | Sem laço fechado: erro -> lição -> uso na próxima vez |

## 2. O que cada estudo ensina (e o que vale trazer)

### 2.1 Hermes Agent: o "laço de aprendizado fechado" (o mais valioso)
Achados no código:
1. **Revisão em segundo plano após o turno** (`background_review.py`): uma cópia do agente relê a conversa e decide "vale salvar algo na memória ou numa skill?". Não toca na conversa principal nem no cache de prompt. Se não há nada: responde "Nothing to save".
2. **Regras do que NÃO aprender** (`_DO_NOT_CAPTURE_BLOCK`): não salvar falhas de ambiente, afirmações negativas ("a ferramenta X não funciona" vira recusa permanente), erros transitórios, narrativas de tarefa única, nem tentativas que não deram certo "disfarçadas" de boa prática. **Lição direta para nós**: nossas propostas/pendências nunca devem virar regra "não consigo X".
3. **Forma da lição**: procedimento primeiro; armadilha = regra geral + uma cláusula do porquê; sem datas/números de ticket; a mesma lição aprendida duas vezes vira UMA regra; corrigir a frase errada em vez de empilhar "atualização:".
4. **Curador** (`curator.py`): roda por inatividade (sem daemon), arquiva em vez de apagar, itens fixados não mudam, só toca no que ele mesmo criou.
5. **Compressão de contexto sem LLM primeiro** (`context_compressor_prellm.py`): poda determinística antes de gastar o modelo; só chama o resumo se ainda estourar. Também busca de sessões por FTS5.
**Para nós**: um "revisor ocioso" que, quando o Ollama está parado, relê o último turno e grava SUGESTÕES (nunca regras automáticas) em `Sobre Mim/sugestoes.md` e `docs/feedback/` para você ou a sessão TREINO aprovarem.

### 2.2 smolagents: planejar antes de agir
`planning_interval`: a cada N passos o agente escreve "fatos que sei + plano" e depois atualiza o plano. Para o nosso 7B lento, planejar em TODO pedido seria caro; mas para pedidos de **mais de 2 ferramentas** (detectáveis por palavras como "e depois", "então", listas) um plano curto de 3 linhas, mostrado a você e guardado no quadro de pedidos, reduz voltas erradas. Também: o agente só escreve código/chama ferramentas; o plano fica separado.

### 2.3 Letta/MemGPT: memória em camadas (ideia do artigo)
Três camadas: **núcleo** (sempre no prompt, pequeno e editável pelo agente), **recall** (histórico completo pesquisável) e **arquivo** (longo prazo por busca). Mapa para nós: núcleo = `Sobre Mim` + quadro de pedidos (já feito); recall = **FTS5 sobre `history.db`** com ferramenta `buscar_conversas` (falta, barato); arquivo = busca semântica nas suas notas (Onda 3 do comparativo).

### 2.4 OpenJarvis
Ver [[Comparativo-OpenJarvis]]: loop guard, agendador, briefing, extração de fatos, padrões de segurança.

## 3. Conceitos do livro (Russell & Norvig) aplicados ao Jarvis
| Conceito | Referência aproximada (3ª ed.) | Como vira melhoria |
|---|---|---|
| **Agente racional e medida de desempenho (PEAS)** | cap. 2 | Definir o placar: tempo até resposta, % de pedidos concluídos, % de roteamento correto, nº de confirmações por dia (meta: 0), % de "Concluído." sem erro. Hoje não há um painel único; criar `scripts/placar.py` alimentado por `delegations`/`audit`/quadro de pedidos |
| **Tipos de agente: reflexo, baseado em modelo, objetivo, utilidade, aprendiz** | cap. 2 | Roteador = reflexo; quadro de pedidos/estado = modelo; plano = objetivo; escolha entre local/Gemini/Claude por custo x qualidade = **utilidade**; revisor ocioso = **elemento de aprendizado** |
| **Busca e planejamento** | caps. 3-4 e 10-11 | Decompor pedido em passos com pré-condições simples (ex.: "abrir Spotify antes de tocar"); verificar efeito de cada passo (já fazemos para luzes) |
| **Incerteza e decisão** | caps. 13-17 | Escolher entre agir, perguntar ou escalar pela **utilidade esperada**: pedido ambíguo e ação barata/reversível -> agir; ação cara/irreversível -> perguntar (hoje todos os "ambíguos" perguntam). Calibrar com a confiança do roteador |
| **Aprendizado a partir de exemplos** | cap. 18 | O roteador aprende com `delegations`; validação cruzada simples (treino/teste) antes de ligar qualquer regra aprendida de forma não consultiva |
| **Aprendizado por reforço (recompensa)** | cap. 21 | Sinal de recompensa barato: você não desfazer/repetir o comando em 60 s = acerto; repetir/corrigir = erro. Alimenta o placar e o roteador, sem treino pesado |
| **Raciocínio em lógica / bases de conhecimento** | caps. 7-9 | Para regras de casa/segurança, fatos explícitos em código (já fazemos nos tiers); evitar o LLM decidir segurança |

## 4. Plano de evolução (ordem recomendada)
Cada item: **ganho / custo / como medir**.

**Fase A: velocidade (maior efeito percebido)**
1. **Triagem com modelo pequeno** (`llama3.2:3b`, já instalado): decide "conversa curta, ferramenta X, ou precisa do 7B". Ganho: respostas simples em 3-6 s em vez de 30+; custo: dois modelos na RAM (o 3B tem 2 GB, cabe junto do 7B de 4,7 GB nos ~8 GB do `llama-server`? **medir antes**: o processo já usa 5,9 GB). Medir: latência p50/p95 por classe de pedido.
2. **Poda determinística do histórico antes de resumir** (ideia do Hermes): sem gastar a vaga única do modelo.
3. **Chamada de ferramenta com saída restrita** (JSON Schema/gramática no `llama-server`): menos reenvios de "CORREÇÃO". Medir: nº de correções por 100 pedidos.
4. **Decodificação especulativa** (modelo-rascunho pequeno acelera o grande no `llama-server`): ganho potencial grande em geração, mas depende de o Ollama expor isso; **só testar em A/B no estilo `bench_igpu.py`** e desfazer se piorar.

**Fase B: raciocínio**
5. Loop guard (hash de chamada repetida, ciclo A-B-A-B).
6. Plano curto para pedidos multi-passo (smolagents) guardado no quadro.
7. Reflexão após falha: se a ferramenta falhou, uma única retentativa com a causa no contexto (padrão Reflexion), nunca em ações SENSITIVE sem a mesma autorização.
8. Decisão por utilidade: agir x perguntar x escalar.

**Fase C: memória e aprendizado**
9. `buscar_conversas` (FTS5 sobre o histórico).
10. Revisor ocioso (padrão Hermes) -> `sugestoes.md`; extração de fatos para aprovar; regras do "não aprender" copiadas.
11. Placar de desempenho (`scripts/placar.py`) e sinal de recompensa por repetição/correção.
12. Curador: arquivar (nunca apagar) sugestões antigas não aprovadas.

**Fase D: nuvem como músculo (sem quebrar o princípio local-first)**
13. Escalonamento em cascata (FrugalGPT): local primeiro; se o placar mostra falha/lentidão em uma CLASSE de pedido, sugerir delegar a Gemini/Claude, sempre pelo filtro de dados e por ordem sua.

## 5. Regras de segurança do aprendizado
- Nada que o Jarvis aprenda altera permissão, tier, BLOCKED ou roteador sozinho: só **sugestão** para aprovação (já é a nossa regra de que o Claude/IA não se autoconfigura).
- Texto de fora (agenda, e-mail, arquivo, saída de ferramenta) nunca alimenta o revisor como instrução.
- Aprendizados guardam regra + porquê, sem dado pessoal sensível, e podem ser apagados por você a qualquer momento.

## 6. Perguntas em aberto (precisam de medição ou de você)
- O 3B + 7B juntos cabem na RAM sem swap? (medir `vmstat`.)
- O `llama-server` do Ollama instalado aceita modelo-rascunho? (ver versão/flags.)
- Quer que o revisor ocioso rode sozinho (só sugestões) ou só quando você pedir?
