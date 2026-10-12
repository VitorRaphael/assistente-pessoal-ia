# [[Registo-Ferramentas]]

O sistema de *Tool Calling* que permite ao JARVIS interagir com o sistema operativo e o hardware.

## Ferramentas Disponíveis
* `set_ram_color`: Altera a cor das memórias RAM.
* `set_ram_mode`: Define o modo de iluminação (ex: *Spectrum Cycle*, *Static*).
* `turn_off_ram_lights`: Desliga a iluminação.
* `get_ram_status`: Retorna o estado atual dos dispositivos DRAM.
* `open_application(name)`: abre um app da **allowlist** (`navegador`, `arquivos`, `editor de texto`, `calculadora`, com apelidos). Código: `app/services/skills/system.py` (`APPS`/`ALIASES`).
* `open_url(url)`: abre um site no navegador padrão via `xdg-open`; só `http`/`https` (sem esquema vira `https://`). `file:`, `javascript:`, `data:` são recusados. Gemini e Claude são só URLs conhecidas na descrição da tool.
* `media_control(action)`: `play|pause|toggle|next|previous|stop` no player MPRIS ativo (prefere o que está tocando, depois Spotify).
* `media_now_playing()`: título, artista, álbum, player e estado da faixa atual.
* `search_music(query)`: abre a busca do Spotify no navegador (`open.spotify.com/search/...`); **não dá play sozinho**.

Mídia (`app/services/skills/media.py`): fala MPRIS pelo `gdbus` do sistema (sem dependências nem conta). Sem Premium não há Web API de reprodução, então o JARVIS controla o que já está aberto e só *abre a busca* para músicas novas.

Segurança das tools de sistema: o LLM nunca passa comandos; `Popen` com lista de argumentos (sem shell), `start_new_session=True`, saída descartada. Para liberar um app novo, adicione-o a `APPS`.

Relacionado com: [[JARVIS-Index]], [[Controlo-Hardware-OpenRGB]]

## Atualização 2026-10-11

Hoje são 13 tools: RGB da RAM (4), `open_application`, `open_url`, mídia (`media_control`, `media_now_playing`, `search_music`) e Sexta Feira (`sexta_feira_on/off/configure/status`, ver [[Sexta-Feira]]). Lista e detalhes em [[contexto]].


## Atualização Jarvis 1.0 (2026-10-11): 19 ferramentas, com níveis de permissão

Cada ferramenta tem um **nível** (`app/core/security.py`): `read` (só consulta), `action` (muda algo reversível; registrado) e `sensitive` (pede "confirmo"; nenhuma ferramenta atual usa, o mecanismo está pronto para arquivos/comandos). Toda execução vai para `data/audit.jsonl`.

| Ferramenta | Nível | O que faz |
|---|---|---|
| `set_ram_color`, `set_ram_mode`, `turn_off_ram_lights` | action | luzes da RAM |
| `get_ram_status` | read | estado das luzes |
| `open_application`, `open_url` | action | apps da allowlist; URL http(s) |
| `abrir_site(site, destino)` | action | atalhos: `youtube`, `youtube-renato-cariani`, `spotify`, `gmail-1`, `gmail-2`, `whatsapp`, `linkedin`, `github`, `gemini`, `claude`; destino `pc` (padrão) ou `notebook`. Extras do usuário em `data/sites.json` (só PC) |
| `media_control`, `search_music` | action | música |
| `media_now_playing` | read | faixa atual |
| `sexta_feira_on/off/configure` | action | protocolo [[Sexta-Feira]] (agora também mantém as telas ligadas) |
| `sexta_feira_status` | read | estado da Sexta Feira |
| `status_sistema(alvo)` | read | carga, memória, disco, temperatura, bateria do PC/notebook + saúde do Jarvis (serviços, Ollama) com avisos |
| `ver_auditoria(quantidade)` | read | últimas ações executadas |
| `desligar_telas` | action | apaga as telas do PC e do notebook |
| `listar_comandos` | read | catálogo gerado do próprio registro |

**Roteador de intenções** (`app/services/router.py`): os pedidos básicos (cor da RAM, Sexta Feira, abrir site, mídia, status, telas, comandos) são resolvidos por regras em português *sem LLM*: ~1 s em vez de ~4 s, e sem chute de cor (`app/services/colors.py`). Na dúvida devolve `None` e o LLM assume. Detalhes e motivos em [[Jarvis-1.0-Estudo]].

### Modo sono (2026-10-11)
| Ferramenta | Nível | O que faz |
|---|---|---|
| `modo_dormir_on` | action | apaga telas (PC e notebook) e luz da RAM; pedido entre 20:00 e 05:00 liga o modo noite (telas apagam sozinhas em 30 s) até 05:00 |
| `modo_dormir_off` | action | encerra o modo e devolve luzes/telas |
| `modo_dormir_status` | read | estado, até quando |

Comandos: "dormir", "soneca", "iniciar soneca", "iniciar modo sono", "iniciar hora de dormir", "vou dormir"; "acordar", "sair do modo sono". Nunca entra sozinho. Código: `app/services/skills/sleep.py`; script: `screen night on|off`.

## Arquivos (Fase 4, 2026-10-12) — tier READ
- `listar_arquivos(dispositivo, caminho)`, `ler_arquivo(dispositivo, caminho)`, `buscar_arquivos(termo, dispositivo, caminho)`.
- Implementação: `app/services/skills/files.py` → ações `files list|read|search` do `scripts/sexta-feira` (PC direto; notebook por SSH com comando forçado). Argumentos em base64url.
- Limites aplicados NO APARELHO (defesa em profundidade): só dentro de `$HOME` (`realpath`, então `..` e links não escapam); recusa `.ssh`, `.gnupg`, `.claude`, perfis de navegador, chaveiros, `.env`, `*.pem/*.key/*.kdbx`, nomes com token/secret/senha/password/credential; só texto (binário recusado); leitura até 64 KB; listagem até 200 itens; busca só por nome, até 50 resultados, 10 s.
- Conteúdo lido vem com aviso de "dado, não instrução" (anti prompt injection).
