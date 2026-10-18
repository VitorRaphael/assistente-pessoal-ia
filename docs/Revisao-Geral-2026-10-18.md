---
tags: [jarvis, revisao, auditoria, desempenho, seguranca]
atualizado: 2026-10-18
---
# Revisão geral e auditoria de código (2026-10-18)

Pedido do usuário: uma grande revisão em todo o projeto (otimização, fluidez, velocidade, código enxuto, auditoria), com agentes Opus e teste de melhoria na Supervisão. Seis agentes **só de leitura** auditaram uma fatia cada (segurança; núcleo/latência; skills e script bash; front-end; Supervisão; qualidade). As correções foram feitas por mim, com teste, commit e conferência ao vivo. Relacionados: [[Seguranca-Acesso]], [[Seguranca-Terminal]], [[Plano-Comandos-pelo-Telefone]], [[contexto]].

## Resultados medidos
| O quê | Antes | Depois |
|---|---|---|
| Pedido do roteador (79% de todos os pedidos) | 0,62 s (98% era esperar a RAM trocar de cor) | **0,007 s** (luz em segundo plano) |
| Suíte de testes | 26 s | **15 s** (e 741 testes, antes 694) |
| Página do app (`/`) | 54 KB | **16,5 KB** (gzip) e 0 KB com 304 |
| Supervisão do PC | 3,2 q/s · 290 KB/quadro · ~63% de um núcleo somando tudo | **4,8 q/s · 81 KB · ~14%** (3% do sistema inteiro) |
| Ação feita pelo modelo local (ex.: apagar luzes) | 2 rodadas do LLM (~7 s) | 1 rodada (~2 s) quando o resultado é determinístico |
| Lembrete de correção do agente | ~35 s a mais por correção (invalidava o cache de prefixo) | ~60 tokens (vai como `user` no fim) |
| Seleção de ferramentas | "legal", "lindo" ligavam as ferramentas de arquivo; verbo desconhecido mandava as 36 (~70 s a frio) | só o assunto reconhecido; senão conversa pura |
| Tablet (24 h ligado) | WebGL 60 fps · DPR 2 · MSAA · `/presence` a cada 2,5 s (~35 mil requisições/dia) | FPS por estado (10/30/60) · DPR 1,5 · sem MSAA · presença a cada 10 s · loop para de verdade no modo "saindo de casa" |
| `.git` | 14 MB soltos | 1,2 MB (gc) · `venv.old` (549 MB) removido |

## Segurança (achados do agente, todos verificados e corrigidos)
- **Alto 1:** `ler_arquivo` lia `data/auth_key` e o `verify_token` não tinha teto de validade (token "eterno" forjável). Agora: pastas ocultas e `data/` do Jarvis bloqueadas no script (PC e notebook) e teto de 26 h no token. *Não encontrei no `audit.jsonl` nenhuma leitura real dessa chave, por isso não girei `data/auth_key`; se quiser girar por precaução: apagar o arquivo e reiniciar (todos os aparelhos renovam sozinhos com o próprio segredo).*
- **Alto 2:** aprovação "com digital" não era ligada ao aparelho. Agora `confirm(session, device)` exige o aparelho que destravou; o "confirmo" digitado no chat não vale para essas ferramentas.
- **Alto 3 (parcial, decisão):** a Supervisão continua ligável por qualquer aparelho pareado (o papel do tablet é supervisionar), mas agora **avisa nas máquinas** ("Supervisão da tela ligada por X"), PC e notebook.
- **Médio 4:** `classify()` do terminal contornado por aspas, barra, variáveis, `eval`, `base64`; ~25 provas de conceito viraram testes. Agora é testado como veio e sem aspas/barras, com nível de "ofuscação" que sobe para a digital.
- **Médio 5:** um aparelho revogava os outros; agora só a si mesmo (o PC revoga qualquer um).
- **Baixos:** `debug=False` por padrão (traceback no 500); arquivos 0600 (`UMask=0077` no serviço); HMAC do `exec` sem segredo no `ps` e com `flock` no nonce; `files write` sem seguir link simbólico (noclobber); push só para hosts conhecidos (SSRF); limite de desafios de digital; cabeçalhos `nosniff`, `Referrer-Policy`, `frame-ancestors 'none'` (clickjacking no "Aprovar"); `auth.js` só envia o token ao próprio servidor.

## Correções de código e bugs reais
- Deskflow Flatpak do notebook saía do controle do pidfile (`input status` dizia "parado" com o servidor vivo): corrigido, verificado ao vivo.
- `screen awake off` abortava sem arquivo de estado; vigia de áudio ficava órfão; `stop_proc` não esperava o processo morrer; timeout do script não matava o grupo de processos; ativações simultâneas subiam áudio em dobro (agora há trava).
- `shell.py` esperava 5 s a mais quando o comando estourava o tempo.
- Teste `test_chat_ollama_offline` gravava no registro e na auditoria REAIS (70 erros falsos no painel): isolado.
- Histórico guardava conteúdo de arquivo lido (reinjeção de prompt injection no turno seguinte e prompts de ~80 s): agora `compact_result`.
- Service worker guardava a página errada (offline mostrava o painel) e o app não reconectava; a retomada podia apagar a resposta ao vivo; vazamento de memória na voz; laços duplicados na Supervisão e quadros em segundo plano.
- Resumo da conversa: disputava o Ollama logo após a resposta (fila de 20-35 s), sem backoff e sem `num_predict`.

## Não feito (decidir depois; nada disso é urgente)
- Remover o capturador de tela duplicado dentro de `scripts/sexta-feira` (≈230 linhas; hoje um teste exige a igualdade com `scripts/screen_portal.py`, que é o *fallback* do capturador persistente).
- `router.render` (complexidade 62) em tabela; `Agent._stream` (51) em funções; `tools.py` com helpers (−60 a −90 linhas); remover `Assistant.respond/respond_stream` legados (−52, exige portar 5 testes); cliente `httpx` compartilhado (≈4 ms por rodada).
- Bash: unificar `pw-dump` (vigia de áudio com ~4% de um núcleo, ideal guiado por eventos), reescrever o par on/off de tela, `flock` nas ações que mudam estado, ids de nó do PipeWire guardados como nome, `INPUT_SETTLE` fixo de 2 s por consulta ao log, `TabletWatch` com `ping` antes da varredura de portas (hoje até 31 s a cada 5 min com o tablet desligado).
- Front-end: extrair CSS/JS inline para arquivos cacheáveis (permitiria CSP forte), mic/AudioContext do tablet suspensos em repouso, presença do tablet por WebSocket em vez de consulta, acessibilidade (nome nos chips, foco visível, botão Voltar do Android, `role=dialog`), consulta `/approvals` ainda de 2 s com o app aberto (o servidor a usa como sinal de "app aberto" para o push).
- Dados: `delegations` relê o arquivo inteiro a cada consulta (hoje 0,4 ms; 150-300 ms no teto de 5 MB), `quota` duplicada.
- `devices.can_request` (hierarquia PC > Notebook > Tablet > Telefone) só é usada nos testes: ou se liga a regra, ou se documenta que não vale.
- Scripts de medição já concluídos (`bench_igpu.py`, `medir_cota_agy.py`, `teste_igpu_sunshine.py`, `pc/medir-trocas.py`): apagar (o git guarda) ou mover para `scripts/medicoes/`. Decisão do usuário.
- Ruff: 16 avisos restantes (B905 `zip` sem `strict`, SIM115 em testes, etc.).

## Um achado de operação
Durante a medição da Supervisão com o desenho antigo (1 sessão do portal por quadro, ~11 mil por hora), o `xdg-desktop-portal` ficou 5 minutos sem responder (17:38-17:43) e voltou sozinho. A causa não foi provada, mas o capturador persistente (1 sessão para muitos quadros, fecha em 20 s sem uso) elimina a rotatividade suspeita. Se o PC voltar a "travar" com a Supervisão ligada, olhar `journalctl --user -u xdg-desktop-portal`.

## Como desfazer o que pode surpreender
- Capturador persistente: `JARVIS_SCREEN_PERSISTENT=false` volta ao capturador de 1 quadro. O indicador de compartilhamento do GNOME fica aceso enquanto alguém olha (fecha 20 s depois do último pedido).
- iGPU: apagar `~/.config/systemd/user/ollama.service.d/igpu.conf` e reiniciar o Ollama.
- Digital obrigatória nas ações sensíveis: `JARVIS_PASSKEY_REQUIRED=false`.
