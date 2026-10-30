---
tags: [jarvis, principio, mobile, desktop, seguranca]
atualizado: 2026-10-30
---

# Jarvis Mobile x Desktop — princípio do projeto

Decisão do usuário em 2026-10-30. Daqui para frente, toda função nova nasce com duas perguntas: **o que ela faz no desktop** e **como o mobile a comanda**. Ligada a [[Orquestracao-de-IA]], [[Novo-App-Jarvis]], [[Seguranca-Acesso]] e [[Seguranca-Terminal]].

## Divisão
| | **Desktop (bancada)** | **Mobile (controle remoto)** |
|---|---|---|
| Papel | Trabalhar: orquestração, executores, worktrees, diffs, painel dos agentes, PVD | Mandar e supervisionar, de onde e quando quiser |
| Interface | Densa, com potência e visibilidade | Simples e rápida |
| Mostra | Agentes, tarefas, tokens, diffs | Estado resumido, resultado, avisos |
| Faz | Executa e orquestra | Dá a ordem, aprova, interrompe, consulta |

## Fluxo central
ordem pelo celular → o PC trabalha sozinho → aviso push ao terminar → o usuário revisa e aprova. Cada tarefa começa de um pedido do usuário (as ordens vêm só dele), com limite de custo e de tempo.

## Segurança do mobile (decisão do usuário)
- **Uma única restrição: a digital (ou senha do aparelho) ao iniciar o app.** Destravado, o app comanda o computador sem novas confirmações do usuário.
- O que continua valendo, por ser do servidor e não do app: pareamento por aparelho, token que vence às 04:00, revogação de aparelho pelo PC, auditoria e `shell.BLOCKED`.
- **Risco aceito pelo usuário:** com o app aberto e destravado, qualquer pedido vale. Celular perdido: revogar o aparelho pelo PC.
- **Feito em 2026-10-30:** o app destravado já rodava as ferramentas do chat sem cartão nem "confirmo" (`trust_unlocked_device`, desde 20/10); faltava a 2ª digital dos comandos de risco ("step-up") em `POST /terminal/run`, agora removida (`ticket`/`credential` ignorados). Comandos barrados (`blocked`) seguem barrados. Teste: `test_terminal_comando_de_risco_roda_sem_segunda_digital`. O front (`app.js`, ramo 409) ficou como código morto inofensivo.

## Desktop: senha do Linux no lugar da digital (decisão do usuário, 2026-10-30)
O PC não tem leitor de digital, então o app desktop (`/`) pedia uma digital que ele não consegue dar. Agora navegador de **computador** (User-Agent sem Android/iPhone/iPad/Mobile) desbloqueia com a **senha do login do Linux**: `POST /passkey/unlock/password`, conferida por `unix_chkpwd` (helper do PAM; usuário comum só confere a própria senha, sem sudo) em `app/core/oslogin.py`. `GET /passkey/status` devolve `password: true` para esses aparelhos. A senha nunca é gravada, logada nem auditada (a auditoria registra só ok/erro); **5 erros travam o aparelho por 60 s**, dobrando a cada rodada (até 15 min). Celular e tablet seguem só com a digital (a rota recusa). Desligar: `JARVIS_DESKTOP_PASSWORD_UNLOCK=false`. Limite aceito: a senha trafega do navegador ao Jarvis (HTTPS pela tailnet ou localhost), e o User-Agent é só uma checagem de aparelho (quem não tem o token do aparelho pareado nem chega à rota). Tela: campo "Senha do Linux" dentro da tela de bloqueio, nas DUAS páginas (`/` em `index.html`+`app.js`, e `/novo` em `novo.html`+`novo.js?v=16`, que é a que o usuário abre no notebook); `passkey.js?v=5`.

**Ícone (2026-10-30):** o ícone correto, em TODAS as páginas (`icon-*` e `novo-*`, favicon do Firefox incluso), é **fundo branco com "JARVIS" em azul**; a esfera não é o ícone. Favicon versionado (`?v=3`, `novo ?v=2`) para furar o cache do Firefox.

## Notificações (decisão do usuário, 2026-10-30)
Todas as notificações automáticas foram **desligadas**: Web Push (`push_enabled=False`, cobre "ação esperando aprovação", "resposta pronta" e "falta autorização"), aviso de Supervisão da tela (`screen_notify=False`), aviso do tablet no notebook (`tablet_watch_notify=False`, só log) e os `notify-send` de `scripts/boot-check.sh` e `scripts/sunshine-guard.sh`. Ficou a ferramenta `notificar`, que só roda se o usuário pedir. Motivo: ao permitir o Claude ler um arquivo, o aviso chegava no desktop e no celular. Para religar o push, `JARVIS_PUSH_ENABLED=true` no `.env`.

## Pendências
1. Tela de aprovação do resultado (sem push; o app aberto mostra os cartões).
2. Definir o que acontece se o PC dormir ou cair (disponibilidade).
