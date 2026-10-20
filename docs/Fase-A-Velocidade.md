# Fase A: velocidade (2026-10-20)

Relacionados: [[Estudo-IA-e-Plano-de-Evolucao]], [[Cérebro-Ollama]], [[Plano-App-e-Tri-IA]].

## Motores de inferência: o que cabe no nosso caso
| Motor | Veredito para este PC (CPU 16 threads + iGPU Vega, 14 GB, 1 usuário) |
|---|---|
| **llama.cpp (o que o Ollama já usa por baixo)** | Mantido. É o motor mais maduro para CPU/Vulkan com GGUF, e **já traz** as otimizações que importam (flash-attn, KV quantizado, decodificação especulativa) |
| vLLM / TensorRT-LLM / SGLang | Descartados: miram GPU NVIDIA e muitos usuários simultâneos |
| MLC-LLM / ExLlama | Descartados: exigem GPU dedicada ou outra cadeia de modelos |
| mistral.rs / candle (Rust) | Possível no futuro; sem ganho medido sobre llama.cpp em CPU, e custaria migrar |
| llama-server **direto** (sem Ollama) | Dá todas as flags, mas perde o gerenciamento de modelos do Ollama. Só vale se o Ollama deixar de repassar uma flag que precisarmos; hoje as `LLAMA_ARG_*` passam |
Fonte: conhecimento prévio + `llama-server --help` desta máquina (v0.5.0-dev do Ollama 0.35.1). Comparação com outros motores NÃO foi medida aqui.

## Medido: decodificação especulativa por n-gram
A cada passo, o motor propõe os próximos tokens copiando sequências que já apareceram no próprio contexto e o modelo as verifica de uma vez. Sem modelo extra, sem RAM extra.
Teste direto no `llama-server` (`scripts/bench_spec.py`, `data/bench_spec.json`, temperatura 0, 120 tokens):
| Tarefa | base | ngram-mod | ngram-map-k | ngram-simple |
|---|---|---|---|---|
| texto livre | 9,29 tok/s | 0,98x | 1,05x | 1,05x |
| copiar o contexto (resumo/citação) | 9,19 | 2,60x | 2,94x | **3,02x** |
| JSON repetitivo | 9,27 | 0,95x | 1,17x | 1,27x |
Teste pela API do Ollama com a variável de ambiente (n=4, m=8): cópia 9,92 -> 34,91 tok/s (**3,5x**), texto livre 10,01 -> 10,11 (1,01x), chamada de ferramenta 10,38 -> 10,46, com a mesma ferramenta e os mesmos argumentos (só o `id` aleatório da chamada muda).
Em saída com temperatura 0 houve pequenas diferenças de texto em 2 casos do teste direto (ruído numérico da verificação em lote); pelo Ollama, texto idêntico nos casos de cópia e livre.

**Aplicado no serviço real** (`~/.config/systemd/user/ollama.service.d/spec.conf`): `LLAMA_ARG_SPEC_TYPE=ngram-simple`, `..._SIZE_N=4`, `..._SIZE_M=8`. Verificado depois do reinício: cópia 34,9 tok/s, livre 10,1, contexto 8192, RAM igual.
**Desfazer**: apagar `spec.conf` e `systemctl --user daemon-reload && systemctl --user restart ollama`.
**Onde ajuda na prática**: resumos, leitura de arquivo e respostas que citam o histórico; quase nada em conversa nova. Ganho esperado no uso do dia a dia: pequeno em média, grande em tarefas de cópia.

## Fase A/B: itens decididos com dados (2026-10-20)
| Item | Evidência medida | Decisão |
|---|---|---|
| **Poda determinística do histórico** (`prune_history` em `assistant.py`) | 44% das mensagens guardadas (564 de 1286) são trace de ferramenta; nas 8 conversas longas reais, as 20 últimas mensagens caem de 7.673 para 4.010 tokens estimados (**-48%**) | **Feito.** Trace só nas últimas 8 mensagens; respostas antigas > 400 caracteres encurtadas no prompt (o banco guarda tudo) |
| **Freio contra loops** (`loopguard.py`) | Hoje o teto é 5 rodadas (até ~1-2 min no CPU); nenhum estouro nos últimos 7 dias, então é seguro e barato | **Feito.** 3ª chamada idêntica ou ciclo A-B-A-B é barrada; após 2 bloqueios o modelo perde as ferramentas e responde em texto. Duas iguais são permitidas ("pula duas músicas") |
| **Reflexão após falha** | Falhas de ferramenta são raras (poucas em 7 dias) | **Feito de forma mínima:** o resultado com erro volta ao modelo com uma dica ("corrija o argumento UMA vez ou explique; não repita") |
| **Saída restrita (JSON Schema)** | Só **2** reenvios por "correção" em 7 dias para 31 chamadas pelo modelo | **Descartado por ora:** o problema quase não ocorre |
| **Plano para pedidos de vários passos** | Só **1,4%** dos 361 pedidos têm sinal de vários passos | **Adiado:** custo de gerar plano (~10 s) maior que o ganho |
| **Agir x perguntar (utilidade)** | **0** perguntas de esclarecimento no registro de delegações | **Descartado:** sem evidência de problema |
| **Triagem com `llama3.2:3b`** | 3B: **20 tok/s** vs 7B 10 tok/s (2x). Mas com os dois carregados a RAM disponível caiu de 5,2 GB para 2,4 GB e o swap de 4 GB encheu (já havia 2,8 GB em uso antes do teste). Qualidade: ignorou "curto" em 3 de 5 respostas e errou a expansão de REST | **Não adotar agora.** Reabrir se a RAM aumentar ou se surgir um modelo de ~1-2 B que siga instruções |

**Achado colateral:** o PC já usa ~2,8 GB de swap com só o 7B carregado; qualquer modelo extra pressiona a memória. Candidatos a investigar: fechar o que consome RAM em segundo plano, quantizar o cache KV (`-ctk q8_0 -ctv q8_0`) para liberar memória.

## Ainda pendente (ver `evolucao/backlog.md`)
- **Modelo-rascunho** para ajudar também em texto livre (precisa baixar um modelo pequeno e testar fora do Ollama).
- Quantização do cache KV e medição de qualidade.
