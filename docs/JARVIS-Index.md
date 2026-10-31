# Projeto JARVIS - Assistente Local

Bem-vindo ao núcleo de documentação do JARVIS, um assistente inteligente e privado a correr no Ubuntu 24.04.

## Módulos Principais
* [[Arquitetura-Agent-Loop]] - O ciclo autónomo de decisão e raciocínio.
* [[Cérebro-Ollama]] - O modelo local responsável pela inteligência.
* [[Controlo-Hardware-OpenRGB]] - A ponte de comunicação com o hardware físico.
* [[Registo-Ferramentas]] - As ferramentas (*tools*) disponíveis para o agente.
* [[Acesso-Remoto-Tailscale]] - Acesso global seguro via Tailscale (VPN de malha), clientes e firewall.
* [[Sexta-Feira]] - Protocolo que junta PC, notebook, tablet e celular (áudio, teclado/mouse, janelas Android) com o notebook como mesa.
* [[Runbook-Tablet-e-Sexta-Feira]] - Falhas conhecidas do tablet/Sexta Feira e como o Jarvis se conserta sozinho ("conserta o tablet").
* [[Jarvis-1.0-Estudo]] - Documento de estudo da versão 1.0: IA, redes neurais, segurança, Claude Code e o que foi construído.
* [[Roadmap-Upgrade]] - Plano de evolução por fases.
* [[Memoria-RAM]] - Para onde vai a RAM, KV quantizado, banda de memória, distribuição leve.
* [[Fase-A-Velocidade]] - Motores, especulação n-gram ligada, pendências.
* [[Laco-de-Evolucao]] e [[Skills-do-Claude]] - aprendizado diário e skills do Claude.
* [[Estudo-IA-e-Plano-de-Evolucao]] - Hermes, smolagents, MemGPT e conceitos do livro de IA virando plano em 4 fases.
* [[Comparativo-OpenJarvis]] - O que aprender do OpenJarvis (Stanford) e em que ordem.
* [[Sobre-Mim-e-Integracoes]] - Pasta "Sobre Mim", agenda, relógio, memória de pedidos.
* [[Plano-App-e-Tri-IA]] - Checklist: app melhor e união Jarvis + Claude + Gemini.
* [[Novo-App-Jarvis]] - Especificação do app novo: minimalista, ícone vivo, voz por padrão, gestos.
* [[Palacio-de-Memoria]] - Memória em árvore de camadas (cérebro externo do usuário).
* [[Jarvis-do-Filme]] - Idealização e plano de elevação: raciocínio, inteligência, memória, controle e humanização.
* [[Jarvis-Desktop]] - A Bancada: TUI em tmux com 4 IAs (Pesquisa, Edição, Desvios, Revisão), cada raia com missão; estudo em docs/estudo-bancada/.
* [[Jarvis-Mobile-e-Desktop]] - Princípio: desktop = bancada de trabalho; mobile = controle remoto, com a digital ao abrir como única trava.
* [[Orquestracao-de-IA]] - Estudo: orquestrar várias IAs para concluir o PVD (Orca, Claude Squad, Alethe, Codex), hierarquia planejador→executor→verificador.
* [[Estrategia-IA-Tripla]] - Debate e decisões da estratégia das 3 IAs.
* [[Pendencias-do-Usuario]] - O que depende de você (sem bloquear o desenvolvimento).
* [[Visao]] - Claude Code como "amigo" pelo app: terminal roxo, PC ou notebook, várias janelas; [[Honestidade-do-Agente]] - o que o Jarvis diz tem de bater com o que executou.
* [[Expansao-VR-Quest3]] - (experimental/temporário) Meta Quest 3 como terminal espacial + 2 câmeras RTSP.
* [[contexto]] - Estado atual completo do projeto (fonte da verdade).
* [[Diario-de-Sessoes]] - Registro cronológico do que foi conversado, decidido e feito.

## Grafo da arquitetura

```mermaid
graph LR
    Cel[Celular / painel web] -->|HTTPS Tailscale Serve| API
    subgraph PC[PC - data center headless]
        API[FastAPI] --> Agente[Agent loop]
        Agente --> Ollama[Ollama gemma4:e4b]
        Agente --> Tools[Tools]
        Agente --> Sobre[Pasta Sobre Mim - perfil do usuário]
        Tools --> Agenda[Agenda iCal só leitura]
        API --> Auth[Token opcional]
        Agente --> Rota[Roteador de intenções sem LLM]
        Rota --> Tools
        Tools --> Pol[Política: níveis read/action/sensitive]
        Pol --> Audit[(Auditoria JSONL)]
        Tools --> Info[Status do sistema e saúde]
        Tools --> Dev[Registro de aparelhos: confiança e capacidades]
        Dev --> Script1
        Dev --> Script2
        API --> Voz[STT Faster-Whisper / TTS Piper]
        Tools --> RGB[OpenRGB - RAM]
        Tools --> Sistema[Apps, URLs, MPRIS]
        Tools --> SF[Sexta Feira]
        SF --> Script1[scripts/sexta-feira local]
        SF --> DFC[Deskflow cliente]
    end
    subgraph NB[Notebook - mesa de trabalho]
        Script2[scripts/sexta-feira via SSH forçado]
        DFS[Deskflow servidor]
        Fone[Fone: áudio do PC]
        Scrcpy[scrcpy: janelas Android]
    end
    SF -->|SSH restrito| Script2
    Script1 -->|RTP áudio| Fone
    DFC <-->|teclado e mouse| DFS
    Script2 --> Scrcpy
    API -->|/visao pombo-correio| Visao[VisaoHub: janelas do Claude]
    Visao -->|claude -p| ClaudePC[Claude no PC]
    Bancada[Bancada tmux: painel + 4 raias] -->|missão + correio| Raias[Pesquisa agy · Edição claude · Desvios claude · Revisão agy]
    Bancada -->|resumo local| Ollama
    Visao -->|SSH claude visao + selo| Script2
    Scrcpy -->|adb sem fio| Tablet[Tablet / celular Android]
    SF -.->|experimental| VR[Expansão VR: Meta Quest 3 + 2 câmeras RTSP]
    style VR stroke-dasharray: 5 5
```

- [[Roadmap-Upgrade]] — projeto de evolução: rapidez e precisão, autoconsciência, permissões, tablet como rosto, modelos.
