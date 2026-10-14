---
tags: [jarvis, runbook, tablet, sexta-feira]
atualizado: 2026-10-13
---
# Runbook — falhas conhecidas do tablet e da Sexta Feira

Soluções consolidadas em 2026-10-13. Relacionado: [[Sexta-Feira]], [[contexto]].

## 1. Tablet sem imagem (Sunshine/Moonlight caiu)
**Sintoma:** o Moonlight não mostra a 2ª tela; no log do Sunshine: `[portalgrab] RemoteDesktop CreateSession failed with response code: 2`; no journal: `Session creation inhibited`.
**Causa (2026-10-14):** depois que o stream reseta, o GNOME recusa criar a sessão de captura (`Session creation inhibited`) e só volta a aceitar **depois de uma mudança na configuração das telas (hotplug)**. Visto 13/10 19:27–19:32 (terminou numa rajada de `No EDID found on connector: DP-1`) e 14/10 05:48–05:53 (terminou ao ligar o cabo HDMI no PC). Reiniciar o Sunshine não adianta nesse estado. Sem lock de tela nem protetor. Não confirmado: qual componente do GNOME mantém o bloqueio.
**Solução, sem monitor/teclado/mouse no PC:**
1. **Automática:** `scripts/sunshine-guard.sh` (autostart) tenta de novo com espera crescente (10→120 s) até a captura voltar; `scripts/boot-check.sh` confere no boot que o Sunshine está **vivo** e **relança o guardião** se ele não existir.
2. **Pelo Jarvis (celular/notebook/painel):** dizer **"conserta o tablet"** (também "arruma a segunda tela", "reinicia o sunshine", "o tablet caiu", "tablet sem imagem"). Roda `scripts/tablet-reparo.sh`: só age se estiver quebrado (se a causa for o bloqueio do GNOME, antes **reaplica o DP-1 via `gdctl` com outra escala por 3 s e volta à original** para provocar a reconfiguração das telas; depois reinicia guardião + Sunshine, espera até 2 min), nunca apaga o token do portal nem mexe no layout das telas.
**Validado com o Sunshine realmente parado (2026-10-13):** "conserta o tablet" → reparado em 7,7 s (guardião e Sunshine mortos) e 27,9 s (Sunshine parado) com o Moonlight pronto para reconectar. A falha por bloqueio do GNOME (`Session creation inhibited`) não pôde ser reproduzida de propósito; nesse caso o script espera até 2 min e, se não voltar, responde "falhou" com o comando do Claude (coberto só por teste unitário).
3. **Diagnóstico para o Claude do PC:** o script grava `data/diagnostico/tablet-<data>.md` (telas, processos, sessão, guardião, Sunshine, portais, boot-check; guarda os 20 últimos). Se o reparo falhar, o Jarvis **mostra** o comando para colar no terminal do PC (`cd ~/"Projeto Jarvis" && claude "Leia data/diagnostico/…md, investigue … Não altere nada antes de eu aprovar."`). O Jarvis **não executa** o Claude: só exibe o texto (o desenho de `claude run` segue em [[Design-Claude-Run]], sem implementação).

**Armadilha:** nunca use `pkill -f`/`pgrep -f` com o nome do script solto: casa com qualquer comando que o cite (inclusive o shell que o chamou). O reparo usa um padrão exato do processo bash do guardião.

## 2. Sexta Feira puxava a tela do celular para o notebook
**Causa:** o celular entrou na ordem só para dar áudio, mas o serviço (código antigo, não reiniciado) ainda abria a janela do scrcpy (`android on`).
**Solução:** o celular usa `android audio` (scrcpy `--no-video --no-control --no-window`): só o som, no fone do notebook. **Sempre reiniciar o Jarvis com `scripts/reiniciar_jarvis.sh` depois de mudar `app/`**, e copiar `scripts/sexta-feira` ao notebook (`scp -o PubkeyAuthentication=no`, porque a chave do agente é a restrita). scrcpy oficial em `~/.local/opt/scrcpy` no notebook (o apt do 24.04 é 1.25, sem áudio).

## 3. Se tudo falhar
Ver `~/.cache/sunshine-guard.log`, `~/.cache/boot-check.log` e o último arquivo em `data/diagnostico/`. Ainda é possível ligar o monitor e aprovar o portal na tela principal (o tablet é a principal: só em último caso).


## 4. Se "conserta o tablet" falhar com `Session creation inhibited`
Último recurso (funcionou em 14/10): ligar o cabo HDMI (monitor) ao PC por alguns segundos; o hotplug destrava o GNOME. A causa agora é medida **antes** de reiniciar (antes saía "processo não estava rodando", porque o guardião em ciclo de reinício mascarava o GNOME).
