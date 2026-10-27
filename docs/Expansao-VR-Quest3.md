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
| 1 | Dual-network + janela flutuante | `app/static/pwa/` (manifest: `display_override`), seletor LAN↔Tailscale em `app/static/pwa/auth.js` | **Não existe APK no repo**: o app é PWA. Decidir: PWA no navegador do Quest (o blueprint proíbe o navegador interno) ou APK/TWA novo. O serviço já escuta em 0.0.0.0 e o CORS já aceita 192.168/16. |
| 2 | WorkspaceManager (`modo_tablet`/`modo_vr`) | `app/services/skills/workspace.py`, tool em `tools.py`, rota `POST /workspace/mode` | Reusa `desktop.py`, `scripts/dp1-virtual.sh`, `sunshine-guard.sh`. Tier SENSITIVE; mexe em tela, logo só com pedido do usuário. Cuidado: `lan-mouse` concorre com o Deskflow da Sexta Feira. |
| 3 | Visão estéreo 2 câmeras | `app/services/skills/spatial_vision.py` (+ deps `opencv-python`, `mediapipe`) | Sem sudo; CPU do Ryzen é disputada com o Ollama (medir antes). Imagens de câmera = dado sensível: só local, nada à nuvem (`dataguard`), URL/senha RTSP em `.env`. |
| 4 | `vr_sandbox.sh deploy/rollback` | `scripts/vr_sandbox.sh` | Só `adb` e pacotes; sem sudo. Deve listar o que instalou para o rollback ser exato. |

## Pontos de atenção
- Endpoint `loginctl unlock-sessions` remoto destrava a sessão: é risco de segurança; exigir digital (passkey) e auditoria, conforme [[Seguranca-Acesso]].
- Resolução 3840×1080@90 Hz na iGPU Vega pode competir com a inferência ([[Memoria-RAM]]).
- Wake-on-LAN e AutoLogin dependem de sudo/BIOS (regra 4 do `CLAUDE.md`).
- Hardware para o teste: Quest, câmeras e IPs ainda não confirmados.

## Próximo passo
Aprovar este plano de arquivos; depois começar pelo Módulo 1 (ou pelo 4, o mais isolado e seguro).
