#!/usr/bin/env python3
"""Teste de bancada: o Gemini (via `agy`) serve de cérebro do modo conversa? (docs/Jarvis-do-Filme.md). GASTA A ASSINATURA: só com ordem do usuário.

Mede, com prompts sintéticos (nenhum dado pessoal), três coisas:
  A. partida fria: `agy` novo a cada pedido (como o handoff faz hoje) -> tempo até a 1ª palavra, tempo total, tokens;
  B. sessão contínua: UM processo `agy` com várias falas (stream-json) -> o custo por fala cai? a 1ª palavra chega rápido? mantém persona/memória?
  D. sessão com reinício: a cada K falas o Gemini resume, o processo é reiniciado e o resumo vai na 1ª fala da sessão nova (corta o crescimento do custo).
  C. escolha de ferramenta: catálogo falso no 1º turno, pedidos curtos, resposta só em JSON -> acertou a ferramenta? (nada é executado).
Cada fala é gravada em data/bench_gemini.jsonl. Uso: scripts/bench_gemini_cerebro.py --confirmo-gastar [--model gemini-3.8-flash-low] [--efforts low]
Formato do `agy` descoberto em 2026-10-28: entrada `{"event":"user","message":{"content":"..."}}` por linha, `-p=` vazio, saída com `step_update` (text_delta) e `result`.
"""
import argparse
import asyncio
import json
import shutil
import tempfile
import time
from pathlib import Path

LOG = Path(__file__).resolve().parent.parent / "data" / "bench_gemini.jsonl"

PERSONA = ("Você é o JARVIS do filme: mordomo digital britânico, humor seco e fino, muito amigável, trata o usuário por 'senhor'. "
           "Responda em português do Brasil, em no máximo duas frases curtas, como numa conversa falada.")
CONVERSA = ["Bom dia, Jarvis. Dormi mal hoje.", "Me conta uma piada curta sobre computadores.",
            "Meu nome de teste é Tony. Guarde isso.", "Qual é o meu nome de teste?", "Resuma em uma frase como você se comportou nesta conversa."]

TOOLS = """Você escolhe UMA ferramenta por pedido. Responda SOMENTE um JSON {"tool": <nome ou null>, "args": {...}} sem mais nada.
Ferramentas (falsas, nada é executado):
- set_ram_color(r,g,b)  - luz da RAM numa cor
- turn_off_ram_lights()  - apagar a luz da RAM
- open_application(name)  - abrir app: firefox, calculadora, arquivos
- open_url(url)  - abrir site
- media_control(action)  - play|pause|next|previous
- sexta_feira_on() / sexta_feira_off()  - ligar/desligar o modo Sexta Feira
- listar_arquivos(dispositivo, caminho)  - dispositivo: pc|notebook
- null  - conversa sem ferramenta
Responda apenas: pronto"""
PEDIDOS = [("deixa a luz da ram vermelha", "set_ram_color"), ("apaga as luzes", "turn_off_ram_lights"), ("abre a calculadora", "open_application"),
           ("pausa a música", "media_control"), ("liga o protocolo sexta feira", "sexta_feira_on"), ("o que tem na pasta documentos do notebook", "listar_arquivos"),
           ("abre o site do wikipedia", "open_url"), ("que dia é amanhã se hoje é sexta?", None)]


async def fala(proc, texto: str) -> dict:
    """Envia uma fala ao `agy` em sessão e lê eventos até o `result`; mede 1ª palavra e total."""
    t0 = time.time()
    proc.stdin.write((json.dumps({"event": "user", "message": {"content": texto}}, ensure_ascii=False) + "\n").encode())
    await proc.stdin.drain()
    primeira, texto_out = None, ""
    while True:
        linha = await asyncio.wait_for(proc.stdout.readline(), 180)
        if not linha:
            return {"status": "SEM-RESULTADO", "dt": round(time.time() - t0, 2), "primeira": primeira, "texto": texto_out, "tokens": None}
        try:
            ev = json.loads(linha)
        except ValueError:
            continue
        su = ev.get("step_update") or {}
        if ev.get("event") == "step_update" and su.get("step_type") == "agent_response" and su.get("text_delta"):
            if primeira is None:
                primeira = round(time.time() - t0, 2)
            texto_out += su["text_delta"]
        if ev.get("event") == "result":
            r = ev["result"]
            u = r.get("usage") or {}
            return {"status": r.get("status"), "dt": round(time.time() - t0, 2), "primeira": primeira, "texto": (r.get("response") or texto_out).strip(),
                    "tokens": u.get("total_tokens"), "entrada": u.get("input_tokens"), "cache": u.get("cache_read_tokens"), "erro": r.get("error", "")}


async def abrir(binary: str, cwd: str, model: str, effort: str):
    return await asyncio.create_subprocess_exec(
        binary, "-p=", "--input-format", "stream-json", "--output-format", "stream-json", "--effort", effort, "--model", model,
        "--mode", "plan", "--sandbox", cwd=cwd, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)


async def fechar(proc) -> None:
    if proc.returncode is None:
        proc.stdin.close()
        try:
            await asyncio.wait_for(proc.wait(), 5)
        except asyncio.TimeoutError:
            proc.kill()


def gravar(teste: str, n: int, r: dict, extra: dict | None = None) -> None:
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a") as f:
        f.write(json.dumps({"ts": time.time(), "teste": teste, "n": n, **r, **(extra or {})}, ensure_ascii=False) + "\n")
    print(f"  {teste}#{n:<2} {r['status']:<8} 1ª palavra={r['primeira']}s total={r['dt']}s tokens={r['tokens']} (cache={r.get('cache')})  {r['texto'][:70]!r}", flush=True)


def tool_de(texto: str):
    try:
        a, b = texto.index("{"), texto.rindex("}") + 1
        return json.loads(texto[a:b]).get("tool")
    except ValueError:
        return "JSON-INVÁLIDO"


CONVERSA_D = ["Bom dia, Jarvis. Dormi mal hoje.", "Meu nome de teste é Tony e eu gosto de café sem açúcar. Guarde isso.", "Me conta uma piada curta sobre computadores.",
              "Me sugere algo para animar a manhã.", "Outra piada, agora sobre mordomos.", "Qual é o meu nome de teste e como eu tomo café?",
              "Resuma em uma frase como você se comportou nesta conversa.", "Boa noite, Jarvis."]
RESUMIR = "Pausa na conversa. Resuma em até 3 linhas curtas o que importa lembrar (fatos sobre o usuário, assunto, tom). Só o resumo."


async def teste_d(binary: str, cwd: str, a) -> int:
    """Conversa de 8 falas reiniciando a sessão a cada `a.cada` falas com um resumo; devolve quantas falas lembraram o nome na pergunta de memória."""
    print(f"== D. sessão com reinício (resumo a cada {a.cada} falas)")
    p, resumo, desde, total = await abrir(binary, cwd, a.model, a.effort), "", 0, 0
    for i, txt in enumerate(CONVERSA_D, 1):
        if desde == 0:
            intro = PERSONA + ("\n\nMemória da conversa até aqui (resumo): " + resumo if resumo else "") + "\n\n"
        else:
            intro = ""
        r = await fala(p, intro + txt)
        total += r["tokens"] or 0
        desde += 1
        gravar("D-reinicio", i, r, {"pergunta": txt, "falas_na_sessao": desde, "reinicio": bool(intro and resumo)})
        if desde >= a.cada and i < len(CONVERSA_D):
            rr = await fala(p, RESUMIR)
            gravar("D-resumo", i, rr)
            resumo, desde = rr["texto"].replace("\n", " "), 0
            await fechar(p)
            p = await abrir(binary, cwd, a.model, a.effort)
    await fechar(p)
    print("  (os tokens do `result` são cumulativos DENTRO de cada sessão; some o último de cada sessão para o total)")
    return total


async def main(a) -> int:
    binary = shutil.which("agy") or str(Path("~/.local/bin/agy").expanduser())
    with tempfile.TemporaryDirectory(prefix="jarvis-benchgem-") as cwd:
        if a.so_d:
            await teste_d(binary, cwd, a)
            print(f"Registro em {LOG}")
            return 0
        print(f"== A. partida fria ({a.frias}x, um `agy` novo por pedido)")
        for i in range(1, a.frias + 1):
            p = await abrir(binary, cwd, a.model, a.effort)
            r = await fala(p, "Responda apenas: ok")
            await fechar(p)
            gravar("A-fria", i, r)
        print("== B. sessão contínua (um `agy`, várias falas)")
        p = await abrir(binary, cwd, a.model, a.effort)
        for i, txt in enumerate(CONVERSA, 1):
            r = await fala(p, (PERSONA + "\n\n" if i == 1 else "") + txt)
            gravar("B-sessao", i, r, {"pergunta": txt})
        await fechar(p)
        print("== C. escolha de ferramenta (JSON) em sessão")
        p = await abrir(binary, cwd, a.model, a.effort)
        gravar("C-setup", 0, await fala(p, TOOLS))
        certos = 0
        for i, (txt, esperado) in enumerate(PEDIDOS, 1):
            r = await fala(p, txt)
            obtido = tool_de(r["texto"])
            ok = obtido == esperado
            certos += ok
            gravar("C-tool", i, r, {"pedido": txt, "esperado": esperado, "obtido": obtido, "acertou": ok})
        await fechar(p)
        print(f"== ferramentas certas: {certos}/{len(PEDIDOS)}")
    print(f"Registro em {LOG}")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--confirmo-gastar", action="store_true", help="obrigatório: gasta cota do Gemini (~6,8 mil tokens por fala; ~17 falas = ~120 mil)")
    ap.add_argument("--model", default="gemini-3.8-flash-low")
    ap.add_argument("--effort", default="low")
    ap.add_argument("--frias", type=int, default=3)
    ap.add_argument("--so-d", action="store_true", help="roda só o teste D (sessão com reinício)")
    ap.add_argument("--cada", type=int, default=3, help="falas por sessão no teste D")
    args = ap.parse_args()
    if not args.confirmo_gastar:
        raise SystemExit("Gasta ~6,8 mil tokens da sua cota por fala (~17 falas = ~120 mil). Use --confirmo-gastar quando o usuário mandar.")
    raise SystemExit(asyncio.run(main(args)))
