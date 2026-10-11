---
tags: [jarvis, sexta-feira, habilidade]
atualizado: 2026-10-11
---

# Protocolo Sexta Feira

Modo liga/desliga que junta PC, notebook, tablet e celular numa "mesa" só. Código: `app/services/skills/sexta_feira.py`; tools em `app/services/tools.py`; contexto geral em [[contexto]].

## O que faz quando ativo

| Parte | Como | Onde roda |
|---|---|---|
| Áudio unificado | Notebook manda o áudio por **RTP (PipeWire)** pela tailnet; o PC recebe e toca no fone do PC | PC: `pipewire -c data/sexta_feira/rtp-source.conf`; notebook: script restrito |
| Teclado e mouse | **Deskflow** (servidor no PC, cliente no notebook); a ordem define de que lado o mouse atravessa | `deskflow-core` nos dois |
| Tablet e celular | **scrcpy** via `adb` sem fio (Tailscale): viram janelas no PC, controladas pelo mouse/teclado do PC; o áudio deles sai no PC | PC |

## Voz/texto

- Ligar: "ativar sexta feira", "ligar sexta feira", "Jarvis, ative o protocolo sexta feira" (o STT às vezes escreve "setx feira"; o verificador aceita).
- Desligar: "desativar a sexta feira". Status: "a sexta feira está ativa?".
- **Configurar** (só com a Sexta Feira ativa): "configurar sexta feira" → o JARVIS pergunta a ordem; responder da **esquerda para a direita**, ex.: "notebook, pc e tablet". Quem não está na lista não participa. O PC precisa estar na lista.
- Tools: `sexta_feira_on`, `sexta_feira_off`, `sexta_feira_configure(order)`, `sexta_feira_status`.

## Limites conhecidos

- Só o **notebook** atravessa a borda da tela. Tablet/celular são janelas do scrcpy; no Wayland não dá para posicionar janelas, então a ordem deles não tem efeito.
- Chamadas telefônicas do Android não passam pelo áudio do scrcpy (o Android bloqueia).
- RTP sobre UDP pelo Tailscale: ~80 ms de buffer; bom para música, vídeo pode ficar defasado.
- `adb tcpip 5555` **zera quando o aparelho reinicia** (refazer com o cabo).
- Deskflow no Wayland pede **permissão de portal** (captura/emulação de entrada) na 1ª vez, em cada máquina.

## Segurança

- O LLM só escolhe entre ações fixas. Sem shell; argumentos validados (IP só 100.64.0.0/10, porta numérica).
- No notebook roda **apenas** `~/.local/bin/sexta-feira` (`scripts/notebook/sexta-feira`) via SSH com **comando forçado** + `from="<IP do PC>"`, `no-pty`, sem forwarding. Chave dedicada `~/.ssh/jarvis_notebook` (sem senha, só serve para esse script).

## Instalação (resumo; passos completos no chat da sessão de 2026-10-11)

1. PC (sudo): `sudo apt install scrcpy adb deskflow`.
2. Notebook (Ubuntu 24.04, sem pacote `deskflow`): `sudo apt install openssh-server flatpak`, `flatpak remote-add --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo`, `flatpak install flathub org.deskflow.deskflow`; copiar `scripts/notebook/sexta-feira` para `~/.local/bin/` (`chmod +x`); colocar a linha da chave em `~/.ssh/authorized_keys` com o `command=` forçado.
3. Android: Opções do desenvolvedor → Depuração USB; com o cabo, `adb tcpip 5555` uma vez em cada aparelho.
4. Config: `JARVIS_SEXTA_*` (ver `app/core/config.py`): `sexta_pc_ip`, `sexta_notebook_host`, `sexta_notebook_user`, `sexta_tablet_host`, `sexta_phone_host`.
