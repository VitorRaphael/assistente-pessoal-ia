---
tags: [jarvis, sexta-feira, habilidade]
atualizado: 2026-10-11
---

# Protocolo Sexta Feira

Modo liga/desliga que junta PC, notebook, tablet e celular numa "mesa" só. Código: `app/services/skills/sexta_feira.py`; tools em `app/services/tools.py`; contexto geral em [[contexto]].

## O que faz quando ativo (modelo atual, 2026-10-11): a mesa é o NOTEBOOK

O **PC é o data center** (headless, roda a IA do JARVIS); o **notebook** tem teclado, mouse, fone e tela. O comando pode vir de qualquer aparelho (celular, painel web, notebook); quem orquestra é o serviço no PC, que fala com o notebook por SSH restrito.

| Parte | Como | Onde roda |
|---|---|---|
| Áudio | O áudio do PC sai por **RTP (PipeWire)** pela tailnet e toca no **fone do notebook** | PC: `sexta-feira audio send on <IP notebook> <porta>` (sink padrão "Sexta Feira"); notebook: `audio recv on <porta>` |
| Teclado e mouse | **Deskflow**: **servidor no notebook**, **cliente no PC**; a ordem define o lado de onde o mouse atravessa | notebook: `input server on <IP> <porta> <left\|right>`; PC: `deskflow-core client` (gerido pelo serviço) |
| Tablet e celular | **scrcpy** com `adb` sem fio (Tailscale): viram **janelas no notebook**, controladas pelo teclado/mouse dele; o áudio deles sai no fone do notebook | notebook: `android on <IP> <porta> <titulo>` |

Um único script, `scripts/sexta-feira`, vai nos dois (PC: chamado direto pelo serviço; notebook: `~/.local/bin/sexta-feira`, SSH com comando forçado).

> **Escopo atual (2026-10-11):** a Sexta Feira une só **PC e notebook** (ordem padrão `PC, notebook`). Tablet e celular ficaram de fora por decisão do usuário; o código do scrcpy segue disponível se forem pedidos na ordem, mas exige adb em rede (cabo uma vez por reinício do aparelho). O KDE Connect foi testado e não permite controlar o tablet com o mouse do notebook.

## Áudio do celular no fone do notebook (2026-10-13)
O celular entra na ordem padrão (`PC, notebook, celular`) **só com o áudio**: o notebook roda `scrcpy --no-video --no-control` (ação `android audio <IP> <porta>`), e o som do Android sai na saída padrão do notebook, junto com o áudio do PC. Assim o fone Bluetooth fica ligado a um único aparelho. Sem janela e sem controle da tela.
- **Exige** no notebook: `scrcpy` ≥ 2.0 (o apt do Ubuntu 24.04 traz 1.25, sem áudio; o script recusa com mensagem clara) e Android ≥ 11. No celular: **Depuração por Wi-Fi** (pareada uma vez **no notebook**: `adb pair IP:porta código`; sobrevive a reinícios). O script do notebook (`adb_connect_any`) tenta a última porta (cache em `~/.cache/sexta-feira/adb-<IP>.port`), depois a 5555 (legado) e, por fim, varre 30000–50000 no IP da tailnet do aparelho (python3 no notebook). Vale para celular e tablet.
- **Não passa**: chamadas telefônicas (o Android bloqueia a captura).
- Falha do celular não derruba o resto (componente `celular` no resultado). Para tirar o celular: "configurar sexta feira" sem ele na ordem.

## Voz/texto

- Ligar: "ativar sexta feira", "ligar sexta feira", "Jarvis, ative o protocolo sexta feira" (o STT às vezes escreve "setx feira"; o verificador aceita).
- Desligar: "desativar a sexta feira". Status: "a sexta feira está ativa?".
- **Configurar** (só com a Sexta Feira ativa): "configurar sexta feira" → o JARVIS pergunta a ordem; responder da **esquerda para a direita**, ex.: "pc, notebook e tablet". Quem não está na lista não participa. O **notebook** precisa estar na lista; sem o PC na lista não há áudio nem teclado compartilhado, só as janelas Android.
- Tools: `sexta_feira_on`, `sexta_feira_off`, `sexta_feira_configure(order)`, `sexta_feira_status`.

## Limites conhecidos

- Só o **PC** atravessa a borda da tela do notebook. Tablet/celular são janelas do scrcpy no notebook; no Wayland não dá para posicionar janelas, então a ordem deles não tem efeito.
- Chamadas telefônicas do Android não passam pelo áudio do scrcpy (o Android bloqueia).
- RTP sobre UDP pelo Tailscale: ~80 ms de buffer; bom para música, vídeo pode ficar defasado.
- `adb tcpip 5555` **zera quando o aparelho reinicia** (refazer com o cabo).
- Deskflow no Wayland pede **permissão de portal**. Com o notebook como servidor, o pedido de *captura de entrada* aparece **no notebook** (onde o usuário está); o PC (sem tela) é cliente e só precisa da permissão de *emulação* **uma vez** (aprovar com a tela ligada na 1ª vez; depois fica guardada). Se o PC voltar a pedir a cada início, é limite do portal do GNOME e a alternativa é ligar a tela.
- O PC não precisa de tela: nada visual roda nele (as janelas do scrcpy abrem no notebook).
- Se o cliente do PC morrer logo após subir, a ativação reporta falha com o fim do log (`data/sexta_feira/input-client.log`).

## Segurança

- O LLM só escolhe entre ações fixas. Sem shell; argumentos validados (IP só 100.64.0.0/10, porta numérica).
- No notebook roda **apenas** `~/.local/bin/sexta-feira` (`scripts/sexta-feira`) via SSH com **comando forçado** + `from="<IP do PC>"`, `no-pty`, sem forwarding. Chave dedicada `~/.ssh/jarvis_notebook` (sem senha, só serve para esse script).

## Instalação (resumo; passos completos no chat da sessão de 2026-10-11)

1. PC (sudo): `sudo apt install deskflow` (o PC não usa mais scrcpy/adb).
2. Notebook (Ubuntu 24.04, sem pacote `deskflow`): `sudo apt install openssh-server flatpak scrcpy adb`, `flatpak remote-add --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo`, `flatpak install flathub org.deskflow.deskflow`; copiar `scripts/notebook/sexta-feira` para `~/.local/bin/` (**reenviar após a inversão de 2026-10-11**: a ação `input on` agora sobe o servidor) (`chmod +x`); colocar a linha da chave em `~/.ssh/authorized_keys` com o `command=` forçado.
3. Android: Opções do desenvolvedor → Depuração USB; com o cabo **ligado ao notebook**, `adb tcpip 5555` uma vez em cada aparelho (zera ao reiniciar o aparelho) e aceitar a chave RSA do notebook.
4. Config: `JARVIS_SEXTA_*` (ver `app/core/config.py`): `sexta_pc_ip`, `sexta_notebook_host`, `sexta_notebook_user`, `sexta_tablet_host`, `sexta_phone_host`.
