---
tags: [jarvis, voz, conversa-ao-vivo, desempenho]
atualizado: 2026-10-18
---
# Conversa ao vivo (voz) — desenho, medidas e limites

Pedido do usuário (2026-10-18): a conversa por voz era lenta e captava o áudio muito mal; foco total em qualidade e velocidade. Relacionados: [[Revisao-Geral-2026-10-18]], [[contexto]].

## Como funciona
1. **Captura (celular):** **tocar na esfera** liga e desliga o modo ao vivo (também há o item "Conversa ao vivo" no hub; o botão do microfone só aparece em navegador sem AudioWorklet, como gravador antigo). Ligado, um anel pontilhado ao redor da esfera respira com o volume da sua voz. `pwa/live-worklet.js` (AudioWorklet) reamostra para **16 kHz mono sem perdas** (nada de MediaRecorder/Opus) com cancelamento de eco, supressão de ruído e ganho automático do navegador.
2. **Detecção de fala (`pwa/live.js`):** piso de ruído que se adapta + histerese + 360 ms de pré-roll (a primeira sílaba não é cortada); fecha a frase após 600 ms de silêncio; descarta estalos (<240 ms de voz); normaliza o volume (ganho até 8×) antes de enviar. Sem modelo e sem rede.
3. **Envio:** WAV 16 kHz pelo mesmo WebSocket (`/ws`). O servidor entrega o vetor direto ao Whisper (sem decodificar com PyAV).
4. **Reconhecimento (`app/services/stt.py`):** Faster-Whisper `small`, **beam 2 + vocabulário do Jarvis** (`stt_prompt`), sem condicionar no texto anterior, filtro de alucinações do Whisper ("Obrigado por assistir"...), 8 threads (o LLM agora roda na iGPU), modelo **pré-carregado** ao subir.
5. **Resposta falada (`app/services/live.py`):** cada frase pronta vira um WAV pequeno enviado como quadro binário; o app agenda uma atrás da outra no relógio do áudio (sem pausa). A 1ª frase pode ser curta (a voz começa cedo). Texto formatado é limpo (markdown, emojis, endereços, código). Respostas prontas do roteador longas (status do sistema) são faladas só no começo (≤260 caracteres); a tela mostra tudo.
6. **Modo voz do modelo:** `VOICE_HINT` pede no máximo 3 frases curtas, sem formatação (só no ao vivo).
7. **Interrupção (barge-in):** falar por cima (200 ms contínuos acima de um limiar maior, por causa do eco) para a voz na hora, interrompe SÓ a resposta daquela conversa (`jobs.cancel`) e envia a nova frase. O laço do WebSocket não fica mais preso durante a resposta.
Protocolo: texto `\x01live:on|off` e `\x01barge` são quadros de controle; binário do servidor = uma frase falada; `{"type":"speech_end"}` marca o fim.

## Medidas (fala sintética em português com ruído, `scripts/bench_voz.py`; servidor real, `scripts/medir_voz_ao_vivo.py`)
| Configuração do reconhecimento | Erro de palavras | Tempo/frase |
|---|---|---|
| small, beam 1, sem vocabulário (antes) | 28,4% | 1,19 s |
| **small, beam 2 + vocabulário (agora)** | **12,6%** | **1,22 s** |
| medium (melhor config) | 18,7% | 3,3 s |
| large-v3-turbo | 19,7% | 4,8 s |
Modelos maiores são mais lentos e não mais precisos neste teste: ficou o `small` ajustado.
- Comando por voz (roteador): transcrição em ~1,3 s e **1ª frase falada ~1,9 s depois do fim da fala** (+0,6 s de silêncio de fechamento no celular).
- Pergunta ao modelo: 1º token ~4,6 s; a voz começa ~5 s depois, em vez de esperar o texto inteiro (31 s numa resposta de 10 frases, antes do modo voz curto).
- Teste de ponta a ponta no navegador real (Chrome com microfone falso, `scripts/teste_ao_vivo_navegador.py`): fala detectada, WAV enviado, transcrição correta, resposta e voz tocando.

## Limites e cuidados
- Os números são de fala sintética; o microfone real do celular e o eco do alto-falante dependem do aparelho (o navegador faz o cancelamento de eco; se vazar, o ao vivo exige volume maior para interromper). Ajustes finos (limiares em `live.js`) devem sair do uso real.
- O primeiro token do modelo local (~4-5 s com prompt frio) é o maior gargalo restante; o prompt estável e o cache de prefixo ajudam nas rodadas seguintes.
- **Testes automáticos NÃO podem tocar áudio na saída do PC** (aconteceu: o Chrome de teste falou no fone do usuário). O teste de navegador usa `--mute-audio`; o servidor de teste (porta 8011, dados em /tmp) é encerrado ao fim.
