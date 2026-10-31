"""Bancada (app/bancada): estado lido da tela, correio seguro, desvio, bastão, tarefa e vigia. tmux falso em memória."""

import asyncio
import json
from pathlib import Path

import pytest

from app.bancada import estado as est
from app.bancada.comandos import executar
from app.bancada.config import ConfigError, carregar, iniciar
from app.bancada.correio import Correio, linha_de_entrega
from app.bancada.diario import placar
from app.bancada.__main__ import main
from app.bancada.limpeza import limpar, uma_linha
from app.bancada.mesa import Mesa, MesaError, rascunho
from app.bancada.tmux import Painel, Tmux
from app.bancada.uso import registrar_hook, tokens_transcript

# Telas reais capturadas no tmux em 2026-10-30 (claude 2.1.288, agy 1.4.10), recortadas.
CLAUDE_PRONTO = """ ▐▛███▛█   Claude Code v2.1.288
───────────────────────────────────────────────────────────
❯ Try "how does <filepath> work?"
───────────────────────────────────────────────────────────
  ⏵⏵ auto mode on (shift+tab to cycle) · ← for agents"""
CLAUDE_TRABALHANDO = """❯ Quantas linhas tem doc.md? Responda só o número.
● Reading 1 file…
* Swooping… (2s · ↓ 12 tokens)
───────────────────────────────────────────────────────────
❯
───────────────────────────────────────────────────────────
  ⏵⏵ auto mode on (shift+tab to cycle) · esc to interrup…"""
CLAUDE_PERMISSAO = """● Write(teste2.txt)
 Create file
 teste2.txt
 Do you want to create teste2.txt?
 ❯ 1. Yes
   2. Yes, and switch to accept edits
   3. No
 Esc to cancel · Tab to amend"""
CLAUDE_CONFIANCA = """ Quick safety check: Is this a project you created or one
 you trust? (Like your own code, a well-known open source
 ❯ No, exit
   Yes, I trust this folder
 Enter to confirm · Esc to cancel"""
AGY_PRONTO = """  Gemini 4 Argon (Medium)
────────────────────────────────────────────────────────────
>
────────────────────────────────────────────────────────────
? for shortcuts                      Gemini 4 Argon · medium"""
AGY_TRABALHANDO = """> Crie o arquivo ola.txt com a palavra oi
⣽  Generating...
────────────────────────────────────────────────────────────
>
────────────────────────────────────────────────────────────
esc to cancel                        Gemini 4 Argon · medium"""
AGY_PERMISSAO = """● Ran (python3 -c 'print(40+2)') (ctrl+o to expand)
Requesting permission for:
   python3 -c 'print(40+2)'
Run this command?
> 1. Yes, run command
  4. No, cancel
  ↑/↓ Navigate · tab Amend · ctrl+g edit/expand command
esc to cancel                        Gemini 4 Argon · medium"""


class TmuxFalso(Tmux):
    """Painéis em memória: `telas[id]` é o que o painel mostra; `digitado` guarda o que a bancada escreveu."""

    def __init__(self):
        super().__init__(runner=self._runner_falso, pausa=0)
        self.paineis_ = {}
        self.digitado = []
        self.comandos = []
        self.opcoes = {}
        self.sessao_opcoes = {}
        self.aberta = True
        self.abas_ = {}
        self.marcas_aba = {}
        self.novas_abas = []

    def _runner_falso(self, args):
        self.comandos.append(list(args[3:]))
        return ""

    def add(self, pid, raia, tela, ativo=False, morto=False):
        self.paineis_[pid] = {"raia": raia, "tela": tela, "ativo": ativo, "morto": morto, "hist": tela}

    def existe(self, sessao):
        return self.aberta

    def disparar(self, *args):
        self.comandos.append(list(args))

    def tela_ativa(self, painel, historico=0):
        return self.tela(painel, historico)

    def abas(self, painel):
        return list(self.abas_.get(painel, []))

    def marcar_aba(self, painel, indice, texto):
        self.marcas_aba[(painel, indice)] = texto

    def nova_aba(self, painel, pasta, comando):
        self.novas_abas.append((painel, pasta, comando))
        return "2"

    def reiniciar_principal(self, painel, pasta, comando):
        self.comandos.append(["respawn-principal", painel])

    def matar_internos(self):
        self.comandos.append(["matar-internos"])

    def alvo(self, sessao):
        return "$1"

    def paineis(self, sessao):
        return [Painel(id=k, raia=v["raia"], ativo=v["ativo"], cliente=True, morto=v["morto"], comando="x")
                for k, v in self.paineis_.items()]

    def tela(self, painel, historico=0):
        return self.paineis_[painel]["hist" if historico else "tela"]

    def digitar(self, painel, linha):
        self.digitado.append((painel, linha))

    def opcao_painel(self, painel, nome, valor):
        self.opcoes[(painel, nome)] = valor

    def opcao_sessao(self, sessao, nome, valor):
        self.sessao_opcoes[nome] = valor

    def ler_opcao_sessao(self, sessao, nome):
        return self.sessao_opcoes.get(nome, "")


@pytest.fixture
def bancada(tmp_path):
    return carregar(tmp_path)   # sem .bancada/bancada.toml: o modelo padrão (4 raias)


@pytest.fixture
def mesa(bancada):
    t = TmuxFalso()
    t.add("%0", "", "painel")
    t.add("%1", "pesquisa", AGY_PRONTO)
    t.add("%2", "edicao", CLAUDE_PRONTO, ativo=True)
    t.add("%3", "desvios", CLAUDE_PRONTO)
    t.add("%4", "revisao", AGY_PRONTO)
    avisos = []
    m = Mesa(bancada, tmux=t, notificar=lambda titulo, corpo: avisos.append(titulo), assentar=0)
    m.avisos = avisos
    return m


# ---------------------------------------------------------------- estado
@pytest.mark.parametrize(("tela", "cli", "esperado"), [
    (CLAUDE_PRONTO, "claude", est.PRONTO),
    (CLAUDE_TRABALHANDO, "claude", est.TRABALHANDO),
    (CLAUDE_PERMISSAO, "claude", est.PERMISSAO),
    (CLAUDE_CONFIANCA, "claude", est.CONFIANCA),
    (AGY_PRONTO, "agy", est.PRONTO),
    (AGY_TRABALHANDO, "agy", est.TRABALHANDO),
    (AGY_PERMISSAO, "agy", est.PERMISSAO),   # o rodapé ainda diz "esc to cancel": permissão vence
])
def test_estado_lido_das_telas_reais(tela, cli, esperado):
    assert est.ler(tela, est.perfil(cli)) == esperado


def test_menu_de_pergunta_do_claude_trava_entregas():
    tela = "Qual opção?\n ❯ 1. Opção A\n   2. Opção B\n Enter to select · ↑/↓ to navigate · Esc to cancel"
    assert est.ler(tela, est.perfil("claude")) == est.PERGUNTA
    assert est.PERGUNTA in est.PRECISA_DE_VOCE


def test_texto_antigo_da_conversa_nao_dispara_estado():
    antigo = "Do you want to create x.txt?\n" + "\n".join(f"linha {i}" for i in range(40)) + "\n" + CLAUDE_PRONTO
    assert est.ler(antigo, est.perfil("claude")) == est.PRONTO


def test_shell_sem_marcador_usa_mudanca_de_tela_e_painel_morto_e_parado():
    assert est.ler("$ ls", est.perfil("bash"), mudou=True) == est.TRABALHANDO
    assert est.ler("$ ls", est.perfil("bash"), mudou=False) == est.PRONTO
    assert est.ler(CLAUDE_PRONTO, est.perfil("claude"), morto=True) == est.PARADO


def test_rascunho_na_caixa_de_entrada():
    assert not rascunho(CLAUDE_PRONTO)          # o "Try ..." é só a dica de fundo
    assert not rascunho(AGY_PRONTO)
    digitando = CLAUDE_PRONTO.replace('Try "how does <filepath> work?"', "corrige o teste de")
    assert rascunho(digitando)


# ---------------------------------------------------------------- limpeza
def test_limpar_tira_escapes_invisiveis_e_segredos():
    sujo = ("\x1b[31mvermelho\x1b[0m \x1b]52;c;ZXZpbA==\x07ok​ ‮oculto "
            "api_key=abc123 token: xyz sk-ant-AAAAAAAAAAAAAAAAAAAAAA AIza" + "B" * 35)
    limpo = limpar(sujo)
    assert "\x1b" not in limpo and "​" not in limpo and "‮" not in limpo
    assert "vermelho" in limpo and "ZXZpbA" not in limpo
    assert "abc123" not in limpo and "xyz" not in limpo and "sk-ant-AAAA" not in limpo and "AIzaBBB" not in limpo
    assert "api_key=***" in limpo


def test_uma_linha_nunca_tem_quebra_e_respeita_limite():
    texto = uma_linha("a\nb\r\nc " + "x" * 500, 50)
    assert "\n" not in texto and "\r" not in texto and len(texto) <= 50


# ---------------------------------------------------------------- config
def test_config_padrao_tem_quatro_raias_e_resolve_referencias(bancada):
    assert [r.id for r in bancada.raias] == ["pesquisa", "edicao", "desvios", "revisao"]
    assert [r.cli for r in bancada.raias] == ["agy", "claude", "claude", "agy"]   # revisora ≠ editora
    assert bancada.raia("2").id == "edicao" and bancada.raia("Conferir").id == "revisao"
    assert bancada.raia_desvios().id == "desvios"
    assert "ÚNICA raia que escreve" in bancada.raia("edicao").missao
    with pytest.raises(ConfigError):
        bancada.raia("9")


def test_iniciar_copia_modelo_e_config_propria_vale(tmp_path):
    iniciar(tmp_path)
    toml = tmp_path / ".bancada" / "bancada.toml"
    assert toml.exists() and (tmp_path / ".bancada" / "missoes" / "edicao.md").exists()
    toml.write_text(toml.read_text().replace('nome = "Bancada"', 'nome = "PVD"'))
    assert carregar(tmp_path).nome == "PVD"


def test_config_recusa_ia_sem_permissoes(tmp_path):
    (tmp_path / ".bancada").mkdir()
    for raia in ('modo = "bypassPermissions"', 'argumentos = ["--dangerously-skip-permissions"]'):
        (tmp_path / ".bancada" / "bancada.toml").write_text(f'[[raia]]\nid = "a"\nprograma = "claude"\n{raia}\n')
        with pytest.raises(ConfigError):
            carregar(tmp_path)


def test_raias_do_claude_editam_so_no_projeto_e_com_esforco_medio(mesa):
    cmd = mesa.comando_raia(mesa.b.raia("edicao"))
    assert "--permission-mode acceptEdits" in cmd and "--effort medium" in cmd


def test_config_invalida_e_recusada(tmp_path):
    (tmp_path / ".bancada").mkdir()
    (tmp_path / ".bancada" / "bancada.toml").write_text('[[raia]]\nid = "A b"\nprograma = "bash"\n')
    with pytest.raises(ConfigError):
        carregar(tmp_path)


# ---------------------------------------------------------------- comandos das raias
def test_comando_do_claude_tem_missao_hooks_e_trava_de_escrita(tmp_path, mesa):
    edicao = mesa.comando_raia(mesa.b.raia("edicao"))
    assert "--append-system-prompt" in edicao and "--settings" in edicao and "Bash(bancada enviar:*)" in edicao
    assert "--disallowedTools" not in edicao
    ajustes = json.loads((mesa.b.dados / "claude" / "edicao.json").read_text())
    assert "Stop" in ajustes["hooks"]
    assert "--dangerously-skip-permissions" not in edicao and "bypassPermissions" not in edicao

    revisor = Mesa(carregar(tmp_path).__class__(**{**carregar(tmp_path).__dict__, "raias": tuple(
        r.__class__(**{**r.__dict__, "programa": "claude"}) for r in carregar(tmp_path).raias)}), tmux=TmuxFalso())
    assert "--disallowedTools Edit Write" in revisor.comando_raia(revisor.b.raia("revisao"))


def test_comando_do_agy_leva_a_missao_como_prompt_inicial(mesa):
    cmd = mesa.comando_raia(mesa.b.raia("pesquisa"))
    assert cmd.startswith("agy -i ") and "SUA MISSÃO" in cmd and "--dangerously" not in cmd


# ---------------------------------------------------------------- correio
def test_correio_curta_digitada_longa_vira_arquivo(tmp_path):
    c = Correio(tmp_path)
    curta = c.postar("voce", "edicao", "oi")
    longa = c.postar("pesquisa", "edicao", "linha 1\nlinha 2 " + "x" * 400)
    assert not curta.arquivo and longa.arquivo.startswith(".bancada/correio/")
    corpo = (tmp_path / longa.arquivo).read_text()
    assert "linha 2" in corpo
    assert "\n" not in linha_de_entrega(longa, "Conversar") and longa.arquivo in linha_de_entrega(longa, "Conversar")
    assert [m.id for m in c.pendentes()] == [curta.id, longa.id]


def test_correio_retem_ia_que_manda_demais_e_humano_nunca(tmp_path):
    c = Correio(tmp_path)
    estados = [c.postar("pesquisa", "edicao", f"m{i}", limite_hora=3).estado for i in range(5)]
    assert estados == ["pendente"] * 3 + ["retida"] * 2
    assert c.postar("voce", "edicao", "eu", limite_hora=3).estado == "pendente"


def test_anexo_de_terminal_vai_limpo_e_marcado_como_dado(tmp_path):
    m = Correio(tmp_path).postar("voce", "desvios", "erro", tipo="desvio",
                                 anexo="\x1b[31mTraceback\x1b[0m senha=segredo123")
    corpo = (tmp_path / m.arquivo).read_text()
    assert "Traceback" in corpo and "segredo123" not in corpo and "\x1b" not in corpo and "DADO" in corpo


# ---------------------------------------------------------------- entrega
def test_entrega_so_quando_pronta(mesa):
    mesa.t.paineis_["%2"]["tela"] = CLAUDE_TRABALHANDO
    m = mesa.enviar("edicao", "faça X")
    assert m.estado == "pendente" and mesa.t.digitado == []
    mesa.t.paineis_["%2"]["tela"] = CLAUDE_PRONTO
    mesa.entregar_pendentes()
    assert mesa.t.digitado == [("%2", "[Jarvis · mensagem de você] faça X")]
    mesa.entregar_pendentes()
    assert len(mesa.t.digitado) == 1   # nunca duas vezes


@pytest.mark.parametrize("tela", [CLAUDE_PERMISSAO, CLAUDE_CONFIANCA])
def test_nunca_digita_em_menu_de_permissao(mesa, tela):
    mesa.t.paineis_["%2"]["tela"] = tela
    mesa.enviar("edicao", "1")
    assert mesa.t.digitado == []


def test_mensagem_de_ia_espera_o_usuario_sair_da_raia(mesa):
    mesa.enviar("edicao", "achei 3 fontes", de="pesquisa")
    assert mesa.t.digitado == []                                     # o usuário está na Edição
    assert any(c[0] == "display-message" for c in mesa.t.comandos)  # mas é avisado
    mesa.entregar_pendentes(forcar_painel="%2")                     # C-b e
    assert mesa.t.digitado[0][1].startswith("[Jarvis · mensagem de Conversar]")


def test_mensagem_de_ia_nao_atropela_rascunho(mesa):
    mesa.t.paineis_["%2"]["ativo"] = False
    mesa.t.paineis_["%2"]["tela"] = CLAUDE_PRONTO.replace('Try "how does <filepath> work?"', "meu texto pela met")
    mesa.enviar("edicao", "oi", de="pesquisa")
    assert mesa.t.digitado == []


def test_raia_nao_manda_para_si(mesa):
    with pytest.raises(MesaError):
        mesa.enviar("edicao", "x", de="edicao")


# ---------------------------------------------------------------- desvio, bastão, tarefa
def test_desvio_leva_o_erro_e_nao_toca_a_origem(mesa):
    mesa.t.paineis_["%2"]["hist"] = "Traceback: KeyError 'x'"
    m = mesa.desvio("o teste quebrou", origem_painel="%2")
    assert m.para == "desvios" and m.tipo == "desvio"
    assert "KeyError" in (mesa.b.pasta / m.arquivo).read_text()
    assert [p for p, _ in mesa.t.digitado] == ["%3"]                 # só a raia Desvios recebeu
    assert "bancada enviar --para edicao" in (mesa.b.pasta / m.arquivo).read_text()


def test_desvio_sem_origem_usa_a_ultima_raia_vista(mesa):
    mesa.t.sessao_opcoes["@bancada_ultima"] = "pesquisa"
    m = mesa.desvio("verifique isso")
    assert "Origem: raia Conversar" in m.texto


def test_bastao_leva_contexto_para_outra_ia(mesa):
    mesa.t.paineis_["%2"]["hist"] = "estado do trabalho: metade feita"
    m = mesa.passar("edicao", "desvios", "cota do Claude acabando")
    assert m.tipo == "bastao" and "metade feita" in (mesa.b.pasta / m.arquivo).read_text()


def test_tarefa_escreve_estado_compartilhado_e_da_largada(mesa):
    enviadas = mesa.tarefa("Pesquisar e escrever um resumo sobre tmux", "3 fontes e revisão aprovada")
    tarefa = (mesa.b.dados / "TAREFA.md").read_text()
    assert "Pesquisar e escrever" in tarefa and "3 fontes" in tarefa and "Só a raia Conferir declara" in tarefa
    assert sorted(m.para for m in enviadas) == ["edicao", "pesquisa"]


def test_status_guarda_as_ultimas_linhas(mesa):
    for i in range(25):
        mesa.status("edicao", f"passo {i}")
    linhas = (mesa.b.dados / "status" / "edicao.md").read_text().splitlines()
    assert len(linhas) == 20 and linhas[-1].endswith("passo 24")


# ---------------------------------------------------------------- vigia
def test_vigia_registra_transicoes_avisa_e_rotula(mesa):
    mesa.b = mesa.b.__class__(**{**mesa.b.__dict__, "aviso_precisa": True})   # aviso no desktop ligado pelo usuário
    mesa.tick()
    mesa.t.paineis_["%1"]["tela"] = AGY_TRABALHANDO
    mesa.tick()
    mesa.t.paineis_["%1"]["tela"] = AGY_PERMISSAO
    situacoes, _ = mesa.tick()
    pesquisa = next(s for s in situacoes if s.raia.id == "pesquisa")
    assert pesquisa.estado == est.PERMISSAO
    assert mesa.avisos == ["Bancada · Conversar precisa de você"]
    assert mesa.t.opcoes[("%1", "@bancada_nivel")] == "alerta"
    assert "permissão" in mesa.t.opcoes[("%1", "@bancada_rotulo")]
    mesa.t.paineis_["%1"]["tela"] = AGY_TRABALHANDO
    mesa.tick()
    mesa.t.paineis_["%1"]["tela"] = AGY_PRONTO
    _, terminaram = mesa.tick()
    assert [r.id for r, _ in terminaram] == ["pesquisa"]


def test_sem_notificacao_do_sistema_por_padrao(mesa):
    """Decisão do usuário (2026-10-30): nada de notificação automática; o estado fica na borda e no painel."""
    assert mesa.b.aviso_precisa is False
    mesa.tick()
    mesa.t.paineis_["%1"]["tela"] = AGY_PERMISSAO
    mesa.tick()
    assert mesa.avisos == [] and mesa.t.opcoes[("%1", "@bancada_nivel")] == "alerta"
    for i in range(25):
        mesa.enviar("edicao", f"m{i}", de="pesquisa")   # retida também não vira notificação
    assert mesa.avisos == []


def test_cota_do_claude_aparece_no_rotulo_e_no_diario(mesa):
    tela = CLAUDE_PRONTO + "\n  You've used 94% of your session limit · resets 9:20pm (America/Sao_Paulo) · /upgrade"
    assert est.cota_usada(tela) == (94, "session")
    assert est.cota_usada(CLAUDE_PRONTO) is None
    mesa.t.paineis_["%2"]["tela"] = tela
    situacoes, _ = mesa.tick()
    assert next(s for s in situacoes if s.raia.id == "edicao").cota == (94, "session")
    assert "cota 94%" in mesa.t.opcoes[("%2", "@bancada_rotulo")]
    mesa.tick()
    assert [e["usado"] for e in mesa.diario.todos() if e["tipo"] == "cota"] == [94]   # uma vez por faixa


def test_vigia_nao_avisa_o_que_voce_ja_esta_vendo(mesa):
    mesa.b = mesa.b.__class__(**{**mesa.b.__dict__, "aviso_precisa": True})
    mesa.tick()
    mesa.t.paineis_["%2"]["tela"] = CLAUDE_PERMISSAO   # a Edição é o painel ativo
    mesa.tick()
    assert mesa.avisos == []


def test_placar_soma_tempo_e_eventos():
    eventos = [
        {"ts": 0, "tipo": "estado", "raia": "edicao", "de": "pronto", "para": "trabalhando"},
        {"ts": 100, "tipo": "estado", "raia": "edicao", "de": "trabalhando", "para": "pronto"},
        {"ts": 110, "tipo": "estado", "raia": "edicao", "de": "pronto", "para": "permissão", "precisa": True},
        {"ts": 120, "tipo": "entregue", "de": "pesquisa", "para": "edicao"},
        {"ts": 130, "tipo": "desvio", "de": "edicao", "para": "desvios"},
    ]
    t = placar(eventos, agora=200)
    assert t["edicao"]["trabalhando_s"] == 100 and t["edicao"]["terminou"] == 1 and t["edicao"]["precisou"] == 1
    assert t["edicao"]["recebidas"] == 1 and t["pesquisa"]["enviadas"] == 1 and t["desvios"]["desvios"] == 1


# ---------------------------------------------------------------- uso
def test_tokens_do_transcript_sem_contar_duas_vezes(tmp_path):
    linhas = [
        {"type": "assistant", "requestId": "r1", "message": {"id": "m1", "usage": {"input_tokens": 10, "output_tokens": 5,
                                                                              "cache_read_input_tokens": 100}}},
        {"type": "assistant", "requestId": "r1", "message": {"id": "m1", "usage": {"input_tokens": 10, "output_tokens": 5}}},
        {"type": "user", "message": {"content": "oi"}},
        {"type": "assistant", "requestId": "r2", "message": {"id": "m2", "usage": {"input_tokens": 1, "output_tokens": 2,
                                                                              "cache_creation_input_tokens": 3}}},
    ]
    t = tmp_path / "s.jsonl"
    t.write_text("\n".join(json.dumps(x) for x in linhas) + "\nlixo\n")
    assert tokens_transcript(t) == {"entrada": 14, "saida": 7, "cache": 100}


def test_hook_registra_evento_e_ignora_lixo(tmp_path):
    registrar_hook(tmp_path, "edicao", json.dumps({"hook_event_name": "Stop", "transcript_path": "/x/s.jsonl"}))
    registrar_hook(tmp_path, "edicao", "não é json")
    eventos = (tmp_path / "eventos.jsonl").read_text().splitlines()
    assert len(eventos) == 1 and json.loads(eventos[0])["transcript"] == "/x/s.jsonl"


# ---------------------------------------------------------------- painel
def test_comandos_do_painel(mesa):
    assert executar(mesa, "m 2 revise a seção 3").startswith("✉ para Trabalhar")
    assert executar(mesa, "d deu erro no import").startswith("⚑ desvio para Erros")
    assert executar(mesa, "t escrever o resumo || revisão aprova").startswith("◎ tarefa criada")
    assert executar(mesa, "m 2").startswith("✖")
    assert executar(mesa, "zz").startswith("✖ comando desconhecido")


def test_painel_textual_monta_e_mostra_as_raias(mesa):
    from app.bancada.painel import PainelApp

    mesa.b = mesa.b.__class__(**{**mesa.b.__dict__, "resumo_local": False})

    async def rodar():
        app = PainelApp(mesa)
        async with app.run_test(size=(160, 9)) as pilot:
            await pilot.pause(0.3)
            assert app.query_one("#cmd") is not None and app.query_one("#linha") is not None
            await pilot.press("?", "enter")
            await pilot.pause(0.3)

    asyncio.run(rodar())


def test_script_existe_e_e_executavel():
    script = Path(__file__).resolve().parents[1] / "scripts" / "bancada"
    assert script.exists() and script.stat().st_mode & 0o111


def test_botoes_do_painel_abrem_tarefa_e_ajuda_em_popup(mesa):
    from textual.widgets import Button

    from app.bancada.painel import PainelApp

    mesa.b = mesa.b.__class__(**{**mesa.b.__dict__, "resumo_local": False})

    async def rodar():
        app = PainelApp(mesa)
        async with app.run_test(size=(160, 9)) as pilot:
            await pilot.pause(0.3)
            assert {b.id for b in app.query(Button)} == {"b-tarefa", "b-nova", "b-ajuda"}
            await pilot.click("#b-tarefa")
            await pilot.click("#b-nova")
            await pilot.click("#b-ajuda")
            await pilot.pause(0.5)

    asyncio.run(rodar())
    popups = [c for c in mesa.t.comandos if c[0] == "display-popup"]
    assert len(popups) == 3 and "tarefa" in popups[0][-1] and "--interativo" in popups[0][-1]
    assert "nova" in popups[1][-1] and "--interativo" in popups[1][-1] and popups[2][-1].endswith("ajuda --esperar")
    with pytest.raises(MesaError):
        mesa.popup("d")


def test_bordas_com_fundo_preto_e_guia_de_uso(mesa, capsys):
    from app.bancada.comandos import GUIA
    from app.bancada.mesa import COR

    mesa._aparencia("%1")
    opcoes = " ".join(" ".join(c) for c in mesa.t.comandos)
    assert f"fg={COR['borda']},bg={COR['fundo']}" in opcoes and f"fg={COR['azul']},bg={COR['fundo']}" in opcoes
    assert "#[default]" not in opcoes   # voltaria ao fundo do tema do terminal
    assert "bind-key ? display-popup" in " ".join(" ".join(c) for c in mesa.t.comandos)
    assert "Desvio" in GUIA and "Tarefa" in GUIA and "Conferir" in GUIA
    assert main(["ajuda"]) == 0 and "COMO USAR" in capsys.readouterr().out


def test_programa_ausente_vira_claude_com_aviso_e_pasta_inexistente_e_recusada(bancada, monkeypatch, capsys, tmp_path):
    from app.bancada import config as cfg

    monkeypatch.setattr(cfg.shutil, "which", lambda x, path=None: None if x == "agy" else "/usr/bin/" + x)
    b, avisos = cfg.sem_programas_ausentes(bancada)
    assert [r.cli for r in b.raias] == ["claude"] * 4 and len(avisos) == 2 and "agy" in avisos[0]
    assert not b.raia("revisao").pode_editar          # a trava de só leitura continua
    monkeypatch.setattr(cfg.shutil, "which", lambda x, path=None: "/usr/bin/" + x)
    assert cfg.sem_programas_ausentes(bancada)[1] == []
    assert main(["abrir", str(tmp_path / "caminho" / "do" / "projeto")]) == 1
    assert "não existe" in capsys.readouterr().err


def test_painel_compacto_deixa_o_resto_para_as_raias():
    from app.bancada.mesa import ALTURA_PAINEL

    assert ALTURA_PAINEL <= 2   # botões/comando 1 + mensagem 1


def test_pasta_pessoal_nao_engole_subpastas_e_pasta_dita_e_exata(tmp_path, monkeypatch):
    from app.bancada.config import DADOS, encontrar_pasta

    casa = tmp_path / "casa"
    (casa / DADOS).mkdir(parents=True)
    projeto = casa / "Projeto"
    projeto.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: casa))
    assert encontrar_pasta(projeto) == projeto          # antes subia até ~/.bancada
    assert encontrar_pasta(casa) == casa
    (projeto / DADOS).mkdir()
    (projeto / "src").mkdir()
    assert encontrar_pasta(projeto / "src") == projeto  # dentro do projeto com bancada continua achando


def test_abrir_nova_encerra_a_mesa_velha_antes_de_criar(tmp_path, monkeypatch):
    from app.bancada import __main__ as m

    falso = TmuxFalso()
    monkeypatch.setattr(m, "Tmux", lambda *a, **k: falso)
    monkeypatch.setattr(m.Mesa, "abrir", lambda self, **k: True)
    monkeypatch.setattr(m, "sem_programas_ausentes", lambda b: (b, []))
    original = m.Mesa.__init__

    def init(self, b, *a, **k):
        original(self, b, tmux=falso)
    monkeypatch.setattr(m.Mesa, "__init__", init)
    assert m.main(["abrir", str(tmp_path), "--nova", "--sem-entrar"]) == 0
    assert ["kill-server"] in falso.comandos


def test_abrir_nova_encerra_a_mesa_quando_a_janela_fecha(tmp_path, monkeypatch):
    from app.bancada import __main__ as m

    falso = TmuxFalso()
    monkeypatch.setattr(m, "sem_programas_ausentes", lambda b: (b, []))
    original = m.Mesa.__init__
    monkeypatch.setattr(m.Mesa, "__init__", lambda self, b, *a, **k: original(self, b, tmux=falso))
    monkeypatch.setattr(m.Mesa, "abrir", lambda self, **k: True)
    monkeypatch.delenv("TMUX", raising=False)
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **k: type("R", (), {"returncode": 0})())
    assert m.main(["abrir", str(tmp_path), "--nova"]) == 0
    assert falso.comandos.count(["kill-server"]) == 2   # antes de abrir (limpa) e depois de sair (encerra)


def test_nome_da_raia_em_destaque_e_comando_tokens(mesa, capsys, monkeypatch):
    from app.bancada.mesa import _FORMATO_BORDA

    assert "#{@bancada_nome}" in _FORMATO_BORDA and "bg=#ffd75f#,fg=#000000#,bold" in _FORMATO_BORDA   # plaquinha colorida
    mesa.t.add("%2", "edicao", CLAUDE_PRONTO)
    mesa.tick()
    assert mesa.t.opcoes[("%2", "@bancada_nome")] == "✎ 2 TRABALHAR"
    assert main(["tokens", "--pasta", str(mesa.b.pasta)]) in (0, 1)


def test_erro_com_colchetes_nao_derruba_o_painel_e_resumo_do_ollama_vem_desligado(mesa, bancada):
    from textual.widgets import Static

    from app.bancada.painel import PainelApp

    assert bancada.resumo_local is False
    mesa.b = mesa.b.__class__(**{**mesa.b.__dict__, "resumo_local": False})

    async def rodar():
        app = PainelApp(mesa)
        async with app.run_test(size=(150, 3)) as pilot:
            await pilot.pause(0.2)
            app._linha("tmux falhou ['tmux', '-S', 'fg=#5fafff', '/x/bancada tarefa'] timed out")
            await pilot.pause(0.2)
            assert "fg=#5fafff" in str(app.query_one("#linha", Static).render())

    asyncio.run(rodar())


def test_painel_do_topo_volta_ao_tamanho_minimo_quando_o_tmux_o_estica(mesa):
    from app.bancada.mesa import ALTURA_PAINEL
    from app.bancada.tmux import Painel

    painel = Painel(id="%0", raia="", ativo=False, cliente=True, morto=False, comando="painel", altura=9)
    mesa.paineis = lambda: [painel]
    mesa.tick()
    assert ["resize-pane", "-t", "%0", "-y", str(ALTURA_PAINEL)] in mesa.t.comandos


def test_nova_sessao_vira_aba_da_raia_sem_dividir_a_tela(mesa):
    assert mesa.nova("edicao") == "2"
    assert mesa.t.novas_abas[0][0] == "%2" and "split-window" not in [c[0] for c in mesa.t.comandos]
    mesa.reiniciar("edicao")
    assert ["respawn-principal", "%2"] in mesa.t.comandos
    mesa.fechar()
    assert ["matar-internos"] in mesa.t.comandos


def test_aba_que_precisa_de_voce_marca_a_aba_e_avisa_na_raia(mesa):
    mesa.t.abas_["%2"] = [(2, CLAUDE_PERMISSAO, False)]
    mesa.tick()
    assert mesa.t.marcas_aba[("%2", 2)] == est.ICONE[est.PERMISSAO]
    assert "aba 2 precisa de você" in mesa.t.opcoes[("%2", "@bancada_rotulo")]
    assert mesa.t.opcoes[("%2", "@bancada_nivel")] == "alerta"
    mesa.t.abas_["%2"] = [(2, CLAUDE_PRONTO, False)]
    mesa.tick()
    assert mesa.t.marcas_aba[("%2", 2)] == ""


def test_comando_externo_abre_tmux_interno_com_abas_clicaveis(mesa):
    r = mesa.b.raia("edicao")
    cmd = mesa.comando_externo(r)
    assert cmd.startswith("exec tmux -L jarvis-lane-") and "new-session -A -s lane -n 1" in cmd
    conf = (mesa.b.dados / "interno" / "edicao.conf").read_text()
    assert "set -g prefix None" in conf and "MouseDown1StatusRight new-window" in conf and "＋ aba" in conf
    assert "window-status-current-format" in conf and "@bancada_nome" in conf


def test_fileiras_de_raias_ficam_com_a_mesma_altura_quando_a_tela_muda(mesa):
    from app.bancada.tmux import Painel

    def p(id_, raia, altura, topo):
        return Painel(id=id_, raia=raia, ativo=False, cliente=True, morto=False, comando="x", altura=altura, topo=topo)
    # painel 2 linhas, fileira de cima enorme (38) e a de baixo espremida (1): como na tela do usuário
    mesa.paineis = lambda: [p("%0", "", 2, 0), p("%1", "pesquisa", 38, 3), p("%2", "edicao", 38, 3),
                            p("%3", "desvios", 1, 42), p("%4", "revisao", 1, 42)]
    mesa.tick()
    assert ["resize-pane", "-t", "%1", "-y", "19"] in mesa.t.comandos
    mesa.t.comandos.clear()
    mesa.tick()   # tamanho da tela igual: não desfaz ajuste manual
    assert not [c for c in mesa.t.comandos if c[0] == "resize-pane"]
