---
tags: [jarvis, honestidade, agente, seguranca]
atualizado: 2026-10-22
---
# Honestidade do agente — o que o Jarvis diz tem de bater com o que o código executou

Relacionado: [[Arquitetura-Agent-Loop]], [[Incidente-2026-10-21-Tablet]], [[Diario-de-Sessoes]]. Código: `app/services/honesty.py` + `app/services/agent.py`. Testes: `tests/test_honestidade.py`.

## Por que existe
Em 21/10, depois do congelamento, o Jarvis (gemma4:e4b) atrapalhou o dia inteiro do usuário: disse "Executando status_sistema" sem chamar nada, "a sequência foi concluída" sem executar, "O Claude foi iniciado" quando abrira o **Gemini**, "não posso consertar o tablet" com `reparar_tablet` disponível, repetiu "foi minimizada" quando o usuário disse que errou, e **reiniciou o PC** ao ler "Eu reiniciei o PC…" (`energia`, auto-aprovada). Análise completa cruzando `history.db` x `audit.jsonl` no Diário.

## Causas no código (antes)
1. `select_tools` olhava só a frase atual: "Ok, faça isso", "Tente de novo", "Conserte o tablet" (sem tópico de tablet) chegavam ao modelo com **zero ferramentas** e ele inventava.
2. A checagem de mentira (`verify`) só rodava se a frase parecesse pedido de ação; o texto começava a sair após 24 caracteres.
3. O texto final após uma ferramenta era do modelo: falha virava "pronto".
4. Nada conferia a ferramenta contra o pedido (Claude x Gemini; "eu reiniciei" x reiniciar).

## Regras agora (todas em código, sem depender do modelo)
| Regra | Onde |
|---|---|
| Continuação ("tente de novo", "faça isso") herda as ferramentas dos 2 pedidos anteriores e conta como pedido de ação | `honesty.is_follow_up` + `_stream` |
| Tópico `tablet/sunshine/moonlight` → `reparar_tablet` | `_TOOL_TOPICS` |
| Resposta que NARRA ação ("executando", "foi concluída", "enviei"…) sem nenhuma ferramenta chamada é trocada por `FALLBACK_NO_TOOL` — em qualquer pedido | `_stream` |
| Sem ferramenta, a resposta é retida até 160 caracteres (`HOLD_NO_TOOL`) para dar tempo de checar | `_stream` |
| "Não posso/não tenho a capacidade" num pedido de ação: reenvia **uma vez** com a lista completa de ferramentas | `CORRECTION_CAN` |
| Todas as ferramentas do pedido falharam e o modelo escreve sucesso: o texto vira "Não consegui: X falhou (erro)" feito pelo código | `honesty.success_over_failure/failure_text` |
| Ferramenta que contradiz o pedido é barrada: `abrir_gemini_no_terminal` quando o usuário disse só "claude"; `energia` quando o usuário só relata ("eu reiniciei") | `honesty.intent_conflict` |
| Recibo no fim da resposta: `↳ Executado: ferramenta ok/FALHOU` (só ferramentas de efeito; fora da voz; **não** vai ao histórico, para o modelo não imitar) | `honesty.receipt`, `SHOW_RECEIPT` |
| "Você errou / mentiu / pare de mentir": a resposta vem do `audit.jsonl` da sessão, o modelo nem é chamado | `honesty.audit_answer` (fast path) |

## Limites conhecidos (honestos)
- A detecção de narração é por lista de palavras: uma mentira com palavras novas pode passar. O recibo cobre esse buraco, porque mostra o que rodou de verdade.
- Retenção de 160 caracteres atrasa um pouco o início de respostas de conversa comum.
- Decisão em aberto: `trust_unlocked_device=True` mantém `energia` auto-aprovada com a digital do app aberto; o guarda de intenção só barra o relato ("eu reiniciei"). Reiniciar/desligar o PC (derruba o Jarvis) poderia sempre pedir confirmação — escolha do usuário.
- Falta validar com o Gemma ao vivo em conversa longa e na voz.
