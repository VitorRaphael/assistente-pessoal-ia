# Perfil do Usuário (como o Jarvis aprende quem você é)

Copie os arquivos de `Sobre Mim/modelo/` para `Sobre Mim/` (um nível acima) e preencha **só o que quiser**: linha em branco é ignorada.
Os arquivos de `Sobre Mim/*.md` **não vão ao git** e só entram no prompt do modelo **local** (nada sai do PC).

Regras:
- Formato: `- Chave: valor`. Frases curtas. Quanto mais específico, melhor ("Música: rock nacional anos 90", não "gosto de música").
- **Nunca** escreva senhas, tokens, CPF ou cartão (o Jarvis também se recusa a anotar isso).
- Teto: ~2600 caracteres no total entram no prompt. Priorize o que muda o jeito de ele agir.
- `anotacoes.md` é escrito pelo próprio Jarvis quando você diz "lembra que eu gosto de...".
- Pode corrigir ou apagar qualquer linha a qualquer momento; a mudança vale na próxima mensagem.

## Jeito mais fácil
Basta falar ou digitar **"Sobre mim, ..."** no app (ex.: "Sobre mim, eu gosto de rock nacional"). O Jarvis classifica o fato, grava no arquivo certo desta pasta e responde só "Anotado em Gostos.".
