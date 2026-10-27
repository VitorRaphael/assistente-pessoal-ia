---
tags: [jarvis, visao, claude, seguranca]
atualizado: 2026-10-27
---
# Visão — sessão remota do Claude Code pelo app do Jarvis

Relacionado: [[Honestidade-do-Agente]], [[Seguranca-Terminal]], [[Plano-Comandos-pelo-Telefone]], [[Diario-de-Sessoes]]. Código: `app/services/visao.py`, rotas `/visao/*` em `app/api/routes.py`, tela em `app/static/index.html` + `pwa/app.js`. Testes: `tests/test_visao.py`, `tests/test_passkey.py::test_visao_*`.

## O que é
Pedido do usuário (2026-10-22): um item **Visão** no menu do app. O Visão (como o do filme dos Vingadores) é uma inteligência com mais raciocínio que o Jarvis, **aliada e amiga** do Vitor, não a IA dele. Na prática é o **Claude Code rodando no PC**, alcançado pelo celular pelo nosso sistema, sem o app do Claude. O Jarvis é o **pombo-correio**: leva o texto do Vitor ao Claude e a resposta de volta, **em código**; o modelo local nunca vê nem reescreve essas mensagens.

Ao tocar em Visão: o app abre a tela e, se a sessão não existe, acorda o Claude no PC (processo `claude -p` em modo `stream-json`, na pasta do projeto) e envia sozinho "Iniciar Projeto Jarvis". Não abre janela de terminal: é um processo em segundo plano, o que evita os problemas de teclado virtual/portal do 21/10.

## Segurança (decisões do usuário + travas minhas)
| Camada | Regra |
|---|---|
| Quem entra | Só aparelho **pareado** e conversa **destravada pela digital** (a de abrir o app). O segredo local do PC não abre a Visão. `/visao/stop` nunca exige digital. |
| Permissões | **Sem digital por ação**, como o usuário pediu: `--permission-mode manual --permission-prompts host`. Cada coisa que muda algo vira um **cartão Permitir/Negar** no app (e aviso push se o app estiver fechado). Nada roda sem o toque. |
| Negado sem perguntar | Comando que o `classify` do terminal marca como **blocked**; qualquer ação que toque arquivos de segredo (`.env`, `auth_key`, `local_token`, `exec_secret`, `passkeys.json`, `auth_devices.json`, `screen_token.json`, `vapid_private.pem`, `push_subs.json`, `gemini_state.json`). Um toque cego no celular não pode vazá-los. |
| Auditoria | `visao_iniciar/mensagem/permissao/encerrar` em `audit.jsonl`. As mensagens entram só com o **tamanho**; as permissões com o resumo da ação. |
| Tempo | A sessão cai sozinha após `visao_idle_min` (120) parada e sem pedido pendente. Botão **Dispensar** encerra e nega o que estiver pendente. |
| Persona | `--append-system-prompt`: o Visão é amigo, não a IA do Vitor; espera a resposta do botão e não contorna uma negação; nunca pede/mostra segredos. |

## Limites e o que NÃO foi validado
- **Não foi testado com um `claude` real.** O classificador de segurança do Claude Code negou (corretamente) que a sessão DEV abrisse um agente por script ("Create Unsafe Agents"), e eu não contornei. O protocolo (`control_request/can_use_tool` e `control_response` com `behavior: allow|deny`) está coberto por testes com um processo **falso**; a primeira execução real é o toque do usuário em Visão. Se falhar, `logs/visao.err` guarda o erro do Claude e a tela mostra "A Visão desconectou".
- O texto que o Vitor manda ao Visão vai à nuvem (é o Claude); o filtro de saída do Jarvis (nível A) **não** se aplica a esse canal. Não escreva senhas.
- Uma sessão por vez. A conversa do Claude não é retomada após encerrar (cada "Acordar" começa uma nova).
- App instalado: o service worker serve o JS antigo uma vez; **feche e abra o app duas vezes** para o item Visão aparecer (cache `jarvis-shell-v11`).

## Melhorias de 2026-10-27 (pedido do usuário)
- **Botão no topo do app** (ícone do Visão, ao lado do status): leva direto à tela do Visão, e o ambiente muda de tema: fundo **roxo**, texto **verde-musgo** e detalhes **dourados**. O mesmo menu "Módulos" continua tendo o item.
- **Conversa em forma de terminal**: janela com barra de título (`visão@pc: ~/Projeto Jarvis`), suas falas como `vitor@pc:~/Projeto Jarvis$ …`, respostas como `visão› …`, ferramentas em cinza-lilás e avisos como `# comentário`; cursor piscando enquanto pensa.
- **Partida silenciosa**: "Iniciar Projeto Jarvis" agora pede ao Claude para responder só "Pronto." e o app **descarta** a resposta dessa primeira rodada (nada de código nem resumo); mostra só "Visão pronta no PC/notebook". Pedidos de permissão feitos durante a partida continuam aparecendo. Enviar antes da hora é recusado com aviso.
- **PC ou Notebook**: seletor antes de acordar (travado enquanto a janela está viva). No PC roda `claude -p` direto; no **notebook** o PC chama a ação fixa `claude visao <validade> <nonce> <selo> <persona>` do script restrito (`scripts/sexta-feira`), que confere o selo HMAC (cobre `"visao:"+persona`, então selo de `exec run` não abre o Visão), entra em `~/Projetos/Projeto Jarvis` e executa o `claude` com flags fixas; o stream-json volta pelo SSH e as permissões continuam sendo botões no app. Auditoria registra `alvo`.
- **Várias janelas**: abas `1 · pc`, `2 · notebook`… (botão **+**, limite `JARVIS_VISAO_MAX_SESSIONS`=3 vivas), cada uma com sua conversa; aba acesa = viva, piscando = pedindo permissão; "×" fecha aba dormente. Rotas novas/alteradas: `vid` em `/visao/start|send|approve|stop|events`, `target` em `start`, `GET /visao/list`.
- Código: `VisaoHub` (`app/services/visao.py`), tela em `app/static/index.html` + `pwa/app.js`/`app.css` (cache do service worker `v12`). Testes: `tests/test_visao.py` (partida silenciosa, janelas, notebook por SSH com selo) e `tests/test_shell.py::test_notebook_claude_visao_so_com_selo_proprio` (script rodado com HOME falso e `claude` falso). 850 testes.
- **Não validado com Claude real nem no notebook real.** Para o notebook funcionar o usuário precisa **atualizar o script lá** (depois do push: `script update` pelo PC, ou `scp scripts/sexta-feira` ao notebook) e ter o `claude` logado nele. Se a janela do notebook cair, o erro aparece no próprio terminal ("desconectou"); para ver a causa: `ssh` manual não funciona (comando forçado), então olhar `~/.cache/sexta-feira` no notebook.
- Aplicativo instalado: feche e abra o app duas vezes para pegar o JS novo.
