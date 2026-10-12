"""Suíte de avaliação do roteador: frases reais (como o usuário fala) e o que se espera.

Esperado: (ferramenta, argumentos) para execução direta; None para "vai para o LLM".
Categorias medem coisas diferentes: `direto` (tem que rotear), `llm` (não pode rotear:
falso positivo é pior que ir ao LLM), `variacao` (erros de digitação e jeitos de falar).
"""

DIRETO = [
    ("deixa a ram verde", ("set_ram_color", {"r": 0, "g": 255, "b": 0})),
    ("coloca a luz da memória em roxo", ("set_ram_color", {"r": 128, "g": 0, "b": 255})),
    ("liga o arco iris na ram", ("set_ram_mode", {"mode": "Rainbow"})),
    ("apagar as luzes da ram", ("turn_off_ram_lights", {})),
    ("desligar luz", ("turn_off_ram_lights", {})),
    ("ativa a sexta feira", ("sexta_feira_on", {})),
    ("iniciar sexta-feira", ("sexta_feira_on", {})),
    ("desativar sexta feira", ("sexta_feira_off", {})),
    ("encerra a sexta feira", ("sexta_feira_off", {})),
    ("desliga as telas", ("desligar_telas", {})),
    ("apaga as telas", ("desligar_telas", {})),
    ("lista os comandos", ("listar_comandos", {})),
    ("quais comandos você tem?", ("listar_comandos", {})),
    ("abre o spotify", ("abrir_site", {"site": "spotify"})),
    ("abrir youtube", ("abrir_site", {"site": "youtube"})),
    ("abre o github", ("abrir_site", {"site": "github"})),
    ("abre o gemini", ("abrir_site", {"site": "gemini"})),
    ("abre o claude", ("abrir_site", {"site": "claude"})),
    ("abre o gmail conta 1", ("abrir_site", {"site": "gmail-1"})),
    ("abrir gmail 2", ("abrir_site", {"site": "gmail-2"})),
    ("abre o youtube no notebook", ("abrir_site", {"site": "youtube", "destino": "notebook"})),
    ("pausar", ("media_control", {"action": "pause"})),
    ("pausa a música", ("media_control", {"action": "pause"})),
    ("próxima música", ("media_control", {"action": "next"})),
    ("volta a música", ("media_control", {"action": "previous"})),
    ("como está o notebook?", ("status_sistema", {"alvo": "notebook"})),
    ("status do pc", ("status_sistema", {"alvo": "pc"})),
    ("como está tudo?", ("status_sistema", {"alvo": "todos"})),
]

VARIACAO = [
    ("abre o whatsapp", ("abrir_site", {"site": "whatsapp"})),
    ("abre o zap web", ("abrir_site", {"site": "whatsapp"})),
    ("abre o linkedin", ("abrir_site", {"site": "linkedin"})),
    ("abre o linkdin", ("abrir_site", {"site": "linkedin"})),
    ("ABRE O SPOTIFY", ("abrir_site", {"site": "spotify"})),
    ("abre o spotifai", ("abrir_site", {"site": "spotify"})),
    ("ativar setxa feira", ("sexta_feira_on", {})),
    ("sesta feira ativar", ("sexta_feira_on", {})),
    ("deixa a ram vermelha", ("set_ram_color", {"r": 255, "g": 0, "b": 0})),
    ("ram azul", ("set_ram_color", {"r": 0, "g": 0, "b": 255})),
]

LLM = [
    "oi",
    "bom dia, jarvis",
    "me explica o que é uma rede neural",
    "o que é o spotify?",
    "como eu abro o youtube?",
    "não abre o spotify",
    "eu abri o gmail ontem",
    "você abriu o youtube?",
    "abre o spotify e depois pausa a música e liga a ram azul",
    "escreve um e-mail para o gmail do meu chefe",
    "qual a diferença entre ram e memória de vídeo?",
    "me ajuda a configurar a sexta feira",
    "a sexta feira é um filme?",
    "pode me contar uma história",
    "quanto é 2 mais 2",
    "resume o que fizemos ontem",
    "tenho que pausar o trabalho e descansar",
    "o youtube do renato cariani é bom?",
    "desliga",
    "liga",
]
