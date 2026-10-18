---
tags: [jarvis, seguranca, acesso, token]
atualizado: 2026-10-18
---
# Segurança de acesso: aparelhos pareados e token que vence todo dia às 04:00

Pedido do usuário (2026-10-18): uma camada a mais de segurança em que os aparelhos (celular, tablet, notebook) acessem o Jarvis **sozinhos, sem digitar token**, e um aparelho novo e estranho seja recusado; o código troca todo dia às 04:00, de forma autônoma. Código: `app/core/deviceauth.py`, `app/pair.py`, `app/static/pwa/auth.js`; testes: `tests/test_deviceauth.py`. Relacionados: [[Seguranca-Terminal]], [[Roadmap-Upgrade]].

## Como funciona
1. **Pareamento (uma vez por aparelho).** No PC: `scripts/parear.sh celular`. Sai um link (e um QR) de uso único, válido por 10 min. Abrir o link no aparelho troca o código pela **credencial própria** dele (`device_id` + segredo) e o código sai da barra de endereços (o `#` nunca vai ao servidor).
2. **Token de acesso.** `v1.<aparelho>.<validade>.<assinatura>`, assinado com uma chave que só o PC tem (`data/auth_key`, 0600). **Vence na próxima 04:00** (hora do PC; se faltar menos de 1 h, na seguinte). Vai em `X-Jarvis-Token`/`Authorization` e, no WebSocket, no subprotocolo `tk.<token>`.
3. **Renovação sozinha.** O aparelho pede token novo com o segredo dele (`POST /auth/token`) antes de vencer, ao abrir o app e ao receber 401. O **segredo também troca** a cada renovação. Várias abas do mesmo aparelho se coordenam (Web Locks) para não gastar o segredo duas vezes.
4. **Aparelho novo/estranho**: sem credencial pareada, recebe 401 (HTTP) ou 4401 (WebSocket). Um código errado 5 vezes em 1 min trava o pareamento por 1 min; contadores separados por aparelho, então quem chuta não bloqueia a renovação dos seus.
5. **Revogação por aparelho**: `scripts/parear.sh --revogar ID` (ou `POST /auth/devices/{id}/revoke`). Perdeu o tablet? Revoga só ele.
6. **Cópia roubada**: se um segredo **já superado** reaparecer, o aparelho é revogado (alguém tem uma cópia antiga); é preciso parear de novo. Resposta de renovação perdida (celular sem sinal) **não** tranca o aparelho: o segredo anterior vale até o novo ser usado.
7. **Scripts do próprio PC** (ex.: `reiniciar_jarvis.sh`) usam o segredo local `data/local_token` (0600), que nunca sai do PC.
8. O token fixo antigo (`JARVIS_API_TOKEN`) continua aceito, se existir.

## Liga e desliga
- `JARVIS_AUTH_ENFORCE=false` (padrão): **fase de pareamento**. A API ainda aceita aparelhos sem pareamento, para ninguém ficar trancado do lado de fora.
- `JARVIS_AUTH_ENFORCE=true` no `.env` (+ `scripts/reiniciar_jarvis.sh`): **só aparelhos pareados** (ou o segredo local). Ligar **depois** de parear celular, tablet e notebook. Voltar atrás = mudar para `false` e reiniciar.
- Páginas (`/`, `/tablet`, `/painel`, `/pwa/*`) e `/health` continuam públicas (são só a casca; os dados exigem token).

## O que NÃO protege (limites honestos)
- Um programa **rodando como você no PC** lê `data/` e o `.env`: ele pega o segredo. É uma camada a mais, não a única.
- Quem tiver o **celular desbloqueado** abre o app pareado. A trava do aparelho continua sendo a defesa disso.
- O QR/link de pareamento é uma credencial por 10 min: não o mande por chat/e-mail; escaneie ou abra direto no aparelho.
- Clientes de linha de comando antigos (`client/mic_client.py`, `client/voice_stream.py`) ainda não enviam token: pararão de funcionar com `AUTH_ENFORCE=true` (hoje não são usados no dia a dia).
- Ainda **não** separa o canal da confirmação ("confirmo") do canal do pedido: isso é a aprovação por digital/passkey (Fase 3).

## Estado (2026-10-18)
Implementado e testado (18 testes de acesso; WebSocket e navegador simulados contra uma cópia isolada do servidor). Pareamento dos aparelhos reais e `AUTH_ENFORCE=true` dependem do usuário abrir os links (ver [[Pendencias-do-Usuario]]).

## App instalado x navegador (2026-10-18)
O app instalado na tela inicial (PWA) guarda a credencial num armazenamento **separado** do navegador onde o link `#pair=` foi aberto; por isso ele pedia pareamento mesmo com o aparelho pareado. Agora o pedido de acesso do app aceita o **link de pareamento colado** (ou só o código): `jarvisAuth.pairFromText`. Cada armazenamento vira um aparelho próprio na lista (`celular`, `celular app`).
