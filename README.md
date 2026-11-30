# Assistente Pessoal IA

Assistente pessoal de IA que roda no meu PC com um modelo local (Ollama,
`gemma4:e4b` na GPU integrada) e é usado por um app no celular, com voz e
trava de segurança. É um projeto de estudo para aprender, na prática, a
construir um agente de IA confiável, medindo cada decisão.

Código aberto sob a licença [MIT](LICENSE).

![Arquitetura](docs/imagens/arquitetura.png)

## O que ele faz

- **Agente com function calling e 48 ferramentas:** estado do PC, sites e
  apps, luzes RGB, reparo do tablet, energia e mais.
- **Roteador de intenções em código:** comandos do dia a dia resolvidos sem
  passar pelo LLM, em cerca de 1 segundo.
- **Voz:** Faster-Whisper (fala → texto) e Piper (texto → fala), com conversa
  ao vivo por WebSocket.
- **Segurança:** só aparelhos pareados, trava por digital (WebAuthn) ou senha
  do aparelho, níveis de permissão e registro de auditoria.
- **Integração com outras IAs:** abre o Claude Code pelo celular, com cada ação
  aprovada num toque, e uma bancada com 4 IAs em paralelo no terminal.

## Engenharia de IA com medição

| | |
|---|---|
| ![Comparação de modelos](docs/imagens/comparacao-de-modelos.png) | ![Honestidade do agente](docs/imagens/honestidade-do-agente.png) |

- **Comparação de modelos:** 4 LLMs locais nos mesmos 12 casos de chamada de
  ferramenta. O primeiro teste estava errado (o prompt passava do limite de
  contexto e era cortado em silêncio); corrigi e refiz as medições. O
  `gemma4:e4b` acertou 12/12 a 14–19 tokens/s, contra 11/12 a ~10 tokens/s do
  modelo anterior. Detalhes em [`docs/Especulacao-e-Modelos.md`](docs/Especulacao-e-Modelos.md).
- **Honestidade do agente:** o modelo dizia "pronto" sem executar nada. Com
  regras, exemplos (few-shot) e um verificador, as ações executadas foram de
  5/15 para 15/15; depois vieram regras em código (recibo do que rodou de
  verdade). Ver [`docs/Honestidade-do-Agente.md`](docs/Honestidade-do-Agente.md).
- **Desempenho:** decodificação especulativa (até 3× em respostas que citam o
  contexto) e poda do histórico que cortou 48% dos tokens. Ver
  [`docs/Fase-A-Velocidade.md`](docs/Fase-A-Velocidade.md).

![Desempenho](docs/imagens/desempenho.png)

## Stack

Python, FastAPI, WebSocket, Ollama, Faster-Whisper, Piper, SQLite, WebAuthn,
PWA (HTML/JS) e Textual. 925 testes automatizados com pytest.

## Rodando

Pré-requisito: [Ollama](https://ollama.com) com o modelo baixado
(`ollama pull gemma4:e4b`).

```bash
python -m venv venv
venv/bin/pip install -r requirements-dev.txt
cp .env.example .env          # ajuste o que precisar; tudo tem padrão
venv/bin/uvicorn app.main:app
venv/bin/python -m pytest     # testes
```

A documentação de cada parte está em [`docs/`](docs/JARVIS-Index.md).
