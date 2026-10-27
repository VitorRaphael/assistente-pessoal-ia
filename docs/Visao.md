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
- ~~Não validado com Claude real nem no notebook real.~~ Ver "Correção de 2026-10-27" abaixo (PC validado com Claude real; notebook pendente). Para o notebook funcionar o usuário precisa **atualizar o script lá** (depois do push: `script update` pelo PC, ou `scp scripts/sexta-feira` ao notebook) e ter o `claude` logado nele. Se a janela do notebook cair, o erro aparece no próprio terminal ("desconectou"); para ver a causa: `ssh` manual não funciona (comando forçado), então olhar `~/.cache/sexta-feira` no notebook.
- Aplicativo instalado: feche e abra o app duas vezes para pegar o JS novo.

## Correção de 2026-10-27: por que os botões de permissão nunca apareciam
- **Sintoma (sessão real de 25/10 06:49-06:54):** o Visão tentava `gdctl`, `tail` e ler `~/.cache/sunshine-guard.log`; o Claude respondia "This command requires approval" / "you haven't granted it yet" e se negava sozinho. Nenhum cartão chegou ao celular ("Não apareceu nenhum botão"). Prova: transcrição `~/.claude/projects/.../94bcb7e0-….jsonl` (resultados das ferramentas com `is_error`).
- **Causa:** só `--permission-mode manual --permission-prompts host` NÃO liga o canal de perguntas. Faltava **`--permission-prompt-tool stdio`**. Testado com o `claude` 2.1.288: sem a flag, o Write vira erro direto (nenhum `control_request`); com a flag, chega `control_request`/`can_use_tool` e o nosso `control_response` (allow/deny) vale.
- **Correção:** a flag foi para o PC (`app/services/visao.py`) e para o notebook (`claude_visao` em `scripts/sexta-feira`); testes travam as duas (`test_claude_sobe_com_o_canal_de_permissao_stdio`, `test_script_do_notebook_tambem_liga_o_canal_stdio`).
- **Validado de verdade no PC (Claude real, pasta vazia):** partida silenciosa (só "Visão pronta no PC"); Write vira cartão, **Permitir** cria o arquivo; comando composto (`ls … | head ; echo`) vira **um** cartão; leitura fora da pasta (`~/.cache/…`) vira cartão; ler o `.env` é **barrado sozinho** pelo Jarvis. Roteiro dos testes: scratchpad da sessão (`e2e.py`, `e2e2.py`), não versionado.
- **Queda com motivo:** quando a janela cai, o app mostra a última linha do erro (`logs/visao.err`), por exemplo `desconectou (erro: ação não permitida)` se o notebook ainda tiver o script antigo.
- **Notebook (pendente do usuário):** `scripts/notebook-versao.sh --atualizar` falhou porque o notebook não tem credencial do GitHub (`git fetch` pede usuário). Caminho manual: copiar `scripts/sexta-feira` com o login normal do usuário (senha) e conferir com `scripts/notebook-versao.sh` (deve dizer IGUAIS). Depois o `claude` precisa estar instalado e logado no notebook, e o clone em `~/Projetos/Projeto Jarvis`.
- **Decisão de segurança mantida:** não há "permitir sempre" nem `--add-dir ~`: regras permanentes do Claude fariam ações passar SEM pedir, escapando do filtro de segredos do Jarvis. Cada ação é um toque.
- **Notebook validado (2026-10-27, Claude real pelo SSH restrito):** o script novo foi copiado à mão (`scp -o PubkeyAuthentication=no … usuario@100.64.0.11:.local/bin/sexta-feira`; o apelido `notebook-vitor` usa a chave restrita, que não deixa copiar). `scripts/notebook-versao.sh` deu IGUAIS. Resultado: janela acordou ("Visão pronta no notebook"), `hostname` rodou direto (comando seguro, como no terminal), Write no clone virou cartão e **Negar** impediu a escrita. Falta só o uso real pelo app (celular).

