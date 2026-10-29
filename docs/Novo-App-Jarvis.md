---
tags: [jarvis, app, design, visao-de-futuro]
atualizado: 2026-10-29
---
# Novo App do Jarvis — repaginação total (especificação do usuário)

Parte do plano [[Jarvis-do-Filme]]. Ordem do usuário em 2026-10-29: modelar e renovar todo o Projeto Jarvis, começando pela hierarquia/delegação de tarefas e pelo app do celular. Memória: [[Palacio-de-Memoria]]. App atual (a ser reformulado): `app/static/pwa/`.

## 1. Por que o Jarvis existe se já existe o Visão?
O Visão é uma **mão** poderosa (Claude Code remoto, por sessão, com custo e supervisão). O Jarvis é a **pessoa**: sempre ligado, por voz, com memória, guardião de segurança e maestro que decide quem faz o quê. Visão, Claude, Gemini e o modelo local passam a ser **ferramentas e cérebros do Jarvis**, acionados por voz ou toque; o usuário não precisa escolher.

## 2. Objetivo (palavras do usuário)
- App na **tela de bloqueio**; acessível em **menos de 5 s**.
- Ao abrir, **nada a configurar**: o Jarvis já está ligado e escutando (conversa ao vivo é o padrão).
- Saudação falada pelo período e pelo dia, exemplo: *"Bom dia, senhor. O que deseja fazer nesta linda manhã de quarta-feira?"* (manhã / tarde / noite).
- Qualquer comando de voz funciona: *"como está minha agenda para a semana?"*, ou uma ação no computador.

## 3. Visual
- **Abertura (3 a 4 s no máximo):** fundo **branco metal brilhoso**, limpo e futurista; transição com o nome **Jarvis** e uma logo em movimento, que some; em seguida a saudação.
- **Tela única:** o mesmo fundo, com o **ícone do Jarvis ao centro, perto do topo**.
- **Ícone:** forma de círculo meio quadrado (nanomaterial com vida própria), **azul limpo, forte e brilhoso, que nunca muda de cor**; comportamento diferente a cada interação e resposta.
- **Quando o Claude trabalha ou responde:** o ícone se transforma, de forma bonita e viva, no mascote do Claude (o "polvinho"), podendo piscar, acenar e interagir.
- Minimalista na tela, complexo no comportamento.

## 4. Gestos e controles
| Gesto | Efeito |
|---|---|
| 2 toques no ícone | alterna conversa ao vivo (voz) e conversa por texto |
| 3 toques na tela | ativa o Visão (ou pedir por voz) |
| Círculo pequeno e discreto, canto inferior direito | delegações em andamento e uso de tokens (como o indicador de contexto do Claude) |
| Botão pequeno de ferramentas, canto inferior esquerdo | abre as poucas funções que ficam: **Terminal** (sudo e comandos só do usuário) e **Supervisão** |

## 5. O que sai do app
Nova conversa; modo estudo (basta perguntar); conversa ao vivo como botão (vira o padrão); tela de Autorização; Avisos e Voz como telas; histórico de conversas (o que importa vai para o [[Palacio-de-Memoria]]).

## 6. Pontos de atenção do plano (a decidir; ver conversa de 2026-10-29)
1. **Autorização continua existindo, sem menu:** ações de risco ainda precisam de confirmação e digital; muda só a apresentação (pergunta na própria tela, "Confirma, senhor?", e digital). Avisos (push) seguem como notificações, sem tela de configuração.
2. **Tela de bloqueio e 5 s:** PWA não vira widget da tela de bloqueio. No Android/Samsung dá para usar atalho da tela de bloqueio, gesto do botão liga/desliga ou ícone/tile; ainda passa pela digital do celular. Alternativa futura: app nativo.
3. **Áudio ao abrir:** navegadores restringem som e microfone sem gesto; precisa de teste no celular real.
4. **Histórico:** manter uma cópia invisível por tempo limitado como rede de segurança, enquanto o Palácio ainda é novo.
5. **Voz ao vivo sempre ligada:** ruído ambiente pode disparar o cérebro (e a cota do Gemini); exige detecção de fala robusta.
6. **Latência do Gemini (2 a 3 s):** o ícone "pensando" e a frase de preenchimento disfarçam a espera.
