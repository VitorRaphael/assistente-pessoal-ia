# Coordenação das duas sessões do Claude (PC)

Desde 2026-10-12 duas sessões do Claude Code trabalham no PC ao mesmo tempo, em terminais diferentes. Este documento é a lei entre elas. Quem abre uma sessão **lê este arquivo, `CLAUDE.md` e `docs/contexto.md`** antes de qualquer coisa.

## Papéis
| | **Sessão DEV** (desenvolvimento) | **Sessão TREINO** (treino e comparação) |
|---|---|---|
| Foco | Código do Jarvis, segurança, habilidades novas (Fases 3, 4, 5), arquitetura | Pedir tarefas ao Jarvis, analisar respostas contra a auditoria, comparar modelos, medir capacidade |
| **É dona de** | `app/`, `scripts/` (menos os de treino), `tests/` (menos `tests/eval/`), `docs/*` de design/roadmap/estudo | `docs/feedback/**`, `tests/eval/**`, `scripts/bench_modelos.py`, `scripts/registrar_feedback.py`, `scripts/analise_feedback.py`, `scripts/treino_marca.sh`, modelo em `.env` |
| **Não faz** | Rodar bateria de testes lentos no Jarvis vivo sem avisar; trocar o modelo | Editar `app/`; mudar permissões, segurança ou roteador |
| Como se comunicam | Lê `docs/feedback/propostas.md` e implementa; marca `[feito]` com o commit | Escreve **propostas** em `docs/feedback/propostas.md` (problema, evidência, sugestão); nunca corrige código sozinha |

## Regras para não se atropelarem
1. **Cada sessão só edita os caminhos que são seus.** Precisa mexer no do outro? Escreva em `docs/feedback/propostas.md` (TREINO→DEV) ou em `docs/Pendencias-de-Treino.md` (DEV→TREINO: "teste isto quando puder").
2. **Git:** antes de começar e antes de cada commit: `git pull --rebase origin docs/baseline-etapa-a`. Commit só dos seus arquivos (`git add <caminhos>`, **nunca `git add -A`**). Push: `git push origin HEAD:docs/baseline-etapa-a`. Conflito? Pare e avise o usuário; não force.
3. **Reiniciar o Jarvis:** somente com `scripts/reiniciar_jarvis.sh` (usa trava; recusa se há treino em andamento; confere a Sexta Feira depois). Nunca `systemctl restart jarvis` direto.
4. **Treino em andamento:** a sessão TREINO roda `scripts/treino_marca.sh start "o que"` antes de uma bateria e `stop` ao terminar. A marca vale 15 min.
5. **Ollama é um só e é lento (CPU):** a sessão TREINO tem prioridade de uso. DEV usa testes automáticos (`pytest` não chama o modelo) e só consulta o Jarvis vivo com pedidos curtos e fora de bateria.
6. **Ambiente do usuário:** nenhuma das duas liga/desliga Sexta Feira, modo sono, telas ou luzes sem o usuário pedir. A sessão TREINO só faz consultas e leituras (lista em `docs/feedback/README.md`).
7. **Modelo do Jarvis:** só a sessão TREINO troca (`JARVIS_OLLAMA_MODEL` no `.env`), registra o motivo no benchmark e reinicia pelo script. A DEV não depende do modelo para testar.
8. **Segurança (`CLAUDE.md` regra 4):** `sudo`/`apt`/serviços globais → parar, mostrar o comando e pedir ao usuário. Nunca mexer em outras pastas/projetos.
9. **Orçamento de tokens:** moderação; pausar perto de 99% da sessão deixando tudo commitado e o diário atualizado (`docs/Diario-de-Sessoes.md`, uma seção por sessão: "DEV" ou "TREINO").
10. **Diário:** cada sessão acrescenta ao fim de `docs/Diario-de-Sessoes.md` com o prefixo `[DEV]` ou `[TREINO]` e **faz `git pull --rebase` logo antes de editar** (arquivo compartilhado: edições pequenas, só no final).

## Estado atual (2026-10-12) para a sessão DEV continuar
**Feito hoje:** roteador (cores, sites, status, sono, arquivos); camada de segurança (tiers, auditoria, confirmações, token); modo sono (nunca entra sozinho; janela 20h–05h só limita o modo noite); Sexta Feira sobrevive ao restart (`KillMode=process`); Fase 4 leitura: `listar_arquivos/ler_arquivo/buscar_arquivos` no PC e notebook (limites no próprio script, base64url); "ler e responder" (`match_read_task` + `_read_and_answer`: o roteador lê, o modelo responde sem ferramentas); defesa contra injeção (delimitador, turno contaminado só-leitura, resposta neutra). 434 testes. Notebook tem clone em `~/Projetos/Projeto Jarvis` e seu próprio Claude Code.
**Em teste (TREINO):** modelo `qwen3:8b` (12/12 no benchmark; `JARVIS_OLLAMA_MODEL` já no `.env`) contra `qwen2.5:7b` (11/12).

**Fila da sessão DEV (em ordem sugerida):**
1. **Registro de aparelhos** (`devices`: nome, endereço, nível de confiança PC > Notebook > Tablet > Telefone, capacidades); ferramentas passam a receber `dispositivo` do registro em vez de assumir PC/notebook. Ver "Hierarquia de confiança" em `Roadmap-Upgrade.md`.
2. **Ações com confirmação (SENSITIVE)** no script restrito: abrir app, notificar, escrever/mover/apagar arquivo (somente em pastas permitidas), sempre com confirmação mostrando o que será feito; primeiro uso real do tier SENSITIVE.
3. **Ação `claude run`** no notebook (delegar tarefa ao Claude Code de lá): confirmação sempre, pasta fixa, ferramentas limitadas, auditada. Regra firme do usuário: **o Claude nunca delega ações pelo Jarvis**; as ordens vêm só do usuário.
4. **Fase 3:** passkey (WebAuthn) no celular para aprovar ações sensíveis; revisar token.
5. **Terminal no PC** (futuro, depois da blindagem): auditoria total, confirmação inicial, conteúdo de arquivo/web nunca dispara comando.
6. Enxugar regex duplicadas entre `agent.py` e `router.py`; Fase 5 (tablet como rosto, voz).
Pendências do usuário (não bloqueiam): ver `docs/Pendencias-do-Usuario.md`.

## Prompt para abrir a sessão DEV (o usuário cola no novo terminal)
> Você é a sessão **DEV** do Projeto Jarvis. Leia `CLAUDE.md`, `docs/contexto.md` e `docs/Coordenacao-Sessoes.md` (a lei entre as duas sessões) e comece pela fila da sessão DEV. Respeite os caminhos que são seus, não faça `git add -A`, reinicie o Jarvis só com `scripts/reiniciar_jarvis.sh` e leia `docs/feedback/propostas.md` antes de cada etapa. Vá devagar, com moderação de tokens, e documente e commite a cada etapa.

## Prompt da sessão TREINO (esta)
Pedir tarefas ao Jarvis (somente consultas/leituras), comparar modelos, registrar feedback, escrever propostas. Nunca editar `app/`.
