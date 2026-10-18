---
tags: [jarvis, plano, seguranca, terminal, passkey]
atualizado: 2026-10-18
---
# Plano — Comandos e prompts pelo telefone aos terminais do PC e do notebook

Objetivo do usuário (2026-10-18): preparar o ambiente para **enviar comando e prompt pelo telefone aos terminais do PC ou do notebook**. Relacionados: [[Seguranca-Terminal]] (contrato atual: terminal vazio, Gemini em janela), [[Seguranca-Acesso]] (aparelhos pareados), [[Roadmap-Upgrade]], [[Plano-App-e-Tri-IA]].

## Decisões do usuário (2026-10-18)
- Comando **livre**. **A digital (passkey) é pedida uma vez por conversa** (ajuste de 2026-10-18, a pedido do usuário: rápido e simples), não por comando. A sessão destrava por até 1 h, expira após 15 min sem uso e o botão Parar trava tudo. Comandos da lista de perigosos (`sudo`, `rm -r`, `dd`, escrita em `~/.ssh`...) pedem a digital DE NOVO, mesmo com a sessão destravada (step-up).
- A saída aparece em uma **sessão de terminal no app** (tela do celular). Ela **nunca volta ao LLM** (mão única, como na Supervisão).
- Hierarquia mantida: nada de terminal livre notebook → PC. Quem manda é o usuário, do telefone.

## Ameaças principais e a defesa
| Ameaça | Defesa |
|---|---|
| Prompt injection pede um comando | O LLM **não** fornece comando: a tela de comandos é do usuário (campo de texto no app), não uma ferramenta do agente. O agente continua sem `executar_comando` |
| Alguém com o token do aparelho (ou um programa no PC) aprova sozinho | A aprovação exige **assinatura WebAuthn** (digital/rosto no telefone) sobre o **hash do texto exato**; o canal do "confirmo" não vale |
| Trocar a ação depois da digital | O desafio assinado = `sha256(nonce + aparelho + ação)` (destravar a conversa X, ou o comando perigoso Y); o servidor recalcula com o que ele guardou. Uso único, expira em 60 s |
| Sessão destravada esquecida aberta | Expira por ociosidade (15 min) e por teto (1 h); Parar e reinício do Jarvis travam tudo; a sessão vale só para o aparelho que a destravou |
| Comando destrutivo digitado por engano | Lista de padrões barrados em código (`rm -rf /`, `mkfs`, `dd of=/dev`, `:(){`, `curl\|sh`, escrita em `~/.ssh`, `.env`...), aviso extra, tempo máximo e saída limitada |
| Segredos vazando na saída | A saída só vai ao celular (nunca ao LLM/nuvem); mascarada por `redact` na auditoria |
| Aparelho perdido | Revogar o aparelho **e** a passkey (`scripts/parear.sh --revogar`) |
| Notebook executando o que o PC não aprovou | O notebook só roda a ação fixa `exec` com um **selo assinado pelo PC** (HMAC com segredo próprio, validade curta, comando dentro do selo). Chave do Jarvis sozinha não executa nada |

## Etapas
- [x] **P1 Passkey (WebAuthn)** (2026-10-18): `app/core/passkey.py` (cadastro com código de uso único gerado no PC por `scripts/parear.sh`... → `python -m app.pair --digital ID`; desafio ligado à ação; contador de assinatura; `SessionUnlocks` = conversa destravada por 1 digital, 15 min ocioso / 1 h teto, Parar trava), rotas `/passkey/*`, `app/static/pwa/passkey.js` (cadastro por `#passkey=` e `jarvisPasskey.unlock(sessão)`). 10 testes com autenticador simulado (ES256). Falta validar com a digital REAL do celular.
- [x] **P2 Portão** (feito junto com P3/P4: `/terminal/run` exige a conversa destravada; step-up por comando de risco, digital ligada ao texto exato): ferramentas/ações marcadas `requires_passkey` só executam com assinatura válida; "confirmo" por texto e `/approvals/.../approve` simples são recusados para elas.
- [x] **P3 Serviço de comando** (2026-10-18: `shell.py`, `classify` bloqueado/step-up/normal, PC com ambiente sem JARVIS_*, tempo 120 s, saída 200 KB, Parar mata; notebook pela ação `exec run` com selo HMAC de 60 s e nonce único; `scripts/instalar-exec-notebook.sh` instala o segredo): `app/services/skills/shell.py` (PC: `bash -c` sem TTY, tempo e saída limitados, pasta fixa; notebook: ação `exec` com selo HMAC no script restrito), filtro de padrões perigosos, auditoria, botão Parar mata o processo.
- [x] **P4 Sessão no app** (chip "Terminal" no app: destino PC/Notebook, saída em streaming, digital sob demanda; validado no celular em 2026-10-18: PC e notebook, digital uma vez por conversa, step-up em `sudo`): rota de execução + fluxo de aprovação por digital + saída em tempo real (SSE/WebSocket) numa tela "Terminal".
- [x] **P5 Prompts** (2026-10-18: botão "Gemini" na tela Terminal → `POST /terminal/gemini`; conversa destravada pela digital, `dataguard`, cota, `agy -p --mode plan --sandbox` em pasta vazia temporária, resposta só no celular; registrado no painel. Falta validar no celular — gasta 1 de cota). Antes:: enviar prompt ao `agy` (Gemini) com digital, no PC (já existe em janela) e saída na sessão do app; Claude Code só pelo binário oficial, iniciado pelo usuário.
- [x] **P6 `agy`** (2026-10-18: regras `deny` gravadas em `~/.gemini/antigravity-cli/settings.json`, formato do doc oficial https://antigravity.google/docs/permissions/ : `command(sudo)`, `command(rm -rf)`, `command(rm -r)`, `command(mkfs)`, `command(regex:curl .*)`, `command(regex:wget .*)`, leitura/escrita de `~/.ssh`, `~/.gnupg`, `.env`, `.git/` e da pasta `data/` do Jarvis; cópia do arquivo original em `settings.json.bak-AAAAMMDD`. **Não verificado ao vivo**: um teste gasta cota do Gemini, e a issue google-antigravity/antigravity-cli#548 relata que o modo `-p` (headless) ignora `allow`; não sabemos se respeita `deny`. Por isso é segunda camada, a primeira continua sendo `--sandbox`, pasta vazia e a sua aprovação na janela). Original: regras `deny` do Antigravity como segunda camada técnica. Conferido em 2026-10-18: `~/.gemini/antigravity-cli/settings.json` só tem `colorScheme`; **não há regra `allow` permissiva**.

## Limites assumidos
- Um programa que roda como você no PC consegue ler os arquivos de `data/` e o selo HMAC: a digital protege contra **quem tem só o token do aparelho** e contra o agente/LLM, não contra malware já no PC.
- WebAuthn exige HTTPS no domínio do `tailscale serve` (`pc.tailnet-exemplo.ts.net`) e navegador com biometria (Chrome no Android).
