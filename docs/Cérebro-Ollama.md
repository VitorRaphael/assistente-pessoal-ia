# [[Cérebro-Ollama]]

O motor de inferência local do JARVIS.

* **Backend**: Ollama (`http://localhost:11434`).
* **Modelo ativo**: `qwen2.5:7b` com suporte a *function calling*.
* **Parâmetros**: Temperatura ajustada para `0.2` quando há ferramentas ativas para garantir precisão no JSON.

Relacionado com: [[JARVIS-Index]], [[Arquitetura-Agent-Loop]]
