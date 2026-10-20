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

## Não feito / pendente (ver `evolucao/backlog.md`)
- **Modelo-rascunho** (ex.: um Qwen2.5 pequeno): precisa baixar um modelo e iniciar o `llama-server` por fora do Ollama; só se o ganho em texto livre (onde o n-gram não ajuda) justificar. Pendente.
- **Triagem com `llama3.2:3b`**: com o 7B carregado sobram ~5,5 GB; cabe, mas não medi swap nem latência. Pendente de medição.
- **Poda determinística do histórico** e **saída restrita (JSON Schema)**: abertos no backlog.
