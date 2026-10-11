import asyncio
import json
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.services.agent import claims_action, looks_like_action_request
from app.services.skills import sexta_feira as sf
from app.services.skills.base import SkillError
from app.services.skills.sexta_feira import (
    SextaFeiraService, _check_tailnet_ip, deskflow_config, normalize_device, validate_order,
)
from app.services.tools import build_default_registry


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Nada de processo, SSH ou adb de verdade: só registra o que seria feito. Estado e pidfiles vão para tmp_path."""
    monkeypatch.setattr(settings, "sexta_state_path", str(tmp_path / "state.json"))
    monkeypatch.setattr(settings, "sexta_run_dir", str(tmp_path / "run"))
    monkeypatch.setattr(sf.shutil, "which", lambda exe: f"/usr/bin/{exe}")
    log = SimpleNamespace(run=[], popen=[], kill=[], adb_ok=True, ssh_ok=True)

    async def fake_run(argv, timeout):
        log.run.append(argv)
        if argv[0] == "adb" and argv[1] == "connect":
            return (0, f"connected to {argv[2]}") if log.adb_ok else (0, f"failed to connect to {argv[2]}")
        if argv[0] == "ssh":
            return (0, "ok") if log.ssh_ok else (255, "Connection refused")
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


def test_aliases_e_ordem():
    assert normalize_device("Celular") == "phone" and normalize_device("Tab S10") == "tablet"
    assert normalize_device("Computador") == "pc" and normalize_device("Notebook ") == "notebook"
    with pytest.raises(SkillError):
        normalize_device("geladeira")
    assert validate_order(["notebook", "PC", "tablet"]) == ["notebook", "pc", "tablet"]
    assert validate_order("pc, notebook e celular") == ["pc", "notebook", "phone"]
    with pytest.raises(SkillError, match="só pode aparecer uma vez"):
        validate_order(["pc", "notebook", "pc"])
    with pytest.raises(SkillError, match="PC precisa"):
        validate_order(["notebook", "tablet"])
    with pytest.raises(SkillError):
        validate_order([])


def test_layout_do_deskflow_segue_a_ordem():
    pc_esq = deskflow_config(["pc", "notebook"])
    assert "pc:\n\t\tright = notebook" in pc_esq and "notebook:\n\t\tleft = pc" in pc_esq
    pc_dir = deskflow_config(["notebook", "tablet", "pc"])  # tablet é janela do scrcpy: não entra no Deskflow
    assert "pc:\n\t\tleft = notebook" in pc_dir and "notebook:\n\t\tright = pc" in pc_dir
    assert "tablet" not in pc_dir
    assert deskflow_config(["pc", "tablet"]) is None


def test_servidor_deskflow_escuta_so_na_tailnet_e_usa_o_layout(env):
    run(SextaFeiraService().activate())
    argv = next(a for a, _ in env.popen if a[0] == "deskflow-core")
    assert argv[1:2] == ["server"] and "-s" in argv and "--new-instance" in argv
    ini = open(argv[argv.index("-s") + 1]).read()
    assert f"interface={settings.sexta_pc_ip}" in ini and "tlsEnabled=false" in ini and "screenName=pc" in ini
    assert "externalConfigFile=" in ini and "deskflow-layout.conf" in ini


def test_so_ip_da_tailnet():
    assert _check_tailnet_ip("100.64.0.13") == "100.64.0.13"
    for bad in ["8.8.8.8", "192.168.0.1", "100.128.0.1", "100.100.1.1; id", "::1", "pc"]:
        with pytest.raises(SkillError):
            _check_tailnet_ip(bad)


def test_ativar_liga_tudo_e_persiste(env):
    result = run(SextaFeiraService().activate())
    assert result["active"] is True
    assert set(result["components"]) == {"audio", "input", "tablet", "celular"}
    assert all(r["ok"] for r in result["components"].values())
    started = [a[0] for a, _ in env.popen]
    assert started.count("pipewire") == 1 and started.count("deskflow-core") == 1 and started.count("scrcpy") == 2
    assert set(ssh_actions(env)) == {f"audio on {settings.sexta_pc_ip} 46000", f"input on {settings.sexta_pc_ip} 24800"}
    assert all(kw["start_new_session"] and not kw.get("shell") for _, kw in env.popen)
    assert json.loads(open(settings.sexta_state_path).read())["active"] is True
    assert any("rtp-source.conf" in " ".join(a) for a, _ in env.popen)
    rx = open(f"{settings.sexta_run_dir}/rtp-source.conf").read()
    assert "source.ip = 0.0.0.0" in rx and "local.ifname = tailscale0" in rx  # IP fixo faria o PipeWire ignorar o notebook


def test_comandos_ao_notebook_so_levam_acoes_fixas(env):
    run(SextaFeiraService().activate())
    for argv in (a for a in env.run if a[0] == "ssh"):
        assert "BatchMode=yes" in argv and "IdentitiesOnly=yes" in argv
        assert not set(";|&$`<>\n") & set(argv[-1])


def test_falha_de_um_componente_nao_derruba_os_outros(env):
    env.adb_ok = False
    result = run(SextaFeiraService().activate())
    assert result["active"] is True  # áudio e teclado seguem
    assert result["components"]["audio"]["ok"] and result["components"]["input"]["ok"]
    assert not result["components"]["tablet"]["ok"] and "adb tcpip" in result["components"]["tablet"]["error"]


def test_tudo_falhando_nao_marca_como_ativa(env):
    env.adb_ok = env.ssh_ok = False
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
    assert len(env.kill) == 4  # receptor RTP, servidor Deskflow, 2 scrcpy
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
    assert env.kill  # servidor antigo parado antes de subir o novo
    assert "left = notebook" in open(f"{settings.sexta_run_dir}/deskflow-layout.conf").read()
    assert svc.status()["order"] == ["notebook", "PC", "tablet"]
    assert svc.status()["running"]["celular"] is False  # celular saiu da ordem


def test_configurar_ordem_invalida_nao_altera_nada(env):
    svc = SextaFeiraService()
    run(svc.activate())
    with pytest.raises(SkillError):
        run(svc.configure(["notebook", "tablet"]))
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
    for slot in (svc.audio_rx, svc.input_srv, *svc.android.values()):
        slot.pidfile.unlink(missing_ok=True)  # reboot: o arquivo de estado diz "ativa", mas nada roda
    assert json.loads(open(settings.sexta_state_path).read())["active"] is True
    assert svc.status()["active"] is False
    with pytest.raises(SkillError, match="não está ativa"):
        run(svc.configure(["pc", "notebook"]))
