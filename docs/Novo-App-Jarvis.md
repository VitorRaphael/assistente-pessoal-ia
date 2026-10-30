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

## 7. Etapa 1 — esqueleto do app novo (2026-10-29)
**Feito:** página separada `/novo` (o app atual em `/` continua intacto durante o desenvolvimento); arquivos `app/static/novo.html`, `pwa/novo.js`, `pwa/novo.css`, `pwa/blob.js`, `pwa/novo.webmanifest`; rotas em `app/main.py` (públicas, CSP forte); teste `test_app_novo_pagina_manifesto_e_scripts`.
- Abertura de ~3,2 s (fundo metal branco, marca desenhada + letras J-A-R-V-I-S) e depois a tela única: **ícone azul vivo** (squircle que respira; cor nunca muda), **saudação falada** montada no aparelho (`Bom dia/Boa tarde/Boa noite, senhor… nesta linda manhã/tarde/noite de <dia>`) com a voz do `/voice/speak`, gerada enquanto a abertura roda.
- **Conversa ao vivo já ligada** (reaproveita `live.js` e o protocolo do `/ws`; mesma sessão `jarvis.sid` do app atual, então a memória continua). Se o navegador bloquear o áudio sem toque, pede um toque ("toque na tela para acordar o Jarvis").
- **Gestos:** 1 toque interrompe · 2 toques alternam voz/texto · 3 toques = prévia do mascote do Claude (**ainda sem ligar ao Visão**).
- **Cantos:** ferramentas (esquerda; por enquanto leva ao painel clássico `/ui`) e círculo de delegações (direita; mostra quantas estão ativas e vira o mascote quando há uma do Claude).
- **Digital:** mesma trava do app atual (pede ao abrir e ao sair da tela).
- Mascote do Claude: o ícone morfa em um polvinho azul com olhos que piscam e seguem o toque (`blob.setMode("claude")`).
- Teste: `/novo?demo&nosplash&still&state=<estado>&mode=claude&view=text` (sem rede nem som; teclas 1-6 trocam o estado, `c` o mascote).
**Ainda não validado:** abertura animada (o Chrome headless não roda as animações CSS; falta ver no celular), áudio e microfone no S24+, atalho na tela de bloqueio, latência real do app aberto em menos de 5 s.
**Próximas etapas:** ligar o Visão ao 3 toques; ferramentas (Terminal e Supervisão) dentro da própria tela; confirmação de ações de risco na tela principal; instalar no S24+ e testar; cérebro Gemini ([[Jarvis-do-Filme]]); Palácio de Memória ([[Palacio-de-Memoria]]).

**Ícone do app (2026-10-29, pedido do usuário):** fundo todo branco com "JARVIS" em azul (`pwa/novo-192.png`, `novo-512.png`, `novo-maskable-512.png`, `novo-apple-touch.png`); o app antigo em `/` mantém os ícones antigos. Para o ícone novo aparecer no celular é preciso desinstalar e instalar o app de novo.

**Correção (2026-10-29):** depois da troca do ícone o Chrome disse que não dava para instalar. Causa: o `novo.js` nunca registrava o service worker (`/sw.js`), exigido para instalar. Registro adicionado (`novo.js?v=2`). Instalar só funciona em HTTPS (endereço Tailscale), não em `http://IP:8000`.

**Corte da 1ª fala (2026-10-29):** no notebook a saudação perdia o início ("Boa tarde"): a saída de áudio estava parada e engole os primeiros ms. `live.js?v=3`: toca 1,5 s de silêncio ao ligar e dá 0,45 s de folga à 1ª fala após 4 s sem tocar (serve também ao app antigo). Áudio pelo fone: deixado de lado a pedido.

**Esfera glitch (2026-10-29, pedido do usuário):** o ícone vivo deixou de ser o quadrado arredondado e virou uma esfera azul com meridianos/paralelos girando e falhas de imagem em faixas (mais frequentes ao pensar, mais fortes no erro; `blob.glitch()`); a cor continua sempre azul e o mascote do Claude segue igual (também com glitch). `blob.js?v=2`, `novo.js?v=3`. Prévia: `/novo?demo&nosplash&still&glitch`.

## 8. Rede neural e "Olá Jarvis" (2026-10-29, pedidos do usuário)
- **Ícone vivo = rede neural** (`pwa/blob.js?v=3`): silhueta "meio redonda" e irregular que respira, contorno escuro e um segundo contorno claro tracejado ao redor, 48 nós ligados aos vizinhos e pulsos de luz correndo pelas conexões (mais pulsos ao pensar). **Só dois tons de azul** (escuro `#0b47c9`, claro `#62b4ff`). No modo Claude os mesmos nós viram a forma do mascote, com olhos. A esfera glitch foi retirada.
- **Fundo branco neve liso** (`#fffafa`), sem gradiente, brilho nem listras (`novo.css?v=2`).
- **Saudação só com "Olá Jarvis"**: o app não fala mais ao abrir. O servidor reconhece a fala "olá/oi/e aí, Jarvis" (só isso; com mais palavras vai ao modelo) e responde sem modelo: `Bom dia/Boa tarde/Boa noite, senhor. O que deseja fazer nesta linda <período> de <dia>?` (`app/services/live.py: is_hello, greeting`, ligado em `routes.py`). Teste: `test_saudacao_ola_jarvis`.
- **Pendente:** a abertura animada ainda tem os dois quadrados azuis; trocar pela rede neural?

## 9. Rede neural 3D e sem aviso de resposta (2026-10-29, pedidos do usuário)
- **Sem notificação quando o Jarvis responde:** removida a chamada `push.answer_ready` em `app/services/jobs.py`. Continuam só os avisos de **autorização pendente** (segurança: o Jarvis fica parado esperando você); se quiser, esses também saem.
- **Rede neural 3D** (`pwa/blob.js?v=6`): 96 nós esféricos em volume (meio redondo, irregular) ligados em 3D, giro com **perspectiva real** (perto = grande e escuro, longe = pequeno e claro), 3 **órbitas** ao redor com satélites, pulsos de luz com brilho correndo pelas conexões, halo azul claro suave, inclinação pelo toque/ponteiro (paralaxe). Mais pulsos e giro mais rápido ao pensar. Dois tons de azul. No modo Claude os mesmos nós formam o mascote de frente, com contorno e olhos.

## 10. Orbe holográfico no app novo (2026-10-29)
O usuário gerou no Claude desktop uma imagem de referência e a sessão paralela reescreveu `pwa/orb.js` (esfera de partículas, órbitas, núcleo brilhante), mas só ligou ao app **antigo** (`/`); o `/novo` usava `blob.js`, por isso "não atualizava". Agora o `/novo` usa o **orb.js** como ícone (`orb.js?v=8`, opção `{light: true}`: luz sem soma aditiva, que sumiria no branco, e **cor travada em azul**, sem mudar por estado) e a **rede neural 3D com o mascote** (`blob.js`) só entra, com fade, quando o Claude trabalha. `novo.js` ganhou uma fachada `blob` que fala com os dois.

## 11. Referência visual e trava só com a digital (2026-10-29)
- **Referência (imagem do usuário, esfera holográfica de partículas com órbitas azuis e douradas):** o `/novo` usa o `orb.js` com a paleta da imagem (azul + órbitas douradas, **sem trocar de cor por estado**) sobre um "palco" escuro circular (`#figure::before`), porque a luz aditiva precisa de fundo escuro para brilhar; o resto da tela segue branco neve. A rede neural 3D com o mascote continua só no modo Claude. Se o palco escuro incomodar, basta remover essa regra do `novo.css`.
- **Trava:** só o **ícone da digital**, sem nome, sem texto, sem balão; o app aparece desfocado atrás. **Pede a digital em toda abertura** (`bootLock` ignora o "desbloqueado" do servidor, então abrir e fechar várias vezes seguidas sempre pede) e ao voltar à tela. Tocar no ícone tenta de novo.
- As confirmações de ações perigosas do cérebro (sudo, apagar etc.) **não** foram removidas; só as barreiras de interface do app.

**Ajuste (2026-10-29, pedido do usuário):** o "palco" escuro foi retirado ("ficou muito ruim"). Decisão do usuário: o fundo continua branco neve e o ícone **não tem fundo**, é só a forma com seus raios azuis e dourados. `orb.js` ganhou o modo `light` completo (sem luz aditiva, sem reflexo no chão, brilhos em azul-escuro, azul forte `[14,118,255]` e dourado `[238,165,24]` fixos) e o `novo.css` só aplica `saturate/contrast` e uma máscara suave nas bordas.

**Ajuste (2026-10-29):** ícone menor (`min(74vw, 40vh, 320px)`) e mais contraste no fundo branco: malha em 3 faixas de profundidade (longe fraco, perto forte), pontos maiores à frente, órbitas mais grossas e as partes da frente com contorno branco para se destacarem sobre a malha (sobreposição). `orb.js?v=12`, `novo.css?v=8`.

## 12. Tema azul-noite (2026-10-29, decisão delegada ao Claude)
O usuário mostrou o print do orbe sobre o disco escuro ("para ficar assim") e pediu que eu escolhesse a melhor cor de fundo. Escolha: **azul-noite profundo** (`#040a18`, com um clarão azul atrás da esfera e um tom mais claro embaixo) em **toda a tela**, no lugar do branco neve, porque a esfera é luz e só brilha de verdade no escuro. `orb.js` volta à luz aditiva original (com a opção `fixed`: paleta azul + dourado sem mudar por estado); aura azul que respira atrás (`#figure::before`); textos claros; botões de vidro escuro; trava e abertura no mesmo tema; dourado nas letras da abertura. Mascote (`blob.js`) com azuis mais claros para o escuro. O modo `light` do orb ficou no código (não usado). Para voltar ao branco neve: reverter este commit.

**Ícone do app (2026-10-29):** os ícones `novo-*.png` agora são o próprio orbe (azul + dourado) sobre o azul-noite, gerados com o `orb.js` em Chrome headless (o maskable com a esfera menor, na zona segura). O print do usuário com a base branca era da versão antiga em cache: o service worker subiu para `v22`. Para ver o ícone novo na tela inicial é preciso desinstalar e instalar de novo.

## 13. Esfera de fios (nova referência do usuário, 2026-10-29)
Nova imagem de referência: fundo claro azul-gelo, bola de fios azul-escuros com o centro oco, "olho" (núcleo azul-marinho com estrela de luz), anel ciano no equador, rastros dourados luminosos, partículas/ícones soltos e sombra no chão. Voltou o **tema claro** (`#f4f7fb`, degradê leve) e o ícone passou a ser o novo **`pwa/sphere.js`** (`JarvisSphere`, mesma API do orb: `setState/setLevel/token/burst/setLive/alert/ripple`): 260 fios em 3D por profundidade (longe fraco, perto forte), 6 órbitas (4 douradas com cauda que se afina e 2 ciano), anel do equador com arco de luz, 96 partículas e 140 poeiras, sinais de luz correndo pelos fios, faíscas, giro por arraste com inércia. **Qualidade 4K:** canvas em resolução cheia do aparelho (até 3x de densidade de pixels) e traços proporcionais ao tamanho. A cor não muda por estado (só ritmo/brilho/pulsos). Ícones do app regenerados a partir dele. O `orb.js` segue no app antigo (`/`). A rede 3D com o mascote continua só no modo Claude.

## 14. Réplica fiel da referência (2026-10-29)
O usuário reprovou a versão desenhada em código ("ficou bem diferente... não tente chutar um modelo parecido"). Agora o ícone **é a própria imagem de referência**: recortada do print dele, com o fundo removido (canal alfa) e salva em `pwa/esfera.png` (376x372). `pwa/sphere.js` a desenha em canvas e dá vida por cima, sem mudar o visual: flutua, respira, inclina com o toque, o núcleo pulsa com a voz (estrela cresce), arcos de luz correm pelo anel ciano, brilhos piscam nos rastros dourados. Ícones do app (`novo-*.png`) gerados dela. **Limite:** a única cópia disponível da referência era um print de 400x902 (esfera com ~300 px), então a nitidez é a dela; não dá para chegar a 4K de verdade sem o arquivo original. **Pedir ao usuário** o arquivo original (a imagem gerada, sem ser print) para trocar `esfera.png` e os ícones. A versão desenhada em código (fios 3D) está no histórico do git (commit `esfera de fios`).

## 15. Recriação em código da referência (2026-10-29)
O usuário reprovou colar o recorte do print ("péssima qualidade e sem vida"): a esfera deve ser **refeita**, não colada. `pwa/sphere.js` é de novo código (vetorial, nítido em qualquer resolução; canvas até 3x), refeito comparando com a imagem: 400 fios finos azul-marinho (casca, internos e **raios curvos do núcleo à casca, a íris**), núcleo escuro com anéis, fibras, aro de luz e estrela de 8 raios, **anel ciano duplo** com pontos e arcos de luz correndo, **rastros dourados de 6 fios paralelos** com brilho e cauda que se afina (+3 trilhas ciano), brilhos sobre os fios, 9 aglomerados de nós/ícones ligados por linhas, faíscas laranja, sombra no chão. Vive: gira, os rastros percorrem as órbitas, sinais de luz correm pelos fios, o núcleo pulsa com a voz; arrastar gira com inércia. `esfera.png` removido. Ícones do app regenerados dele.

## 12. Núcleo vivo e trava que falha fechada (2026-10-29, pedidos do usuário)
- **Núcleo da esfera** (`pwa/sphere.js?v=8`, `core()`): o disco escuro colado sobre a íris foi trocado por um coração de luz integrado: névoa azul sem borda, 54 fibras onduladas (curvas à mão, giram em sentidos opostos e se afinam) que continuam os raios da íris, 5 arcos de luz quebrados em vez de aro fechado, estrela que respira e 6 raios que oscilam. Reage ao nível de voz.
- **Digital que "nunca aparecia"**: causa real = o aparelho "celular app novo" (`8cc0512684bb`) foi pareado mas **não tem digital cadastrada** (só o "celular app" tem). `bootLock` tratava "sem digital" e também erro/401 como "libera", então a trava nunca abria e, sem destravar, a aprovação automática (`trust_unlocked_device`) não vale: cada ação pedia confirmação. Agora (`novo.js?v=11`): erro de rede/401 mantém a trava; aparelho sem digital mostra a trava com a mensagem "No PC: scripts/parear.sh --digital"; tocar na digital refaz a checagem.
- **Pendente do usuário:** cadastrar a digital no "celular app novo" (`scripts/parear.sh --digital` e abrir o link nesse app). Depois disso a regra "sem pedir permissão" passa a valer nele.
- **Cadastro dentro da trava (2026-10-29):** aparelho sem digital agora mostra, na própria trava, um campo para colar o link de cadastro e o sensor do celular é chamado ali (`registerFromText`); `scripts/parear.sh` passou a aceitar `--digital ID` (antes tratava a palavra como nome de aparelho). Cadastrar pelo link aberto no navegador vale só para o navegador: no app instalado, cole o link no campo.

## 13. Digital/senha do próprio aparelho, sem cadastro no PC (2026-10-30, pedido do usuário)
A tentativa de senha própria (2026-10-29) foi **revertida**: o usuário quer a digital e a senha/PIN **do celular**, não uma senha nova do Jarvis. Na web isso só existe via WebAuthn (o sistema do celular pede a digital ou, se preferir, o padrão/PIN); o que atrapalhava era o cadastro por link no PC, que o app instalado nem recebia (os logs mostravam só `/passkey/status`, nenhuma tentativa de `register`).
- **Primeira vez, sem passo no PC:** `/passkey/register/begin|finish` aceitam `code` vazio para um aparelho pareado **sem** digital; o telefone pede a digital/senha dele, o aparelho fica cadastrado e a conversa já sai destravada (`finish` recebe `session`). Aparelho que já tem digital só ganha outra com código do PC (`scripts/parear.sh --digital ID`). `platform=false` (PC sem leitor próprio, ex.: Linux) aceita outro dispositivo/chave.
- **`/novo`:** ao abrir, trava e chama o sistema do celular na hora (`tryUnlock`; o app trava de novo ao sair da tela e a cada abertura). Se o navegador exigir um toque, o ícone da digital repete. Mensagem curta só em caso de erro. Campo de colar link e senha própria removidos. `passkey.js?v=4`, `novo.js?v=14`, SW `v30`.
- **Risco aceito:** quem tivesse só o token do aparelho (sem o telefone) poderia cadastrar a própria digital antes do dono; o token já é a identidade do aparelho e o cadastro exige verificação do usuário no autenticador. Se quiser fechar, voltar a exigir código do PC.
- 857 testes.

## 14. Esfera mais limpa e núcleo dentro da estrutura (2026-10-30, pedido do usuário)
- O núcleo ainda parecia colado porque era desenhado **depois** de todos os fios, por cima da bola. Agora é desenhado logo depois dos fios de trás e **antes** dos do meio e da frente: os fios da casca passam por cima dele, então ele fica realmente dentro da esfera. Halo menor (sem névoa além do centro) e metade das fibras.
- Menos linhas azuis para ficar "clean" como a referência: 400 → 230 fios (130 de casca, 35 internos, 65 de íris) e brilhos 150 → 90. `sphere.js?v=10`, SW `v31`.
- Visto só em captura estática do Chrome headless (estado `idle`); o estado `speaking` não consegui capturar (o headless trava com 60 fps).
- **Núcleo com mais força (2026-10-30):** coração branco-quente no centro, halo azul mais intenso, 3 ondas de energia que nascem no centro e se abrem até a íris (mais rápidas com a voz) e raios mais longos e grossos; continua desenhado antes dos fios do meio e da frente. `sphere.js?v=11`, SW `v32`. Visto em captura parada (`idle`).

## 15. Teclado próprio e terminal do Claude Code (2026-10-30, pedido do usuário)
- **2 toques, corrigido:** o campo de texto nunca aparecia porque o `<form id="textbar">` ficava preso ao atributo `hidden` (a regra `[hidden]{display:none!important}` vencia o CSS do modo texto). Agora `setMode` controla o `hidden`. O teclado do Android **não abre mais**: o campo é um `<div>` e quem digita é o **teclado do app** (`pwa/novo-kbd.js`): QWERTY pt-BR com ç, caps (toque duplo no ⇧), 123/símbolos, acentos por tecla morta (tecla `´^` abre a faixa ´ ` ^ ~ ¨ e vale para a próxima vogal), apagar, espaço, enviar e uma seta que volta à voz. Tema claro, vidro e azul JARVIS; vibração curta ao tocar.
- **3 toques, novo:** abre o **terminal do Claude Code** (`pwa/novo-term.js`), tela cheia, preto, com grade de luz discreta, detalhes em terracota e azul, cabeçalho com o mascote (SVG de pixels, pisca e balança; mais rápido quando o Claude pensa), escolha PC/Notebook, acordar/dispensar, estado, cartões **Permitir/Negar** e o mesmo teclado em versão escura. Usa o servidor do **Visão** (`/visao/*`, [[Visao]]), uma janela ("1"); fechar (X ou a seta do teclado) **não encerra** a sessão. O microfone fica desligado enquanto o terminal está aberto e volta ao fechar. A prévia antiga do mascote (blob) foi retirada do gesto.
- **Mascote:** desenhei de memória o "Clawd" do Claude Code (corpo largo, braços, 4 pernas, olhos escuros) na cor terracota `#D97757`; a cor oficial é laranja-terracota, não vermelha. Se tiver a imagem original, trocar o `<svg class="polvo">` em `novo.html`.
- **Servidor:** `app/main.py` registra `novo-kbd.js` e `novo-term.js` em `STATIC_FILES` (sem isso davam 404). `novo.css?v=16`, `novo.js?v=15`, SW `v33`. Visto só em Chrome headless (`/novo?demo&nosplash&view=text|term`); **não testado no celular** nem com o Claude real pelo app novo.
