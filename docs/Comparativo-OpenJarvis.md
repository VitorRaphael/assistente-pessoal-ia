# Comparativo: OpenJarvis (Stanford) × Projeto Jarvis (2026-10-20)

Relacionados: [[JARVIS-Index]], [[Roadmap-Upgrade]], [[Sobre-Mim-e-Integracoes]], [[Estrategia-IA-Tripla]].
Base: clone raso de `github.com/open-jarvis/OpenJarvis` (Apache 2.0, commit de 2026-10-20), lido só como texto (nada executado). Tamanhos por contagem de linhas `.py`.

## 1. O que é cada um
| | OpenJarvis | Nosso Jarvis |
|---|---|---|
| Natureza | Framework de pesquisa ("Intelligence Per Watt"): primitivas para agentes locais, avaliação por energia/latência/custo, laço de aprendizado | Assistente pessoal já integrado ao SEU hardware e rotina |
| Tamanho | ~200 mil linhas Python (+ Rust, frontend, app desktop), 657 arquivos de teste | ~8,7 mil linhas Python, 43 arquivos de teste, 780 testes |
| Foco | Generalidade: 8 agentes, 30+ canais (Telegram, Discord, WhatsApp...), 40+ conectores, treino (SFT/GRPO), evals (37 mil linhas) | Profundidade no seu caso: PC + notebook + tablet + celular, Wayland, RGB, modo sono, Sunshine |

Conclusão honesta: ele é **muito maior e mais genérico**, não necessariamente "melhor". Boa parte é infraestrutura de pesquisa (treino de modelos, mineração, medição de energia, benchmarks) que não nos serve. Mas tem peças de engenharia que valem copiar a ideia (nunca o código inteiro: dependências pesadas, outro modelo de segurança).

## 2. Onde NÓS estamos à frente (pelo que a lista de módulos dele mostra)
Não encontrei equivalente em `src/openjarvis/` para: digital (passkey) por aparelho + pareamento, controle de janelas/teclado no Wayland, orquestração PC↔notebook↔tablet, modo sono/Sexta Feira, RGB, painel de delegação Jarvis/Claude/Gemini com filtro de dados sensíveis antes de sair do PC, aprovação com o comando inteiro. Segurança de ação no dispositivo é o nosso ponto forte.

## 3. O que ele tem e nós não (ordem de valor para nós)
| # | Peça dele (arquivo) | O que faz | Nós hoje | Esforço | Decisão |
|---|---|---|---|---|---|
| 1 | `scheduler/` + `agents/proactive_agent.py` | Tarefas por cron/intervalo/uma vez ("me lembra às 15h"), agente proativo que age de madrugada e pede aprovação do resto | Só tarefas fixas (verificador de 6 h, 04:00 do token). Nenhum lembrete pedido por voz | Médio | **FAZER**: ferramenta `agendar_lembrete` + tabela de tarefas + push |
| 2 | `agents/morning_digest.py` | Briefing diário (agenda, e-mail, clima, notícias) falado | Temos `ver_agenda`, `data_e_hora`, sem briefing | Baixo (depois do 1) | **FAZER**: "bom dia" lê agenda + pendências + estado do PC |
| 3 | `memory/extractor.py` + `store.py` | Em segundo plano, o modelo local extrai fatos duráveis de cada conversa (dedupe, teto) | "Sobre mim" é manual; resumo da conversa só guarda o que cabe em 150 palavras | Baixo | **FAZER**, com cuidado: rodar só quando o Ollama está ocioso (vaga única), gravar em `Sobre Mim/sugestoes.md` para você aprovar |
| 4 | `agents/loop_guard.py` | Detecta chamada idêntica repetida (hash), ciclo A-B-A-B, estouro de contexto | Só `MAX_ITERATIONS` | Baixo | **FAZER** (poucas linhas, evita o modelo girar 100 s no CPU) |
| 5 | `sessions/compression.py` (`rule_based_precompression`) | Compressão de histórico SEM chamar LLM | Resumo usa o Ollama e compete com o pedido do usuário | Baixo | **FAZER** como 1º estágio; LLM só se ainda estourar |
| 6 | `security/injection_scanner.py`, `credential_stripper.py` | Lista de padrões de injeção de prompt e de chaves (sk-, AKIA, ghp_, xoxb-, Bearer) | Temos `classify`/`redact`; a lista dele é mais extensa | Baixo | **FAZER**: conferir e importar os padrões que faltam, com testes |
| 7 | `security/taint.py` | Rótulos de dado (PII, SECRET, USER_PRIVATE, EXTERNAL) e política de quais rótulos cada ferramenta aceita | `tainted` é booleano (leu arquivo/agenda -> sem ações) | Médio | **AVALIAR**: útil para handoff Gemini/Claude e agenda |
| 8 | `connectors/hybrid_search.py`, `embeddings.py`, `knowledge_*` | Busca BM25 + vetores sobre notas/e-mails com contexto de thread | Só `buscar_arquivos` por nome/texto | Médio-alto | **AVALIAR**: indexar o vault Obsidian e `docs/` (nomic-embed-text no Ollama; SQLite FTS5 sozinho já ajuda) |
| 9 | `traces/`, `telemetry/` | Registro de cada passo (inferência, ferramenta) com tempos por fase | `delegations` + `audit` (sem tempo por fase) | Baixo-médio | **FAZER** parte: tempo por fase no painel (já pedimos medir o modelo local) |
| 10 | `connectors/gmail.py`, `gcalendar.py`, `google_auth.py` | Um OAuth cobre Gmail/Agenda/Tarefas | Agenda por iCal (leitura); Gmail nada | Médio | **DEPENDE DE VOCÊ**: criar credencial Google (escopos só-leitura) |
| 11 | `mcp/client.py` | Consumir ferramentas MCP de terceiros | Nenhum | Médio | **AVALIAR** só o cliente. **NÃO FAZER o servidor MCP**: conflita com a regra "o Claude nunca delega ações pelo Jarvis" |
| 12 | `security/capabilities.py` | RBAC por agente (file:read, network:fetch...) | Camadas READ/ACTION/SENSITIVE + `needs_unlock` | Médio | **ADIAR**: nossas camadas cobrem; só faria sentido com vários agentes autônomos |
| 13 | `channels/whatsapp_baileys.py` | WhatsApp via protocolo não oficial (ponte Node, QR) | Nada | Médio | **CAUTELA**: não oficial, risco de banimento do seu número; só se aceitar o risco |
| 14 | `speech/` (faster-whisper, Kokoro, VAD por RMS com 1,5 s de silêncio) | STT/TTS plugáveis | Já temos STT/TTS; ajustamos o silêncio para 1,4 s | Baixo | Nada (já equivalente) |
| 15 | `skills/` (padrão agentskills.io) | Catálogo de skills importáveis | Skills são código nosso | Alto | **NÃO FAZER agora** |
| 16 | `learning/` (SFT/GRPO, roteador aprendido), `evals/`, `mining/`, `rust/`, `desktop/`, 30 canais | Pesquisa e escala | Roteamento aprendido consultivo já existe | Muito alto | **NÃO FAZER**: custo alto, retorno baixo para uso pessoal |

## 4. Plano em ondas
**Onda 1 (pequena, só código nosso; 1 sessão):** #4 loop guard, #5 pré-compressão sem LLM, #6 padrões de segurança, #9 tempos por fase.
**Onda 2 (valor diário):** #1 lembretes/agendador persistente + #2 briefing "bom dia" + #3 extração de fatos para aprovação.
**Onda 3 (decisões suas):** #10 Gmail (credencial Google), #8 busca nas suas notas, #7 rótulos de dado.
**Fora de escopo:** #11 servidor MCP, #12, #15, #16; #13 só com sua aceitação do risco.

## 5. Regras que valem para qualquer coisa copiada
- Copiar a ideia e reescrever pequeno e testado; nada de importar o pacote (dependências Rust/GPU/treino). Licença Apache 2.0 permite, com aviso de origem se copiarmos trecho.
- Tudo que sai do PC passa pelo filtro de dados; texto vindo de fora (agenda, e-mail, arquivo) nunca dispara ações no mesmo turno.
- Ollama tem 1 vaga: qualquer trabalho em segundo plano espera o modelo ocioso (como o resumo já faz).
