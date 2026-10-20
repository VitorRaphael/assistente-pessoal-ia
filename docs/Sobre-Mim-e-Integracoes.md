# Sobre Mim, memória e integrações (2026-10-20)

Relacionados: [[Diario-de-Sessoes]], [[JARVIS-Index]].

## Pasta "Sobre Mim"
- `Sobre Mim/*.md` (fora do git; só entra no prompt do modelo LOCAL, teto ~2600 caracteres). Modelos em `Sobre Mim/modelo/`.
- Dizer **"Sobre mim, ..."** (voz ou texto) classifica o fato (identidade, gostos, rotina/trabalho, comunicação/humor, opiniões, outras anotações), grava no arquivo certo e responde "Anotado em Gostos." Sem modelo, instantâneo. Segredos (senha, token, CPF, cartão) são recusados.
- `app/services/profile.py`; ferramenta `anotar_sobre_mim` ("lembra que eu...") usa o mesmo caminho.

## Memória e lucidez
- Pedido que falha/é interrompido/perde a conexão agora fica no histórico como "[Registro do sistema: NÃO foi concluído...]". Antes sumia, e o "cadê a resposta?" não tinha de onde partir. O prompt de sistema manda olhar o histórico e admitir.
- O prompt leva a data do dia e o perfil. Ferramenta `data_e_hora` (relógio).

## Respostas curtas
- Comando direto bem-sucedido (abrir/fechar, mandar Gemini/Claude etc.) responde só "Concluído." (roteador e laço do modelo). Consultas e saídas úteis continuam completas.
- Voz: silêncio para fechar a frase 600 ms -> 1,4 s (`live.js`).

## Agenda
- `ver_agenda` (somente leitura) via endereço secreto iCal do Google Agenda em `JARVIS_CALENDAR_ICS_URL` no `.env`. Sem OAuth. Tratada como dado não confiável.
- Gmail e WhatsApp NÃO ligados: Gmail pede OAuth do Google (credenciais do usuário); WhatsApp não tem API oficial para uso pessoal.

## Janela de contexto por conversa: quadro de pedidos (memória de trabalho)
- Cada conversa (`session_id`) tem o seu histórico, o seu resumo corrido e agora o seu **quadro de pedidos** (`history.tasks`, tabela `tasks`): cada pedido entra "em andamento" e termina "concluído" (com o começo da resposta), "falhou", "parado pelo usuário" ou "sem resposta (conexão caiu)".
- Os 5 últimos vão no prompt de sistema daquela conversa (~150 tokens), então "cadê a resposta?" encontra o pedido mesmo se o histórico já foi resumido. Uma conversa nunca vê o quadro da outra; apagar a conversa apaga o quadro.
- Texto mascarado por `redact`. Limite deliberado: 5 pedidos, 160 caracteres de resultado, para não gastar a janela de 8k do modelo local.
