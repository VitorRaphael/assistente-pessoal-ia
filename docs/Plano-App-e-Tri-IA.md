---
tags: [jarvis, plano, app, tri-ia]
atualizado: 2026-10-18
---
# Plano — App melhor e união Jarvis + Claude + Gemini

Checklist vivo. Marcar `[x]` ao concluir (com commit) e registrar no [[Diario-de-Sessoes]]. Debate e justificativas em [[Estrategia-IA-Tripla]]; pesquisa Gemini em [[Prompts-Pesquisa-Gemini]]. Hierarquia de aparelhos em [[Roadmap-Upgrade]].

## >>> ONDE ESTAMOS (leia isto primeiro) <<<
**Nome do mini projeto:** *Plano — App melhor e união Jarvis + Claude + Gemini* (este arquivo). O debate de fundo está em [[Estrategia-IA-Tripla]]: como Jarvis (local, 1º, guarda os dados sensíveis), Claude (2º, poder central, não recebe senhas) e Gemini (3º, trabalho braçal para poupar tokens do Claude) trabalham juntos, com um painel para ver quem recebeu cada tarefa.

| Etapa | O quê | Situação |
|---|---|---|
| 1 | Permissão explicada + botão de parar | **Feita** |
| 2 | Registro de delegações + painel `/painel` + filtro de saída | **Feita** (falta só medir a cota real do Gemini) |
| 3 | Janelas de conversa | **Feita** |
| 4 | Ver PC e notebook no celular/tablet (Supervisão) | **Feita** (PC e notebook funcionando; falta só você abrir a aba Notebook no S24+) |
| 0 | Medir o Jarvis local (por que o LLM é lento) | Não começada |
| 5 | Handoffs automáticos Jarvis → Gemini / Claude | **PRÓXIMA** (é onde as 3 IAs passam a trabalhar juntas de verdade) |
| 6 | Modo estudo (professor + NotebookLM) | Depois da 5 |

**Fora do plano, resolvido no caminho (2026-10-18):** PC travando = hubs raiz USB do A520 em laço (corrigido, regra udev gravada); "saindo/voltei da oficina" falhando = notebook fora da rede (suspenso/tampa), agora com mensagem clara; áudio picotando = Wi-Fi do notebook com economia de energia (no cabo está ótimo). Detalhes no [[Diario-de-Sessoes]] e em [[Pendencias-do-Usuario]].

## Decisões firmes (2026-10-17)
- [x] Hierarquia de confiança/dados: **Jarvis (1) > Claude (2) > Gemini (3, trabalho braçal)**. O usuário delega; o Jarvis recebe primeiro, guarda os dados sensíveis, autoriza ou escala a aprovação ao usuário.
- [x] Envio à nuvem começa no **nível A**: só conteúdo público e código do próprio projeto (nada de `.env`, segredos, dados pessoais).
- [x] Claude e Gemini devolvem **texto**, nunca ordens que o Jarvis execute. Ordens vêm só do usuário.
- [x] App continua **PWA** (sem app nativo por ora).
- [x] Botão de parar é **único**: para tudo; só pede confirmação se houver ação sensível em curso.
- [x] **Fora do escopo:** envio de fotos e vídeos pelo Jarvis (reabrir só se houver modelo de visão local).
- [x] Papéis: **celular** = redigir comandos e aprovar; **tablet** = supervisionar (ver o que o PC/notebook fazem).

## Etapa 0 — Medir o Jarvis local (só leitura)
- [ ] Prompt decomposto por seção (persona, regras, memória, histórico, ferramentas)
- [ ] `vmstat 1` durante uma chamada; swap/zram atuais
- [ ] Cache de prefixo (parte fixa primeiro, variável no fim)
- [ ] Teste A/B da iGPU (avisar antes; derruba a Sexta Feira)

## Etapa 1 — Permissão explicada e botão de parar (núcleo de segurança)
- [x] Tela de permissão no celular: o que será feito, onde, quem pediu, o que sai do PC, Aprovar/Negar (cartões em `index.html`, consulta `/approvals` a cada 2 s; falta validar no celular real)
- [ ] Mesma tela para aprovações vindas da delegação à nuvem (`sai_do_pc` já existe no `info`; liga na Etapa 2/5)
- [x] Botão de parar: cancela a corrida do agente e ações em andamento (não desfaz o que já foi feito). `POST /stop` + botão vermelho no lugar do enviar; validado ao vivo (parou o LLM em ~4 s)
- [x] Testes + documentação + commit (521 testes)
- [ ] Pendente: aprovação só com digital/passkey (Fase 3) — hoje qualquer aparelho com o token aprova; botão de parar também no tablet

## Etapa 2 — Registro de delegações e painel
- [x] Formato do registro: quem recebeu, por quê (regra), tempo, cota, resultado (`app/services/delegation.py`, `data/delegations.jsonl`, 0600; o agente registra cada pedido)
- [x] Painel ao vivo + histórico (FastAPI): `/painel` (`painel.html`), link no painel do celular; falta ver no tablet/celular
- [x] Classificador de dados e filtro de saída em código (nível A) com testes (`app/core/dataguard.py`): bloqueia segredos, dados pessoais e arquivos fora do projeto/`.env`/`data`/`.git`; ainda NÃO está ligado a nenhum envio (não existe envio)
- [x] Contador de cota do Gemini (`delegations.quota()/quota_ok()`, janela móvel, reserva para o uso manual). O limite (200/24 h) é ESTIMATIVA de fórum: medir e ajustar em `gemini_quota_limit`

## Etapa 3 — Janelas de conversa
- [x] Lista, criar, renomear e apagar conversas (usa `session_id`; tabela `conversations`, menu "☰ Conversas" no painel do celular, histórico carregado ao abrir). Falta validar no celular real
- [ ] O modo `estudo` já existe como marca da conversa; o comportamento é da Etapa 6

## Etapa 4 — Ver o PC e o notebook no tablet
Achados (2026-10-17): o PC roda GNOME 50 em Wayland; a captura direta do GNOME (`org.gnome.Shell.Screenshot`) é **negada** a programas comuns. Caminho viável: portal ScreenCast/PipeWire (há `pipewiresrc`, `jpegenc` e `python3-gi` no sistema), que pede **uma autorização única na tela do PC**. O monitor do PC é o virtual `DP-1` 3072x1920 (o mesmo que o tablet mostra pelo Moonlight). O notebook precisa de uma ação nova `screenshot` no script restrito (o usuário copia o script) e de saber se lá é Wayland ou X11. Regras: modo "Supervisão" ligado só por pedido do usuário, desliga sozinho, imagem só na memória, nunca vai ao LLM nem à nuvem, auditado.
- [x] PC: serviço `app/services/screen.py` + capturador `scripts/screen_portal.py` (portal ScreenCast, 1 quadro por vez, permissão lembrada em `data/screen_token.json`); rotas `/screens`, `/screens/on|off`, `/screens/pc.jpg`; botão Parar também desliga; tela "Supervisão" no app (telefone e tablet). 6 testes (capturador falso).
- [x] PC: autorizado e validado no S24+ (tela cheia, proporção, fluidez ~3 quadros/s)
- [x] Notebook (código): ação `screen shot [largura]` no script restrito (capturador embutido, cópia idêntica a `scripts/screen_portal.py`, conferida por teste); serviço com fonte por aparelho; rota `/screens/notebook.jpg`; abas PC | Notebook no app; SSH reaproveitado (ControlMaster) para não refazer o handshake a cada quadro.
- [x] (feito em 2026-10-18; script atualizado, pacotes ok, captura validada por SSH e pelo Jarvis: 1280x800, ~0,5 s/quadro) Notebook (usuário): copiar `scripts/sexta-feira` para `~/.local/bin/sexta-feira` no notebook; instalar `gstreamer1.0-tools gstreamer1.0-pipewire python3-gi` se faltar; clicar em "Compartilhar" na tela do notebook na 1ª vez; validar
- [ ] (se o print não bastar) transmissão ao vivo

## Etapa 5 — Handoffs automáticos
- [ ] Verificar termos de uso da automação das CLIs (Claude e Gemini por assinatura)
- [ ] Medir a cota real do Gemini CLI no plano do usuário (ver [[Prompts-Pesquisa-Gemini]])
- [ ] Jarvis → Gemini: tarefa braçal simples (resumir arquivo), medindo cota
- [ ] Jarvis → Claude: resumos prontos
- [ ] Roteamento aprendido a partir dos dados do painel

## Etapa 6 — Modo estudo
- [ ] Pesquisar se o NotebookLM tem API oficial
- [ ] Modo "professor" no app (Gemini modelo simples)
- [ ] Preparação de material para o NotebookLM (pasta de fontes)

## Pendências do usuário
- [ ] Rodar P1 e P2 de [[Prompts-Pesquisa-Gemini]] e medir a cota do Gemini CLI
- [ ] Conferir as configurações de privacidade/treino das contas Claude e Gemini
- [ ] Confirmar o nome do Flash-Lite (3.1 ou 3.6)
