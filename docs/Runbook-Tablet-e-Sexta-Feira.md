---
tags: [jarvis, runbook, tablet, sexta-feira]
atualizado: 2026-10-13
---
# Runbook — falhas conhecidas do tablet e da Sexta Feira

Soluções consolidadas em 2026-10-13. Relacionado: [[Sexta-Feira]], [[contexto]].

## 1. Tablet sem imagem (Sunshine/Moonlight caiu)
**Sintoma:** o Moonlight não mostra a 2ª tela; no log do Sunshine: `[portalgrab] RemoteDesktop CreateSession failed with response code: 2`; no journal: `Session creation inhibited`.
**Causa (confirmada e reproduzida em 2026-10-14):** com o **protetor de tela do GNOME ativo** (`org.gnome.ScreenSaver.GetActive = true`, mesmo sem senha: `lock-enabled=false`, `LockedHint=no`), o GNOME recusa criar a sessão de captura (`Session creation inhibited`). Ao desativar o protetor (`SetActive false`) a captura volta. Reiniciar o Sunshine ou reaplicar as telas com o protetor ativo NÃO adianta; o hotplug do HDMI só ajudou porque tirou o protetor. **Origem do protetor (confirmada por horário):** o valor "normal" da tela é `idle-delay=300` (`~/.cache/sexta-feira/screen-previous`); quando a Sexta Feira é **desativada** ele volta e a tela apaga em 5 min. 13/10: desativada 19:18:04 → screencast caiu 19:22:01 → falhas desde 19:27. 14/10: desativada 19:49:57, PC ocioso a noite toda, falha às 05:48 quando o tablet voltou. **Prevenção:** o `sunshine-guard.sh` desativa o protetor sozinho antes de reiniciar o Sunshine (validado: protetor ativo + Sunshine parado → captura de volta em ~12 s, sem reparo manual).
**Solução, sem monitor/teclado/mouse no PC:**
1. **Automática:** `scripts/sunshine-guard.sh` (autostart) tenta de novo com espera crescente (10→120 s) até a captura voltar; `scripts/boot-check.sh` confere no boot que o Sunshine está **vivo** e **relança o guardião** se ele não existir.
2. **Pelo Jarvis (celular/notebook/painel):** dizer **"conserta o tablet"** (também "arruma a segunda tela", "reinicia o sunshine", "o tablet caiu", "tablet sem imagem"). Roda `scripts/tablet-reparo.sh`: só age se estiver quebrado (se a causa for o bloqueio do GNOME, antes **desativa o protetor de tela do GNOME** (`SetActive false`) e, se não bastar, reaplica o DP-1 via `gdctl`; depois reinicia guardião + Sunshine, espera até 2 min), nunca apaga o token do portal nem mexe no layout das telas.
**Validado com o Sunshine realmente parado (2026-10-13):** "conserta o tablet" → reparado em 7,7 s (guardião e Sunshine mortos) e 27,9 s (Sunshine parado) com o Moonlight pronto para reconectar. A falha por bloqueio do GNOME (`Session creation inhibited`) não pôde ser reproduzida de propósito; nesse caso o script espera até 2 min e, se não voltar, responde "falhou" com o comando do Claude (coberto só por teste unitário).
3. **Diagnóstico para o Claude do PC:** o script grava `data/diagnostico/tablet-<data>.md` (telas, processos, sessão, guardião, Sunshine, portais, boot-check; guarda os 20 últimos). Se o reparo falhar, o Jarvis **mostra** o comando para colar no terminal do PC (`cd ~/"Projeto Jarvis" && claude "Leia data/diagnostico/…md, investigue … Não altere nada antes de eu aprovar."`). O Jarvis **não executa** o Claude: só exibe o texto (o desenho de `claude run` segue em [[Design-Claude-Run]], sem implementação).

**Armadilha:** nunca use `pkill -f`/`pgrep -f` com o nome do script solto: casa com qualquer comando que o cite (inclusive o shell que o chamou). O reparo usa um padrão exato do processo bash do guardião.

## 2. Sexta Feira puxava a tela do celular para o notebook
**Causa:** o celular entrou na ordem só para dar áudio, mas o serviço (código antigo, não reiniciado) ainda abria a janela do scrcpy (`android on`).
**Solução:** o celular usa `android audio` (scrcpy `--no-video --no-control --no-window`): só o som, no fone do notebook. **Sempre reiniciar o Jarvis com `scripts/reiniciar_jarvis.sh` depois de mudar `app/`**, e copiar `scripts/sexta-feira` ao notebook (`scp -o PubkeyAuthentication=no`, porque a chave do agente é a restrita). scrcpy oficial em `~/.local/opt/scrcpy` no notebook (o apt do 24.04 é 1.25, sem áudio).

## 3. Se tudo falhar
Ver `~/.cache/sunshine-guard.log`, `~/.cache/boot-check.log` e o último arquivo em `data/diagnostico/`. Ainda é possível ligar o monitor e aprovar o portal na tela principal (o tablet é a principal: só em último caso).


## 4. Se "conserta o tablet" falhar com `Session creation inhibited`
Último recurso (funcionou em 14/10): ligar o cabo HDMI ao PC por alguns segundos. A causa agora é medida **antes** de reiniciar (antes saía "processo não estava rodando", porque o guardião em ciclo de reinício mascarava o GNOME).

## 5. Validação final (2026-10-14, 06:36)
Com `idle-delay=0`: protetor ativado + Sunshine parado → o guardião desativou o protetor e restaurou a captura em 12 s, sem intervenção; "conserta o tablet" com tudo saudável → `resultado=ok` (não mexe em nada); 511 testes. Cenário `Session creation inhibited` reproduzido e coberto em 3 camadas: `idle-delay=0` (prevenção), guardião (automático) e "conserta o tablet" (manual).

## 6. "Saindo/Voltei para a Oficina" não mexe no tablet (`tablet: False`) — `adb` offline (2026-10-14)
**Sintoma:** log `presence: ... tablet: False`; `adb devices` mostra o tablet como `offline` e a porta da Depuração por Wi-Fi aberta. `adb disconnect`/`kill-server` não resolvem. **Causa provável:** serviço de Depuração por Wi-Fi do Android travado/autorização velha (depois de muito tempo parado). **Solução:** no tablet, Opções do desenvolvedor → Depuração por Wi-Fi: desligar e ligar (aceitar o aviso se aparecer). A porta muda e o Jarvis a acha sozinho. Validado: apagar e "voltei" (acordar, PIN, Moonlight) ok pelo wifi.

**Atualização 2026-10-16:** reincidência (18:44/18:45 "Saindo/Voltei para a Oficina" não mexeram no tablet). `adb devices` = `offline` com a porta aberta; `adb connect` dizia "already connected", o que o código aceitava sem validar. Agora `_wifi_debug_target` confere com `adb shell true`, derruba a sessão velha (`adb disconnect`) e só então varre outra porta. Se o Android continuar travado (porta aberta, handshake sem resposta), nada no PC resolve: a mensagem do Jarvis manda desligar/ligar a Depuração por Wi-Fi no tablet. 512 testes.

### Vigia do `adb` do tablet (2026-10-16)
`TabletWatch` (em `presence.py`, tarefa de fundo no `lifespan`) confere o `adb` a cada 5 min. Após 2 falhas seguidas notifica **uma vez** no notebook (`notify-send`): "Depuração por Wi-Fi caiu: desligue e ligue" ou "tablet fora da rede" (distingue por ping). Avisa de novo quando volta. Só marca como avisado se a notificação chegou (notebook ligado). As respostas de "Saindo/Voltei" também dizem o que fazer se o tablet falhar. Validado ao vivo: após religar a Depuração (porta mudou 39353→41431) a varredura achou, "saindo" apagou e "voltei" acendeu e abriu o Moonlight; a notificação chegou ao notebook. 514 testes.
**Blindagem contra reset:** já vale o que o celular tem (porta em cache + varredura + validação por `adb shell true`). O Android só liga a Depuração por Wi-Fi pelo usuário, então o que o PC pode fazer é avisar. Dica no tablet: Opções do desenvolvedor > **Desativar tempo limite de autorização do adb** (evita a autorização expirar sozinha).
