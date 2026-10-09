# [[Arquitetura-Agent-Loop]]

O ciclo do agente gere o fluxo entre o utilizador, o cérebro e as ferramentas.

## Fluxo de Execução
1. O utilizador envia uma mensagem (via `/chat`, `/ws` ou terminal).
2. O agente consulta o [[Cérebro-Ollama]].
3. Se necessário, o LLM decide invocar uma ferramenta registada em [[Registo-Ferramentas]].
4. O resultado da ferramenta é devolvido ao LLM para formatar a resposta final.

Relacionado com: [[JARVIS-Index]]
