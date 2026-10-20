# Modelo de pedido de pesquisa ao Gemini (Argon, esforço máximo)

Regras: só informação pública; nada de dados pessoais, caminhos do usuário, segredos; no máximo ~6000 caracteres. O Gemini NÃO vê o projeto.

Contexto (genérico): assistente pessoal local em Python/FastAPI; LLM local qwen2.5:7b via Ollama/llama.cpp em CPU de 16 threads + iGPU Vulkan, 14 GB de RAM, ~10 tok/s de geração.

Pergunta (uma só, específica): <ex.: quais técnicas de inferência em CPU para modelos 7B têm o melhor ganho medido de latência por pedido de chat curto com ferramentas? Compare, cite artigos/repositórios e números.>

Formato esperado: (1) resumo de 5 linhas; (2) tabela técnica x ganho medido x custo/risco x fonte; (3) 3 experimentos testáveis com critério de aceite.
