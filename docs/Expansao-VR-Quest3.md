---
tags: [jarvis, expansao, experimental, vr, quest3]
status: temporario-teste
fonte: ~/Downloads/Blueprint Arquitetural VR Linux e IA Local.pdf
---

# Expansão experimental: Meta Quest 3 como terminal espacial

> **Temporária e só para teste.** Por decisão do usuário (2026-10-27) ela NÃO entra em `contexto.md` nem em `CLAUDE.md`; vive só aqui e como ramo no grafo do [[JARVIS-Index]]. Se virar definitiva, migrar para o `contexto.md` nesse momento.

## Ideia
O Quest 3 vira *thin client*: janelas do PC (Moonlight), do notebook (Artemis) e do app da IA lado a lado, mais 2 câmeras de segurança RTSP dando consciência espacial ao Jarvis. Base já operacional: Tailscale, monitores virtuais GNOME ([[Incidente-2026-10-21-Tablet]]), Sunshine/Moonlight, [[Sexta-Feira]].

## Regras do teste "Zero-Trace" (Quest emprestado, rede LAN 5 GHz)
1. Sem perfil secundário; usar o perfil do dono (APKs ficam em "Fontes desconhecidas").
2. Sem gravador do VR (sobe para o app Meta Horizon); gravar pelo OBS no PC.
3. Guardian: só criar Limite Estacionário; nunca "Limpar histórico de limites".
4. Anotar o IPD antes; não abrir o navegador do VR.
5. Rollback: restaurar IPD, esquecer teclado/Wi-Fi, `adb uninstall`, logout no app, revogar o certificado mTLS no painel do Sunshine (`https://localhost:47990`).
Firewall em LAN: Sunshine TCP 47984/47989/48010 e UDP 47998–48000 + porta da API, só da sub-rede local.

## Módulos (ordem do blueprint) e onde caem no repo
| # | Módulo | Arquivos propostos | Observação |
|---|---|---|---|
| 1 | Dual-network + janela flutuante (**decisão 2026-10-27: sem app**, ver abaixo) | `app/static/pwa/` (manifest: `display_override`), seletor LAN↔Tailscale em `app/static/pwa/auth.js` | **Não existe APK no repo**: o app é PWA. Decidir: PWA no navegador do Quest (o blueprint proíbe o navegador interno) ou APK/TWA novo. O serviço já escuta em 0.0.0.0 e o CORS já aceita 192.168/16. |
| 2 | WorkspaceManager (`tablet`/`vr`) | `app/services/skills/workspace.py`, tools `workspace_modo`/`workspace_status` em `tools.py`, rota `GET /workspace`, `tests/test_workspace.py` | **FEITO (2026-10-27)**, ver abaixo. Plano original: Reusa `desktop.py`, `scripts/dp1-virtual.sh`, `sunshine-guard.sh`. Tier SENSITIVE; mexe em tela, logo só com pedido do usuário. Cuidado: `lan-mouse` concorre com o Deskflow da Sexta Feira. |
| 3 | Visão estéreo 2 câmeras | `app/services/skills/spatial_vision.py` (+ deps `opencv-python`, `mediapipe`) | Sem sudo; CPU do Ryzen é disputada com o Ollama (medir antes). Imagens de câmera = dado sensível: só local, nada à nuvem (`dataguard`), URL/senha RTSP em `.env`. |
| 4 | `vr_sandbox.sh deploy/rollback` | `scripts/vr_sandbox.sh`, `tests/test_vr_sandbox.py` | **FEITO (2026-10-27)**, ver abaixo. |

## Módulo 4 — `scripts/vr_sandbox.sh` (feito, só testado com `adb` falso)
- `deploy`: exige exatamente 1 aparelho autorizado, tira a foto dos apps de terceiros, instala cada `.apk` de `data/vr_sandbox/apks/` **sem `-r`** (nunca sobrescreve app do dono) e grava só o que apareceu a mais em `data/vr_sandbox/instalados.txt`.
- `rollback`: desinstala só o que está nesse registro, confere que a lista de apps ficou idêntica à de antes e imprime o checklist de devolução (IPD, Wi-Fi/Bluetooth, logout, revogar mTLS do Sunshine). Sem registro, não remove nada.
- `status` e `checklist` completam. Sem sudo. 5 testes (`tests/test_vr_sandbox.py`).
- **Pendente do usuário:** colocar os APKs (Moonlight, Artemis, app da IA) em `data/vr_sandbox/apks/`. Nunca rodado com um Quest real; o logout do app da IA, o IPD e o Sunshine continuam manuais (checklist).

## Módulo 1 — decisão: nenhum app no Quest (feito)
- Uso do VR será **só na LAN**, na mesma rede do PC e do notebook. Escolhido o caminho mais simples: o Quest roda apenas **Moonlight** (PC) e **Artemis** (notebook); o Jarvis é visto como janela dentro do stream do PC (`/tablet`, `/ui`). Sem APK próprio, sem PWA no navegador do VR (regra 4 do Zero-Trace), sem mudança no backend. Voltar à ideia do APK só se o teste mostrar falta de uma janela flutuante própria (limite: passkey/WebAuthn provavelmente não roda em WebView no Quest).
- `scripts/vr_rede_verificar.sh [IP_LAN_notebook]` (só leitura, sem sudo): confere IP de LAN, as 6 portas do Sunshine ouvindo, resposta do Sunshine pelo IP da LAN (PC e notebook) e avisa do `ufw` (não dá para ler sem sudo; imprime o comando pronto com a sub-rede certa).
- Medido hoje: Sunshine do PC OK nas 6 portas e respondendo em `192.168.50.8`. **A API do Jarvis escuta só em 127.0.0.1:8000** (o contexto antigo dizia 0.0.0.0; hoje o acesso é por Tailscale Serve): irrelevante para esta opção, relevante se um dia houver app no Quest. O painel do Sunshine (47990) está aberto na LAN. Pendente: IP de LAN do notebook, regra do `ufw` (sudo do usuário, só se o Moonlight não achar o PC).

## Módulo 2 — `workspace.py` (feito, testado com `gdctl`/`gsettings`/`loginctl` falsos; 843 testes passando)
- `workspace_modo(perfil=tablet|vr)` (SENSITIVE, exige digital, **sem aprovação automática**) e `workspace_status` (leitura; também `GET /workspace`). Config: `workspace_vr_mode` (2560x1440), `workspace_vr_scale` (1.25), `workspace_tablet_mode`.
- `vr`: troca só o modo/escala do DP-1 **preservando o layout** (Acer fica onde está; recusa se o DP-1 não for o mais à direita ou se houver espelhamento), destrava a sessão só se estiver bloqueada (`loginctl unlock-sessions`), guarda o `idle-delay` e põe 0. `tablet` desfaz e restaura o `idle-delay`. Resolução **sem `--persistent`**: reboot volta ao tablet. Avisa se o Sunshine não roda; mostra se Deskflow/lan-mouse rodam.
- **Descoberta importante:** o EDID virtual do DP-1 só oferece até **1920x1200** (27 modos). `2560x1440`/`3840x1080` NÃO existem hoje: o perfil `vr` recusa com mensagem clara e **não muda nada**. Para funcionar, gerar um EDID novo com esses modos (`scripts/gen_edid_tablet.py` + `edid-tablet-instalar.sh`, exige sudo do usuário e cuidado com o histórico do boot, ver [[Incidente-2026-10-21-Tablet]]). Alternativa sem sudo: usar no VR um modo que já existe (ex.: 1920x1080).
- Desvios do blueprint: não há `POST /workspace/mode` (trocar de perfil passa pela ferramenta, com confirmação e digital, por mexer em tela e destravar sessão); Wake-on-LAN não implementado (depende de BIOS/sudo); o Jarvis em execução ainda tem o código antigo até um `scripts/reiniciar_jarvis.sh`.

## Decisões de 2026-10-27 (EDID e notebook)
- **Resolução do VR = 1920x1080** (modo que o DP-1 já oferece; sem sudo, sem mexer no EDID): `.env` com `JARVIS_WORKSPACE_VR_MODE=1920x1080` e `JARVIS_WORKSPACE_VR_SCALE=1.0` (vale após reiniciar o Jarvis). EDID maior (2560x1440) só se a nitidez não agradar; é arriscado (ver [[Incidente-2026-10-21-Tablet]]).
- **Notebook** (LAN `192.168.50.233`, descoberto pelo `tailscale status`): **sem Sunshine** (nenhum processo, porta 47989 fechada); `ufw` ativo. Para o Artemis funcionar é preciso instalar/rodar o Sunshine no notebook e liberar as portas no `ufw` de lá (sudo do usuário). Rodar depois `scripts/vr_rede_verificar.sh 192.168.50.233`.

- **Notebook atualizado (2026-10-27, mesmo dia):** Sunshine (Flatpak) instalado e rodando, regras do `ufw` criadas, encoders VAAPI (H.264/HEVC/AV1) da Intel detectados, e `vr_rede_verificar.sh 192.168.50.233` dá OK. Falta o usuário criar usuário/senha no painel `https://localhost:47990` do notebook e parear Moonlight/Artemis no Quest (aba PIN). Obs.: no notebook o Sunshine foi iniciado à mão (`flatpak run`), sem autostart; a captura usa o portal do Wayland.
- Bug corrigido no verificador: dentro de `chk`, `$1` era o rótulo, então o teste do notebook sempre falhava.

## Plano C — cliente web no navegador do Quest (pesquisado em 2026-10-27, ainda NÃO instalado)
Motivo: Quest emprestado, o dono pode não aceitar o modo desenvolvedor (precisa de conta registrada na Meta). O Horizon OS não tem instalador de APK, então sem `adb` não há Moonlight/Artemis; o que sobra é o navegador do VR em **janela privada**.
- **Candidato principal: Moonlight Web** (`github.com/MrCreativ3001/moonlight-web-stream`, GPL-3.0, v3.0.1 de 26/10/2026, ~730 estrelas): servidor em Rust que recebe o tráfego do **Sunshine** (o que já temos) e entrega ao navegador por **WebRTC**. Instalação: binário da release ou Docker; roda em `:8080`; o 1º usuário criado vira admin; adiciona o host (`localhost`) e pareia com PIN no Sunshine. Aceita vários hosts (PC e notebook).
- **HTTPS importa:** sem contexto seguro o navegador cai num decodificador de vídeo antigo, **com mais latência**, e perde teclado completo/gamepad. Solução: certificado autoassinado (`generate_certificate.py`, o navegador do VR vai avisar; aceitar). Tailscale não entra (o headset emprestado não deve ter Tailscale).
- Rede: liberar no `ufw` do PC a porta do servidor web e a faixa UDP do WebRTC (`webrtc.port_range`, ex. 40000-40010), só para a sub-rede (**sudo do usuário**).
- Outro candidato, descartado por ora: **Selkies** (WebRTC), suporte a Wayland ainda "planejado"; o PC usa GNOME/Wayland. `linckosz/moonlight-web` (motor próprio) fica como reserva.
- Teste previsto: tudo no PC e no celular com navegador normal antes do dia do Quest; no dia o Quest só abre a URL em janela privada. Latência e nitidez serão piores que o Moonlight nativo (medir).
- Incógnitas: o navegador do Quest suporta WebCodecs/WebRTC o bastante? Várias janelas lado a lado (PC e notebook)? Teclado Bluetooth e captura do mouse funcionam? Só o teste responde.

- **Baixado (2026-10-27, com aval do usuário):** release v3.0.1 `moonlight-web-x86_64-unknown-linux-gnu.tar.gz` (10 618 941 bytes, igual ao tamanho publicado; sha256 `a46acb1f…99f1a`) em `data/vr_web/moonlight-web/` (fora do git), extraído em `package/` (`web-server` ELF x86-64 de 26 MB + `static/`). **Ainda NÃO executado.** Próximo: gerar certificado autoassinado, rodar só em localhost e medir; depois LAN/`ufw`.

- **Teste local (2026-10-27, PC, `127.0.0.1:8080`, sem LAN):** Moonlight Web rodando; pareado com o Sunshine do PC (a 1ª tentativa deu 409 "pairing session already exists": sessão pendente por cartões duplicados; resolveu removendo o duplicado e esperando). **A transmissão do Desktop apareceu no navegador** (cursor e relógio atualizando; imagem em "túnel" por espelhamento). No **Firefox 158** a imagem apareceu sozinha, na mesma aba, alguns segundos depois da mensagem de ICE (o usuário não trocou nenhuma configuração nem testou outro navegador); a espera inicial era só a conexão. **Correção:** uma versão anterior desta nota tratava isso como falha de codec de vídeo; estava errado. O log tem ~44 000 erros `Failed to send RTP: unsupported codec type by this transceiver` MESMO com o vídeo funcionando: a faixa afetada é desconhecida, hipótese = **áudio** (decodificador incompatível), só confirmável ouvindo. O Sunshine usa `h264_vulkan` no PC (tela DP-1, a do tablet). **Resultado informado pelo usuário (2ª abertura, ~11:39):** o mouse mexe a stream **na hora, sem atraso perceptível** (localhost, mesmo PC, sem rede real no meio: só vale como piso). A conexão leva ~7–10 s para a imagem aparecer: o servidor espera STUN do Google (`stun.l.google.com`) estourar o tempo; para LAN, desligar com `--disable-default-webrtc-ice-servers` (também evita enviar o IP público) — ainda não aplicado. **Pendente:** som, teclado, nitidez; repetir pelo celular na LAN (Chromium) com HTTPS autoassinado e o `ufw`.
- Atenção operacional: uma notificação "Claude: open Jarvis-Machine in Moonlight Web, click Desktop…" apareceu no teste e não veio desta sessão (provavelmente outra sessão do Claude). Registrar para o usuário conferir.

- **`scripts/vr_web.sh start|stop|status`** (escrito, NÃO executado ainda): sobe o Moonlight Web em `https://<IP da LAN>:8443` com certificado autoassinado de 7 dias (openssl), STUN do Google desligado, WebRTC em UDP 40000-40010 e IP de LAN anunciado; imprime o comando do `ufw` (sudo do usuário, só a sub-rede). Para o dia do Quest: janela privada, usuário temporário no Moonlight Web (trocar/apagar depois), esquecer o Wi-Fi ao devolver; `vr_sandbox.sh` e APKs não são necessários neste plano.

- **2026-10-27 11:49 — via LAN (`https://192.168.50.8:8443`, HTTPS autoassinado, STUN do Google desligado):** o `vr_web.sh start` subiu (1ª tentativa falhou por a flag do STUN exigir `true`/`false`; corrigido); PC e notebook aparecem pareados (ícone "!" do PC sumiu com **Reload**); **o Desktop do notebook foi transmitido** ao navegador do PC (tela dele, com o painel do Sunshine à mostra). Ainda não medido: som, atraso do notebook, teclado, PC via 8443, celular. No notebook apareceu o ícone de microfone na barra superior durante a transmissão (a investigar se é só o Sunshine).

- **2026-10-27 12:0x — preparo final:** criado o usuário temporário `vrteste` no Moonlight Web (a tela de admin travou ao trocar o perfil, então, com autorização do usuário, o `role_id` foi trocado para `User` direto no `data.json`; backup em `data.json.bak-antes-vrteste`, fora do git). `JarvisVR` segue admin. O servidor travou no desligamento normal e precisou de `kill -KILL`. Sem som e sem teste de celular (decisão do usuário: ir direto ao Quest). **Ao devolver o Quest:** apagar `vrteste` e, se usado, tirar o Global dos hosts.

## Roteiro do teste no Quest (plano C), na ordem
**Antes (no PC/notebook, uma vez):**
1. Notebook: Sunshine rodando (`flatpak run dev.lizardbyte.app.Sunshine`) e `vr_rede_verificar.sh 192.168.50.233` em OK.
2. PC: `scripts/vr_web.sh start` (o usuário roda; o classificador do Claude bloqueou a execução pela sessão por expor serviço na LAN) e o `ufw` com o comando que ele imprime (sudo).
3. Em `https://192.168.50.8:8443`, criar um usuário **temporário** (senha só para o teste), adicionar o PC (`localhost`) e o notebook (`192.168.50.233`) e parear o notebook pelo PIN no painel do Sunshine dele (`https://localhost:47990` no notebook).
4. Teste no celular (mesma Wi-Fi, Chrome): imagem, **som**, toque e atraso.
**No dia (Quest do amigo, mesma Wi-Fi 5 GHz):**
5. Navegador do VR em **janela privada**; abrir `https://192.168.50.8:8443`; aceitar o aviso do certificado; entrar com o usuário temporário; não salvar senha; não baixar nada.
6. Testar: imagem, atraso, teclado/mouse Bluetooth, duas janelas (PC e notebook), som.
**Ao devolver:** fechar a janela privada; Wi-Fi: Esquecer; Bluetooth: Esquecer; IPD no valor original; `scripts/vr_web.sh stop`; apagar/trocar a senha do usuário temporário no Moonlight Web; `ufw delete` das regras 8443 e 40000:40010.

## Pontos de atenção
- Endpoint `loginctl unlock-sessions` remoto destrava a sessão: é risco de segurança; exigir digital (passkey) e auditoria, conforme [[Seguranca-Acesso]].
- Resolução 3840×1080@90 Hz na iGPU Vega pode competir com a inferência ([[Memoria-RAM]]).
- Wake-on-LAN e AutoLogin dependem de sudo/BIOS (regra 4 do `CLAUDE.md`).
- Hardware para o teste: Quest, câmeras e IPs ainda não confirmados.

## Próximo passo
Decidir o EDID maior (Módulo 2) e PWA x APK (Módulo 1); depois Módulo 3 (visão).
