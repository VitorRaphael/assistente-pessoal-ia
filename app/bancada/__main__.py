"""Linha de comando da bancada: `bancada <comando>` (atalho em scripts/bancada)."""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from .config import ConfigError, carregar, encontrar_pasta, iniciar, sem_programas_ausentes
from .correio import HUMANO
from .diario import placar
from .limpeza import uma_linha
from .mesa import Mesa, MesaError
from .tmux import SOCKET, Tmux, TmuxError


def _pasta(args) -> Path:
    bruto = getattr(args, "pasta", None) or os.environ.get("BANCADA_DIR") or os.getcwd()
    return encontrar_pasta(Path(bruto))


def _carregar(pasta: Path):
    """Config já adaptada a esta máquina (programa ausente → claude). Todo subcomando passa por aqui, para o painel e a mesa concordarem."""
    return sem_programas_ausentes(carregar(pasta))


def _mesa(args) -> Mesa:
    return Mesa(_carregar(_pasta(args))[0])


def _perguntar(texto: str) -> str:
    try:
        return input(texto).strip()
    except (EOFError, KeyboardInterrupt):
        return ""


def _mostrar_raias(mesa: Mesa) -> None:
    print("  ".join(f"{mesa.b.numero(r)} {r.icone} {r.titulo}" for r in mesa.b.raias))


def _fim_popup(texto: str) -> None:
    """No popup, a resposta fica visível por um instante antes de fechar."""
    print(texto)
    time.sleep(1.4)


def cmd_ajuda(args) -> int:
    from .comandos import GUIA
    print(GUIA)
    if args.esperar:   # dentro do popup: fica na tela até uma tecla
        input("\n[Enter para fechar] ")
    return 0


def cmd_abrir(args) -> int:
    pasta = Path(args.pasta or os.getcwd()).expanduser().resolve()
    if not pasta.is_dir():
        raise MesaError(f"a pasta {pasta} não existe. Use o caminho REAL do seu projeto (ex.: bancada abrir ~/Projeto-jarvis).")
    if args.iniciar:
        print(f"modelo copiado: {iniciar(pasta)}")
    config, avisos = _carregar(pasta if args.pasta else encontrar_pasta(pasta))   # pasta dita = exatamente ela
    for aviso in avisos:
        print(f"⚠ {aviso}")
    mesa = Mesa(config)
    if args.nova:   # recomeço limpo: some qualquer mesa velha (de outra pasta, com raias antigas) deste servidor próprio da bancada
        try:
            mesa.t.cmd("kill-server")
        except TmuxError:
            pass   # nada aberto
        mesa.t.matar_internos()   # e o tmux interno (abas) de cada raia
    largura, altura = os.get_terminal_size() if sys.stdout.isatty() else (200, 50)
    criou = mesa.abrir(largura=largura, altura=max(altura - 1, 30))
    print(f"bancada {'criada' if criou else 'já aberta'}: {mesa.sessao} ({mesa.b.pasta})")
    if args.sem_entrar:
        return 0
    if SOCKET in os.environ.get("TMUX", ""):
        mesa.t.cmd("switch-client", "-t", f"={mesa.sessao}")
        return 0
    # Fundo do terminal preto enquanto a mesa está aberta (acaba com o roxo do tema na barra e nas bordas); volta ao sair.
    tty = sys.stdout.isatty()
    if tty:
        sys.stdout.write("\033]11;#000000\007")
        sys.stdout.flush()
    if args.nova:   # fechar a janela do terminal manda SIGHUP: vira saída normal para o `finally` encerrar a mesa
        signal.signal(signal.SIGHUP, lambda *_: sys.exit(129))
    try:
        return subprocess.run(["tmux", "-L", SOCKET, "attach-session", "-t", f"={mesa.sessao}"]).returncode
    finally:
        if tty:
            sys.stdout.write("\033]111\007")
            sys.stdout.flush()
        if args.nova:
            signal.signal(signal.SIGHUP, signal.SIG_DFL)
        if args.nova:   # mesa do ícone vive só enquanto a janela está aberta: fechou, encerrou; o próximo clique abre limpa
            try:
                mesa.t.cmd("kill-server")
            except TmuxError:
                pass
            mesa.t.matar_internos()


def cmd_painel(args) -> int:
    from .painel import rodar   # Textual só carrega quando o painel abre

    rodar(_mesa(args))
    return 0


def cmd_enviar(args) -> int:
    mesa = _mesa(args)
    de = HUMANO if args.interativo else (args.de or os.environ.get("BANCADA_RAIA") or HUMANO)
    para, texto = args.para, " ".join(args.texto).strip()
    if args.interativo:
        _mostrar_raias(mesa)
        para = para or _perguntar("✉ Para qual raia? ")
        texto = texto or _perguntar("Mensagem: ")
        if not para or not texto:
            _fim_popup("cancelado")
            return 1
    elif not texto and not sys.stdin.isatty():
        texto = sys.stdin.read()
    if not para:
        raise MesaError("diga --para <raia>")
    m = mesa.enviar(para, texto, de=de)
    resposta = f"✉ {m.id} para {mesa.b.raia(m.para).titulo}: {m.estado}"
    _fim_popup(resposta) if args.interativo else print(resposta)
    return 0


def cmd_desvio(args) -> int:
    mesa = _mesa(args)
    nota = " ".join(args.texto).strip()
    if not nota:
        origem = mesa.raia_do_painel(args.de_painel) if args.de_painel else None
        print(f"⚑ Desvio{f' a partir de {origem.titulo}' if origem else ''}: o fim da tela vai junto; a raia de origem não é tocada.")
        nota = _perguntar("O que aconteceu / o que fazer? ")
        if not nota:
            _fim_popup("cancelado")
            return 1
    m = mesa.desvio(nota, origem_painel=args.de_painel or "")
    _fim_popup(f"⚑ enviado para {mesa.b.raia(m.para).titulo} ({m.estado})")
    return 0


def cmd_passar(args) -> int:
    mesa = _mesa(args)
    de = args.de or (mesa.raia_do_painel(args.de_painel).id if args.de_painel and mesa.raia_do_painel(args.de_painel) else "")
    para, nota = args.para, " ".join(args.nota).strip()
    if args.interativo:
        _mostrar_raias(mesa)
        de = de or _perguntar("⇄ Passar o bastão DE qual raia? ")
        para = para or _perguntar(f"De {mesa.b.raia(de).titulo} PARA qual raia? ")
        nota = nota or _perguntar("Nota (opcional): ")
    if not de or not para:
        _fim_popup("cancelado")
        return 1
    m = mesa.passar(de, para, nota)
    _fim_popup(f"⇄ bastão para {mesa.b.raia(m.para).titulo} ({m.estado})")
    return 0


def cmd_tarefa(args) -> int:
    mesa = _mesa(args)
    objetivo, criterio = " ".join(args.objetivo).strip(), args.criterio or ""
    if args.interativo or not objetivo:
        objetivo = objetivo or _perguntar("◎ Objetivo da tarefa: ")
        criterio = criterio or _perguntar("Critério de pronto (opcional): ")
    if not objetivo:
        _fim_popup("cancelado")
        return 1
    enviadas = mesa.tarefa(objetivo, criterio)
    _fim_popup(f"◎ tarefa criada; largada para {', '.join(mesa.b.raia(m.para).titulo for m in enviadas) or 'ninguém'}")
    return 0


def cmd_status(args) -> int:
    raia = args.raia or os.environ.get("BANCADA_RAIA")
    if not raia:
        raise MesaError("rode dentro de uma raia ou use --raia")
    print(_mesa(args).status(raia, " ".join(args.texto)))
    return 0


def cmd_entregar(args) -> int:
    mesa = _mesa(args)
    entregues = mesa.entregar_pendentes(forcar_painel=args.painel or "")
    texto = f"✉ {len(entregues)} entregue(s)" if entregues else "✉ nada para entregar agora (raia ocupada ou fila vazia)"
    try:
        mesa.t.cmd("display-message", "-d", "3000", texto)
    except TmuxError:
        print(texto)
    return 0


def cmd_estado(args) -> int:
    mesa = _mesa(args)
    paineis = mesa.paineis()
    for r in mesa.b.raias:
        p = mesa.principal(r, paineis)
        estado = mesa.ler_estado(r, p)[0] if p else "sem painel"
        print(f"{mesa.b.numero(r)} {r.icone} {r.titulo:<10} {r.cli:<7} {estado}")
    for m in mesa.correio.pendentes():
        print(f"  ✉ fila: {m.de} → {m.para}: {uma_linha(m.texto, 70)}")
    return 0


def cmd_diario(args) -> int:
    for e in _mesa(args).diario.ultimos(args.n):
        hora = time.strftime("%H:%M:%S", time.localtime(e.get("ts", 0)))
        resto = {k: v for k, v in e.items() if k not in ("ts", "tipo")}
        print(f"{hora} {e.get('tipo', '?'):<9} {uma_linha(str(resto), 150)}")
    return 0


def cmd_placar(args) -> int:
    mesa = _mesa(args)
    tabela = placar(mesa.diario.todos())
    print(f"{'raia':<10} {'trabalhando':>11} {'terminou':>8} {'precisou':>8} {'receb.':>6} {'envio':>5} {'desvios':>7}")
    for r in mesa.b.raias:
        x = tabela.get(r.id, {})
        print(f"{r.titulo:<10} {int(x.get('trabalhando_s', 0)) // 60:>9}min {x.get('terminou', 0):>8} "
              f"{x.get('precisou', 0):>8} {x.get('recebidas', 0):>6} {x.get('enviadas', 0):>5} {x.get('desvios', 0):>7}")
    return 0


def cmd_tokens(args) -> int:
    from .estado import cota_usada
    from .uso import curto

    mesa = _mesa(args)
    usados = mesa._tokens_atuais()
    print(f"{'raia':<10} {'IA':<7} {'entrada':>9} {'saída':>9} {'cota':>6}")
    for r, p in ((r, mesa.principal(r)) for r in mesa.b.raias):
        t = usados.get(r.id, {})
        cota = cota_usada(mesa.t.tela(p.id)) if p is not None else None
        print(f"{r.titulo:<10} {r.cli:<7} {curto(t.get('entrada', 0)) if t else '-':>9} {curto(t.get('saida', 0)) if t else '-':>9} "
              f"{(str(cota[0]) + '%') if cota else '-':>6}")
    print("(entrada/saída: só raias claude; o agy não informa tokens. cota: o que a própria IA mostra na tela)")
    return 0


def cmd_simples(args) -> int:
    mesa = _mesa(args)
    if args.acao == "fechar":
        mesa.fechar()
    elif args.acao == "foco":
        mesa.foco(args.raia)
    elif args.acao == "reiniciar":
        mesa.reiniciar(args.raia)
    elif args.acao == "nova":
        if args.interativo:
            _mostrar_raias(mesa)
            raia = _perguntar("＋ Em qual raia? (número ou nome) ")
            programa = _perguntar("   Programa (Enter = o da raia · bash = terminal simples) ")
            if not raia:
                return 0
            _fim_popup(f"＋ novo terminal na raia {mesa.b.raia(raia).titulo}" if mesa.nova(raia, programa) else "")
            return 0
        raia = args.raia or (mesa.raia_do_painel(args.de_painel).id if args.de_painel and mesa.raia_do_painel(args.de_painel) else "")
        if not raia:
            raise MesaError("diga a raia (ou use C-b n dentro dela)")
        mesa.nova(raia, args.programa or "")
    return 0


def cmd_aba(args) -> int:
    _mesa(args).aba(args.de_painel or "", args.ref)
    return 0


def cmd_hook(_args) -> int:
    """Hook do Claude: nunca quebra a sessão da IA (sempre sai com 0)."""
    from .uso import registrar_hook

    try:
        pasta, raia = os.environ.get("BANCADA_DIR"), os.environ.get("BANCADA_RAIA", "")
        if pasta and raia:
            registrar_hook(Path(pasta) / ".bancada", raia, sys.stdin.read())
    except Exception:   # noqa: BLE001 - hook falho atrapalharia a IA; o diário só perde um evento
        pass
    return 0


def cmd_iniciar(args) -> int:
    print(f"modelo copiado: {iniciar(Path(args.pasta or os.getcwd()).resolve())} — edite as raias e missões lá.")
    return 0


def montar_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="bancada", description="Bancada do Jarvis: várias IAs em terminais, cada raia com uma missão.")
    sub = p.add_subparsers(dest="comando", required=True)

    def novo(nome: str, func, ajuda: str):
        s = sub.add_parser(nome, help=ajuda)
        s.add_argument("--pasta", help="pasta do projeto (padrão: atual / BANCADA_DIR)")
        s.set_defaults(func=func)
        return s

    s = novo("abrir", cmd_abrir, "abre (ou volta para) a bancada do projeto")
    s.add_argument("pasta_pos", nargs="?", metavar="pasta")
    s.add_argument("--iniciar", action="store_true", help="copia o modelo de raias/missões para .bancada/")
    s.add_argument("--sem-entrar", action="store_true", help="só cria, sem abrir a tela")
    s.add_argument("--nova", action="store_true", help="começa uma mesa limpa e a encerra ao fechar a janela (o ícone do menu usa isto)")
    s = novo("ajuda", cmd_ajuda, "explica como usar a mesa de trabalho e seus atalhos")
    s.add_argument("--esperar", action="store_true")
    s = novo("iniciar", cmd_iniciar, "copia o modelo (bancada.toml + missões) para .bancada/ do projeto")
    novo("painel", cmd_painel, "painel de controle (roda no topo da bancada)")
    s = novo("enviar", cmd_enviar, "manda uma mensagem a uma raia")
    s.add_argument("--para")
    s.add_argument("--de")
    s.add_argument("--de-painel", dest="de_painel")
    s.add_argument("--interativo", action="store_true")
    s.add_argument("texto", nargs="*")
    s = novo("desvio", cmd_desvio, "manda um erro lateral para a raia Erros, com o fim da tela de origem")
    s.add_argument("--de-painel", dest="de_painel")
    s.add_argument("texto", nargs="*")
    s = novo("passar", cmd_passar, "passa o bastão de uma raia para outra")
    s.add_argument("--de")
    s.add_argument("--para")
    s.add_argument("--de-painel", dest="de_painel")
    s.add_argument("--interativo", action="store_true")
    s.add_argument("nota", nargs="*")
    s = novo("tarefa", cmd_tarefa, "cria a .bancada/TAREFA.md e dá a largada")
    s.add_argument("--criterio")
    s.add_argument("--interativo", action="store_true")
    s.add_argument("objetivo", nargs="*")
    s = novo("status", cmd_status, "registra o progresso da raia (usado pelas IAs)")
    s.add_argument("--raia")
    s.add_argument("texto", nargs="+")
    s = novo("entregar", cmd_entregar, "entrega as mensagens na fila (C-b e)")
    s.add_argument("--painel")
    novo("estado", cmd_estado, "mostra o estado de cada raia")
    novo("tokens", cmd_tokens, "tokens usados e cota de cada raia")
    s = novo("diario", cmd_diario, "linha do tempo da bancada")
    s.add_argument("-n", type=int, default=30)
    novo("placar", cmd_placar, "medidas por raia (tempo trabalhando, avisos, mensagens, desvios)")
    for acao in ("fechar", "foco", "reiniciar", "nova"):
        s = novo(acao, cmd_simples, f"{acao} (raia)")
        s.set_defaults(acao=acao)
        if acao != "fechar":
            s.add_argument("raia", nargs="?", default="")
        if acao == "nova":
            s.add_argument("programa", nargs="?", default="")
            s.add_argument("--de-painel", dest="de_painel")
            s.add_argument("--interativo", action="store_true")
    s = novo("aba", cmd_aba, "troca de aba na raia (+ próxima, - anterior, ou o número)")
    s.add_argument("--de-painel", dest="de_painel")
    s.add_argument("ref")
    sub.add_parser("hook", help="(interno) hook do Claude").set_defaults(func=cmd_hook)
    return p


def main(argv: list[str] | None = None) -> int:
    args = montar_parser().parse_args(argv)
    if getattr(args, "pasta_pos", None):
        args.pasta = args.pasta_pos
    try:
        return args.func(args)
    except (MesaError, ConfigError, TmuxError, ValueError) as e:
        print(f"✖ {e}", file=sys.stderr)
        if getattr(args, "interativo", False) or getattr(args, "de_painel", None):
            time.sleep(2)
        return 1


if __name__ == "__main__":
    sys.exit(main())
