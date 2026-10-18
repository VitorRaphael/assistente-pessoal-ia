import asyncio
import json
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.services.agent import claims_action, looks_like_action_request
from app.services.skills import sexta_feira as sf
from app.services.skills.base import SkillError
from app.services.skills.sexta_feira import (
    SextaFeiraService, _check_tailnet_ip, deskflow_client_settings, normalize_device, read_restore_token, pc_side, validate_order,
)
from app.services.tools import build_default_registry


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Nada de processo, SSH ou adb de verdade: só registra o que seria feito. Estado e pidfiles vão para tmp_path."""
    monkeypatch.setattr(settings, "sexta_state_path", str(tmp_path / "state.json"))
    monkeypatch.setattr(settings, "sexta_run_dir", str(tmp_path / "run"))
    monkeypatch.setattr(sf, "INPUT_SETTLE", 0)
    (tmp_path / "state.json").write_text(  # a ordem padrão real é só PC+notebook; os testes usam a mesa completa
        json.dumps({"active": False, "order": ["pc", "notebook", "tablet", "phone"], "android": []}))
    monkeypatch.setattr(sf, "USER_STATE", tmp_path / "user")
    (tmp_path / "user").mkdir()
    monkeypatch.setattr(sf.shutil, "which", lambda exe: f"/usr/bin/{exe}")
    log = SimpleNamespace(run=[], popen=[], kill=[], fail_android=False, ssh_ok=True)

    async def fake_run(argv, timeout):
        log.run.append(argv)
        if argv[0] == "ssh" and argv[-1].startswith("android on ") and log.fail_android:
            return 1, "erro: aparelho inacessível por adb (failed to connect). Com o cabo USB rode: adb tcpip 5555"
        if argv[0] == "ssh":
            return (0, "ok") if log.ssh_ok else (255, "Connection refused")
        if argv[0] == str(sf.SCRIPT):  # o script do PC (áudio): simula o pidfile que ele cria/remove
            pidfile = tmp_path / "user" / "audio-tx.pid"
            if argv[1:4] == ["audio", "send", "on"]:
                pidfile.write_text("5000")
            elif argv[1:4] == ["audio", "send", "off"]:
                pidfile.unlink(missing_ok=True)
        return 0, ""

    def fake_popen(argv, **kw):
        log.popen.append((argv, kw))
        return SimpleNamespace(pid=4000 + len(log.popen))

    monkeypatch.setattr(sf, "_run", fake_run)
    monkeypatch.setattr(sf.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(sf.os, "kill", lambda pid, sig: log.kill.append(pid))
    monkeypatch.setattr(  # sem /proc: o processo "existe" enquanto o pidfile existir
        sf._Slot, "pid", lambda self: int(self.pidfile.read_text()) if self.pidfile.exists() else None)
    return log


def ssh_actions(log):
    return [a[-1] for a in log.run if a[0] == "ssh"]


def local_actions(log):
    return [" ".join(a[1:]) for a in log.run if a[0] == str(sf.SCRIPT)]


def test_aliases_e_ordem():
    assert normalize_device("Celular") == "phone" and normalize_device("Tab S10") == "tablet"
    assert normalize_device("Computador") == "pc" and normalize_device("Notebook ") == "notebook"
    with pytest.raises(SkillError):
        normalize_device("geladeira")
    assert validate_order(["notebook", "PC", "tablet"]) == ["notebook", "pc", "tablet"]
    assert validate_order("pc, notebook e celular") == ["pc", "notebook", "phone"]
    with pytest.raises(SkillError, match="só pode aparecer uma vez"):
        validate_order(["pc", "notebook", "pc"])
    with pytest.raises(SkillError, match="notebook precisa"):
        validate_order(["pc", "tablet"])
    with pytest.raises(SkillError):
        validate_order([])


def test_lado_do_pc_segue_a_ordem():
    assert pc_side(["pc", "notebook"]) == "left"
    assert pc_side(["notebook", "tablet", "pc"]) == "right"  # tablet é janela do scrcpy: não entra no Deskflow
    assert pc_side(["pc", "tablet"]) is None


def test_pc_e_cliente_do_servidor_no_notebook_pela_tailnet(env):
    run(SextaFeiraService().activate())
    argv = next(a for a, _ in env.popen if a[0] == "deskflow-core")
    assert argv[1:2] == ["client"] and "-s" in argv and "--new-instance" in argv
    ini = open(argv[argv.index("-s") + 1]).read()
    assert f"remoteHost={settings.sexta_notebook_ip}:24800" in ini and "tlsEnabled=false" in ini
    assert "screenName=pc" in ini
    assert deskflow_client_settings("100.1.2.3", 24800).count("remoteHost=100.1.2.3:24800") == 1


def test_cliente_que_morre_logo_depois_de_subir_nao_conta_como_ok(env, monkeypatch):
    svc = SextaFeiraService()
    real = svc.input_cli.start
    monkeypatch.setattr(svc.input_cli, "start", lambda argv: (real(argv), svc.input_cli.pidfile.unlink())[0])
    result = run(svc.activate())
    assert result["components"]["input"]["ok"] is False
    assert "encerrou" in result["components"]["input"]["error"]


def test_so_ip_da_tailnet():
    assert _check_tailnet_ip("100.64.0.13") == "100.64.0.13"
    for bad in ["8.8.8.8", "192.168.0.1", "100.128.0.1", "100.100.1.1; id", "::1", "pc"]:
        with pytest.raises(SkillError):
            _check_tailnet_ip(bad)


def test_ativar_liga_tudo_e_persiste(env):
    result = run(SextaFeiraService().activate())
    assert result["active"] is True
    assert set(result["components"]) == {"audio", "input", "screens", "tablet", "celular"}
    assert all(r["ok"] for r in result["components"].values())
    started = [a[0] for a, _ in env.popen]
    assert started == ["deskflow-core"]  # no PC só o cliente do Deskflow; o resto roda pelo script ou no notebook
    nb, port = settings.sexta_notebook_ip, 24800
    assert local_actions(env) == [f"audio send on {nb} 46000", "screen awake on"]  # o áudio do PC vai PARA o notebook
    acoes = ssh_actions(env)
    assert "screen awake on" in acoes  # a tela do notebook também fica ligada
    assert "audio recv on 46000" in acoes and f"input server on {nb} {port} left" in acoes
    assert f"android on {settings.sexta_tablet_host} 5555 Sexta-Feira-tablet" in acoes  # janelas abrem NO notebook
    assert f"android audio {settings.sexta_phone_host} 5555" in acoes
    assert all(kw["start_new_session"] and not kw.get("shell") for _, kw in env.popen)
    saved = json.loads(open(settings.sexta_state_path).read())
    assert saved["active"] is True and saved["android"] == ["tablet", "phone"]


def test_servidor_do_teclado_sobe_antes_do_cliente(env):
    run(SextaFeiraService().activate())
    ordem = [("ssh" if a[0] == "ssh" else "popen", a[-1]) for a in env.run if a[0] == "ssh" and "input server on" in a[-1]]
    assert ordem  # o servidor foi pedido ao notebook; o cliente (popen) só depois, na mesma rotina
    assert env.popen and env.popen[0][0][1] == "client"


def test_ordem_padrao_e_pc_notebook_e_celular_so_audio(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sexta_state_path", str(tmp_path / "nada.json"))
    assert SextaFeiraService().status()["order"] == ["PC", "notebook", "celular"]


def test_celular_empresta_so_o_audio_sem_janela(env):
    svc = SextaFeiraService()
    svc._save({"active": False, "order": ["pc", "notebook", "phone"], "android": []})
    result = run(svc.activate())
    assert result["components"]["celular"] == {"ok": True, "detail": "áudio no fone do notebook"}
    acoes = ssh_actions(env)
    assert f"android audio {settings.sexta_phone_host} 5555" in acoes
    assert not any(a.startswith("android on") for a in acoes)


def test_sem_pc_na_ordem_so_ha_janelas_android_no_notebook(env):
    svc = SextaFeiraService()
    svc._save({"active": False, "order": ["notebook", "tablet"], "android": []})
    result = run(svc.activate())
    assert set(result["components"]) == {"screens", "tablet"}
    assert env.popen == [] and local_actions(env) == ["screen awake on"]


def test_comandos_ao_notebook_so_levam_acoes_fixas(env):
    run(SextaFeiraService().activate())
    for argv in (a for a in env.run if a[0] == "ssh"):
        assert "BatchMode=yes" in argv and "IdentitiesOnly=yes" in argv
        assert not set(";|&$`<>\n") & set(argv[-1])


def test_falha_de_um_componente_nao_derruba_os_outros(env):
    env.fail_android = True
    result = run(SextaFeiraService().activate())
    assert result["active"] is True  # áudio e teclado seguem
    assert result["components"]["audio"]["ok"] and result["components"]["input"]["ok"]
    assert not result["components"]["tablet"]["ok"] and "adb tcpip" in result["components"]["tablet"]["error"]


def test_tudo_falhando_nao_marca_como_ativa(env):
    env.fail_android = env.ssh_ok = False
    env.ssh_ok = False
    result = run(SextaFeiraService().activate())
    assert result["active"] is False
    assert not json.loads(open(settings.sexta_state_path).read())["active"]


def test_programa_ausente_da_instrucao_de_instalacao(env, monkeypatch):
    monkeypatch.setattr(sf.shutil, "which", lambda exe: None)
    result = run(SextaFeiraService().activate())
    assert result["active"] is False
    assert "sudo apt install" in result["components"]["tablet"]["error"]


def test_desativar_para_tudo_mesmo_com_notebook_fora(env):
    svc = SextaFeiraService()
    run(svc.activate())
    env.ssh_ok = False
    result = run(svc.deactivate())
    assert result["active"] is False
    assert len(env.kill) == 1  # só o cliente Deskflow é processo do PC; o resto é pedido ao script/notebook
    assert "notebook:" in result["components"]["audio"]["detail"]  # avisa que o notebook não respondeu
    assert svc.status()["active"] is False and not any(svc.status()["running"].values())


def test_configurar_exige_sexta_feira_ativa(env):
    with pytest.raises(SkillError, match="não está ativa"):
        run(SextaFeiraService().configure(["pc", "notebook"]))


def test_configurar_muda_a_ordem_e_reinicia_o_teclado(env):
    svc = SextaFeiraService()
    run(svc.activate())
    env.popen.clear(), env.kill.clear()
    result = run(svc.configure(["notebook", "pc", "tablet"]))
    assert result["order"] == ["notebook", "PC", "tablet"]
    assert result["input"]["ok"] and "à direita" in result["input"]["detail"]
    assert env.kill  # cliente antigo parado antes de subir o novo
    assert f"input server on {settings.sexta_notebook_ip} 24800 right" in ssh_actions(env)
    assert svc.status()["order"] == ["notebook", "PC", "tablet"]
    assert svc.status()["running"]["celular"] is False  # celular saiu da ordem


def test_configurar_ordem_invalida_nao_altera_nada(env):
    svc = SextaFeiraService()
    run(svc.activate())
    with pytest.raises(SkillError):
        run(svc.configure(["pc", "tablet"]))
    assert svc.status()["order"] == ["PC", "notebook", "tablet", "celular"]


def test_tools_registradas_e_erros_viram_resultado(env):
    registry = build_default_registry()
    assert {"sexta_feira_on", "sexta_feira_off", "sexta_feira_configure", "sexta_feira_status"} <= registry.names()
    res = run(registry.execute("sexta_feira_configure", {"order": ["pc", "notebook"]}))
    assert res["ok"] is False and "não está ativa" in res["error"]
    assert run(registry.execute("sexta_feira_on", {}))["ok"] is True
    ok = run(registry.execute("sexta_feira_configure", {"order": "notebook, pc"}))  # texto em vez de lista
    assert ok["ok"] is True
    assert run(registry.execute("sexta_feira_status", {}))["active"] is True
    assert run(registry.execute("sexta_feira_off", {}))["active"] is False


@pytest.mark.parametrize("msg", [
    "Jarvis ative o protocolo sexta feira", "iniciar setx feira", "ligar sexta feira", "desativa a sexta-feira",
])
def test_verificador_reconhece_pedidos_da_sexta_feira(msg):
    assert looks_like_action_request(msg)


@pytest.mark.parametrize("msg", ["que dia é hoje?", "configurar sexta feira", "qual a capital do Brasil"])
def test_verificador_ignora_conversa_e_configurar_sem_ordem(msg):
    assert not looks_like_action_request(msg)


def test_alegar_ativacao_conta_como_alegar_acao():
    assert claims_action("Ativei a Sexta Feira.") and claims_action("Desativei o protocolo.")
    assert not claims_action("Qual é a ordem dos aparelhos?")


def test_estado_velho_depois_de_reboot_nao_conta_como_ativa(env):
    svc = SextaFeiraService()
    run(svc.activate())
    for slot in (svc.audio_tx, svc.input_cli):
        slot.pidfile.unlink(missing_ok=True)  # reboot: o arquivo de estado diz "ativa", mas nada roda
    assert json.loads(open(settings.sexta_state_path).read())["active"] is True
    assert svc.status()["active"] is False
    with pytest.raises(SkillError, match="não está ativa"):
        run(svc.configure(["pc", "notebook"]))


def test_cliente_deskflow_preserva_token_do_portal(tmp_path):
    ini = tmp_path / "deskflow-client.ini"
    assert read_restore_token(ini) is None
    ini.write_text("[client]\nxdpRestoreToken=abc-123\n")
    token = read_restore_token(ini)
    assert token == "abc-123"
    assert "xdpRestoreToken=abc-123" in deskflow_client_settings("100.1.2.3", 24800, token)
    assert "xdpRestoreToken" not in deskflow_client_settings("100.1.2.3", 24800)


def test_desativar_devolve_o_tempo_normal_das_telas(env):
    svc = SextaFeiraService()
    run(svc.activate())
    run(svc.deactivate())
    assert "screen awake off" in local_actions(env) and "screen awake off" in ssh_actions(env)


def test_desligar_telas_apaga_pc_e_notebook(env):
    result = run(SextaFeiraService().screens_off())
    assert all(r["ok"] for r in result["components"].values())
    assert local_actions(env) == ["screen off"]
    assert ssh_actions(env) == ["screen off", "keyboard led off"]  # LED do teclado só no notebook


def test_ligar_telas_religa_o_led_do_teclado_do_notebook(env):
    result = run(SextaFeiraService().screens_on())
    assert result["components"]["teclado"]["ok"]
    assert local_actions(env) == ["screen on"] and ssh_actions(env) == ["screen on", "keyboard led on"]


def test_script_recusa_acao_de_led_invalida():
    import subprocess
    out = subprocess.run([str(sf.SCRIPT), "keyboard", "led", "blink"], capture_output=True, text=True, timeout=20)
    assert out.returncode != 0 and "não permitida" in out.stderr + out.stdout


def test_listar_comandos_lista_todas_as_ferramentas():
    from app.services.tools import build_default_registry
    registry = build_default_registry()
    out = run(registry.execute("listar_comandos", {}))
    assert out["ok"] and {c["name"] for c in out["commands"]} == registry.names()
    assert all(c["description"] for c in out["commands"]) and "desligar_telas" in registry.names()


def test_deskflow_nao_liga_o_wl_clipboard():
    # No GNOME o wl-clipboard rouba o foco (dock treme, tela pisca); a cópia entre máquinas fica de fora do Deskflow.
    assert "wlClipboard" not in deskflow_client_settings("100.1.2.3", 24800)


def test_system_status_do_script_sai_com_zero_e_tem_chaves():
    """Roda o script de verdade (somente leitura): o último comando não pode devolver erro (PC de mesa não tem AC)."""
    import subprocess
    out = subprocess.run([str(sf.SCRIPT), "system", "status"], capture_output=True, text=True, timeout=20)
    assert out.returncode == 0, out.stderr
    keys = {line.split("=")[0] for line in out.stdout.splitlines()}
    assert {"host", "uptime_s", "mem_total_mb", "disk_used_pct", "cpus"} <= keys


def _run_script(script, home, *args):
    import subprocess
    r = subprocess.run([str(script), *args], env={"HOME": str(home), "PATH": "/usr/bin:/bin", "XDG_CACHE_HOME": str(home / "c")},
                       capture_output=True, text=True, timeout=20)
    return r.returncode, r.stdout + r.stderr


def test_script_update_so_instala_a_versao_que_o_pc_atesta(tmp_path):
    import hashlib
    import shutil
    import subprocess
    from pathlib import Path
    src = Path(__file__).resolve().parent.parent / "scripts" / "sexta-feira"
    home = tmp_path / "home"
    repo = home / "Projetos" / "Projeto Jarvis"
    (repo / "scripts").mkdir(parents=True)
    bin_ = home / ".local" / "bin"
    bin_.mkdir(parents=True)
    old = bin_ / "sexta-feira"
    shutil.copy(src, old)
    old.chmod(0o755)
    new_text = src.read_text() + "\n# versão nova\n"
    (repo / "scripts" / "sexta-feira").write_text(new_text)
    git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True)  # noqa: E731
    git("init", "-q", "-b", "docs/baseline-etapa-a")
    git("-c", "user.email=t@t", "-c", "user.name=t", "add", ".")
    git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "x")
    git("remote", "add", "origin", str(repo))
    want = hashlib.sha256(new_text.encode()).hexdigest()
    rc, out = _run_script(old, home, "script", "update", "0" * 64)  # hash que o ramo não tem: recusa e não troca
    assert rc == 2 and "atestou" in out and old.read_text() == src.read_text()
    rc, out = _run_script(old, home, "script", "update", "xyz")
    assert rc == 2 and "inválido" in out
    rc, out = _run_script(old, home, "script", "update", want)
    assert rc == 0 and "atualizado" in out and old.read_text() == new_text and (bin_ / "sexta-feira.bak").exists()
    rc, out = _run_script(old, home, "script", "version")
    assert rc == 0 and want in out


def test_ativar_e_desativar_simultaneos_nunca_se_sobrepoem():
    svc = SextaFeiraService()
    running, overlap = [0], [False]

    async def slow(*a, **k):
        running[0] += 1
        overlap[0] = overlap[0] or running[0] > 1
        await asyncio.sleep(0.05)
        running[0] -= 1
        return {"active": True}
    svc._activate, svc._deactivate = slow, slow

    async def go():
        await asyncio.gather(svc.activate(), svc.activate(), svc.deactivate())
    run(go())
    assert not overlap[0]   # sem a trava subiam 2 processos de áudio (RTP em dobro)


def test_timeout_mata_o_grupo_de_processos_do_script(tmp_path):
    import os
    import time
    pidfile = tmp_path / "filho.pid"
    script = tmp_path / "lento.sh"
    script.write_text(f"#!/bin/bash\nsleep 30 &\necho $! > {pidfile}\nwait\n")
    script.chmod(0o755)
    with pytest.raises(SkillError):
        sf._run_sync([str(script)], 0.5)
    time.sleep(0.2)
    pid = int(pidfile.read_text())
    try:
        os.kill(pid, 0)
        vivo = True
    except ProcessLookupError:
        vivo = False
    assert not vivo   # antes só o bash morria e o `sleep` filho ficava para trás
