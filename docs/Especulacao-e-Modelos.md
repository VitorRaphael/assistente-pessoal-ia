# Decodificação especulativa, banda da RAM e candidatos a modelo (2026-10-21)

## RAM
- Sem sudo não deu para ler o SPD (dmidecode). Medição direta (C + OpenMP, leitura): 1 thread 11,7 GB/s; 2 → 23,4; **4 → 43,2 GB/s**; 8 → 40; 16 → 30,5.
- DDR4-3200 dual-channel = 51,2 GB/s teóricos; 43 GB/s = 84% (típico do máximo prático). Canal único não passaria de ~22-25 GB/s. **Conclusão: dual-channel e perto do limite do 5700G (3200).** Confirmação exata: `sudo dmidecode -t memory | grep -E "Speed|Locator|Size"`.
- Ganho possível: só subir clock/FCLK na BIOS (DDR4-3600 com FCLK 1800 ≈ +12%), dependente do kit; risco de instabilidade. Não feito.

## Decodificação especulativa — medido (qwen2.5:7b Q4_K_M, iGPU, 120 tokens, `scripts/bench_spec.py`)
| variante | texto livre | copia contexto | JSON |
|---|---|---|---|
| base | 9,2 tok/s | 9,3 | 9,4 |
| ngram-simple (em uso) | 9,9 (1,08x) | 27,6 (2,98x) | 11,9 (1,27x) |
| draft qwen2.5:0.5b, n-max 4 (GPU ou CPU, igual) | 10,9 (1,19x) | 21,6 (2,32x) | 17,1 (1,83x) |
| draft n-max 8 | 6,4 (0,70x) | 20,9 | 13,4 |
- Rascunho por modelo pequeno (+397 MB) ganha em texto livre (1,2x) e JSON (1,8x), mas perde do n-gram quando copia texto. n-max 8 piora o texto livre.
- Ganho em chat comum é pequeno (~1,2x) porque a aceitação é baixa (71 de 185 tokens). Fontes externas concordam: chat ~0,9-1,2x, código/matemática 1,5-2x, 7B em GPU rápida pode até regredir.
- MTP/EAGLE (cabeça de rascunho dentro do modelo): só existem GGUFs para Qwen3.6 27B/35B, grandes demais para 7,1 GB de GTT.

## Candidatos a modelo
- Qwen3.6-35B-A3B (17-22 GB), Qwen3-30B-A3B (~18 GB), gpt-oss-20b (14 GB): MoE com ~3B ativos, mas **não cabem** em 14,3 GB de RAM com o sistema rodando.
- Cabem: Granite 4.2 8B (5,3 GB, denso, bom em ferramentas), Qwen3.5-9B (denso), Gemma 4 E2B/E4B (relatado 22 tok/s no 5700G). Todos densos: velocidade parecida com a atual ou menor, ganho só em qualidade.
- Para MoE de verdade seriam necessários ~32 GB de RAM.
- Não medi nenhum desses ainda (TREINO é dono de trocas de modelo).
