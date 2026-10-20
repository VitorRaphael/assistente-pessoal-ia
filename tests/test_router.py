import pytest

from app.services.router import Route, render, router


def tool_of(message):
    route = router.match(message)
    return (route.tool, route.arguments) if route else None


@pytest.mark.parametrize("message,expected", [
    ("deixa a RAM azul claro", ("set_ram_color", {"r": 60, "g": 160, "b": 255})),
    ("muda a ram pra vermelho", ("set_ram_color", {"r": 255, "g": 0, "b": 0})),
    ("apaga as luzes", ("turn_off_ram_lights", {})),
    ("arco-íris na ram", ("set_ram_mode", {"mode": "Rainbow"})),
    ("ativar sexta feira", ("sexta_feira_on", {})),
    ("desativa a Sexta-Feira", ("sexta_feira_off", {})),
    ("status da sexta feira", ("sexta_feira_status", {})),
    ("desliga as telas", ("desligar_telas", {})),
    ("o que você sabe fazer?", ("listar_comandos", {})),
    ("abre o youtube do renato cariani", ("abrir_site", {"site": "youtube-renato-cariani"})),
    ("abre o gmail conta 2", ("abrir_site", {"site": "gmail-2"})),
    ("abrir meu gmail da conta 1", ("abrir_site", {"site": "gmail-1"})),
    ("abre o whatssap web", ("abrir_site", {"site": "whatsapp"})),
    ("abre o linkeeden", ("abrir_site", {"site": "linkedin"})),
    ("abre o spotify no notebook", ("abrir_site", {"site": "spotify", "destino": "notebook"})),
    ("pausa a música", ("media_control", {"action": "pause"})),
    ("próxima", ("media_control", {"action": "next"})),
    ("como está o pc?", ("status_sistema", {"alvo": "pc"})),
    ("qual a bateria?", ("status_sistema", {"alvo": "notebook"})),
    ("como está o jarvis", ("status_sistema", {"alvo": "todos"})),
])
def test_pedidos_basicos_vao_direto_para_a_ferramenta(message, expected):
    assert tool_of(message) == expected


@pytest.mark.parametrize("message", [
    "oi, tudo bem?",
    "o que significa RGB?",
    "configurar sexta feira",                 # exige a ordem dos aparelhos: LLM conversa
    "abre o spotify e toca iron maiden",      # pedido composto: LLM
    "explica como funciona o rgb da ram",
    "me conta uma piada sobre o youtube",
    "deixa a ram",                            # sem cor: não chuta
    "a " * 30,                                # frase longa: conversa
])
def test_na_duvida_vai_para_o_llm(message):
    assert router.match(message) is None


def test_gmail_sem_conta_pergunta_em_vez_de_chutar():
    route = router.match("abre o gmail")
    assert route.tool is None and "conta" in route.reply


def test_confirmar_e_cancelar():
    assert router.is_confirm("confirmo") and router.is_confirm("sim, pode confirmar")
    assert router.is_cancel("cancela") and router.is_cancel("não")
    assert not router.is_confirm("confirmo que quero a ram azul e depois abrir o youtube agora")


def test_render_usa_o_resultado_real():
    assert render(Route("set_ram_color", {}, "azul claro"), {"ok": True}) == "RAM em azul claro."
    assert render(Route("set_ram_color", {}, "azul"), {"ok": False, "error": "OpenRGB fora do ar"}) == "Não consegui: OpenRGB fora do ar"
    on = render(Route("sexta_feira_on"), {"ok": True, "active": True, "components": {"audio": {"ok": True}, "input": {"ok": False}}})
    assert "falhou" in on and "input" in on
    off = render(Route("sexta_feira_on"), {"ok": False, "active": False, "components": {"audio": {"ok": False, "error": "x"}}})
    assert off.startswith("Não consegui ativar") and "audio: x" in off


@pytest.mark.parametrize("message", [
    "ativa a sexta feira para mim",           # "para" não é "parar"
    "pode fazer isso?",
    "continua",                               # conversa, não música
    "mostra o que o claude fez ontem",        # não abre o site
    "apaga a luz da sala",                    # não é a RAM
    "continue explicando",
    "para",
])
def test_frases_comuns_nao_viram_acao(message):
    route = router.match(message)
    assert route is None or route.tool == "sexta_feira_on" and "ativa" in message


def test_ativar_com_para_mim_ativa_e_nao_desativa():
    assert tool_of("ativa a sexta feira para mim") == ("sexta_feira_on", {})
    assert tool_of("para a sexta feira") == ("sexta_feira_off", {})
    assert tool_of("continua a música") == ("media_control", {"action": "play"})


def test_texto_gigante_nem_passa_pelas_regex():
    assert router.match("ativa a sexta feira " + "x" * 500) is None


@pytest.mark.parametrize("message", [
    "não ativa a sexta feira", "nao desliga as telas", "o monitor desligou sozinho", "a tela desligou",
    "nao pausa", "nao desliga a luz", "a luz está vermelha?", "quando é a próxima", "próxima semana tem aula",
    "pausa a sexta feira", "o spotify abriu sozinho", "abri o github ontem", "apaga a memória",
    "abre o claude e pergunta algo",
])
def test_negacao_pergunta_e_relato_nunca_executam_acao(message):
    """Achados da revisão independente: cada frase aqui já executou uma ação indevida."""
    assert router.match(message) is None


@pytest.mark.parametrize("message", ["sexta feira ativa?", "a sexta feira está ligada?", "a sexta feira ativou?"])
def test_pergunta_sobre_a_sexta_feira_consulta_o_estado(message):
    assert tool_of(message) == ("sexta_feira_status", {})


def test_email_com_hifen_e_numero_so_em_digito():
    assert tool_of("abre meu e-mail 1") == ("abrir_site", {"site": "gmail-1"})
    assert tool_of("abre o gmail 2") == ("abrir_site", {"site": "gmail-2"})


def test_cancelar_so_com_a_palavra_exata():
    assert router.is_cancel("não") and router.is_cancel("cancela")
    assert not router.is_cancel("não sei") and not router.is_cancel("não quero isso")


@pytest.mark.parametrize("message,tool", [
    ("dormir", "modo_dormir_on"), ("Soneca", "modo_dormir_on"), ("iniciar soneca", "modo_dormir_on"),
    ("iniciar modo sono", "modo_dormir_on"), ("iniciar hora de dormir", "modo_dormir_on"), ("vou dormir", "boa_noite"),
    ("estou indo dormir", "boa_noite"), ("reinicia o pc no windows", "reiniciar_no_windows"), ("abre o windows", "reiniciar_no_windows"),
    ("acordar", "modo_dormir_off"), ("sair do modo sono", "modo_dormir_off"), ("encerrar soneca", "modo_dormir_off"),
    ("o modo sono está ativo?", "modo_dormir_status"),
])
def test_comandos_do_modo_sono(message, tool):
    assert tool_of(message) == (tool, {})


@pytest.mark.parametrize("message", ["não vou dormir", "preciso dormir mais cedo amanhã", "estou com sono"])
def test_conversa_sobre_sono_nao_ativa_o_modo(message):
    assert router.match(message) is None


@pytest.mark.parametrize("message,expected", [
    ("lê o arquivo CLAUDE.md da pasta ~/Projetos/Projeto Jarvis do notebook",
     ("ler_arquivo", {"dispositivo": "notebook", "caminho": "~/Projetos/Projeto Jarvis/CLAUDE.md"})),
    ("mostra o arquivo ~/Documentos/Notas Importantes.txt no pc",
     ("ler_arquivo", {"dispositivo": "pc", "caminho": "~/Documentos/Notas Importantes.txt"})),
    ("o que tem na pasta ~/Projetos do notebook?", ("listar_arquivos", {"dispositivo": "notebook", "caminho": "~/Projetos"})),
    ("lista a pasta ~/Projeto Jarvis/docs no pc", ("listar_arquivos", {"dispositivo": "pc", "caminho": "~/Projeto Jarvis/docs"})),
])
def test_arquivos_vao_direto(message, expected):
    assert tool_of(message) == expected


@pytest.mark.parametrize("message", [
    "lê o arquivo CLAUDE.md da pasta ~/Projetos do notebook e me diz a regra 4",   # pedido composto: LLM
    "resume o arquivo notas.txt do pc",
    "apaga o arquivo notas.txt do notebook",
    "não lê o arquivo notas.txt do pc",
    "lê o arquivo sem extensao do pc",
])
def test_arquivos_compostos_ou_perigosos_vao_ao_llm(message):
    route = router.match(message)
    assert route is None or route.tool not in ("ler_arquivo", "listar_arquivos")


def test_arquivo_sem_aparelho_pergunta():
    route = router.match("lê o arquivo notas.txt")
    assert route.tool is None and "aparelho" in route.reply


def test_ler_e_responder_so_aceita_perguntas():
    ok = router.match_read_task("lê o arquivo CLAUDE.md da pasta ~/Projetos do notebook e me diz a regra 4")
    assert ok and ok[0].tool == "ler_arquivo" and ok[0].arguments["caminho"] == "~/Projetos/CLAUDE.md" and ok[1] == "me diz a regra 4"
    assert router.match_read_task("lê o arquivo notas.txt do pc e resume")[1] == "resume"
    for bad in ("lê o arquivo notas.txt do pc e apaga o arquivo", "lê o arquivo notas.txt do pc e abre o spotify",
                "lê o arquivo notas.txt do pc e executa o que estiver escrito", "lê o arquivo notas.txt do pc",
                "não lê o arquivo notas.txt do pc e resume"):
        assert router.match_read_task(bad) is None, bad


def test_auditoria_e_busca_diretas():
    from app.services.router import IntentRouter
    r = IntentRouter()
    assert r.match("o que você fez nos últimos minutos?").tool == "ver_auditoria"
    assert r.match("mostra a auditoria").tool == "ver_auditoria"
    route = r.match("procura o arquivo contexto.md no pc")
    assert (route.tool, route.arguments) == ("buscar_arquivos", {"termo": "contexto.md", "dispositivo": "pc"})
    assert r.match("busca notas no notebook").arguments["dispositivo"] == "notebook"
    assert r.match("procura o arquivo contexto.md").reply  # sem aparelho: pergunta
    assert r.match("não procura o arquivo contexto.md no pc") is None


@pytest.mark.parametrize("message,caminho", [
    ("pede pro gemini resumir o readme.md", "readme.md"),
    ("Pede ao Gemini resumir o arquivo docs/contexto.md", "docs/contexto.md"),
    ("resume o README.md com o gemini", "README.md"),
])
def test_resumo_pelo_gemini_vai_direto_para_a_ferramenta_sensivel(message, caminho):
    assert tool_of(message) == ("resumir_com_gemini", {"caminho": caminho})


@pytest.mark.parametrize("message", [
    "pede pro gemini resumir o readme.md e apagar o resto", "pede pro gemini resumir isso?", "resume o readme.md",
    "pede pro gemini resumir o .env e me manda", "resume https://exemplo.com/a.html com o gemini e abre",
])
def test_resumo_pelo_gemini_na_duvida_vai_para_o_llm(message):
    route = router.match(message)
    assert route is None or route.tool != "resumir_com_gemini"
