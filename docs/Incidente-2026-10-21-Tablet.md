---
tags: [jarvis, incidente, tablet, amdgpu]
atualizado: 2026-10-21
---
# Incidente 2026-10-21 — congelamento, tablet sem imagem e conversa Jarvis×Claude

Relacionado: [[Runbook-Tablet-e-Sexta-Feira]], [[Memoria-RAM]], [[Especulacao-e-Modelos]], [[Diario-de-Sessoes]].
Fusos: journal e `audit.jsonl` em hora local (-03); `history.db` em UTC (+3 h); `~/.claude/projects/*.jsonl` em UTC.

## Linha do tempo (hora local)
| Hora | Evento | Fonte |
|---|---|---|
| ~11:50-11:59 | Jarvis age no notebook (minimizar, fechar aba, abrir terminal): PC ainda saudável | audit |
| ~12:00 | RAM a 96%, tela congelada >6 min; usuário reinicia pelo botão | relato; journal do boot anterior NÃO existe (começa 12:05:44) |
| 12:05:44 | Boot -6: `list_add/list_del corruption` no kernel, chamados pelo `gnome-shell` via `amdgpu_cs_ioctl -> ttm_bo_validate -> ttm_lru_walk_for_evict`. Centenas de milhares de linhas de WARNING (1,1 M linhas em 2 h; journal com 3,1 GB) | journal |
| 12:08-12:17 | Boot -5: `Failed to read EDID` / `No EDID found on connector: DP-1`; guardião: "DP-1 não apareceu em 3 min" | journal, sunshine-guard.log |
| 12:18-12:44 | Boot -4: Sunshine sem captura (tentativas 1-4...), `xdg-desktop-portal` estoura timeout, `xdg-desktop-portal-gtk: cannot open display`. Journal para de gravar às 12:44:11 | journal |
| 12:35 | Jarvis `reparar_tablet` falha ("processo do Sunshine não estava rodando") | audit |
| 12:36-12:41 | Jarvis tenta delegar ao Claude: `terminal_run` + `executar_comando claude "..."` | audit |
| 12:55 | Jarvis `energia reiniciar pc` (ok=True), mas o journal não mostra novo boot até 16:15 | audit |
| 12:57-13:26 | Jarvis abre terminal no PC, digita `claude`, "Iniciar Projeto Jarvis", Enter: várias ações `False`; 13:16 `reparar_tablet` falha de novo; `abrir_terminal` pede digital 4x | audit |
| 13:59 | "saindo da oficina" | audit |
| 16:12 | "cheguei na oficina": PC sem imagem/tablet. 4 boots seguidos (16:15, 16:19, 16:23, 16:26); o último pela **recuperação do GRUB** (`nomodeset dis_ucode_ldr`) | journal, /proc/cmdline |
| 16:26 | Boot 0: `amdgpu probe failed with error -22` (por causa do `nomodeset`); só existe `card0-Unknown-1` (simpledrm 1024x768); Sunshine: nenhum encoder | journal |
| 16:31 | Reparo do tablet falha: causa de software não existe | `data/diagnostico/tablet-20261021-162913.md` |

## Causas
1. **Raiz do tablet sem imagem hoje**: o PC estava no kernel em modo recuperação com `nomodeset`. Sem `amdgpu` não há DP-1, Vulkan nem VAAPI; o Sunshine não acha encoder e nenhum reparo em software resolve. Solução: reiniciar pela entrada normal do GRUB.
2. **Congelamento**: pressão de memória (RAM 96%) com `gemma4:e4b` usando todo o limite de GTT (7,17 GB) da iGPU, somada às telas extras. O kernel 7.0.0-38 exibe corrupção de listas no caminho TTM do `amdgpu` (eviction) chamada pelo `gnome-shell`. A evidência direta do congelamento se perdeu (journal do boot congelado ausente); o que é medido é a corrupção no boot seguinte (12:05:44). **Hipótese, não fato:** a GTT cheia + RAM baixa estressa o TTM e o bug do kernel faz o resto.
3. **Por que o Jarvis e o Claude não resolveram**:
   - O Jarvis rodou `cd ~/Projeto Jarvis && claude "..."` **sem aspas no caminho com espaço**, pelo `executar_comando`/`terminal_run`; e depois digitou `claude` sozinho no terminal. O Claude abriu em `~/Jarvis` (só tem `gemini-workspace`, vazio) e respondeu "o arquivo não existe", sem achar o diagnóstico (sessões `1fadc688` e `ed01e72d`, 12:39-12:41).
   - Essas sessões eram não interativas e restritas ao diretório de trabalho: buscas fora dele foram bloqueadas e pediam aprovação que ninguém podia dar.
   - Mesmo com o caminho certo, a causa era de boot/GRUB/kernel, fora do alcance do reparo de Sunshine. O diagnóstico mostrava `xrandr` vazio e "DP-1 não apareceu", mas o script só concluía "processo do Sunshine não estava rodando".
   - Às 13:25 o digitar_texto no terminal do PC foi negado/bloqueado ("pedido leu conteúdo de arquivo", guarda contra injeção) e depois deu `Timeout was reached (24)` (portal do teclado virtual sem sessão gráfica).
   - `energia reiniciar pc` às 12:55 retornou ok sem que o PC reiniciasse (não confirmado o porquê).

## Melhorias propostas (não implementadas; DEV decide)
- `tablet-reparo.sh`: checar **antes** se `amdgpu` está carregado e se há `card*-DP-1`; se `/proc/cmdline` tiver `nomodeset`, dizer "reinicie pela entrada normal do GRUB" em vez de reiniciar o Sunshine em loop (hoje o guardião gasta 58+ tentativas).
- Corrigir a montagem do comando do Claude (aspas no caminho com espaço) e usar `claude` interativo no diretório certo, ou `--add-dir`.
- Alerta de memória: avisar/descarregar o modelo quando RAM livre < ~2 GB; avaliar `gemma4:e2b` (plano B) enquanto o kernel 7.0.0-38 tiver o bug de TTM.
- Journal: limitar o spam (`RateLimit`/`SystemMaxUse`) para não perder o boot congelado.
- Conferir `energia reiniciar` (retorno ok sem boot).

## Adendo (16:41): reinício remoto bloqueado
`systemctl reboot`, `systemctl reboot -i`, `busctl ...Reboot` e `gnome-session-quit --reboot --force` falharam (inibidor `gnome-session` "user session inhibited", modo block; timeouts do D-Bus). Provável explicação do `energia reiniciar pc` das 12:55 ter retornado ok sem reiniciar. Sem sudo, só `sudo reboot` (ou o botão) resolve. Melhoria: `energia reiniciar` deve conferir `uptime` depois e relatar falha.

## Adendo (2026-10-22 05:40): boot normal travou no amdgpu, PC só subiu em recuperação
- 05:33 usuário reinicia pelo botão. Boot normal (05:34:19, cmdline padrão com `video=DP-1:1920x1200@60e`) trava na init do `amdgpu` logo após `snd_hda_intel ... bound ... amdgpu_dm_audio_component`; 05:35:23 `systemd-udevd: 0000:05:00.0 Worker ... taking a long time`; log termina. Reset forçado e escolha da entrada de recuperação (`recovery nomodeset dis_ucode_ldr`) às 05:36.
- GRUB está correto (`GRUB_DEFAULT=0`, menu oculto). Boot normal de 21/10 16:41 funcionou 12 h: travamento intermitente.
- Suspeitas (não confirmadas): `video=DP-1:...e` forçando conector sem EDID; bug TTM do kernel 7.0.0-38; reinício a quente. Teste 1: boot frio (tirar da tomada 30 s). Teste 2: editar a entrada no GRUB (`e`) sem `video=DP-1...`. Ver resultado no Diário.

## Adendo (2026-10-22 05:52): boot frio também falhou — culpado quase certo é `video=DP-1:1920x1200@60e`
Boots do dia (journal): -3 05:34 normal (travou no amdgpu), -2 05:36 recuperação (ok), **-1 05:46 normal após boot frio (travou)**, 0 05:49 recuperação (atual, `nomodeset`).
- Boot frio (-1), linha do tempo: 05:46:30 `amdgpu` inicializa e o kernel registra `[drm] forcing DP-1 connector on` (efeito do `video=DP-1:...e`). **05:46:33 → 05:47:57: 84 s parado** (udev "Worker ... taking a long time" às 05:47:28), terminando em `EDID err: 2, on connector: DP-1` / `Failed to read EDID`. Depois o amdgpu termina de subir, o `gnome-shell` do GDM sobe às 05:48:09-20 (card1 em modo atômico) e **o log acaba às 05:48:20**, na tela de login. Reset forçado pelo usuário.
- Sem WARNING de lista corrompida nem `ring timeout` nesses boots: não é o bug de TTM do 21/10 12:05, é o conector forçado sem EDID (hang no init + congelamento ao o GNOME abrir o conector).
- Descartado: reinício a quente (o boot frio falhou igual). Falta provar só o teste 2 abaixo.
- **Correção proposta (precisa de sudo, o Claude não tem):** tirar `video=DP-1:1920x1200@60e` de `GRUB_CMDLINE_LINUX_DEFAULT` em `/etc/default/grub:10` e rodar `sudo update-grub`. Teste sem gravar nada: no GRUB, tecle `e` na entrada normal, apague `video=DP-1:1920x1200@60e` e `Ctrl+X`. Se subir, gravar a mudança. Depois, se o Sunshine/tablet precisar de DP-1 virtual, usar EDID próprio (`drm.edid_firmware=DP-1:edid/...` com o arquivo em initramfs) em vez de forçar sem EDID, ou conferir o cabo/dummy plug do DP-1.
- Enquanto isso o PC fica em recuperação (`nomodeset`): sem DP-1, sem encoder, tablet sem imagem. O Jarvis (CPU/Ollama) funciona normal.

## Adendo (2026-10-25): `video=DP-1...e` removido do GRUB; EDID próprio para o tablet
- Usuário apagou `video=DP-1:1920x1200@60e` de `/etc/default/grub` e rodou `update-grub` (boot de teste já tinha subido sem ele, editado na tecla `e`).
- DP-1 agora aparece `disconnected` (não há monitor físico): o tablet precisa de monitor virtual. Gerado EDID 1920x1200@60 (CVT-RB, 154 MHz) em `data/edid/jarvis-tablet-1920x1200.bin` (gerador: `scripts/gen_edid_tablet.py`).
- `scripts/edid-tablet-instalar.sh` copia para `/lib/firmware/edid/jarvis-tablet.bin` e inclui no initramfs. **Este Ubuntu usa dracut** (não initramfs-tools): hooks de `/etc/initramfs-tools/hooks` são ignorados; a inclusão é por `/etc/dracut.conf.d/jarvis-edid.conf` (`install_items`) + `dracut -f`. Conferido com `lsinitrd`.
- Teste pendente (temporário, tecla `e` no GRUB): acrescentar `drm.edid_firmware=DP-1:edid/jarvis-tablet.bin video=DP-1:e`. Se subir e o tablet ganhar imagem, gravar em `GRUB_CMDLINE_LINUX_DEFAULT` + `update-grub`.

## Adendo (2026-10-25 06:30): teste `drm.edid_firmware` + `video=DP-1:e` no boot falhou; runtime por debugfs funcionou
- Boot de teste (06:01): sem erro de EDID nem de kernel, GDM subiu em 9 s, mas **o monitor HDMI-A-1 ficou preto e o tablet sem imagem**; reset forçado. Hipótese (não provada): DP-1 forçado "on" desde o boot faz o GDM montar duas telas e apaga o HDMI.
- Alternativa que **funcionou** (boot limpo, sem parâmetros): `edid_override` + `force=on` + `trigger_hotplug` em `/sys/kernel/debug/dri/1/DP-1/` => DP-1 `connected` 1920x1200 ao lado do HDMI-1, monitor intacto. Desfazer: `force=off`, `edid_override=reset`, hotplug.
- Automação: `scripts/dp1-virtual.sh` (espera sessão de usuário, não-GDM) + `jarvis-dp1.service` + `dp1-virtual-instalar.sh` (sudo). O caminho GRUB/dracut do EDID fica sem uso.

## Adendo (2026-10-25 06:20): tablet recuperado (DP-1 virtual + novo token do portal)
- Com o DP-1 virtual ligado pelo `jarvis-dp1`, o Sunshine via os dois monitores mas o portal respondia `RemoteDesktop Start: no streams in response` (503 no Moonlight), sem janela de permissão: o `portal_token` de 13/10 era de outro layout.
- Correção: guardião parado, `portal_token` movido para `portal_token.antigo` (cópia `portal_token.20261025.bak`), Sunshine reiniciado. O GNOME abriu o pedido de compartilhamento no monitor principal (HDMI-1); o usuário aceitou; encoders `h264_vulkan`/`hevc_vulkan` achados. Guardião religado.
- Lição: com o tablet fora de ordem, o monitor principal agora é o HDMI-1, então o pedido do portal aparece onde o usuário vê. Se o 503 voltar com "no streams", trocar o token assim.

## Adendo (2026-10-25 06:35): setup só com o tablet (sem o monitor Acer)
- Pedido do usuário: tirar o Acer do setup; o tablet é a tela principal e fica à esquerda do notebook. `gdctl set --persistent` com só `DP-1` (1920x1200, principal, 0,0): HDMI-1 desligado no GNOME; Sunshine segue transmitindo.
- Deskflow já estava certo: `data/sexta_feira.json` = `pc, notebook, phone` (o "pc" é a área de trabalho mostrada no tablet; fica à esquerda do notebook).
- `scripts/dp1-virtual.sh` agora reaplica esse layout depois de ligar o DP-1 (reinstalar com `dp1-virtual-instalar.sh`). Para voltar o Acer: `gdctl set --persistent` com HDMI-1 `--primary` e DP-1 `--right-of`.
- Áudio do Sunshine: `audio_sink = sink-sunshine-stereo` no `sunshine.conf` (backup `.20261025.bak`); aguardando teste do usuário.

## Adendo (2026-10-25 06:45): Acer como reserva do tablet
- Regra do usuário: o Acer fica fora do setup; só entra no lugar do tablet se o tablet falhar.
- `scripts/sunshine-guard.sh`: após 4 falhas seguidas de captura, `acer_on` (HDMI-1 principal em 0,0, DP-1 à direita se existir; flag `~/.cache/acer-fallback`); com a captura saudável por 3 checagens (~90 s) e DP-1 presente, `acer_off` volta a só-tablet. Limite: detecta falha de captura/Sunshine, não falha do Wi-Fi/app do tablet.
- Se o DP-1 virtual nem subir (`jarvis-dp1` falha antes do gdctl), o Acer simplesmente continua ligado.

## Adendo (2026-10-25 06:55): áudio resolvido e serviço dp1 final instalado
- Áudio do Moonlight confirmado pelo usuário com `audio_sink = sink-sunshine-stereo` no `sunshine.conf` (causa: o Sunshine não resolvia o monitor do sink padrão, `pa_simple_new() failed`).
- `dp1-virtual-instalar.sh` rodado com a versão que reaplica o layout só-tablet. Teste de boot frio ainda pendente.

## Adendo (2026-10-25 06:45): blindagem do setup do tablet
- `dp1-virtual.sh` reescrito: só tira o Acer do layout depois de (1) DP-1 `connected` (4 tentativas de hotplug) e (2) o GNOME listar o DP-1; qualquer falha desfaz o force e deixa o Acer ligado; valida EDID (128 bytes), monta debugfs se faltar, acha o `DP-1` por glob (índice do card pode mudar), espera sessão de usuário real (não GDM), logs no journal (`journalctl -t jarvis-dp1`). Serviço com `Restart=on-failure`, `TimeoutStartSec=900`, limite de 5 tentativas/h.
- `sunshine-guard.sh`: reserva do Acer só liga se o HDMI-1 existe, usa o estado real do `xrandr` (não só a flag), `timeout` no gdctl, e só volta a só-tablet após 5 min de permanência (sem vai-e-volta).
- Novos: `scripts/tablet-backup.sh` (guarda `sunshine.conf`, `portal_token`, `monitors.xml`, EDID, serviço em `~/.local/share/jarvis-backup-tablet/`, 8 últimas, fora do git) e `scripts/tablet-verificar.sh` (14 checagens, só leitura). `tests/test_scripts_tablet.py` (sintaxe + regra de ouro).
- Reinstalar com `dp1-virtual-instalar.sh` (ele roda backup e verificação no fim).

## Adendo (2026-10-25 07:10): boot "frio" falhou porque o Sunshine nunca subiu (autostart inválido)
- Leitura errada minha antes: o boot de 06:45 não foi bom. `jarvis-dp1` tirou o Acer (layout só-tablet), mas **nada transmitia ao tablet**: tela preta nos dois; "conserta o tablet" falhou e o usuário foi ao recovery (`nomodeset`, onde DP-1/encoder não existem e o reparo falha por definição).
- Causa: `~/.config/autostart/dev.lizardbyte.app.Sunshine.desktop` e `jarvis-boot-check.desktop` tinham `Exec=.../Projeto\ Jarvis/...`; o parser do systemd rejeita (`Undefined escape sequence \ `, "Failed to parse file ... ignoring it") e o GNOME também. Sunshine-guard e boot-check não rodaram em nenhum boot recente.
- Correção (arquivos do usuário, sem sudo): `Exec="/home/usuario/Projeto Jarvis/scripts/..."` entre aspas; backup em `~/.local/share/jarvis-backup-tablet/`. O gerador `systemd-xdg-autostart-generator` agora cria os dois serviços sem erro.
- Lição: o antigo "boot frio travou" de 22/10 ainda pode ter outra causa; este caso específico não foi travamento de GPU. Teste pendente: reiniciar em modo normal e conferir `journalctl -b | grep autostart` sem erro e Sunshine ativo.
- Risco a considerar: com o Acer fora do layout, se o Sunshine falhar o usuário fica sem tela; o guardião só cobre falha de captura com o Sunshine rodando.

## Adendo (2026-10-25 07:30): layout final Acer | tablet (principal) | notebook
- Pedido do usuário: Acer volta como tela secundária à ESQUERDA do tablet (Acer -> tablet principal -> notebook via Deskflow). Substitui o "setup só com o tablet".
- `dp1-virtual.sh`: aplica `gdctl set --persistent` com HDMI-1 em 0,0 e DP-1 `--primary --right-of HDMI-1`; sem HDMI-1, só o tablet. `sunshine-guard.sh`: `acer_off` virou no-op (o Acer nunca sai); `acer_on` religa no layout novo se ele cair. Reinstalar o serviço: `scripts/dp1-virtual-instalar.sh` (sudo).
