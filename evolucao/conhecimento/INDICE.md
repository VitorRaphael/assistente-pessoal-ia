# Índice do conhecimento acumulado

Uma linha por descoberta: `AAAA-MM-DD | assunto | resultado | fonte`. Regra: lição = regra geral + porquê; resultado negativo diz o ambiente ("neste PC, com X"), não "X não funciona".

2026-10-20 | decodificação especulativa n-gram (llama-server) | até 3x em geração que copia texto, +17-27% em JSON, ~+5% em texto livre, zero RAM extra | `scripts/bench_spec.py`, `data/bench_spec.json`
2026-10-20 | OpenJarvis/Hermes/smolagents | ideias e prioridades em `docs/Estudo-IA-e-Plano-de-Evolucao.md` | leitura de código aberto (somente leitura)
2026-10-20 | poda determinística do histórico | -48% de tokens (7.673 -> 4.010) nas conversas longas reais, sem chamar o modelo | `prune_history`, `tests/test_loopguard_prune.py`
2026-10-20 | triagem com llama3.2:3b neste PC (14 GB, swap 4 GB) | 2x mais rápido, mas RAM disponível 5,2 -> 2,4 GB, swap cheio e respostas menos obedientes; reabrir se a RAM mudar | `docs/Fase-A-Velocidade.md`
2026-10-20 | frequência real de casos | pedidos multi-passo 1,4%; correções do modelo 2 em 7 dias; perguntas de esclarecimento 0: não gastar esforço nesses | `data/history.db`, log do serviço (contagens)
2026-10-20 | cache KV quantizado (Qwen2.5-7B, iGPU) | q4_0 corrompe a saída; q8_0 economiza só 210 MB (-4% geração); q8_0 dobra o contexto por +44 MB | `scripts/bench_kv.py`, `data/bench_kv.json`
2026-10-20 | gargalo de velocidade | geração ~47 GB/s lidos = teto do DDR4 dois canais: mais RAM livre não acelera; modelo com menos pesos ativos (MoE) ou menor quantização acelera | cálculo 4,7 GB x 10 tok/s; `docs/Memoria-RAM.md`
2026-10-20 | limite de modelo na iGPU | GTT de 7,1 GB (metade da RAM); acima disso o modelo roda parte na CPU | `/sys/class/drm/card1/device/mem_info_gtt_total`
