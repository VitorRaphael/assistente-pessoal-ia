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

