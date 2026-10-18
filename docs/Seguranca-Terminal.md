---
tags: [jarvis, seguranca, terminal, gemini]
atualizado: 2026-10-18
---
# Segurança do terminal e do "Gemini no terminal"

Pedido do usuário (2026-10-18): o Jarvis deve poder **abrir o terminal** e **abrir o Gemini e disparar prompts**, só depois de blindar tudo. Este documento é o contrato; o código está em `app/services/skills/launcher.py` e os testes em `tests/test_launcher.py`. Relacionados: [[Roadmap-Upgrade]] (hierarquia de aparelhos), [[Plano-App-e-Tri-IA]] (regras das 3 IAs), [[Coordenacao-Sessoes]].

## DECISÃO DO USUÁRIO (2026-10-18): controle total pelo celular
O usuário decidiu que o assistente pode propor **qualquer comando** nos aparelhos e **desligar/reiniciar/suspender** (ferramentas `executar_comando` e `energia`), para comandar o setup por frase ("desliga o notebook", "reinicia o serviço X"). Isto SUPERA a regra antiga "não existe ferramenta para executar comandos" abaixo. Salvaguardas mantidas: (1) as duas são SENSITIVE + `needs_unlock`: só rodam depois do cartão de aprovação com o **comando inteiro** e a **digital** do aparelho que destravou a conversa; (2) a saída aparece só na tela do usuário e **nunca volta ao LLM** (a confirmação roda fora do laço do modelo), então o modelo não vê resultado de comando para encadear ações sozinho; (3) `shell.BLOCKED` (apagar a raiz/pasta pessoal, formatar disco, `curl | sh`, fork bomb) continua barrado mesmo com a aprovação; (4) o turno que leu arquivo/web continua bloqueando ferramentas de efeito (anti prompt injection); (5) o comando que o LLM escreve nunca pode vir de texto de arquivo/site/resultado de ferramenta (instrução no prompt + cartão visível). Próximas camadas (ver conversa de 2026-10-18): fluxos entre IAs por linha de comando (Gemini `agy -p` -> Claude) e, depois, automação de janelas (Wayland exige o portal RemoteDesktop).

## Modelo de desbloqueio: digital AO ABRIR o app (2026-10-18, pedido do usuário)
A digital por conversa/ação atrapalhava a conversa por voz. Agora: o app pede a digital **ao abrir** e **sempre que sai da tela** (fechar e reabrir 2 s depois pede de novo: `visibilitychange`/`pagehide` travam o app e o aparelho no servidor, `/passkey/lock-device`). Destravado, o servidor guarda o desbloqueio **por aparelho** (conversas novas herdam por `/passkey/attach`, sem nova digital; ociosidade 30 min e teto 8 h só como rede de segurança se o app for morto sem avisar). Ferramentas marcadas `auto` rodam **direto, sem cartão nem digital**, quando o aparelho que pediu está destravado (`current_device` vem da conexão): `executar_comando` só se `classify` = normal; `abrir_terminal`, `abrir_app_no_aparelho`, `notificar`, `criar_arquivo`. Continuam pedindo **"confirmo"** (falado ou digitado, sem digital) ou o botão Aprovar: `energia`, `apagar_arquivo`, comandos de risco (sudo, rm -r, systemctl stop...), e tudo que envia dados à nuvem. Sem digital cadastrada, nada é automático (volta o "confirmo" de sempre). O turno contaminado (leu arquivo/web) segue sem ferramentas de efeito.

## O que existe (e o que NÃO existe)
| Perfil | O que faz | O que o Jarvis NÃO faz |
|---|---|---|
| `abrir_terminal` | Abre uma janela de terminal **vazia** (`ptyxis`, processo próprio) em `~/Jarvis`. | Não digita nada nela, não lê o que o usuário digita. |
| `abrir_gemini_no_terminal(prompt)` | Abre uma janela com o Antigravity CLI (`agy`) **já com o prompt**, em `~/Jarvis/gemini-workspace` (pasta vazia), modo `plan` + `--sandbox`. | Não aprova as permissões do `agy` por ele, não usa `--dangerously-skip-permissions`, não lê a resposta da janela. |

**Não existe** "executar comando no terminal". O LLM nunca fornece comando, programa ou opção: só um **texto de prompt**. Quem monta o comando é o código, a partir de perfis fixos.

## Ameaças e defesas
| # | Ameaça | Defesa (em código) |
|---|---|---|
| 1 | *Prompt injection*: um arquivo/site lido faz o modelo pedir um terminal ou um prompt malicioso | Ferramentas são **SENSITIVE**: pedem "confirmo" com o texto exato na tela; num turno que já leu conteúdo de fora (arquivo/web) o agente só deixa ferramentas de **leitura** (regra `tainted`, já existente) |
| 2 | O LLM inventa um comando ou opção | Não há parâmetro de comando. O prompt vai como **um único argumento** (nunca por shell): `;`, `$()`, crases e aspas não têm efeito |
| 3 | Prompt que vira opção do programa (`--dangerously-skip-permissions`) | O prompt **sempre** recebe um prefixo fixo ("Pedido do usuário: …"), então nunca começa com `-`. Teste garante que nenhuma opção perigosa aparece em nenhum caso |
| 4 | Segredos/dados pessoais vão ao Gemini no prompt | `dataguard.check_outbound` bloqueia (e-mail, CPF, senha, token, pasta pessoal…). Nada é aberto se barrar |
| 5 | O Gemini (agente) mexe nos seus arquivos | Pasta de trabalho **vazia e dedicada**; `--sandbox` (os comandos que o agente rodar ficam num contêiner do sistema operacional, segundo a documentação do Antigravity); nenhuma pasta extra (`--add-dir`); o `agy` ainda pede permissão **na própria janela**, vista por você. **Atenção:** `--mode plan` é só uma instrução acrescentada ao prompt (pede ao modelo para planejar), **não é uma trava técnica**; não conte com ele como defesa |
| 6 | Abuso/loop (muitas janelas, gasto de cota) | Limite de lançamentos por hora, no máximo 1 janela do Gemini aberta por vez, cota do Gemini conferida e registrada (1 por prompt) |
| 7 | Mostrar uma confirmação diferente do que roda | A tela de aprovação é montada em código e mostra o **prompt inteiro**, o programa e a pasta (nada de resumo do LLM) |
| 8 | Perder o controle | O botão **Parar** fecha as janelas do Gemini abertas pelo Jarvis (processos próprios). Chave geral `JARVIS_TERMINAL_ENABLED=false` desliga as duas ferramentas |
| 9 | Saída da janela volta ao LLM e o ataca | **Mão única**: o Jarvis nunca lê o que aparece na janela |
| 10 | Rastro | Auditoria (`ver_auditoria`), painel de delegações (executor `gemini`, `saiu_do_pc`) e log do serviço |

## Fora do escopo (decisão futura, cada um com seu desenho)
- Rodar **comandos** no terminal pelo Jarvis (ou pelo celular). Exigiria lista de comandos permitidos, confirmação por comando e, idealmente, aprovação com digital (Fase 3).
- Tablet e celular. **Notebook (2026-10-18):** só o terminal VAZIO, pela ação fixa `terminal open` do script restrito (`abrir_terminal` com `dispositivo=notebook`; mesma confirmação, chave geral e limite por hora; o Jarvis não digita nem lê nada). Gemini em janela e comandos continuam só no PC. Acesso livre PC → notebook é do USUÁRIO, por chave própria com passphrase (`scripts/chave-humana-notebook.sh`), nunca do Jarvis; o sentido notebook → PC não existe.
- Ler a resposta da janela (quebraria a mão única).

## Como mudar a política
Tudo está em `launcher.py` (perfis, limites) e nas `settings` (`terminal_enabled`, `terminal_launches_per_hour`). Qualquer afrouxamento precisa de teste novo e de decisão do usuário registrada aqui.

## Estado (2026-10-18)
- Implementado e testado: `tests/test_launcher.py` (25 testes: argumentos maliciosos, dados pessoais, limites, uma janela por vez, Parar, chave geral, tela de aprovação com o prompt inteiro, injeção por arquivo lido). Total do projeto: 617 testes.
- Validado ao vivo: "abre o gemini no terminal e pergunta o que é um loop" → confirmação com o prompt e "sai do PC" → janela do `agy` (modo plan, sandbox, pasta vazia) → Parar fechou a janela.
- Limite conhecido: o Jarvis só consegue fechar pelo Parar as janelas abertas **desde o último restart do serviço** (ele guarda os processos em memória). Janelas abertas antes de um restart seguem abertas até você fechar.
- Limite conhecido: o `agy` é um agente. Mesmo em modo plan/sandbox ele pode pedir permissão para coisas na janela; quem responde é **você**, olhando a tela. Nunca responda "sim para tudo" a um agente que recebeu texto de terceiros.

## Lacunas conhecidas na base (2026-10-18, a tratar antes de ampliar para o notebook)
1. **API sem token** (**resolvido em 2026-10-18**: `JARVIS_AUTH_ENFORCE=true`, só aparelhos pareados; antes: acesso por aparelho pareado com token que vence às 04:00, ver [[Seguranca-Acesso]]): a proteção hoje é só a rede. O Jarvis escuta apenas em `127.0.0.1` e é exposto pela tailnet (`tailscale serve`, **sem Funnel**), então quem alcança é: PC, notebook, S24+ e tablet, mais qualquer programa rodando no PC. Qualquer um deles pode pedir **e** confirmar.
2. **Confirmação no mesmo canal do pedido** (**resolvido em 2026-10-18** para as ferramentas com `needs_unlock`: criar/apagar arquivo, resumir com Gemini, briefing para o Claude, abrir terminal, Gemini em janela; a conversa precisa estar destravada pela digital, senão o "confirmo" e o botão Aprovar são recusados e o app pede a digital; `JARVIS_PASSKEY_REQUIRED=false` relaxa; sem digital cadastrada não bloqueia). Antes: "confirmo" é uma mensagem como outra qualquer (ou `POST /approvals/.../approve`). Só aprovação com digital/passkey (Fase 3) separa os canais.
3. **Regras permanentes do `agy`**: o Antigravity tem arquivo próprio de permissões (`allow`/`deny`/`ask`). Falta (a) conferir se há regras `allow` antigas, (b) criar `deny` para `sudo`, `rm -rf`, `curl`/`wget`, escrita em `~/.ssh` e `.env`, como segunda camada **técnica** fora do prompt.
